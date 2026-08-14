# Cloud Testing Guide

## Smoke Test (Kafka → LLM → Verdict)
- Publish a sample event:
  - python [producer.py](file:///root/dl-llm-idps/cloudSetup/producer.py)
- Observe verdicts:
  - Create a quick consumer for response-topic or use kubectl logs on the distributor.
- Confirm distributor applies rules:
  - Agents should receive /block or /unblock calls; check logs on nodes or /stats HTTP endpoint.

## End-to-End with Local Agent
- Run the integration harness:
  - python [integration_test.py](file:///root/dl-llm-idps/cloudSetup/integration_test.py)
- Scenarios covered:
  - UDP flood (drop, TTL clamp to high band)
  - SYN flood flip (LLM allow → validator drops safely)
  - DNS amplification (drop with high TTL)
  - Slowloris (low PPS + long connections → drop)
- Outputs:
  - Prints verdicts, heuristics, agent_status from /block, and agent_stats from /stats.

## Attack Generation (Lab)
- Use the attack runner (lab only):
  - [attack_runner.py](file:///root/dl-llm-idps/edge/tools/attacks/attack_runner.py)
  - Modes:
    - HOIC (HTTP burst)
    - UDP flood
- Monitor:
  - Agent /stats and /metrics [main.go](file:///root/dl-llm-idps/edge/agent/cmd/edge-agent/main.go)
  - Rule distributor logs [rule_distributor.py](file:///root/dl-llm-idps/cloudSetup/rule_distributor.py)
  - Consumer logs / KEDA scaling [keda-scaler.yaml](file:///root/dl-llm-idps/cloudSetup/k8s/keda-scaler.yaml)

## Observability
- Jaeger traces:
  - node → Kafka → LLM → verdict → node path in [jaeger-setup.yaml](file:///root/dl-llm-idps/cloudSetup/k8s/jaeger-setup.yaml)
- Key latencies:
  - Decision time (LLM), Kafka lag, distributor application time, agent enforcement time.

## Validation Checklist
- request-topic receives events under load
- LLM responds with strict JSON; consumer clamps TTL/confidence
- response-topic carries verdicts promptly
- Distributor applies rules to all AGENT_URLS
- Agents show increased map_size and corresponding drops on /stats
