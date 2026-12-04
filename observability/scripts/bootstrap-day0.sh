#!/usr/bin/env bash
# ==============================================================================
# Day-0 Bootstrap Script for LGTM+P Observability Platform (Idempotent)
# Purpose: Initialize namespace, least-privilege SeaweedFS S3 IAM/Buckets,
#          and required Kubernetes Secrets (Zero-Secret-in-Git)
# ==============================================================================
set -euo pipefail

OBS_NS="observability"
SW_NS="seaweedfs"
WATCHDOG_PING_URL="${WATCHDOG_PING_URL:-http://10.62.107.236/ping/REPLACE_WITH_UUID}"

echo ">>> [1/5] Đảm bảo namespace '${OBS_NS}' tồn tại..."
kubectl get ns "${OBS_NS}" >/dev/null 2>&1 || kubectl create ns "${OBS_NS}"

# Hàm lấy Secret cũ nếu đã tồn tại (chống ghi đè làm đứt kết nối Pod đang chạy), nếu chưa có mới sinh ngẫu nhiên
ensure_s3_secret() {
  local secret_name="$1"
  local default_ak="$2"
  local sk=""

  if kubectl get secret "${secret_name}" -n "${OBS_NS}" >/dev/null 2>&1; then
    echo "    [ Giữ nguyên ] Secret '${secret_name}' đã tồn tại."
    sk=$(kubectl get secret "${secret_name}" -n "${OBS_NS}" -o jsonpath='{.data.S3_SECRET_ACCESS_KEY}' | base64 -d)
  else
    sk="$(openssl rand -hex 20)"
    kubectl create secret generic "${secret_name}" -n "${OBS_NS}" \
      --from-literal=S3_ACCESS_KEY_ID="${default_ak}" \
      --from-literal=S3_SECRET_ACCESS_KEY="${sk}"
    echo "    [ Tạo mới ] Đã khởi tạo Secret '${secret_name}'."
  fi
  REPLY_SK="${sk}"
}

echo ">>> [2/5] Khởi tạo K8s Secrets kết nối S3 cho Loki, Tempo & Pyroscope..."
ensure_s3_secret "loki-s3-credentials"      "loki-s3-key";      LOKI_SK="${REPLY_SK}"
ensure_s3_secret "tempo-s3-credentials"     "tempo-s3-key";     TEMPO_SK="${REPLY_SK}"
ensure_s3_secret "pyroscope-s3-credentials" "pyroscope-s3-key"; PYRO_SK="${REPLY_SK}"

echo ">>> [3/5] Cập nhật phân quyền Least-Privilege IAM trong '${SW_NS}/seaweedfs-s3-iam'..."
TMP_IAM="$(mktemp)"
kubectl get secret seaweedfs-s3-iam -n "${SW_NS}" -o jsonpath='{.data.seaweedfs_s3_config}' | base64 -d \
  | jq \
      --arg loki_sk "${LOKI_SK}" \
      --arg tempo_sk "${TEMPO_SK}" \
      --arg pyro_sk "${PYRO_SK}" '
      .identities |= map(select(.name | IN("loki-storage-user", "tempo-storage-user", "pyroscope-storage-user") | not)) + [
        {
          "name": "loki-storage-user",
          "credentials": [{ "accessKey": "loki-s3-key", "secretKey": $loki_sk }],
          "actions": [
            "Read:loki-chunks", "Write:loki-chunks", "List:loki-chunks", "Tagging:loki-chunks", "Admin:loki-chunks",
            "Read:loki-ruler",  "Write:loki-ruler",  "List:loki-ruler",  "Tagging:loki-ruler",  "Admin:loki-ruler",
            "Read:loki-admin",  "Write:loki-admin",  "List:loki-admin",  "Tagging:loki-admin",  "Admin:loki-admin"
          ]
        },
        {
          "name": "tempo-storage-user",
          "credentials": [{ "accessKey": "tempo-s3-key", "secretKey": $tempo_sk }],
          "actions": [
            "Read:tempo-traces", "Write:tempo-traces", "List:tempo-traces", "Tagging:tempo-traces", "Admin:tempo-traces"
          ]
        },
        {
          "name": "pyroscope-storage-user",
          "credentials": [{ "accessKey": "pyroscope-s3-key", "secretKey": $pyro_sk }],
          "actions": [
            "Read:pyroscope-profiles", "Write:pyroscope-profiles", "List:pyroscope-profiles", "Tagging:pyroscope-profiles", "Admin:pyroscope-profiles"
          ]
        }
      ]
    ' > "${TMP_IAM}"

kubectl create secret generic seaweedfs-s3-iam -n "${SW_NS}" \
  --from-file=seaweedfs_s3_config="${TMP_IAM}" \
  --dry-run=client -o yaml | kubectl apply -f -
rm -f "${TMP_IAM}"

echo ">>> [4/5] Cuộn lại seaweedfs-filer (1 lần duy nhất) & khởi tạo đủ 5 S3 Buckets..."
kubectl rollout restart sts/seaweedfs-filer -n "${SW_NS}"
kubectl rollout status sts/seaweedfs-filer -n "${SW_NS}"

kubectl exec -i -n "${SW_NS}" seaweedfs-filer-0 -- \
  weed shell -master=seaweedfs-master.${SW_NS}.svc.cluster.local:9333 -filer=127.0.0.1:8888 << 'WEED_EOF'
s3.bucket.create -name loki-chunks
s3.bucket.create -name loki-ruler
s3.bucket.create -name loki-admin
s3.bucket.create -name tempo-traces
s3.bucket.create -name pyroscope-profiles
s3.bucket.list
WEED_EOF

echo ">>> [5/5] Đảm bảo Secret 'alertmanager-watchdog-webhook' tồn tại..."
if kubectl get secret alertmanager-watchdog-webhook -n "${OBS_NS}" >/dev/null 2>&1; then
  echo "    [ Giữ nguyên ] Secret 'alertmanager-watchdog-webhook' đã tồn tại."
else
  kubectl create secret generic alertmanager-watchdog-webhook -n "${OBS_NS}" \
    --from-literal=url="${WATCHDOG_PING_URL}"
  echo "    [ Tạo mới ] Đã khởi tạo Secret 'alertmanager-watchdog-webhook' (Cập nhật lại khi có UUID thật)."
fi

echo "=== [HOÀN TẤT] Day-0 Bootstrap sẵn sàng 100%! Tiếp theo chạy: kubectl apply -f bootstrap-root-app.yaml ==="
