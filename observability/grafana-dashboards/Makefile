.RECIPEPREFIX = >
.PHONY: fetch generate build validate apply

fetch:
> ./scripts/fetch-and-sanitize.sh

generate:
> python3 ./scripts/generate-seaweedfs-dashboard.py
> python3 ./scripts/generate-alloy-dashboard.py
> python3 ./scripts/generate-k8s-logs-dashboard.py
> python3 ./scripts/generate-cilium-envoy-dashboard.py
> python3 ./scripts/generate-ebpf-apm-dashboard.py
> python3 ./scripts/generate-pyroscope-dashboard.py

build: fetch generate

validate:
> kubectl kustomize . > /dev/null
> @echo "[OK] Kustomize manifests hợp lệ 100%!"

apply: validate
> kubectl apply --server-side -k .
