#!/usr/bin/env bash
set -euo pipefail
export MSYS_NO_PATHCONV=1
export MSYS2_ARG_CONV_EXCL="*"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"
NGINX_CERTS_DIR="certs"
VAULT_CERTS_DIR="../vault/certs"

mkdir -p "${NGINX_CERTS_DIR}" "${VAULT_CERTS_DIR}"

if [[ -f "${NGINX_CERTS_DIR}/s3.labskj.internal.crt" && -f "${VAULT_CERTS_DIR}/kes.crt" ]]; then
  echo "TLS certificates already exist. Skipping generation."
  exit 0
fi

echo "Generating Lab SKJ Root CA..."
openssl genrsa -out "${NGINX_CERTS_DIR}/labskj-ca.key" 4096
openssl req -x509 -new -nodes -key "${NGINX_CERTS_DIR}/labskj-ca.key" -sha256 -days 825 \
  -subj "/C=ID/ST=DIY/L=Yogyakarta/O=UGM Lab SKJ/OU=Monggo Simpan/CN=LabSKJ-Root-CA" \
  -out "${NGINX_CERTS_DIR}/labskj-ca.crt"

cat > "${NGINX_CERTS_DIR}/s3.ext" <<'EOF'
authorityKeyIdentifier=keyid,issuer
basicConstraints=CA:FALSE
keyUsage = digitalSignature, nonRepudiation, keyEncipherment, dataEncipherment
subjectAltName = @alt_names

[alt_names]
DNS.1 = s3.labskj.internal
DNS.2 = localhost
DNS.3 = nginx
IP.1 = 127.0.0.1
IP.2 = 10.10.30.10
EOF

echo "Generating Nginx TLS 1.3 leaf certificate for s3.labskj.internal..."
openssl genrsa -out "${NGINX_CERTS_DIR}/s3.labskj.internal.key" 2048
openssl req -new -key "${NGINX_CERTS_DIR}/s3.labskj.internal.key" \
  -subj "/C=ID/ST=DIY/L=Yogyakarta/O=UGM Lab SKJ/OU=Edge/CN=s3.labskj.internal" \
  -out "${NGINX_CERTS_DIR}/s3.labskj.internal.csr"
openssl x509 -req -in "${NGINX_CERTS_DIR}/s3.labskj.internal.csr" \
  -CA "${NGINX_CERTS_DIR}/labskj-ca.crt" -CAkey "${NGINX_CERTS_DIR}/labskj-ca.key" -CAcreateserial \
  -out "${NGINX_CERTS_DIR}/s3.labskj.internal.crt" -days 365 -sha256 -extfile "${NGINX_CERTS_DIR}/s3.ext"

cat > "${VAULT_CERTS_DIR}/kes.ext" <<'EOF'
authorityKeyIdentifier=keyid,issuer
basicConstraints=CA:FALSE
keyUsage = digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth, clientAuth
subjectAltName = @alt_names

[alt_names]
DNS.1 = kes
DNS.2 = localhost
IP.1 = 127.0.0.1
IP.2 = 10.10.20.9
EOF

echo "Generating KES TLS certificate..."
openssl genrsa -out "${VAULT_CERTS_DIR}/kes.key" 2048
openssl req -new -key "${VAULT_CERTS_DIR}/kes.key" \
  -subj "/C=ID/ST=DIY/L=Yogyakarta/O=UGM Lab SKJ/OU=KMS/CN=kes" \
  -out "${VAULT_CERTS_DIR}/kes.csr"
openssl x509 -req -in "${VAULT_CERTS_DIR}/kes.csr" \
  -CA "${NGINX_CERTS_DIR}/labskj-ca.crt" -CAkey "${NGINX_CERTS_DIR}/labskj-ca.key" -CAcreateserial \
  -out "${VAULT_CERTS_DIR}/kes.crt" -days 365 -sha256 -extfile "${VAULT_CERTS_DIR}/kes.ext"

cp "${NGINX_CERTS_DIR}/labskj-ca.crt" "${VAULT_CERTS_DIR}/labskj-ca.crt"
rm -f "${NGINX_CERTS_DIR}"/*.csr "${NGINX_CERTS_DIR}/s3.ext" "${VAULT_CERTS_DIR}"/*.csr "${VAULT_CERTS_DIR}/kes.ext"
chmod 600 "${NGINX_CERTS_DIR}"/*.key "${VAULT_CERTS_DIR}"/*.key

echo "TLS certificates generated in ${SCRIPT_DIR}/${NGINX_CERTS_DIR} and $(cd "${VAULT_CERTS_DIR}" && pwd)."
