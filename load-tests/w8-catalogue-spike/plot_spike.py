#!/usr/bin/env python3
"""Vẽ biểu đồ Spike Load (RPS, p95, số Pod Ready) cho một hoặc nhiều chế độ, căn trục thời gian theo lúc spike bắt đầu.

Cần matplotlib (pip install matplotlib). Nếu máy chưa có, dùng ảnh chụp Grafana của TV4 thay thế.

Ví dụ (so sánh 3 chế độ trên cùng một hình):
  python plot_spike.py --out results/w8/spike-compare.png \
    --run "No HPA|results/w8/no-k6.txt|results/w8/no-hpa.csv|results/w8/no-prom.csv" \
    --run "CPU HPA|results/w8/cpu-k6.txt|results/w8/cpu-hpa.csv|results/w8/cpu-prom.csv" \
    --run "RPS HPA|results/w8/rps-k6.txt|results/w8/rps-hpa.csv|results/w8/rps-prom.csv"
Mỗi --run gồm: nhãn|log k6|CSV record_hpa.sh|CSV export_prom.py
"""

import argparse
import sys

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # pragma: no cover
    sys.exit("Chưa cài matplotlib: pip install matplotlib (hoặc dùng ảnh chụp Grafana).")

from analyze_spike import parse_markers, read_series

COLORS = ["#2a6fdb", "#d9822b", "#2e9e5b", "#8a4fbf"]


def load(spec):
    label, k6log, hpa_csv, prom_csv = spec.split("|")
    markers = parse_markers(open(k6log, encoding="utf-8", errors="replace").read())
    anchor = markers["spike_start"]
    hpa = read_series(hpa_csv, anchor, ["cat_ready", "cat_desired"])
    prom = read_series(prom_csv, anchor, ["rps", "p95_ms"])
    return label, markers, hpa, prom


def rel(rows, anchor, col):
    pts = [((t - anchor).total_seconds(), v[col]) for t, v in rows if v[col] is not None]
    return [p[0] for p in pts], [p[1] for p in pts]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", action="append", required=True, help="nhãn|k6log|hpa.csv|prom.csv (lặp lại cho mỗi chế độ)")
    ap.add_argument("--out", default="spike-compare.png")
    ap.add_argument("--title", default="Spike Load - catalogue-service")
    args = ap.parse_args()

    runs = [load(s) for s in args.run]
    fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
    for i, (label, mk, hpa, prom) in enumerate(runs):
        c = COLORS[i % len(COLORS)]
        anchor = mk["spike_start"]
        x, y = rel(prom, anchor, "rps")
        axes[0].plot(x, y, color=c, label=label, linewidth=1.8)
        x, y = rel(prom, anchor, "p95_ms")
        axes[1].plot(x, y, color=c, label=label, linewidth=1.8)
        x, y = rel(hpa, anchor, "cat_ready")
        axes[2].step(x, y, where="post", color=c, label=f"{label} (Ready)", linewidth=1.8)
        xd, yd = rel(hpa, anchor, "cat_desired")
        if xd:
            axes[2].step(xd, yd, where="post", color=c, linestyle=":", linewidth=1.2, label=f"{label} (HPA muốn)")
        spike_len = (mk["spike_end"] - mk["spike_start"]).total_seconds()
        for ax in axes:
            ax.axvline(0, color="#888", linestyle="--", linewidth=0.8)
            ax.axvline(spike_len, color="#888", linestyle="--", linewidth=0.8)

    axes[0].set_ylabel("RPS đo được (Prometheus)")
    axes[1].set_ylabel("p95 độ trễ (ms)")
    axes[2].set_ylabel("Số Pod")
    axes[2].set_xlabel("Giây kể từ lúc spike bắt đầu (đường đứt nét: bắt đầu và kết thúc spike)")
    axes[1].set_yscale("log")
    for ax in axes:
        ax.grid(alpha=0.3)
        ax.legend(loc="upper right", fontsize=8)
    axes[0].set_title(args.title)
    fig.tight_layout()
    fig.savefig(args.out, dpi=150)
    print(f"Đã lưu {args.out}")


if __name__ == "__main__":
    main()
