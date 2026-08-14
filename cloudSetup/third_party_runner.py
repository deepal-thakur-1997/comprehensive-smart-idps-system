import os
import subprocess
import time
import json
import shutil
import urllib.request
import socket

def agent_stats():
    try:
        with urllib.request.urlopen("http://127.0.0.1:8080/stats", timeout=2) as r:
            return json.loads(r.read().decode())
    except Exception:
        return {}

def run_cmd_collect(name, cmd):
    pre = agent_stats()
    t0 = time.time()
    proc = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    drops0 = pre.get("drops", 0) or 0
    first_counter_ts = None
    lines = []
    while True:
        line = proc.stdout.readline()
        if line:
            lines.append(line.rstrip("\n"))
        # poll agent stats while command runs
        try:
            st = agent_stats()
            if st and (st.get("drops", 0) or 0) > drops0 and first_counter_ts is None:
                first_counter_ts = time.time()
        except Exception:
            pass
        if proc.poll() is not None:
            break
        time.sleep(0.5)
    t1 = time.time()
    post = agent_stats()
    res = {
        "name": name,
        "command": cmd,
        "start_ts": t0,
        "end_ts": t1,
        "duration_sec": round(t1 - t0, 3),
        "pre_stats": pre,
        "post_stats": post,
        "delta_drops": (post.get("drops", 0) - drops0) if post else None,
        "delta_passes": (post.get("passes", 0) - pre.get("passes", 0)) if post and pre else None,
        "map_size_change": (post.get("map_size", 0) - pre.get("map_size", 0)) if post and pre else None,
        "time_to_counter_sec": round((first_counter_ts - t0), 3) if first_counter_ts else None,
        "tool_output_tail": lines[-50:]
    }
    return res

def default_ip():
    try:
        out = subprocess.check_output("hostname -I", shell=True, text=True).strip().split()
        # prefer first non-loopback
        for ip in out:
            if ip != "127.0.0.1":
                return ip
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

def main():
    ip = default_ip()
    scenarios = []
    if shutil.which("wrk"):
        scenarios.append(("wrk_http", f"wrk -t4 -c200 -d5s http://127.0.0.1:8080/stats"))
    if shutil.which("ab"):
        scenarios.append(("ab_http", f"ab -n 5000 -c 200 http://127.0.0.1:8080/stats"))
    if shutil.which("slowhttptest"):
        scenarios.append(("slowloris_http", f"slowhttptest -c 200 -l 8 -r 50 -u http://127.0.0.1:8080/ -p 3"))
    if shutil.which("nping"):
        scenarios.append(("nping_udp", f"nping --udp -c 5000 --rate 1000 -p 9999 {ip}"))
    if shutil.which("iperf3"):
        scenarios.append(("iperf3_local", f"bash -lc \"(iperf3 -s >/tmp/iperf3.log 2>&1 &) ; sleep 1 ; iperf3 -c 127.0.0.1 -t 5 ; pkill -f 'iperf3 -s' || true\""))
    if shutil.which("tcpreplay") and shutil.which("tcpdump"):
        scenarios.append((
            "tcpreplay_udp",
            f"bash -lc \"(tcpdump -i eth0 udp port 9999 -w /tmp/udp_hping.pcap -c 1000 >/dev/null 2>&1 &) ; sleep 0.5 ; nping --udp -c 1000 --rate 1000 -p 9999 {ip} >/dev/null 2>&1 ; sleep 0.5 ; tcpreplay --intf1=eth0 /tmp/udp_hping.pcap\""
        ))

    results = []
    meta = {
        "agent_pre": agent_stats(),
        "host_ip": ip,
        "start_ts": time.time()
    }
    # optional filter via env RUN_SCENARIOS=comma,list
    allow = None
    if os.environ.get("RUN_SCENARIOS"):
        allow = set([s.strip() for s in os.environ["RUN_SCENARIOS"].split(",") if s.strip()])
    for name, cmd in scenarios:
        if allow and name not in allow:
            continue
        res = run_cmd_collect(name, cmd)
        results.append(res)
        print(f"[{name}] duration={res['duration_sec']}s dropsΔ={res['delta_drops']} passesΔ={res['delta_passes']} mapΔ={res['map_size_change']} ttc={res['time_to_counter_sec']}s")
    meta["end_ts"] = time.time()
    bundle = {"metadata": meta, "scenarios": results}
    path = "/root/dl-llm-idps/cloudSetup/third_party_test_report.json"
    with open(path, "w") as f:
        json.dump(bundle, f, indent=2)
    print(json.dumps({"report_path": path, "scenario_count": len(results)}, indent=2))

if __name__ == "__main__":
    main()
