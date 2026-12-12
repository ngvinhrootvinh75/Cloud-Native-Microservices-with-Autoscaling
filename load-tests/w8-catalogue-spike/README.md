# W8-TV2-01 — Spike Load cho catalogue-service

Đặt thư mục này tại `load-tests/w8-catalogue-spike/`. Kết quả lưu ở `load-tests/results/w8/`.

## Nội dung
| File | Vai trò |
|---|---|
| `spike-test.js` | k6 ramping-arrival-rate: nền 20 rps (2 phút) → spike 150 rps (giữ 5 phút) → về nền 8 phút. In dòng `W8_MARKERS` (UTC) |
| `k6-w8-job.yaml` | Job `k6-w8-spike` + ConfigMap `k6-w8-script` chạy trong cluster |
| `analyze_spike.py` | Tính thời gian phát hiện / Pod Ready / đủ Pod / scale-down, p95, lỗi, dropped_iterations; ghi dòng vào `summary.csv` |
| `plot_spike.py` | Vẽ biểu đồ so sánh 3 chế độ (cần matplotlib) |

Dùng lại `load-tests/record_hpa.sh` (mỗi lần chạy một tên file CSV riêng) và `load-tests/w7-catalogue-metrics/export_prom.py`.

## Quy trình mỗi chế độ (lặp 3 lần: nohpa, cpu, rps)
1. Báo team, xin cửa sổ test độc quyền (~17 phút/lượt + 6 phút hạ nhiệt). Ghi giờ UTC.
2. Chuẩn bị chế độ:
   - nohpa: `kubectl delete hpa catalogue-service-hpa catalogue-service-hpa-rps --ignore-not-found` rồi `kubectl scale deploy/catalogue-service --replicas=2`
   - cpu: `kubectl delete hpa catalogue-service-hpa-rps --ignore-not-found; kubectl apply -f k8s/catalogue-hpa.yaml`
   - rps: `kubectl delete hpa catalogue-service-hpa --ignore-not-found; kubectl apply -f k8s/catalogue-hpa-rps.yaml`
   Đợi còn 2 Pod Ready, `kubectl top nodes` không quá tải.
3. Terminal 1: port-forward Prometheus `kubectl -n monitoring port-forward svc/<tên-svc-prometheus> 9090:9090`.
4. Terminal 2: `CAT_HPA=<tên hpa> ./load-tests/record_hpa.sh results/w8/<mode>-hpa.csv` (với nohpa, tên HPA không tồn tại là bình thường; cột desired để trống).
5. Terminal 3:
   ```
   kubectl create configmap k6-w8-script --from-file=spike-test.js -o yaml --dry-run=client | kubectl apply -f -
   kubectl delete job k6-w8-spike --ignore-not-found
   kubectl apply -f k6-w8-job.yaml
   kubectl logs -f job/k6-w8-spike | tee results/w8/<mode>-k6.txt
   ```
   Dừng ngay (`kubectl delete job k6-w8-spike`) nếu p95 > 1 s kéo dài kèm lỗi hoặc node bão hòa; ghi lại lý do.
6. Xong: dừng record_hpa.sh (Ctrl+C), chạy `kubectl describe hpa` lưu vào `results/w8/<mode>-describe.txt`, rồi:
   ```
   python ../w7-catalogue-metrics/export_prom.py --start <start trong W8_MARKERS> --end <end + 2 phút> --out results/w8/<mode>-prom.csv
   python analyze_spike.py --mode <mode> --k6-log results/w8/<mode>-k6.txt --hpa-csv results/w8/<mode>-hpa.csv --prom-csv results/w8/<mode>-prom.csv --out-csv results/w8/summary.csv
   ```
7. Sau cả 3 lượt: `python plot_spike.py --out results/w8/spike-compare.png --run "No HPA|…" --run "CPU HPA|…" --run "RPS HPA|…"`.
8. Trả cluster về cấu hình chuẩn (HPA mà team thống nhất, thường là CPU), báo team.

## Lưu ý khi diễn giải
- Giữ nguyên kịch bản và thông số cho cả 3 chế độ; chỉ đổi HPA.
- Rate window (2 phút) làm RPS HPA trễ; Prometheus scrape 15 s và Metrics Server làm số liệu CPU có độ phân giải ~15–60 s.
- `dropped_iterations` là tải bị mất, tính cùng với lỗi HTTP.
- Giới hạn: maxReplicas × DB_POOL_MAX ≤ 97 kết nối; node B-series có thể bị giới hạn CPU burst; Pod Pending do thiếu CPU request làm scale-up chậm hơn HPA mong muốn.
- Nếu SPIKE_RATE 150 quá nặng cho node, giảm bằng biến môi trường trong `k6-w8-job.yaml` (BASE_RATE, SPIKE_RATE, SPIKE_HOLD).
