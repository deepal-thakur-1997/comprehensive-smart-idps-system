# Cloud Orchestrator Architecture

## Components
- Kafka (Strimzi) — Telemetry bus with request-topic and response-topic [kafka-setup.yaml](file:///root/dl-llm-idps/cloudSetup/k8s/kafka-setup.yaml)
- KEDA — Autoscaling on Kafka lag for LLM consumers [keda-scaler.yaml](file:///root/dl-llm-idps/cloudSetup/k8s/keda-scaler.yaml)
- Milvus — Vector DB for incident context retrieval [milvus-standalone.yaml](file:///root/dl-llm-idps/cloudSetup/k8s/milvus-standalone.yaml)
- MCP Server — HTTP bridge to Milvus for retrieval/upsert [mcp-server.yaml](file:///root/dl-llm-idps/cloudSetup/k8s/mcp-server.yaml)
- LLM Service — Ollama with Llama 3.2 3B pulled at init [llm-service.yaml](file:///root/dl-llm-idps/cloudSetup/k8s/llm-service.yaml)
- Orchestrator Consumer — Reads request-topic, enriches with MCP context, calls LLM, publishes verdicts [consumer.py](file:///root/dl-llm-idps/cloudSetup/consumer.py)
- Rule Distributor — Consumes response-topic and applies /block,/unblock on agents [rule_distributor.py](file:///root/dl-llm-idps/cloudSetup/rule_distributor.py)

## Data Flow
- Node → Kafka
  - Low-confidence detections publish a compact event to request-topic with features and evidence IDs.
- Kafka → LLM
  - Consumer retrieves K nearest “knowledge cards” from Milvus via MCP, then prompts the LLM with strict JSON-only instructions.
- LLM → Kafka
  - Model responds with a verdict JSON: {action, ttl_seconds, confidence, reason}. The consumer validates/clamps outputs and publishes to response-topic.
- Kafka → Nodes
  - Rule distributor applies verdicts to all agents via HTTP endpoints in [main.go](file:///root/dl-llm-idps/edge/agent/cmd/edge-agent/main.go).

## Decision Contract
- JSON schema
  - action: drop|allow
  - ttl_seconds: 0 or 600–3600 (severity-aware clamping)
  - confidence: 0.0–1.0
  - reason: short string
- Heuristics + calibration
  - Consumer fuses flow heuristics (UDP flood, SYN flood, DNS amp, Slowloris, HOIC-like) and applies calibrated TTL/conf thresholds [calibration.json](file:///root/dl-llm-idps/cloudSetup/calibration.json).
- Retrieval augmentation
  - First run seeds default context; subsequent runs upsert adjudications to Milvus for consistent reasoning.

## Topics and Scaling
- request-topic — node → control plane
- response-topic — control plane → nodes
- KEDA ScaledObject
  - Scales LLM consumers on request-topic lag; bounded min/max replicas [keda-scaler.yaml](file:///root/dl-llm-idps/cloudSetup/k8s/keda-scaler.yaml).

## Network and Security
- Private tailnet
  - Orchestrator and agents join a Tailscale network; use MagicDNS; restrict traffic to the tailnet interface.
- ACLs
  - Allow nodes → Kafka; allow distributor → agents (/block,/unblock); deny internet exposure.
- Agent auth
  - Optional bearer token on /block,/unblock configured via TOKEN env in [edge agent](file:///root/dl-llm-idps/edge/agent/cmd/edge-agent/main.go).

## References
- End-to-end orchestrator design and test plan [orchestrator.md](file:///root/dl-llm-idps/cloudSetup/orchestrator.md)
- Deployment script [run-all.sh](file:///root/dl-llm-idps/cloudSetup/run-all.sh)
