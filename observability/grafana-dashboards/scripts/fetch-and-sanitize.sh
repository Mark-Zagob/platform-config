#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Danh mục khai báo: "THƯ_MỤC|TÊN_FILE|UID_CỐ_ĐỊNH|GNET_ID"
DASHBOARDS=(
  "01-infra-compute-storage|node-exporter-full|infra-node-exporter|1860"
  "02-infra-networking|haproxy-full|infra-haproxy|12693"
  "01-infra-compute-storage|longhorn|infra-longhorn|16888"
  "02-infra-networking|ingress-nginx|infra-ingress-nginx|9614"
  "03-platform-services|argocd|plat-argocd|14584"
)

for entry in "${DASHBOARDS[@]}"; do
  IFS='|' read -r folder name uid gnet_id <<< "$entry"
  out_file="${BASE_DIR}/${folder}/json/${name}.json"
  tmp_file="$(mktemp)"

  echo ">>> Đang tải [${name}] (Grafana ID: ${gnet_id})..."
  curl -fsSL "https://grafana.com/api/dashboards/${gnet_id}/revisions/latest/download" -o "$tmp_file"

  # 1. Tìm tất cả tên biến input kiểu prometheus trong __inputs và thay thế bằng uid "prometheus"
  prom_vars=$(jq -r '.__inputs[]? | select(.pluginId == "prometheus" or .type == "datasource") | .name' "$tmp_file" || true)
  for var in $prom_vars "DS_PROMETHEUS"; do
    sed -i "s/\${${var}}/prometheus/g; s/\$${var}\b/prometheus/g" "$tmp_file"
  done

  # 2. Chuẩn hóa Schema cho Grafana 13: xóa __inputs/__requires, gán UID cố định, khóa UI
  jq --arg uid "$uid" '
    del(.__inputs, .__requires)
    | .id = null
    | .uid = $uid
    | .editable = false
    | walk(
        if type == "object" and (.datasource? == "prometheus" or .datasource? == "Prometheus") then
          .datasource = {"type": "prometheus", "uid": "prometheus"}
        else . end
      )
  ' "$tmp_file" > "$out_file"

  # 3. Bảo vệ etcd: Nếu file > 700KB thì minify để không bao giờ chạm trần 1MiB của ConfigMap
  file_size=$(stat -c%s "$out_file")
  if [ "$file_size" -gt 700000 ]; then
    echo "    [!] File lớn (${file_size} bytes) -> Tự động nén gọn JSON bảo vệ etcd..."
    jq -c . "$out_file" > "$tmp_file" && mv "$tmp_file" "$out_file"
  else
    rm -f "$tmp_file"
  fi

  echo "    [OK] Đã lưu: ${out_file} ($(stat -c%s "$out_file") bytes)"
done
