import os
import json
import time
import types
import requests as real_requests
import subprocess
import sys
import asyncio
sys.path.append(os.path.join(os.path.dirname(__file__)))
import consumer as c
import rule_distributor as rd

def start_agent():
    env = os.environ.copy()
    env["NIC"] = env.get("NIC", "eth0")
    env["PORT"] = env.get("PORT", "8080")
    env["BLOCKLIST_SNAPSHOT"] = env.get("BLOCKLIST_SNAPSHOT", "/tmp/blocklist.json")
    agent_dir = os.path.join(os.path.dirname(__file__), "..", "edge", "agent")
    p = subprocess.Popen(["go", "run", "./cmd/edge-agent"], cwd=agent_dir, env=env)
    return p

class StubRequests:
    def __init__(self, llm_json):
        self.llm_json = llm_json
    def post(self, url, json=None, timeout=10):
        if "sse" in url:
            return types.SimpleNamespace(json=lambda: {"result": ""})
        if "api/generate" in url:
            return types.SimpleNamespace(json=lambda: {"response": self.llm_json})
        return types.SimpleNamespace(json=lambda: {})

def run_flow(ev, llm_json):
    c.requests = StubRequests(llm_json)
    asyncio.run(c.get_initial_context())
    heur = c.compute_heuristics(ev)
    p = {
        "src_ip": ev.get("src_ip",""),
        "dst_ip": ev.get("dst_ip",""),
        "protocol": ev.get("protocol",""),
        "src_port": ev.get("src_port",0),
        "dst_port": ev.get("dst_port",0),
        "features": ev.get("features",{}),
        "dl_class": ev.get("dl_class",""),
        "dl_confidence": ev.get("dl_confidence",0.0),
        "heuristics": heur,
    }
    prompt = json.dumps(p, separators=(",",":"))
    resp_text = asyncio.run(c.call_llm(prompt))
    out = json.loads(resp_text)
    v = c.validate_verdict(out, ev, heur)
    return v, heur

def agent_block(ip, ttl):
    url = f"http://127.0.0.1:8080/block?ip={ip}&ttl={ttl}"
    r = real_requests.post(url, timeout=3)
    return r.status_code

def agent_stats():
    url = "http://127.0.0.1:8080/stats"
    r = real_requests.get(url, timeout=3)
    return r.json()

def main():
    agent = start_agent()
    time.sleep(1.5)
    scenarios = []
    ev_udp = {
        "decision_id":"int-udp",
        "node_id":"edge-1",
        "src_ip":"203.0.113.77",
        "dst_ip":"198.51.100.13",
        "protocol":"udp",
        "src_port":11111,
        "dst_port":9999,
        "features":{"pkt_rate":1600,"avg_pkt_len":90},
        "dl_class":"DDOS attack-UDP",
        "dl_confidence":0.65,
    }
    llm_udp = json.dumps({"action":"drop","ttl_seconds":800,"confidence":0.75,"reason":"udp flood detected"})
    scenarios.append(("UDP flood", ev_udp, llm_udp))
    ev_syn = {
        "decision_id":"int-syn",
        "node_id":"edge-3",
        "src_ip":"203.0.113.20",
        "dst_ip":"198.51.100.2",
        "protocol":"tcp",
        "src_port":34567,
        "dst_port":80,
        "features":{"pkt_rate":1200,"syn_ratio":0.9},
        "dl_class":"DDOS attack-SYN",
        "dl_confidence":0.90,
    }
    llm_syn = json.dumps({"action":"allow","ttl_seconds":0,"confidence":0.60,"reason":"model uncertain"})
    scenarios.append(("SYN flood flip", ev_syn, llm_syn))
    ev_dns = {
        "decision_id":"int-dns",
        "node_id":"edge-4",
        "src_ip":"198.51.100.200",
        "dst_ip":"203.0.113.5",
        "protocol":"udp",
        "src_port":40000,
        "dst_port":53,
        "features":{"pkt_rate":800,"avg_pkt_len":900},
        "dl_class":"DDOS attack-DNS amp",
        "dl_confidence":0.80,
    }
    llm_dns = json.dumps({"action":"drop","ttl_seconds":600,"confidence":0.80,"reason":"dns amplification"})
    scenarios.append(("DNS amplification", ev_dns, llm_dns))
    ev_slow = {
        "decision_id":"int-slow",
        "node_id":"edge-5",
        "src_ip":"203.0.113.45",
        "dst_ip":"198.51.100.9",
        "protocol":"tcp",
        "src_port":50001,
        "dst_port":80,
        "features":{"pkt_rate":20,"conn_avg_duration":180,"open_conns":600,"avg_pkt_len":80},
        "dl_class":"DoS Slowloris",
        "dl_confidence":0.70,
    }
    llm_slow = json.dumps({"action":"drop","ttl_seconds":3600,"confidence":0.70,"reason":"slowloris detected"})
    scenarios.append(("Slowloris", ev_slow, llm_slow))
    results = []
    for name, ev, llm_json in scenarios:
        verdict, heur = run_flow(ev, llm_json)
        if verdict["action"] == "drop":
            status = agent_block(ev["src_ip"], verdict["ttl_seconds"])
            stats = agent_stats()
        else:
            status = None
            stats = agent_stats()
        results.append({"scenario":name,"verdict":verdict,"heuristics":heur,"agent_status":status,"agent_stats":stats})
    # Demonstrate rule distributor pushing the same verdict to the local agent
    rd.AGENT_URLS = ["http://127.0.0.1:8080"]
    rd.AGENT_TOKEN = ""
    rd.apply_verdict(results[0]["verdict"])
    stats_after_rd = agent_stats()
    results.append({"scenario":"RuleDistributor push", "verdict":results[0]["verdict"], "agent_status":200, "agent_stats":stats_after_rd})
    print(json.dumps(results, indent=2))
    agent.terminate()
    agent.wait()

if __name__ == "__main__":
    main()
