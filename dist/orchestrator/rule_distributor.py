import os
import json
import asyncio
import requests
from aiokafka import AIOKafkaConsumer

BOOTSTRAP_SERVERS = os.getenv("BOOTSTRAP_SERVERS", "my-cluster-kafka-bootstrap.kafka.svc:9092")
RESP_TOPIC = os.getenv("RESP_TOPIC", "response-topic")
AGENT_URLS = [u for u in os.getenv("AGENT_URLS", "").split(",") if u]
AGENT_TOKEN = os.getenv("AGENT_TOKEN", "")

def apply_verdict(v):
    action = v.get("action", "allow")
    subject = v.get("subject", {})
    ip = subject.get("src_ip", "")
    ttl = int(v.get("ttl_seconds", 0))
    headers = {}
    if AGENT_TOKEN:
        headers["Authorization"] = "Bearer " + AGENT_TOKEN
    for base in AGENT_URLS:
        try:
            if action == "drop" and ttl > 0:
                requests.post(f"{base}/block", params={"ip": ip, "ttl": ttl}, headers=headers, timeout=5)
            elif action == "allow":
                requests.post(f"{base}/unblock", params={"ip": ip}, headers=headers, timeout=5)
        except Exception:
            pass

async def run():
    consumer = AIOKafkaConsumer(
        RESP_TOPIC,
        bootstrap_servers=BOOTSTRAP_SERVERS,
        group_id="rule-distributor",
        auto_offset_reset="latest"
    )
    await consumer.start()
    try:
        async for msg in consumer:
            try:
                v = json.loads(msg.value.decode("utf-8"))
            except Exception:
                continue
            apply_verdict(v)
    finally:
        await consumer.stop()

if __name__ == "__main__":
    asyncio.run(run())
