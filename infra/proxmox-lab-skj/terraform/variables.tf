variable "proxmox_endpoint" {
  type        = string
  description = "Proxmox VE API URL (e.g., https://10.10.10.2:8006/)"
}

variable "proxmox_api_token" {
  type        = string
  sensitive   = true
  description = "Proxmox VE API token (user@pam!token=secret)"
}

variable "proxmox_insecure" {
  type    = bool
  default = false
}

variable "proxmox_host_1" {
  type    = string
  default = "pve-skj-01"
}

variable "proxmox_host_2" {
  type    = string
  default = "pve-skj-02"
}

variable "ubuntu_template_vmid" {
  type    = number
  default = 9000
}

variable "ssd_datastore" {
  type    = string
  default = "local-lvm"
}

variable "data_datastore" {
  type    = string
  default = "skj-hdd-pool"
}

variable "vm_bridge" {
  type    = string
  default = "vmbr0"
}

variable "ssh_public_key" {
  type        = string
  description = "Operator SSH public key for Lab SKJ management access (VLAN 10)"
}
