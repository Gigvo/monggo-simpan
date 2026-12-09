"""Generate Restic AES-256 zero-knowledge backup commands and systemd timer units (Cuplikan 2.3)."""

from app.config import settings
from app.schemas import ResticBundleResponse


def build_restic_bundle(bucket_name: str, access_key_id: str = "SKJ_CLIENT_KEY") -> ResticBundleResponse:
    """Generate ready-to-run Zsh commands and systemd timer for automated encrypted backups."""
    endpoint = settings.s3_public_endpoint.rstrip("/")
    repo_uri = f"s3:{endpoint}/{bucket_name}"

    zsh_commands = f"""# 1. Konfigurasi kredensial & repositori Restic (Zero-Knowledge AES-256)
export AWS_ACCESS_KEY_ID="{access_key_id}"
export AWS_SECRET_ACCESS_KEY="<MASUKKAN_SECRET_KEY_ANDA>"
export RESTIC_PASSWORD="<MASUKKAN_PASSPHRASE_ENKRIPSI_LOKAL>"
export RESTIC_REPOSITORY="{repo_uri}"

# 2. Inisialisasi repositori (jalankan sekali saja)
restic init

# 3. Backup inkremental terdeduplikasi & terenkripsi ke bucket WORM
restic backup ~/data-penting --exclude-caches --tag harian

# 4. Kebijakan retensi: 14 harian & 4 mingguan
restic forget --keep-daily 14 --keep-weekly 4 --prune
"""

    restore_verify = f"""export AWS_ACCESS_KEY_ID="{access_key_id}"
export AWS_SECRET_ACCESS_KEY="<MASUKKAN_SECRET_KEY_ANDA>"
export RESTIC_PASSWORD="<MASUKKAN_PASSPHRASE_ENKRIPSI_LOKAL>"
export RESTIC_REPOSITORY="{repo_uri}"

mkdir -p /tmp/restic-verify
restic restore latest --target /tmp/restic-verify
find /tmp/restic-verify -type f -exec sha256sum {{}} +
"""

    systemd_service = f"""[Unit]
Description=Monggo Simpan Automated Restic Backup ({bucket_name})
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
EnvironmentFile=/etc/monggo-simpan/restic.env
ExecStart=/usr/bin/restic backup /srv/data-penting --exclude-caches --tag harian
ExecStartPost=/usr/bin/restic forget --keep-daily 14 --keep-weekly 4 --prune
Nice=10
IOSchedulingClass=best-effort
"""

    systemd_timer = f"""[Unit]
Description=Jadwal Backup Harian Restic ke {bucket_name} (02:00 WIB)

[Timer]
OnCalendar=*-*-* 02:00:00
RandomizedDelaySec=15m
Persistent=true

[Install]
WantedBy=timers.target
"""

    return ResticBundleResponse(
        bucket_name=bucket_name,
        repository_uri=repo_uri,
        zsh_commands=zsh_commands,
        restore_verify_commands=restore_verify,
        systemd_service=systemd_service,
        systemd_timer=systemd_timer,
    )
