# KEDA + Kafka Autoscaling System Design

This README provides the complete setup for an event-driven autoscaling system on Kubernetes using **KEDA** (the scaler) and **Strimzi Kafka** (the queue).

---

## Port forwarding for Kafka Producer:
1. kubectl get pods -n kafka
2. kubectl port-forward -n kafka pod/my-cluster-kafka-nodes-0 9092:9092
3. echo "127.0.0.1 my-cluster-kafka-nodes-0.my-cluster-kafka-brokers.kafka.svc" | sudo tee -a /etc/hosts
4. Update producer.py, set:
        BOOTSTRAP_SERVERS = '127.0.0.1:9092'
5. run producer.py

## Cleanup
```bash
run ./cloudSetup/cleanup.sh
```

## Fresh Start after cleanup:

### 1. Start the Cluster with High Resources
Since we are running an LLM and Kafka, you must give Minikube at least 8GB of RAM.
```bash
colima start --cpu 4 --memory 8 --arch arm64
minikube start
```

### 2. Run the Automation Script
This will install all the "brains" (KEDA, Strimzi, OTel) and sync your consumer.py.
```bash
cd IDPS-System
chmod +x cloudSetup/run-all.sh
./cloudSetup/run-all.sh
```

### 3. Verify the LLM "Warm-up"
The script will finish, but the LLM Pod needs a few minutes to download the 1GB model weights. Do not run the producer yet.
```bash
# Watch the download progress
kubectl logs -l app=llm -c pull-model -f
```
Wait until it says success and the pod status is 1/1 Running.

### Ensure Kafka Topics exist
```bash
kubectl exec -n kafka my-cluster-kafka-nodes-0 -- bin/kafka-topics.sh --create --bootstrap-server localhost:9092 --replication-factor 1 --partitions 1 --topic request-topic --if-not-exists
kubectl exec -n kafka my-cluster-kafka-nodes-0 -- bin/kafka-topics.sh --create --bootstrap-server localhost:9092 --replication-factor 1 --partitions 1 --topic response-topic --if-not-exists
```

### 4. Open the Kafka "Bridge"
Open a new terminal tab and keep this running to let your Mac talk to Kafka:
```bash
kubectl port-forward -n kafka pod/my-cluster-kafka-nodes-0 9092:9092
```

### 5. Open the MCP "Bridge"
```bash
kubectl port-forward svc/mcp-service 8080:80
```
Then from your host:
```bash
curl -v http://localhost:8080/sse
```

### 6. Run the Final Load Test
Go back to your main terminal and fire the producer:
```bash
python3 producer.py
```

### 7. Steps to see trace
Port Forward for OTEL jaeger: 
```bash
kubectl port-forward svc/jaeger-all-in-one-query 16686:16686
Check http://localhost:16686
```


### Some basic commands
```bash
kubectl apply -f cloudSetup/k8s/otel-config.yaml
kubectl rollout restart deployment otel-collector-collector
kubectl delete pod -l app=mcp-milvus --force --grace-period=0
```
