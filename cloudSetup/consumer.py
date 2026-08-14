import os
import asyncio
import json
import requests
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer

BOOTSTRAP_SERVERS = os.getenv('BOOTSTRAP_SERVERS', 'my-cluster-kafka-bootstrap.kafka.svc:9092')
LLM_ENDPOINT = os.getenv('LLM_ENDPOINT', "http://llm-service:11434/api/generate")
REQ_TOPIC = os.getenv('REQ_TOPIC', 'request-topic')
RES_TOPIC = os.getenv('RES_TOPIC', 'response-topic')
MCP_URL = os.getenv('MCP_URL', "http://mcp-service/sse")
OLLAMA_MODEL = os.getenv('OLLAMA_MODEL', 'llama3.2:3b')
SYSTEM_PROMPT = os.getenv('SYSTEM_PROMPT', 'You adjudicate suspect network flows. Return strict JSON with fields action(drop|allow), ttl_seconds(int), confidence(float 0..1), reason(short). Be conservative about false positives. If evidence is weak, allow with ttl_seconds=0. If evidence indicates attack, drop with ttl_seconds between 600 and 3600. Do not include extra fields.')
CALIB_PATH = os.getenv('CALIB_PATH', '/app/calibration.json')
LOCAL_CONTEXT = ""
DEFAULT_CONTEXT = [
    "verdict_schema: action(drop|allow), ttl_seconds(0 or 600-3600), confidence(0-1), reason(short)",
    "low_confidence_band: escalate when dl_confidence in [0.40,0.80); prefer allow over false positive",
    "ddos_signals: pkt_rate>1000/s; syn_ratio>0.8; asymmetry dst<<src",
    "signature_HOIC_http: high GET burst varied query strings ports[80,443]",
    "signature_UDP_flood: sustained high PPS on UDP; minimal response traffic",
    "signature_SYN_flood: syn_ratio>0.9; many incomplete handshakes",
    "signature_Slowloris: many partial HTTP headers; long-lived connections; low PPS",
    "signature_DNS_amp: UDP dst_port=53; very large responses relative to requests",
    "allowlist_hints: internal RFC1918 may be benign; verify service roles",
    "ttl_hygiene: global rules expire; nodes persist snapshot; herd immunity apply drop to all nodes"
]

async def get_initial_context():
    global LOCAL_CONTEXT
    try:
        payload = {
            "method": "call_tool",
            "params": {
                "name": "milvus_vector_search",
                "arguments": {"collection_name": "ips_context", "query_text": "general ips rules", "limit": 5}
            }
        }
        resp = requests.post(MCP_URL, json=payload, timeout=10)
        LOCAL_CONTEXT = resp.json().get('result', '')
    except Exception as e:
        pass
    if not LOCAL_CONTEXT:
        LOCAL_CONTEXT = "\n".join(DEFAULT_CONTEXT)
        await seed_mcp_initial_context(DEFAULT_CONTEXT)

async def update_mcp_async(prompt, result):
    try:
        payload = {
            "method": "call_tool",
            "params": {
                "name": "milvus_upsert_data",
                "arguments": {"collection_name": "ips_context", "data": [{"text": prompt, "result": result}]}
            }
        }
        requests.post(MCP_URL, json=payload, timeout=5)
    except Exception as e:
        pass

async def seed_mcp_initial_context(items):
    try:
        payload = {
            "method": "call_tool",
            "params": {
                "name": "milvus_upsert_data",
                "arguments": {"collection_name": "ips_context", "data": [{"text": i, "result": "seed"} for i in items]}
            }
        }
        requests.post(MCP_URL, json=payload, timeout=5)
    except Exception as e:
        pass

def compute_heuristics(ev):
    f = ev.get("features", {})
    proto = ev.get("protocol", "").lower()
    dst_port = int(ev.get("dst_port", 0))
    pkt_rate = float(f.get("pkt_rate", f.get("pps", 0)))
    syn_ratio = float(f.get("syn_ratio", 0))
    avg_len = float(f.get("avg_pkt_len", 0))
    conn_avg_duration = float(f.get("conn_avg_duration", 0))
    open_conns = int(f.get("open_conns", 0))
    hints = []
    severity = "none"
    if proto == "udp" and pkt_rate >= 1000:
        hints.append("udp_flood_candidate")
        severity = "high"
    if proto == "udp" and dst_port == 53 and avg_len > 600:
        hints.append("dns_amp_candidate")
        severity = "high"
    if proto == "tcp" and syn_ratio >= 0.8 and pkt_rate >= 800:
        hints.append("syn_flood_candidate")
        severity = "high"
    if proto == "tcp" and dst_port in (80, 443) and pkt_rate >= 500:
        hints.append("hoic_http_candidate")
        if severity != "high":
            severity = "medium"
    if proto == "tcp" and dst_port in (80, 443) and pkt_rate < 100:
        if conn_avg_duration >= 60 or open_conns >= 200:
            hints.append("slowloris_candidate")
            if conn_avg_duration >= 120 or open_conns >= 500:
                severity = "high"
            elif severity != "high":
                severity = "medium"
    if severity == "none" and pkt_rate >= 400:
        hints.append("burst_activity")
        severity = "medium"
    return {"severity": severity, "hints": hints, "pkt_rate": pkt_rate, "syn_ratio": syn_ratio}

def validate_verdict(out, ev, heur):
    action = out.get("action", "allow")
    ttl = int(out.get("ttl_seconds", 0) or 0)
    conf = float(out.get("confidence", 0.5) or 0.5)
    reason = out.get("reason", "unspecified") or "unspecified"
    calib = load_calibration()
    if is_private(ev.get("src_ip","")) and heur.get("severity") != "high" and ev.get("dl_confidence", 0.0) < float(calib.get("rfc1918_allow_threshold", 0.6)):
        action = "allow"
        ttl = 0
    if action not in ("drop", "allow"):
        action = "allow"
    if action == "allow":
        ttl = 0
    if action == "drop":
        lo = int(calib.get("ttl", {}).get("low", 600))
        hi = int(calib.get("ttl", {}).get("high", 1800))
        mid = int(calib.get("ttl", {}).get("medium", 900))
        if ttl < lo:
            ttl = lo
        if ttl > 3600:
            ttl = 3600
        if heur.get("severity") == "high":
            ttl = max(ttl, hi)
        elif heur.get("severity") == "medium":
            ttl = max(ttl, mid)
        if conf < float(calib.get("min_conf_drop", 0.6)):
            ttl = max(lo, min(ttl, int(calib.get("low_conf_drop_ttl", 900))))
    if conf < 0:
        conf = 0.0
    if conf > 1:
        conf = 1.0
    if heur.get("severity") == "high" and action == "allow" and ev.get("dl_confidence", 0.0) >= 0.85:
        action = "drop"
        ttl = max(int(calib.get("ttl", {}).get("low", 600)), ttl or int(calib.get("low_conf_drop_ttl", 900)))
        reason = reason or "heuristics_high+dl_high"
    return {"action": action, "ttl_seconds": ttl, "confidence": conf, "reason": reason}

def is_private(ip):
    try:
        parts = [int(x) for x in ip.split(".")]
        if len(parts) != 4:
            return False
        if parts[0] == 10:
            return True
        if parts[0] == 172 and 16 <= parts[1] <= 31:
            return True
        if parts[0] == 192 and parts[1] == 168:
            return True
        return False
    except Exception:
        return False

_CALIB_CACHE = None
def load_calibration():
    global _CALIB_CACHE
    if _CALIB_CACHE is not None:
        return _CALIB_CACHE
    try:
        with open(CALIB_PATH, "r") as f:
            _CALIB_CACHE = json.load(f)
            return _CALIB_CACHE
    except Exception:
        _CALIB_CACHE = {
            "ttl": {"high": 1800, "medium": 900, "low": 600},
            "min_conf_drop": 0.6,
            "low_conf_drop_ttl": 900,
            "rfc1918_allow_threshold": 0.6
        }
        return _CALIB_CACHE

async def call_llm(prompt):
    try:
        enriched_prompt = f"{SYSTEM_PROMPT}\n\nIPS Context:\n{LOCAL_CONTEXT}\n\nIncident:\n{prompt}"
        payload = {"model": OLLAMA_MODEL, "prompt": enriched_prompt, "stream": False, "format": "json", "options": {"temperature": 0}}
        response = requests.post(LLM_ENDPOINT, json=payload, timeout=60)
        return response.json().get('response', '{}')
    except Exception as e:
        return '{}'

async def consume_and_respond():
    await get_initial_context()
    consumer = AIOKafkaConsumer(REQ_TOPIC, bootstrap_servers=BOOTSTRAP_SERVERS, group_id="my-group",
        session_timeout_ms=60000,
        max_poll_interval_ms=600000,
        rebalance_timeout_ms=120000,
        auto_offset_reset='earliest' )
    producer = AIOKafkaProducer(bootstrap_servers=BOOTSTRAP_SERVERS)
    await consumer.start()
    await producer.start()
    try:
        async for msg in consumer:
            data = json.loads(msg.value.decode('utf-8'))
            prompt = data.get('payload')
            if prompt is None:
                ev = data
                p = {
                    "src_ip": ev.get("src_ip", ""),
                    "dst_ip": ev.get("dst_ip", ""),
                    "protocol": ev.get("protocol", ""),
                    "src_port": ev.get("src_port", 0),
                    "dst_port": ev.get("dst_port", 0),
                    "features": ev.get("features", {}),
                    "dl_class": ev.get("dl_class", ""),
                    "dl_confidence": ev.get("dl_confidence", 0.0),
                }
                heur = compute_heuristics(ev)
                p["heuristics"] = heur
                prompt = json.dumps(p, separators=(",", ":"))
            result = await call_llm(prompt)
            try:
                out = json.loads(result)
            except Exception:
                out = {}
            if prompt is None:
                heur = {"severity": "none", "hints": []}
            v = validate_verdict(out, data, heur if prompt is None else json.loads(prompt).get("heuristics", {"severity": "none", "hints": []}))
            action = v["action"]
            ttl = v["ttl_seconds"]
            conf = v["confidence"]
            reason = v["reason"]
            decision_id = data.get("decision_id", data.get("correlation_id", ""))
            subject = {"type": "ip", "src_ip": data.get("src_ip", "")}
            provenance = {
                "node_id": data.get("node_id", ""),
                "dl_class": data.get("dl_class", ""),
                "dl_confidence": data.get("dl_confidence", 0.0),
                "retrieval_ids": data.get("evidence_ids", []),
            }
            verdict = {
                "version": "1.0",
                "decision_id": decision_id,
                "action": action,
                "subject": subject,
                "ttl_seconds": ttl,
                "confidence": conf,
                "reason": reason,
                "provenance": provenance,
                "signature": None,
            }
            await producer.send_and_wait(RES_TOPIC, json.dumps(verdict).encode('utf-8'))
            asyncio.create_task(update_mcp_async(prompt, result))
    finally:
        await consumer.stop()
        await producer.stop()

if __name__ == "__main__":
    asyncio.run(consume_and_respond())
