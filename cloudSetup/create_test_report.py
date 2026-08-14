import json
import os
import socket
import platform
import subprocess
from datetime import datetime, timezone

def sh(cmd):
    try:
        p = subprocess.run(cmd, shell=True, check=False, capture_output=True, text=True)
        if p.returncode == 0:
            return p.stdout.strip()
        return ""
    except Exception:
        return ""

def read_json(path):
    with open(path, "r") as f:
        return json.load(f)

def write_json(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, indent=2)

def main():
    root = os.path.dirname(os.path.abspath(__file__))
    integ_path = os.path.join(root, "results_integration.json")
    ids_path = os.path.join(os.path.dirname(root), "edge", "ids_service", "results_ids.json")
    integ = read_json(integ_path)
    ids = read_json(ids_path)
    ts_ip = sh("tailscale ip -4") or ""
    git_commit = sh("git -C /root/dl-llm-idps rev-parse HEAD") or ""
    metadata = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "hostname": socket.gethostname(),
        "os": platform.platform(),
        "tailscale_ipv4": ts_ip,
        "git_commit": git_commit,
        "kafka_nodeport": 9094
    }
    report = {
        "metadata": metadata,
        "orchestrator_integration": integ,
        "ids_tests": ids
    }
    out_path = os.path.join(root, "test_report.json")
    write_json(out_path, report)
    print(out_path)

if __name__ == "__main__":
    main()
