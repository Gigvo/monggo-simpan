.PHONY: init-certs up up-kms down logs init-cluster init-vault test-backend test-frontend commission bench backup-321 lint

SHELL := /bin/bash

init-certs:
	chmod +x infra/nginx/generate-certs.sh
	./infra/nginx/generate-certs.sh

up: init-certs
	docker compose up -d --build

up-kms: init-certs
	docker compose -f docker-compose.yml -f docker-compose.kms.yml --profile kms up -d --build

down:
	docker compose --profile kms down

logs:
	docker compose logs -f --tail=100

init-cluster:
	chmod +x infra/minio/init-cluster.sh
	./infra/minio/init-cluster.sh

init-vault:
	chmod +x infra/vault/init-vault-kes.sh
	./infra/vault/init-vault-kes.sh

test-backend:
	cd services/control-plane && uv run pytest --cov=app --cov-report=term-missing --cov-fail-under=80 || (python3 -m pytest --cov=app --cov-report=term-missing --cov-fail-under=80)

test-frontend:
	cd services/web-portal && npm run lint && npx tsc --noEmit && npm test && npm run build

commission:
	python3 scripts/commissioning/run_commissioning.py

bench:
	chmod +x scripts/benchmark/run-network-storage-bench.sh scripts/benchmark/run-warp-bench.sh
	./scripts/benchmark/run-warp-bench.sh

backup-321:
	chmod +x scripts/backup/backup-321-controlplane.sh
	./scripts/backup/backup-321-controlplane.sh

lint:
	docker compose config --quiet
	find scripts infra -name '*.sh' -exec bash -n {} +
	python3 -m py_compile scripts/commissioning/run_commissioning.py
