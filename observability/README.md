# Enterprise Cloud-Native Observability Platform (LGTM+P)

Hệ thống giám sát toàn diện **Metrics – Logs – Traces – Continuous Profiling** thiết kế theo kiến trúc **Modular Pillars + ArgoCD App-of-Apps** dành cho cụm Kubernetes On-Premise (RHEL 10, Kernel 6.12, Cilium eBPF CNI, Longhorn & SeaweedFS S3) hoạt động sau Corporate Proxy.

---

## 1. Kiến trúc Tổng thể & Luồng Đồng bộ (ArgoCD Sync Waves)

Chỉ cần apply duy nhất file `bootstrap-root-app.yaml`, ArgoCD sẽ tự động dàn dựng toàn bộ nền tảng theo thứ tự ưu tiên:

| Sync Wave | ArgoCD Application | Đường dẫn Nguồn | Chức năng chính |
|---|---|---|---|
| **Wave 0** | `observability-shared-access` | `00-shared-access/` | Cilium Gateway `HTTPRoute`, `Mailpit` SMTP/Webmail, Cross-NS `NetworkPolicy`, và bộ Datasources liên kết chéo (`Prometheus ⇄ Tempo ⇄ Loki ⇄ Pyroscope`). |
| **Wave 1** | `kube-prometheus-stack` | `pillars/01-metrics/values.yaml` | Prometheus (TSDB + Exemplars + Remote Write Receiver), Alertmanager & Grafana 13 (Sidecar Provisioning). |
| **Wave 1** | `loki` | `pillars/02-logs/values.yaml` | Cụm Loki 3.7 `SimpleScalable` (Write/Read/Backend + Memcached) chuẩn TSDB `v13` lưu trên SeaweedFS S3. |
| **Wave 1** | `tempo` | `pillars/03-traces/values.yaml` | Grafana Tempo 3.1 lưu `vParquet` trên SeaweedFS S3, tích hợp `metrics-generator` sinh Service Graph & Span RED Metrics. |
| **Wave 1** | `pyroscope` | `pillars/04-profiling/values.yaml` | Grafana Pyroscope 2.5 lưu biểu đồ lửa CPU Flamegraph trên SeaweedFS S3. |
| **Wave 2** | `observability-metrics-configs` | `pillars/01-metrics/kustomize/` | `ServiceMonitor`, `PodMonitor`, `ScrapeConfig` (External HAProxy LBs) & bộ `PrometheusRule` + `AlertmanagerConfig`. |
| **Wave 2** | `grafana-alloy` | `pillars/05-collectors/values.yaml` | DaemonSet thu thập Containerd CRI Logs trên toàn bộ Nodes (dùng `structured_metadata` chống phình Index). |
| **Wave 2** | `grafana-alloy-ebpf` | `pillars/05-collectors/ebpf-values.yaml` | DaemonSet đặc quyền trên Dataplane Nodes chạy **Zero-Code eBPF Tracing (`beyla.ebpf`)** & **CPU Profiling (`pyroscope.ebpf`)**. |
| **Wave 3** | `grafana-dashboards` | `grafana-dashboards/` | Toàn bộ kho **Dashboard-as-Code** chia theo 6 thư mục chức năng (`00`–`04`, `90`). |

---

## 2. Điều kiện Tiên quyết Hạ tầng (Day-0 Prerequisites)

Trước khi triển khai lên một cụm Kubernetes mới, cần đảm bảo **4 điều kiện nền** sau (nằm ngoài phạm vi GitOps):

### 2.1. Gán nhãn Node Dataplane
Các thành phần xử lý dữ liệu nặng (`Loki`, `Tempo`, `Pyroscope`, `alloy-ebpf`) yêu cầu nhãn `node-role.lab/dataplane=true` để tránh ảnh hưởng tới Control Plane thuần:
```bash
kubectl label nodes si0vm13254 si0vm13257 si0vm13258 node-role.lab/dataplane=true --overwrite
```

### 2.2. Tinh chỉnh Kernel `sysctl` trên các Node RHEL 10 (CIS Hardened)
Trên các bản RHEL áp dụng CIS Hardening mặc định (`kptr_restrict=2`), cần cấu hình `/etc/sysctl.d/99-ebpf-observability.conf` trên các Node để Cilium CNI và eBPF Profiler hoạt động ổn định:
```ini
net.ipv4.conf.all.rp_filter = 0
net.ipv4.conf.default.rp_filter = 0
kernel.kptr_restrict = 1
kernel.perf_event_paranoid = 1
```
*(Áp dụng bằng lệnh `sysctl --system`).*

### 2.3. Cấu hình Proxy & OCI Registry trên ArgoCD
* Deployment `argocd-repo-server` cần được khai báo `HTTP_PROXY` / `HTTPS_PROXY` và `NO_PROXY` nội bộ để kéo được Helm chart từ Internet.
* Đăng ký OCI Registry `ghcr.io` (Type: `helm`, Enable OCI: `true`) và Git Repo nội bộ trong ArgoCD.

### 2.4. Khởi tạo SeaweedFS S3 Buckets, IAM & Kubernetes Secrets (Zero-Secret-in-Git)
Toàn bộ khóa S3 không lưu trong Git mà được sinh tự động qua script bất biến đi kèm:
```bash
# Tuỳ chọn: Truyền sẵn link Ping của External Dead Man's Switch (Healthchecks trên VM ngoài cụm)
export WATCHDOG_PING_URL="http://10.62.107.236/ping/<UUID-CUA-BAN>"

# Tự động tạo namespace, cấp quyền IAM tối thiểu cho 5 S3 buckets và sinh K8s Secrets
./scripts/bootstrap-day0.sh
```

---

## 3. Kích hoạt Triển khai Tự động (Day-1 GitOps Deployment)

Sau khi hoàn tất bước `bootstrap-day0.sh`, kích hoạt toàn bộ nền tảng chỉ bằng **1 lệnh duy nhất**:

```bash
kubectl apply -f bootstrap-root-app.yaml
```
*(Lưu ý: Ứng dụng `kube-prometheus-stack` chủ đích để chế độ Manual Sync nhằm bảo vệ StatefulSet TSDB — trong lần cài đặt đầu tiên hoặc khi sửa `pillars/01-metrics/values.yaml`, bấm **Sync** 1 lần trên ArgoCD UI).*

---

## 4. Danh mục Điểm truy cập Dịch vụ

| Dịch vụ | Địa chỉ truy cập | Ghi chú |
|---|---|---|
| **Grafana UI** | `https://grafana.lab-tud.rb-ias.bosch.com` | Cổng giao diện hợp nhất (Metrics, Logs, Traces, Flamegraphs). |
| **Prometheus UI** | `https://prometheus.lab-tud.rb-ias.bosch.com` | Kiểm tra Targets, TSDB Status & PromQL Rules. |
| **Alertmanager UI** | `https://alertmanager.lab-tud.rb-ias.bosch.com` | Quản lý trạng thái Alerts & tạo Silences bảo trì. |
| **Mailpit Webmail** | `https://mailpit.lab-tud.rb-ias.bosch.com` | Hộp thư nhận cảnh báo `[WARNING]` / `[CRITICAL]` nội bộ Lab. |
| **Dead Man's Switch** | `https://10.62.107.236` | Container `Healthchecks` độc lập ngoài cụm K8s canh gác nhịp tim `Watchdog`. |

---

## 5. Quy trình Vận hành & Mở rộng Hàng ngày (Day-2 Operations)

* **Cập nhật hoặc sinh mới Dashboards-as-Code:**
  ```bash
  make -C grafana-dashboards build validate
  git add grafana-dashboards/ && git commit -m "chore(dashboards): rebuild dashboards" && git push
  ```
* **Mở rộng Zero-Code eBPF Tracing/Profiling cho ứng dụng mới:**
  * Nếu đặt tên Namespace mới theo chuẩn tiền tố **`iro-lab-*`**: `alloy-ebpf` **tự động phát hiện 100%**, không cần sửa cấu hình.
  * Nếu dùng tên Namespace khác: Bổ sung tên namespace vào khối `discovery` trong `pillars/05-collectors/ebpf-values.yaml` rồi `git push` (`config-reloader` sẽ tự nạp nóng không cần restart Pod).
  * Mẹo mở khóa tên hàm JIT cho ứng dụng **.NET C#**: Thêm biến môi trường `DOTNET_PerfMapEnabled=1` vào Deployment của ứng dụng.
