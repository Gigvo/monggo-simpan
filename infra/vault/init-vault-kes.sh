#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VAULT_CONTAINER="${VAULT_CONTAINER:-vm-control-vault}"
INIT_KEYS_FILE="${SCRIPT_DIR}/init-keys.json"

echo "Checking Vault status in container ${VAULT_CONTAINER}..."
if ! docker ps --format '{{.Names}}' | grep -qx "${VAULT_CONTAINER}"; then
  echo "Vault container ${VAULT_CONTAINER} is not running. Start stack first with 'make up'." >&2
  exit 1
fi

INIT_STATUS=$(docker exec "${VAULT_CONTAINER}" vault status -format=json 2>/dev/null || true)
IS_INITIALIZED=$(echo "${INIT_STATUS}" | python3 -c "import sys,json; print(json.load(sys.stdin).get('initialized', False))" 2>/dev/null || echo "False")

if [[ "${IS_INITIALIZED}" != "True" ]]; then
  echo "Initializing Vault (1 key share, threshold 1 for Lab SKJ dev/pilot)..."
  docker exec "${VAULT_CONTAINER}" vault operator init -key-shares=1 -key-threshold=1 -format=json > "${INIT_KEYS_FILE}"
  chmod 600 "${INIT_KEYS_FILE}"
fi

UNSEAL_KEY=$(python3 -c "import json; print(json.load(open('${INIT_KEYS_FILE}'))['unseal_keys_b64'][0])")
ROOT_TOKEN=$(python3 -c "import json; print(json.load(open('${INIT_KEYS_FILE}'))['root_token'])")

echo "Unsealing Vault..."
docker exec "${VAULT_CONTAINER}" vault operator unseal "${UNSEAL_KEY}" >/dev/null

echo "Configuring KV v2 engine and AppRole for MinIO KES..."
docker exec -e VAULT_TOKEN="${ROOT_TOKEN}" "${VAULT_CONTAINER}" sh -c '
  vault secrets enable -path=kv kv-v2 2>/dev/null || true
  vault auth enable approle 2>/dev/null || true
  cat <<POLICY | vault policy write kes-policy -
path "kv/data/kes/*" {
  capabilities = ["create", "read", "update", "delete", "list"]
}
path "kv/metadata/kes/*" {
  capabilities = ["list", "read", "delete"]
}
POLICY
  vault write auth/approle/role/kes-role token_policies="kes-policy" token_ttl=1h token_max_ttl=4h >/dev/null
'

ROLE_ID=$(docker exec -e VAULT_TOKEN="${ROOT_TOKEN}" "${VAULT_CONTAINER}" vault read -field=role_id auth/approle/role/kes-role/role-id)
SECRET_ID=$(docker exec -e VAULT_TOKEN="${ROOT_TOKEN}" "${VAULT_CONTAINER}" vault write -f -field=secret_id auth/approle/role/kes-role/secret-id)

echo "Vault initialized & unsealed. KES AppRole provisioned:"
echo "  KES_VAULT_APPROLE_ID=${ROLE_ID}"
echo "  KES_VAULT_APPROLE_SECRET=<stored in Vault; export before starting --profile kms>"
echo "  Create master key once KES is up: kes key create skj-s3-master-key"
