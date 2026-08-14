# Cloud Installation Guide

## Prerequisites
- kubectl, helm, and a Kubernetes cluster (minikube, kind, or cloud-managed)
- Docker registry access if using custom images
- Sufficient resources for Kafka, Milvus, and the LLM service

## Deploy the Control Plane
- Bootstrap operators and services:
  - Run [run-all.sh](file:///root/dl-llm-idps/cloudSetup/run-all.sh)
  - This installs KEDA, Strimzi (Kafka), Jaeger/OTel, Milvus Operator + Standalone, MCP server, Ollama LLM, consumer, scaler, app deployment, and rule distributor.
- Verify pods:
  - kubectl get pods -A
  - Ensure Milvus status is Healthy before MCP and consumer start.

## Configure Agent Connectivity
- Rule distributor config:
  - Edit [rule-distributor.yaml](file:///root/dl-llm-idps/cloudSetup/k8s/rule-distributor.yaml) env:
    - AGENT_URLS: comma-separated HTTP base URLs (e.g., http://agent-1:8080,http://agent-2:8080)
    - AGENT_TOKEN: optional bearer token for agent APIs
- Apply changes:
  - kubectl apply -f cloudSetup/k8s/rule-distributor.yaml

## LLM Service
- Model pull on init:
  - [llm-service.yaml](file:///root/dl-llm-idps/cloudSetup/k8s/llm-service.yaml) uses an init container to pull llama3.2:3b.
- Endpoint:
  - Set LLM_ENDPOINT in consumer env if using a different hostname/namespace.

## Calibration and Context
- Calibration:
  - Edit [calibration.json](file:///root/dl-llm-idps/cloudSetup/calibration.json) (TTL bands, thresholds).
  - Re-run [run-all.sh](file:///root/dl-llm-idps/cloudSetup/run-all.sh) to refresh the ConfigMap.
- First-run context:
  - Consumer seeds default “knowledge cards” if MCP is empty [consumer.py](file:///root/dl-llm-idps/cloudSetup/consumer.py).

## Systemd Alternative (No Kubernetes)
- Build orchestrator package:
  - bash [package_orchestrator.sh](file:///root/dl-llm-idps/cloudSetup/deploy/package_orchestrator.sh)
  - Output: dist/orchestrator-node.tar.gz
- Install on a host:
  - scp dist/orchestrator-node.tar.gz <user>@<host>:/tmp/
  - ssh <user>@<host> 'mkdir -p ~/orch && tar -xzf /tmp/orchestrator-node.tar.gz -C ~/orch && bash ~/orch/orchestrator/install.sh'
  - Edit /etc/default/orchestrator (BOOTSTRAP_SERVERS, REQ_TOPIC/RES_TOPIC, LLM_ENDPOINT, OLLAMA_MODEL, CALIB_PATH, AGENT_URLS, AGENT_TOKEN)
  - sudo systemctl start orchestrator-consumer
  - sudo systemctl start rule-distributor

## Node Installation
- Portable tarball:
  - bash [package_node.sh](file:///root/dl-llm-idps/edge/deploy/package_node.sh)
  - scp dist/edge-agent-node.tar.gz <user>@<node>:/tmp/
  - ssh <user>@<node> 'mkdir -p ~/edge && tar -xzf /tmp/edge-agent-node.tar.gz -C ~/edge && bash ~/edge/edge-agent/install.sh'
  - sudo nano /etc/default/edge-agent (NIC, PCAP, PORT, BLOCKLIST_SNAPSHOT, XDP_OBJ)
  - sudo systemctl start edge-agent

## Connectivity (Tailnet)
- Install Tailscale on orchestrator hosts and nodes; join the same tailnet.
- Use MagicDNS hostnames for AGENT_URLS; restrict firewall rules to the tailnet interface.
- Optionally assign tags and ACLs to control which services can call /block,/unblock.
