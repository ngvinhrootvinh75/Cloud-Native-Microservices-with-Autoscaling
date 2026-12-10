#!/usr/bin/env python3
"""Xuất số liệu catalogue từ Prometheus ra CSV và (tuỳ chọn) tóm tắt theo từng bậc tải của steps-test.js.

Chỉ dùng thư viện chuẩn của Python (không cần pip install).

Ví dụ (Prometheus đã port-forward ra localhost:9090):
  python export_prom.py --start 2026-12-06T04:10:00Z --end 2026-12-06T04:22:00Z --out w7-metrics.csv \
      --rates 10,20,40,60 --hold 120 --ramp 10

--start/--end:  khoảng thời gian UTC (lấy từ dòng W7_START / W7_END trong log k6, hoặc rộng hơn một chút).
--rates/--hold/--ramp: nếu có, in bảng tóm tắt mỗi bậc (khớp RATES/HOLD/RAMP của steps-test.js, tính bằng giây)
                       và hệ số tương quan giữa tải đưa vào và RPS đo được. Mốc bắt đầu bậc 1 lấy theo --start,
                       nên hãy đặt --start đúng bằng W7_START (hoặc dùng --k6-start).
"""

import argparse
import csv
import json
import statistics
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

JOB = "catalogue-service"
QUERIES = {
    "rps": f'sum(rate(http_requests_total{{job="{JOB}"}}[1m]))',
    "p95_ms": f'1000 * histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{{job="{JOB}"}}[1m])))',
    "avg_ms": (
        f'1000 * sum(rate(http_request_duration_seconds_sum{{job="{JOB}"}}[1m]))'
        f' / sum(rate(http_request_duration_seconds_count{{job="{JOB}"}}[1m]))'
    ),
    "err_pct": (
        f'100 * sum(rate(http_request_errors_total{{job="{JOB}"}}[1m]))'
        f' / clamp_min(sum(rate(http_requests_total{{job="{JOB}"}}[1m])), 1e-9)'
    ),
    "cpu_m": (
        'sum(rate(container_cpu_usage_seconds_total{namespace="default",'
        'pod=~"catalogue-service-.*",container="catalogue-service"}[1m])) * 1000'
    ),
    "replicas": f'count(up{{job="{JOB}"}} == 1)',
}


def parse_time(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def query_range(base, expr, start, end, step):
    params = urllib.parse.urlencode(
        {"query": expr, "start": start.timestamp(), "end": end.timestamp(), "step": step}
    )
    with urllib.request.urlopen(f"{base}/api/v1/query_range?{params}", timeout=30) as resp:
        body = json.load(resp)
    if body.get("status") != "success":
        raise RuntimeError(f"Prometheus báo lỗi: {body}")
    series = body["data"]["result"]
    if not series:
        return {}
    out = {}
    for ts, val in series[0]["values"]:
        try:
            v = float(val)
        except ValueError:
            continue
        if v == v:  # bỏ NaN
            out[int(float(ts))] = v
    return out


def median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def fmt(v, digits=1):
    return "-" if v is None else f"{v:.{digits}f}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prom", default="http://localhost:9090")
    ap.add_argument("--start", required=True, help="UTC, ví dụ 2026-12-06T04:10:00Z")
    ap.add_argument("--end", required=True)
    ap.add_argument("--step", type=int, default=15, help="giây, mặc định 15 (bằng chu kỳ scrape)")
    ap.add_argument("--out", default="w7-metrics.csv")
    ap.add_argument("--rates", help="các bậc request/giây, ví dụ 10,20,40,60")
    ap.add_argument("--hold", type=int, default=120, help="giây giữ mỗi bậc")
    ap.add_argument("--ramp", type=int, default=10, help="giây chuyển bậc")
    ap.add_argument("--k6-start", help="UTC, mốc W7_START nếu khác --start")
    args = ap.parse_args()

    start, end = parse_time(args.start), parse_time(args.end)
    try:
        data = {name: query_range(args.prom, expr, start, end, args.step) for name, expr in QUERIES.items()}
    except urllib.error.URLError as exc:
        sys.exit(f"Không kết nối được Prometheus ở {args.prom}: {exc}. Đã port-forward chưa? (kubectl port-forward -n monitoring svc/prometheus-kube-prometheus-prometheus 9090:9090)")
    stamps = sorted(set().union(*[set(d) for d in data.values()]))
    if not stamps:
        sys.exit("Không có dữ liệu. Kiểm tra: target catalogue-service UP chưa, khoảng thời gian đúng UTC chưa, có tải chưa.")

    cols = list(QUERIES)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["time_utc"] + cols)
        for t in stamps:
            w.writerow(
                [datetime.fromtimestamp(t, timezone.utc).strftime("%H:%M:%S")]
                + [("" if data[c].get(t) is None else round(data[c][t], 3)) for c in cols]
            )
    print(f"Đã ghi {len(stamps)} dòng vào {args.out}")

    if not args.rates:
        return
    rates = [int(r) for r in args.rates.split(",")]
    t0 = (parse_time(args.k6_start) if args.k6_start else start).timestamp()
    print("\nBậc | tải đưa vào (req/s) | RPS đo được | RPS/Pod | p95 (ms) | avg (ms) | lỗi (%) | CPU (m) | Pod")
    offered, measured = [], []
    for i, rate in enumerate(rates):
        b0 = t0 + i * (args.ramp + args.hold) + args.ramp  # bắt đầu giữ bậc
        b1 = b0 + args.hold
        lo = b0 + 0.4 * args.hold  # bỏ 40% đầu của bậc để tránh giai đoạn chuyển tiếp
        pick = lambda name: median([v for t, v in data[name].items() if lo <= t <= b1])
        rps, p95, avg, err, cpu, pods = (pick(n) for n in ("rps", "p95_ms", "avg_ms", "err_pct", "cpu_m", "replicas"))
        per_pod = (rps / pods) if (rps is not None and pods) else None
        print(f"{i+1:>3} | {rate:>19} | {fmt(rps):>11} | {fmt(per_pod):>7} | {fmt(p95,0):>8} | {fmt(avg,0):>8} | {fmt(err,2):>7} | {fmt(cpu,0):>7} | {fmt(pods,0):>3}")
        if rps is not None:
            offered.append(rate)
            measured.append(rps)
    if len(offered) >= 3:
        r = statistics.correlation(offered, measured)
        print(f"\nHệ số tương quan Pearson giữa tải đưa vào và RPS đo được: r = {r:.3f}")
        print("Gợi ý đọc: r >= 0.98 và RPS đo được gần bằng tải đưa vào thì metric phản ánh đúng traffic.")


if __name__ == "__main__":
    main()
