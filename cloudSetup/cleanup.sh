# Get the directory where THIS script (run-all.sh) is located
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"

# Delete the App, Scaler, and LLM Deployment
kubectl delete -f "$SCRIPT_DIR/k8s/app-deploy.yaml" --ignore-not-found
kubectl delete -f "$SCRIPT_DIR/k8s/consumer-deploy.yaml" --ignore-not-found
kubectl delete -f "$SCRIPT_DIR/k8s/llm-service.yaml" --ignore-not-found
kubectl delete -f "$SCRIPT_DIR/k8s/keda-scaler.yaml" --ignore-not-found
kubectl delete -f "$SCRIPT_DIR/k8s/mcp-server.yaml" --ignore-not-found
kubectl delete -f "$SCRIPT_DIR/k8s/milvus-standalone.yaml" --ignore-not-found

# Force remove any "stuck" pods or PVCs
kubectl delete pvc ollama-pvc --force --grace-period=0 2>/dev/null
kubectl delete configmap consumer-script 2>/dev/null



# Delete Kafka Cluster (This takes a moment to release storage)
kubectl delete -f "$SCRIPT_DIR/k8s/kafka-setup.yaml" --ignore-not-found
kubectl delete -f "$SCRIPT_DIR/k8s/jaeger-setup.yaml" --ignore-not-found
kubectl delete -f "$SCRIPT_DIR/k8s/otel-config.yaml" --ignore-not-found
# Clean up Milvus Operator
kubectl delete -f https://raw.githubusercontent.com/zilliztech/milvus-operator/main/deploy/manifests/deployment.yaml --ignore-not-found

# Cleanup Kafka PVCs specifically
kubectl delete pvc -n kafka -l strimzi.io/cluster=my-cluster



# Uninstall the "Brains"
helm uninstall keda -n keda
helm uninstall strimzi-cluster-operator -n kafka
helm uninstall opentelemetry-operator -n observability
helm uninstall cert-manager -n cert-manager

# Delete the namespaces to clean up service accounts/secrets
kubectl delete namespace keda kafka observability cert-manager --ignore-not-found


minikube stop || true
minikube delete --all --purge || true
pkill -9 -f colima || true
pkill -9 -f qemu-system || true
colima stop -f || true
colima delete -f || true

# Clearing kubectl API cache to prevent mapping errors
rm -rf ~/.kube/cache 2>/dev/null
# Final wipe of hidden metadata folders
rm -rf ~/.colima ~/.lima 2>/dev/null
