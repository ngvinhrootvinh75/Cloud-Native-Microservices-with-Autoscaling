#!/usr/bin/env bash
# Dung lai toan bo he thong Group10 tren Azure AKS bang mot lenh.
# Cach chay (tu thu muc goc repo, trong Git Bash hoac Cloud Shell):
#   export SUBSCRIPTION_ID=<id>
#   bash infra/aks-setup.sh
# Bien tuy chon: RG, CLUSTER, LOCATION, NODE_COUNT, NODE_SIZE, NODEPOOL_NAME, CREATE_CLUSTER=false
set -euo pipefail

SUBSCRIPTION_ID="${SUBSCRIPTION_ID:?Can dat bien SUBSCRIPTION_ID}"
RG="${RG:-rg-cloud-native-project}"
CLUSTER="${CLUSTER:-nt533-aks}"
LOCATION="${LOCATION:-southeastasia}"
NODE_COUNT="${NODE_COUNT:-2}"
NODE_SIZE="${NODE_SIZE:-Standard_B2as_v2}"
NODEPOOL_NAME="${NODEPOOL_NAME:-pool8gb}"
CREATE_CLUSTER="${CREATE_CLUSTER:-true}"

echo ">> 1. Chon subscription"
az account set --subscription "$SUBSCRIPTION_ID"

if [ "$CREATE_CLUSTER" = "true" ]; then
  echo ">> 2. Tao resource group va cluster (bo qua neu da co)"
  az group create -n "$RG" -l "$LOCATION" -o none
  if ! az aks show -g "$RG" -n "$CLUSTER" -o none 2>/dev/null; then
    az aks create -g "$RG" -n "$CLUSTER" -l "$LOCATION" \
      --nodepool-name "$NODEPOOL_NAME" \
      --node-count "$NODE_COUNT" --node-vm-size "$NODE_SIZE" \
      --generate-ssh-keys -o none
  fi
fi

echo ">> 3. Ket noi kubectl vao cluster"
az aks get-credentials -g "$RG" -n "$CLUSTER" --overwrite-existing
kubectl get nodes

echo ">> 4. Cai Ingress NGINX va Load Balancer"
helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm upgrade --install ingress-nginx ingress-nginx/ingress-nginx \
  --namespace ingress-nginx --create-namespace \
  --set controller.replicaCount=2 \
  --set 'controller.service.annotations.service\.beta\.kubernetes\.io/azure-load-balancer-health-probe-request-path=/healthz'
kubectl -n ingress-nginx rollout status deployment/ingress-nginx-controller --timeout=300s

echo ">> 5. Cai monitoring (Prometheus, Grafana tren Azure Disk)"
helm upgrade --install prometheus prometheus-community/kube-prometheus-stack \
  --version 92.17.0 --namespace monitoring --create-namespace \
  -f monitoring/values-aks.yaml
kubectl apply -f monitoring/servicemonitor.yaml

echo ">> 6. Cai Prometheus Adapter (custom metric http_requests_per_second cho HPA)"
helm upgrade --install prometheus-adapter prometheus-community/prometheus-adapter \
  --version 5.4.2 --namespace monitoring \
  -f monitoring/prometheus-adapter-values.yaml

echo ">> 7. Trien khai PostgreSQL"
kubectl apply -f k8s/postgres-secret.yaml
kubectl apply -f k8s/postgres-init-configmap.yaml
kubectl apply -f k8s/database-statefulset.yaml
kubectl rollout status statefulset/postgres --timeout=300s

echo ">> 8. Trien khai API Service va Catalogue Service"
kubectl apply -f k8s/catalogue-deployment.yaml
kubectl apply -f k8s/api-deployment.yaml
kubectl apply -f k8s/api-service.yaml
kubectl apply -f k8s/hpa.yaml
kubectl apply -f k8s/catalogue-hpa.yaml
kubectl rollout status deployment/catalogue-service --timeout=300s
kubectl rollout status deployment/api-service --timeout=300s

echo ">> 9. Ingress rule"
kubectl apply -f k8s/ingress.yaml

echo ">> 10. Ket qua"
kubectl get pods -A -o wide
kubectl get pvc -A
kubectl get hpa
echo "IP public:"
kubectl -n ingress-nginx get svc ingress-nginx-controller \
  -o jsonpath='{.status.loadBalancer.ingress[0].ip}'; echo
echo ">> Xong. Neu can du lieu cu: bash k8s/backup-restore.sh restore k8s/backup-cloud.sql"