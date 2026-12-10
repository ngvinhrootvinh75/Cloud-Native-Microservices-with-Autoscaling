# W7 - Metrics tùy chỉnh cho Catalogue (TV2)

Mục tiêu (W7-TV2-01): Prometheus thu đúng request rate và latency của catalogue, có PromQL, metric tương quan với tải,
và đề xuất metric (RPS hoặc latency) để scale catalogue.

## Chuẩn bị (Minikube + stack của TV4)
Làm theo `monitoring/README.md` (Metrics Server, kube-prometheus-stack, `kubectl apply -f monitoring/servicemonitor.yaml`).
Kiểm tra Prometheus: `kubectl port-forward -n monitoring svc/prometheus-kube-prometheus-prometheus 9090:9090`,
mở http://localhost:9090/targets, target `catalogue-service` phải UP. Job label của ServiceMonitor là `catalogue-service`.

## Chạy tải theo bậc
```bash
kubectl create configmap k6-w7-script --from-file=steps-test.js=load-tests/w7-catalogue-metrics/steps-test.js \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f load-tests/w7-catalogue-metrics/k6-w7-job.yaml
kubectl logs -f job/k6-w7-steps          # tìm dòng W7_START và W7_END (UTC)
```
Chạy lại: `kubectl delete job k6-w7-steps` rồi apply lại. Đổi các bậc bằng biến RATES trong Job.

## Xuất số liệu và đối chiếu
```bash
python load-tests/w7-catalogue-metrics/export_prom.py --start <W7_START> --end <W7_END + 1 phút> \
  --out w7-metrics.csv --rates 10,20,40,60 --hold 120 --ramp 10
```
In bảng từng bậc (tải đưa vào, RPS đo được, RPS/Pod, p95, avg, lỗi, CPU, số Pod) và hệ số tương quan.
Nếu `--start` khác W7_START thì thêm `--k6-start <W7_START>`.
