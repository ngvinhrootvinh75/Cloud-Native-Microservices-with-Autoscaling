# Cloud-Native Microservices with Autoscaling

Đồ án môn **NT533 – Hệ tính toán phân bố**, Nhóm 10, lớp NT533.R12
GVHD: ThS Nguyễn Văn Bảo

Hệ thống gồm 2 microservice (API và Catalogue) và PostgreSQL, triển khai trên **Azure Kubernetes Service (AKS)** với 2 node.
Hệ thống tự co giãn bằng **HPA theo CPU và theo RPS (custom metric)**, được giám sát bằng **Prometheus và Grafana**, và cập nhật không gián đoạn bằng **GitHub Actions và Rolling Update**.

## Thành viên

| Họ tên | MSSV |
|---|---|
| Trần Phú Thành | 24521641 |
| Nguyễn Nhật Long Hưng | 24520611 |
| Nguyễn Nhật Thanh | 24521633 |
| Võ Diệp Thành | 24521644 |

## Kiến trúc

```mermaid
flowchart LR
    U[Client] -->|HTTP| I[Ingress NGINX]
    I --> A[API Service<br/>:8000 · 2–10 Pod]
    A -->|HTTPX| C[Catalogue Service<br/>:8001 · 2–10 Pod]
    C -->|SQL| D[(PostgreSQL 15<br/>:5432 · PVC 5Gi)]

    A -. /metrics .-> P[Prometheus]
    C -. /metrics .-> P
    P --> G[Grafana]
    P --> PA[Prometheus Adapter]
    PA -->|RPS| H1[HPA API]
    MS[Metrics Server] -->|CPU| H1
    MS -->|CPU| H2[HPA Catalogue]
    H1 -.->|scale| A
    H2 -.->|scale| C
```

| Thành phần | Công nghệ |
|---|---|
| Dịch vụ | Python, FastAPI |
| Cơ sở dữ liệu | PostgreSQL 15 (StatefulSet, Azure Disk) |
| Container | Docker, Docker Hub (`thanhfelix/nt533-*`) |
| Điều phối | Kubernetes trên AKS (2 × Standard_B2as_v2) |
| Định tuyến | Ingress NGINX |
| Autoscaling | HPA, Metrics Server, Prometheus Adapter |
| Giám sát | kube-prometheus-stack (Prometheus, Grafana) |
| CI/CD | GitHub Actions, `deploy/deploy.ps1` (rolling update và tự rollback) |
| Kiểm thử tải | k6 (chạy trong cụm) |

## Cấu trúc thư mục

```
api-service/          API gateway (FastAPI) + unit test + API_CONTRACT.md
catalogue-service/    CRUD sản phẩm (FastAPI) + test + script seed
k8s/                  Manifest: Deployment, Service, StatefulSet, Ingress, HPA
monitoring/           Values Helm, ServiceMonitor, dashboard Grafana, Prometheus Adapter
infra/aks-setup.sh    Dựng lại toàn bộ hệ thống trên AKS bằng một lệnh
deploy/deploy.ps1     CD: rolling update và tự rollback khi thất bại
load-tests/           Script k6, Job chạy trong cụm, kết quả từng tuần (results/w4–w8)
docs/                 DATABASE.md, ROLLBACK_AND_VERSIONING.md
.github/workflows/    CI cho API và Catalogue
```

## Chạy ở máy local (không cần Azure)

Yêu cầu: Docker Desktop. File `docker-compose.yml` dựng PostgreSQL, Catalogue Service và API Service trên máy.

```bash
docker compose up --build -d
curl http://localhost:8000/health
curl http://localhost:8000/products
```

Dừng và xóa dữ liệu local: `docker compose down -v`

## Triển khai lên AKS

Yêu cầu: Azure CLI (đã `az login`), kubectl, Helm và một shell bash (Git Bash, WSL hoặc Azure Cloud Shell).

Nếu tài khoản có nhiều subscription, chọn đúng subscription trước:
`az account set --subscription "<tên hoặc ID>"`

Chạy từ thư mục gốc repo:

```bash
export SUBSCRIPTION_ID=$(az account show --query id -o tsv)
bash infra/aks-setup.sh
```

Script sẽ:
1. Tạo resource group `rg-cloud-native-project` và cluster AKS `nt533-aks` (2 node Standard_B2as_v2), bỏ qua nếu đã có.
2. Cài Ingress NGINX. Azure tự cấp Load Balancer và IP public.
3. Cài Prometheus, Grafana (kube-prometheus-stack 92.17.0) và Prometheus Adapter.
4. Triển khai PostgreSQL, API Service, Catalogue Service, HPA và Ingress.
5. In trạng thái Pod, HPA và IP public.

Biến tùy chọn: `RG`, `CLUSTER`, `LOCATION`, `NODE_COUNT`, `NODE_SIZE`, `CREATE_CLUSTER=false` (dùng cluster có sẵn).

Khôi phục dữ liệu mẫu:

```bash
bash k8s/backup-restore.sh restore k8s/backup-cloud.sql
```

Mở Grafana:

```bash
kubectl port-forward -n monitoring svc/prometheus-grafana 3000:80
```

Sau đó truy cập `http://localhost:3000`. Chi tiết xem `monitoring/README.md`.

## Autoscaling

| HPA | Metric | Ngưỡng | Min–Max |
|---|---|---|---|
| `api-service-hpa` (`k8s/hpa.yaml`) | CPU + RPS | 70% + 20 req/s mỗi Pod | 2–10 |
| `catalogue-service-hpa` (`k8s/catalogue-hpa.yaml`) | CPU | 70% | 2–10 |
| `api-service-hpa-rps` / `catalogue-service-hpa-rps` (`k8s/api-hpa-rps.yaml`, `k8s/catalogue-hpa-rps.yaml`) | Chỉ RPS (dùng khi so sánh) | 10 / 30 req/s | 2–10 |

- CPU lấy từ Metrics Server (có sẵn trong AKS). RPS lấy từ Prometheus qua Prometheus Adapter (metric `http_requests_per_second`).
- Mỗi Deployment chỉ được có một HPA.
- Giới hạn 10 Pod được tính theo kết nối PostgreSQL: mỗi Pod Catalogue mở tối đa 8 kết nối, nên 8 × (10 + 1) + 5 = 93 ≤ 97 kết nối khả dụng (100 trừ 3 dành cho superuser).

## CI/CD

- **CI:** push hoặc PR vào `main` sẽ chạy test. Gắn tag `api-vX.Y.Z` hoặc `catalogue-vX.Y.Z` sẽ build và push image `vX.Y.Z` lên Docker Hub.
- **CD:** `.\deploy\deploy.ps1 -Service api-service -Tag v1.0.2` thực hiện rolling update. Nếu rollout thất bại, script tự rollback.
- Không dùng tag `:latest`. Quy ước đầy đủ xem `docs/ROLLBACK_AND_VERSIONING.md`.

## Kết quả kiểm thử

Hệ thống đã được kiểm thử với 4 kịch bản (Normal, Spike, Sustained, Failure/Recovery) bằng k6.
Các dịch vụ có dự phòng đều giữ 0% lỗi HTTP khi scale và khi gặp sự cố.
Số liệu chi tiết trong `load-tests/results/w8/`.
