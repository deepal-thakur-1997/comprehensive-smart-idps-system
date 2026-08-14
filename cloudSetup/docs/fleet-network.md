# Fleet Networking and Node Connectivity

## Private Network (Tailnet)
- Install Tailscale on orchestrator hosts and all edge nodes.
- Join the same tailnet; enable MagicDNS so agents and control plane resolve each other by name.
- Restrict firewalls to allow traffic only on the Tailscale interface.

## Agent Endpoints
- Agents expose HTTP APIs on PORT (default 8080) [main.go](file:///root/dl-llm-idps/edge/agent/cmd/edge-agent/main.go)
  - /block?ip=IP&ttl=SECONDS
  - /unblock?ip=IP
  - /stats (drops, passes, map_size)
  - /metrics (Prometheus format)
- Optional bearer token:
  - Set TOKEN env on agents; distributor passes Authorization: Bearer <TOKEN>.

## Distributor → Agents
- Configure agent URLs:
  - Set AGENT_URLS in [rule-distributor.yaml](file:///root/dl-llm-idps/cloudSetup/k8s/rule-distributor.yaml) to MagicDNS names (e.g., http://edge-1.tail:8080).
- Push rules:
  - Distributor posts /block or /unblock for each URL; retries are simple fire-and-forget.

## Node → Kafka
- Nodes publish suspect events (low-confidence) to request-topic via a node-side publisher (or future agent plugin).
- Control plane consumers scale with KEDA on topic lag [keda-scaler.yaml](file:///root/dl-llm-idps/cloudSetup/k8s/keda-scaler.yaml).

## Security and ACLs
- Tailnet ACLs:
  - Allow agents → Kafka brokers, allow distributor → agents, allow agents → Jaeger (optional).
  - Deny external internet for brokers/LLM/vector DB.
- mTLS (optional):
  - Consider service mesh or sidecar proxies for mTLS if required; otherwise bearer tokens suffice on agent APIs.

## DNS and Naming
- Prefer MagicDNS or internal cluster DNS for service discovery.
- Keep AGENT_URLS stable; update distributor env when nodes are added/removed.
