terraform {
  required_version = ">= 1.6.0"
  required_providers {
    proxmox = {
      source  = "bpg/proxmox"
      version = "~> 0.66"
    }
  }
}

provider "proxmox" {
  endpoint  = var.proxmox_endpoint
  api_token = var.proxmox_api_token
  insecure  = var.proxmox_insecure
}

locals {
  service_vms = {
    "vm-edge-nginx" = {
      node      = var.proxmox_host_1
      vmid      = 210
      cores     = 2
      memory_mb = 4096
      os_gb     = 30
      nics = [
        { bridge = var.vm_bridge, vlan = 30, ip = "10.10.30.10/24", gw = "10.10.30.1" },
        { bridge = var.vm_bridge, vlan = 20, ip = "10.10.20.10/24", gw = null },
        { bridge = var.vm_bridge, vlan = 10, ip = "10.10.10.10/24", gw = null },
      ]
    }
    "vm-control-kms" = {
      node      = var.proxmox_host_1
      vmid      = 211
      cores     = 4
      memory_mb = 8192
      os_gb     = 60
      nics = [
        { bridge = var.vm_bridge, vlan = 10, ip = "10.10.10.11/24", gw = "10.10.10.1" },
        { bridge = var.vm_bridge, vlan = 20, ip = "10.10.20.9/24", gw = null },
      ]
    }
    "vm-observability" = {
      node      = var.proxmox_host_1
      vmid      = 212
      cores     = 4
      memory_mb = 8192
      os_gb     = 100
      nics = [
        { bridge = var.vm_bridge, vlan = 10, ip = "10.10.10.12/24", gw = "10.10.10.1" },
      ]
    }
  }

  minio_nodes = {
    "vm-minio-01" = { vmid = 221, ip_vlan20 = "10.10.20.11/24", ip_vlan10 = "10.10.10.21/24" }
    "vm-minio-02" = { vmid = 222, ip_vlan20 = "10.10.20.12/24", ip_vlan10 = "10.10.10.22/24" }
    "vm-minio-03" = { vmid = 223, ip_vlan20 = "10.10.20.13/24", ip_vlan10 = "10.10.10.23/24" }
    "vm-minio-04" = { vmid = 224, ip_vlan20 = "10.10.20.14/24", ip_vlan10 = "10.10.10.24/24" }
  }
}

resource "proxmox_virtual_environment_vm" "service_nodes" {
  for_each  = local.service_vms
  name      = each.key
  node_name = each.value.node
  vm_id     = each.value.vmid

  clone {
    vm_id = var.ubuntu_template_vmid
  }

  cpu {
    cores = each.value.cores
    type  = "host"
  }

  memory {
    dedicated = each.value.memory_mb
  }

  disk {
    datastore_id = var.ssd_datastore
    interface    = "scsi0"
    size         = each.value.os_gb
    ssd          = true
    discard      = "on"
  }

  dynamic "network_device" {
    for_each = each.value.nics
    content {
      bridge  = network_device.value.bridge
      vlan_id = network_device.value.vlan
      model   = "virtio"
    }
  }

  initialization {
    user_account {
      username = "skjadmin"
      keys     = [var.ssh_public_key]
    }
    dynamic "ip_config" {
      for_each = each.value.nics
      content {
        ipv4 {
          address = ip_config.value.ip
          gateway = ip_config.value.gw
        }
      }
    }
  }
}

resource "proxmox_virtual_environment_vm" "minio_nodes" {
  for_each  = local.minio_nodes
  name      = each.key
  node_name = var.proxmox_host_2
  vm_id     = each.value.vmid

  clone {
    vm_id = var.ubuntu_template_vmid
  }

  cpu {
    cores = 4
    type  = "host"
  }

  memory {
    dedicated = 8192
  }

  # 30 GB SSD OS
  disk {
    datastore_id = var.ssd_datastore
    interface    = "scsi0"
    size         = 30
    ssd          = true
    discard      = "on"
  }

  # 4 x 250 GB Data Disks (4 TB Raw across 4 nodes -> 2.7 TB Effective EC:4)
  dynamic "disk" {
    for_each = [1, 2, 3, 4]
    content {
      datastore_id = var.data_datastore
      interface    = "scsi${disk.value}"
      size         = 250
      discard      = "on"
    }
  }

  network_device {
    bridge  = var.vm_bridge
    vlan_id = 20
    model   = "virtio"
  }

  network_device {
    bridge  = var.vm_bridge
    vlan_id = 10
    model   = "virtio"
  }

  initialization {
    user_account {
      username = "skjadmin"
      keys     = [var.ssh_public_key]
    }
    ip_config {
      ipv4 {
        address = each.value.ip_vlan20
      }
    }
    ip_config {
      ipv4 {
        address = each.value.ip_vlan10
        gateway = "10.10.10.1"
      }
    }
  }
}
