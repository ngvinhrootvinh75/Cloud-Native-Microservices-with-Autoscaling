#!/usr/bin/env python3
"""Tính các chỉ số Spike Load của catalogue-service cho MỘT lần chạy (một chế độ autoscaling).

Chỉ dùng thư viện chuẩn của Python. Đầu vào:
  --k6-log   log của Job k6 (có dòng W8_MARKERS và phần tổng kết cuối)
  --hpa-csv  file CSV do record_hpa.sh ghi (số Pod theo thời gian, khoảng 5-10 giây/dòng)
  --prom-csv file CSV do ../w7-catalogue-metrics/export_prom.py xuất (RPS, p95, lỗi, CPU, bước 15 giây)

Ví dụ:
  python analyze_spike.py --mode cpu-hpa --k6-log results/w8/cpu-k6.txt \
      --hpa-csv results/w8/cpu-hpa.csv --prom-csv results/w8/cpu-prom.csv --out-csv results/w8/summary.csv

Mỗi lần chạy thêm một dòng vào --out-csv, để có bảng so sánh 3 chế độ.
Lưu ý độ phân giải: CSV của record_hpa.sh cách nhau vài giây, còn p95/RPS của Prometheus dùng cửa sổ rate 1 phút
nên mượt hơn thực tế. Các thời gian dưới đây chính xác tới cỡ chục giây, không hơn.
"""

import argparse
import csv
import os
import re
import statistics
import sys
from datetime import datetime, timedelta, timezone

MARKER_RE = re.compile(r"W8_MARKERS\s+(.*)")


def parse_iso(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def parse_markers(log_text):
    m = MARKER_RE.search(log_text)
    if not m:
        sys.exit("Không thấy dòng W8_MARKERS trong log k6. Dùng đúng spike-test.js và lấy log từ đầu (kubectl logs job/k6-w8-spike).")
    kv = dict(tok.split("=", 1) for tok in m.group(1).split() if "=" in tok)
    out = {k: parse_iso(kv[k]) for k in ("start", "spike_start", "spike_full", "spike_end", "end")}
    out["base_rate"] = int(kv.get("base_rate", 0))
    out["spike_rate"] = int(kv.get("spike_rate", 0))
    return out


def to_ms(value, unit):
    return float(value) * {"µs": 0.001, "us": 0.001, "ms": 1.0, "s": 1000.0}[unit]


def parse_k6_summary(log_text):
    res = {}
    m = re.search(r"http_reqs\.+:\s+(\d+)\s+([\d.]+)/s", log_text)
    if m:
        res["requests"], res["avg_rps"] = int(m.group(1)), float(m.group(2))
    m = re.search(r"http_req_failed\.+:\s+([\d.]+)%", log_text)
    if m:
        res["failed_pct"] = float(m.group(1))
    m = re.search(r"dropped_iterations\.+:\s+(\d+)", log_text)
    res["dropped"] = int(m.group(1)) if m else 0
    m = re.search(r"http_req_duration\.+:.*?p\(95\)=([\d.]+)(µs|us|ms|s).*?p\(99\)=([\d.]+)(µs|us|ms|s)", log_text)
    if m:
        res["k6_p95_ms"], res["k6_p99_ms"] = to_ms(m.group(1), m.group(2)), to_ms(m.group(3), m.group(4))
    m = re.search(r"http_req_duration\.+:.*?max=([\d.]+)(µs|us|ms|s)", log_text)
    if m:
        res["k6_max_ms"] = to_ms(m.group(1), m.group(2))
    return res


def to_float(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def read_series(path, anchor, columns):
    """Đọc CSV có cột time_utc (HH:MM:SS) -> danh sách (datetime, {cột: số}). Xử lý qua nửa đêm."""
    rows, day, prev = [], anchor.replace(hour=0, minute=0, second=0, microsecond=0), None
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                h, mi, s = (int(x) for x in r["time_utc"].split(":"))
            except (KeyError, ValueError):
                continue
            t = day + timedelta(hours=h, minutes=mi, seconds=s)
            if prev is not None and t < prev - timedelta(hours=1):
                day += timedelta(days=1)
                t += timedelta(days=1)
            prev = t
            rows.append((t, {c: to_float(r.get(c)) for c in columns}))
    return rows


def med(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def first_time(rows, start, pred):
    for t, v in rows:
        if t >= start and pred(v):
            return t
    return None


def secs(a, b):
    return None if a is None or b is None else (a - b).total_seconds()


def fmt(v, unit="", digits=0):
    return "-" if v is None else f"{v:.{digits}f}{unit}"


def analyze(markers, hpa_rows, prom_rows, k6):
    ss, se = markers["spike_start"], markers["spike_end"]
    out = {}

    # ---- Số Pod ----
    pre = [v["cat_ready"] for t, v in hpa_rows if ss - timedelta(seconds=90) <= t < ss]
    base = med(pre)
    out["baseline_pods"] = base
    ready_after = [(t, v["cat_ready"]) for t, v in hpa_rows if t >= ss and v["cat_ready"] is not None]
    peak = max((r for _, r in ready_after), default=None)
    out["peak_pods"] = peak
    desired_vals = [v["cat_desired"] for t, v in hpa_rows if t >= ss and v["cat_desired"] is not None]
    out["peak_desired"] = max(desired_vals) if desired_vals else None
    out["max_pending"] = max((v["cat_pending"] for t, v in hpa_rows if v["cat_pending"] is not None and t >= ss), default=None)

    t_detect = first_time(hpa_rows, ss, lambda v: v["cat_desired"] is not None and base is not None and v["cat_desired"] > base)
    t_ready1 = first_time(hpa_rows, ss, lambda v: v["cat_ready"] is not None and base is not None and v["cat_ready"] > base)
    t_full = first_time(hpa_rows, ss, lambda v: v["cat_ready"] is not None and peak is not None and v["cat_ready"] >= peak)
    out["detect_s"] = secs(t_detect, ss)         # từ lúc spike bắt đầu tới lúc HPA đổi "desired"
    out["first_ready_s"] = secs(t_ready1, ss)    # tới lúc có Pod mới Ready đầu tiên
    out["full_scale_s"] = secs(t_full, ss) if (peak and base and peak > base) else None  # tới lúc đủ số Pod cao nhất
    t_down = first_time(hpa_rows, se, lambda v: v["cat_ready"] is not None and base is not None and v["cat_ready"] <= base)
    out["scale_down_s"] = secs(t_down, se) if (peak and base and peak > base) else None       # từ lúc spike kết thúc tới lúc về lại số Pod nền
    out["cpu_peak_m"] = max((v["cat_cpu_total_m"] for t, v in hpa_rows if t >= ss and v["cat_cpu_total_m"] is not None), default=None)

    # ---- Độ trễ, lỗi, RPS (Prometheus) ----
    pbase = med([v["p95_ms"] for t, v in prom_rows if ss - timedelta(seconds=90) <= t < ss])
    out["p95_baseline_ms"] = pbase
    win = [(t, v) for t, v in prom_rows if ss <= t <= se + timedelta(seconds=120)]
    pk = max(((v["p95_ms"], t) for t, v in win if v["p95_ms"] is not None), default=(None, None))
    out["p95_peak_ms"], out["p95_peak_s"] = pk[0], secs(pk[1], ss)
    out["err_peak_pct"] = max((v["err_pct"] for t, v in win if v["err_pct"] is not None), default=None)
    out["rps_peak"] = max((v["rps"] for t, v in win if v["rps"] is not None), default=None)
    if pk[1] is not None and pbase is not None:
        limit = max(2 * pbase, pbase + 20)
        rec = first_time(prom_rows, pk[1], lambda v: v["p95_ms"] is not None and v["p95_ms"] <= limit)
        out["p95_recover_s"] = secs(rec, ss)     # từ lúc spike bắt đầu tới lúc p95 về lại <= 2 lần mức nền
    else:
        out["p95_recover_s"] = None
    out.update(k6)
    return out


def print_report(mode, markers, r):
    print(f"\n=== Spike Load - chế độ: {mode} ===")
    print(f"Tải nền {markers['base_rate']} rps -> spike {markers['spike_rate']} rps")
    print(f"Spike bắt đầu : {markers['spike_start'].strftime('%H:%M:%S')} UTC | kết thúc: {markers['spike_end'].strftime('%H:%M:%S')} UTC")
    print(f"Số Pod        : nền {fmt(r['baseline_pods'])} -> đỉnh {fmt(r['peak_pods'])} (HPA muốn tối đa {fmt(r['peak_desired'])}); Pending tối đa {fmt(r['max_pending'])}")
    print(f"Thời gian phản ứng (tính từ lúc spike bắt đầu):")
    print(f"  HPA đổi desired        : {fmt(r['detect_s'], ' s')}")
    print(f"  Pod mới đầu tiên Ready : {fmt(r['first_ready_s'], ' s')}")
    print(f"  Đủ số Pod cao nhất     : {fmt(r['full_scale_s'], ' s')}")
    print(f"  Giảm Pod về mức nền    : {fmt(r['scale_down_s'], ' s')} sau khi spike kết thúc")
    print(f"Độ trễ        : p95 nền {fmt(r['p95_baseline_ms'], ' ms')} | p95 đỉnh {fmt(r['p95_peak_ms'], ' ms')} tại +{fmt(r['p95_peak_s'], ' s')} | p95 về mức nền sau +{fmt(r['p95_recover_s'], ' s')}")
    print(f"              (cả bài, theo k6) p95 {fmt(r.get('k6_p95_ms'), ' ms')}, p99 {fmt(r.get('k6_p99_ms'), ' ms')}, max {fmt(r.get('k6_max_ms'), ' ms')}")
    print(f"Lỗi           : request lỗi {fmt(r.get('failed_pct'), ' %', 2)} | dropped_iterations {r.get('dropped', 0)} | lỗi đỉnh theo Prometheus {fmt(r['err_peak_pct'], ' %', 2)}")
    print(f"Tải           : RPS đỉnh đo được {fmt(r['rps_peak'], ' rps', 1)} (đưa vào {markers['spike_rate']}) | CPU Catalogue đỉnh {fmt(r['cpu_peak_m'], ' m')}")
    print("(dropped_iterations > 0 nghĩa là hệ thống không theo kịp tốc độ gửi; tính là mất tải, không chỉ riêng lỗi HTTP)")


COLUMNS = [
    "mode", "spike_start_utc", "base_rate", "spike_rate", "baseline_pods", "peak_pods", "peak_desired", "max_pending",
    "detect_s", "first_ready_s", "full_scale_s", "scale_down_s", "p95_baseline_ms", "p95_peak_ms", "p95_peak_s",
    "p95_recover_s", "k6_p95_ms", "k6_p99_ms", "k6_max_ms", "failed_pct", "dropped", "err_peak_pct", "rps_peak",
    "cpu_peak_m", "requests",
]


def append_csv(path, mode, markers, r):
    new = not os.path.exists(path) or os.path.getsize(path) == 0
    row = {c: r.get(c) for c in COLUMNS}
    row.update(
        mode=mode,
        spike_start_utc=markers["spike_start"].strftime("%Y-%m-%dT%H:%M:%SZ"),
        base_rate=markers["base_rate"],
        spike_rate=markers["spike_rate"],
    )
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        if new:
            w.writeheader()
        w.writerow({k: ("" if v is None else (round(v, 2) if isinstance(v, float) else v)) for k, v in row.items()})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", required=True, help="nhãn chế độ: no-hpa | cpu-hpa | rps-hpa")
    ap.add_argument("--k6-log", required=True)
    ap.add_argument("--hpa-csv", required=True)
    ap.add_argument("--prom-csv", required=True)
    ap.add_argument("--out-csv", help="thêm một dòng tóm tắt vào file này")
    args = ap.parse_args()

    log_text = open(args.k6_log, encoding="utf-8", errors="replace").read()
    markers = parse_markers(log_text)
    anchor = markers["spike_start"]
    hpa_rows = read_series(args.hpa_csv, anchor, ["cat_current", "cat_desired", "cat_cpu_total_m", "cat_ready", "cat_pending"])
    prom_rows = read_series(args.prom_csv, anchor, ["rps", "p95_ms", "avg_ms", "err_pct", "cpu_m", "replicas"])
    if not hpa_rows or not prom_rows:
        sys.exit("CSV rỗng hoặc sai định dạng (cần cột time_utc dạng HH:MM:SS).")
    result = analyze(markers, hpa_rows, prom_rows, parse_k6_summary(log_text))
    print_report(args.mode, markers, result)
    if args.out_csv:
        append_csv(args.out_csv, args.mode, markers, result)
        print(f"\nĐã thêm dòng tóm tắt vào {args.out_csv}")


if __name__ == "__main__":
    main()
