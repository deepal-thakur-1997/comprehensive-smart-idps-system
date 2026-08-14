#!/bin/bash
set -e # Exit if any step fails

# Get the directory where THIS script (run-all.sh) is located
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"

# 1. Install Operators (KEDA, Strimzi, OTel, Cert-Manager)
"$SCRIPT_DIR/operators/setup-keda-system.sh"

# WAIT for Operators to initialize CRDs
echo "Waiting for Operators to initialize..."
sleep 30 
rm -rf ~/.kube/cache # CRITICAL: Prevents 'mapping not found' errors

# 2. Sync your Python Logic
echo "Creating/Updating Consumer ConfigMap..."
# This command generates the YAML for the ConfigMap and applies it.
# It works for both first-time creation and subsequent updates.
kubectl create configmap consumer-script --from-file="$SCRIPT_DIR/consumer.py" \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl create configmap rule-distributor-script --from-file="$SCRIPT_DIR/rule_distributor.py" \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl create configmap orchestrator-calibration --from-file="$SCRIPT_DIR/calibration.json" \
  --dry-run=client -o yaml | kubectl apply -f -

# 3. Deploy Observability Infrastructure
kubectl apply -f "$SCRIPT_DIR/k8s/otel-config.yaml"
kubectl apply -f "$SCRIPT_DIR/k8s/jaeger-setup.yaml"

# 4. Deploy Kafka Infrastructure
kubectl apply -f "$SCRIPT_DIR/k8s/kafka-setup.yaml"
echo "Waiting for Kafka to be Ready..."
kubectl wait kafka/my-cluster --for=condition=Ready --timeout=300s -n kafka
echo "Creating Kafka topics..."
kubectl apply -f "$SCRIPT_DIR/k8s/topic-request.yaml"
kubectl apply -f "$SCRIPT_DIR/k8s/topic-response.yaml"

# 5. Deploy App and Scaler
# Install Milvus Operator (requires cert-manager)
kubectl apply -f https://raw.githubusercontent.com/zilliztech/milvus-operator/main/deploy/manifests/deployment.yaml
# Wait for the namespace to actually exist first
sleep 10
until kubectl get ns milvus-operator >/dev/null 2>&1; do
  echo "Waiting for namespace 'milvus-operator'..."
  sleep 2
done
rm -rf ~/.kube/cache # Clear cache again after CRD install
# Deploy Milvus Standalone (lightweight)
# Use --validate=false to skip client-side mapping checks if cache is stubborn
kubectl apply -f "$SCRIPT_DIR/k8s/milvus-standalone.yaml" --validate=false

# CRITICAL: Wait for Milvus to be Healthy
echo "Waiting for Milvus to initialize (this takes ~2 mins)..."
sleep 10
# This checks the Custom Resource status specifically
until [ "$(kubectl get milvus my-milvus -o jsonpath='{.status.status}' 2>/dev/null)" == "Healthy" ]; do
  echo "Still waiting for Milvus..."
  sleep 10
done
echo "Milvus is Healthy!"

kubectl apply -f "$SCRIPT_DIR/k8s/mcp-server.yaml"
kubectl apply -f "$SCRIPT_DIR/k8s/llm-service.yaml"
kubectl apply -f "$SCRIPT_DIR/k8s/consumer-deploy.yaml"
kubectl apply -f "$SCRIPT_DIR/k8s/keda-scaler.yaml"
kubectl apply -f "$SCRIPT_DIR/k8s/app-deploy.yaml"
kubectl apply -f "$SCRIPT_DIR/k8s/rule-distributor.yaml"

echo "Successfully deployed."
echo "Check pods with: kubectl get pods -A"
