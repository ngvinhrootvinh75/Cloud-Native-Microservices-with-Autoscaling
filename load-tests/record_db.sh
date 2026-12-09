#!/usr/bin/env bash
# W7-TV3-01: ghi so Pod, ket noi DB, CPU/RAM Postgres va node theo thoi gian.
# Chay trong mot cua so rieng TRUOC khi ban tai, dung bang Ctrl+C sau khi HPA giam ve min.
#   bash load-tests/record_db.sh w7-db-run1.csv 10
OUT="${1:-db-metrics.csv}"
INTERVAL="${2:-10}"

echo "time_utc,cat_pods,api_pods,conn_total,conn_active,conn_idle,db_cpu,db_mem,node_cpu_mem,pending" > "$OUT"
echo "Ghi vao $OUT moi ${INTERVAL}s. Nhan Ctrl+C de dung."

while true; do
  now=$(date -u +%H:%M:%S)
  cat=$(kubectl get deploy catalogue-service -o jsonpath='{.status.readyReplicas}')
  api=$(kubectl get deploy api-service -o jsonpath='{.status.readyReplicas}')
  conn=$(kubectl exec postgres-0 -- psql -U postgres -d catalogue_db -tA -F, -c "SELECT count(*), count(*) FILTER (WHERE state='active'), count(*) FILTER (WHERE state LIKE 'idle%') FROM pg_stat_activity WHERE datname='catalogue_db' AND pid<>pg_backend_pid();")
  db=$(kubectl top pod postgres-0 --no-headers | awk '{print $2","$3}')
  nodes=$(kubectl top nodes --no-headers | awk '{printf "%s/%s ", $3, $5}')
  pend=$(kubectl get pods --field-selector=status.phase=Pending --no-headers 2>/dev/null | wc -l)
  echo "$now,${cat:-0},${api:-0},$conn,$db,$nodes,$pend" >> "$OUT"
  echo "$now | cat=${cat:-0} api=${api:-0} | conn(total,active,idle)=$conn | db=$db | nodes=$nodes | pending=$pend"
  sleep "$INTERVAL"
done