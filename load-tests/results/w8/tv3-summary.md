# Kết quả Kiểm thử Tải Duy Trì (Sustained Load) & Bảng Tối Ưu – Tuần 8 (TV3)

## 1. Tóm tắt kết quả thực nghiệm (2 Worker Nodes AKS)
- **Run 1 (`150 RPS`, `15 phút`):** Hệ thống chịu tải ổn định, `0%` lỗi HTTP, `P95 = 45.7ms`.
- **Run 2 (`250 RPS`, `10 phút`):** Chạm điểm bão hòa tại **`130.94 req/s`** (`47.2%` dropped iterations), `P95 = 3.50s` (`0%` lỗi HTTP).

## 2. Xác định nút thắt cổ chai (Bottleneck)
- **PostgreSQL (`postgres-0`):** Hoàn toàn khỏe (CPU đỉnh `95m / 101m` trên `1000m`; RAM đỉnh `65Mi / 149Mi` trên `512Mi`; max `24 / 72` trên `97` user connections; `0` deadlock; `0` restart).
- **Worker Nodes AKS (2 nodes):** CPU 2 node đạt đỉnh `60%` (`vmss00000c`) và `74%` (`vmss00000d`).
- **Điểm gãy thực sự (`api-service`):** Hiện tượng **Connection Pinning (HTTP Keep-Alive)** khiến 300 VUs giữ kết nối TCP vào **2 Pod `api-service` ban đầu** (`lqhzz`, `q7zhd`), làm 2 Pod này chạm trần CPU limit **`500m`** (`480m–500m`), trong khi **8 Pod mới scale ra gần như rảnh (`2m–3m` CPU)**.

## 3. Bảng Đề Xuất Tối Ưu (Optimization Table)

| Thành phần / Tham số | Cấu hình hiện tại | Số liệu đo W8 (Run 1 / Run 2) | Đề xuất tối ưu | Lý do kỹ thuật |
| :--- | :--- | :--- | :--- | :--- |
| **PostgreSQL (`postgres-0`)** | Req `250m/256Mi`, Lim `1000m/512Mi`, `max_connections=100` | CPU đỉnh `95m / 101m`, RAM `65Mi / 149Mi`, Conn `24 / 72` | **Giữ nguyên** | Biên độ CPU/RAM còn dư ~70–90%, 0 deadlock. |
| **`catalogue-service`** | Req `100m/128Mi`, Lim `500m/256Mi`, `DB_POOL_MAX=8` | Scale `7 / 9` Pod, CPU đều `56–83m/Pod`, RAM `45–49Mi` | **Giữ nguyên** | Tải chia đều; max `10 Pod × 8 = 80 < 97` user connections. |
| **`api-service`** | Req `100m/128Mi`, Lim `500m/256Mi`, `maxReplicas=10` | Run 2: 2 Pod đầu chạm `500m`, 8 Pod mới `2–3m`, P95 `3.50s` | **Nâng CPU Limit lên `1000m`** (Req `200m`) + L7 LB / ngắt Keep-Alive định kỳ | Giảm CPU throttling trên Pod giữ kết nối dài và cân bằng tải đều cho Pod mới. |
| **Ngưỡng HPA `api-service`** | CPU `70%` + Custom `20 RPS/Pod` | Chạm `10/10` Pod ngay từ 150 RPS (`ScalingLimited: True` ở 250 RPS) | Tăng target custom metric lên **`35–40 RPS/Pod`** | Tránh chạm trần `maxReplicas` quá sớm khi tải chưa vượt ngưỡng. |
| **Worker Nodes AKS** | 2 Nodes (`vmss00000c`, `vmss00000d`) | CPU node tối đa `60%` và `74%` | **Giữ nguyên 2 Nodes** | Hạ tầng node vẫn dư ~26–40% CPU ở điểm gãy ứng dụng. |
