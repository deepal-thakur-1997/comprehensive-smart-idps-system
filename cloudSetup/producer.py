import os
import json
import asyncio
import time
from aiokafka import AIOKafkaProducer

BOOTSTRAP_SERVERS = os.getenv("BOOTSTRAP_SERVERS", "my-cluster-kafka-bootstrap.kafka.svc:9092")
REQ_TOPIC = os.getenv("REQ_TOPIC", "request-topic")

async def run():
    p = AIOKafkaProducer(bootstrap_servers=BOOTSTRAP_SERVERS)
    await p.start()
    try:
        ev = {
            "decision_id": f"{int(time.time())}-demo",
            "node_id": "edge-node-1",
            "src_ip": "10.1.2.3",
            "dst_ip": "10.9.8.7",
            "protocol": "tcp",
            "src_port": 12345,
            "dst_port": 80,
            "timestamps": {"start": int(time.time())},
            "features": {"pkt_rate": 1200, "syn_ratio": 0.9},
            "dl_class": "DDOS attack-HOIC",
            "dl_confidence": 0.42,
            "evidence_ids": []
        }
        await p.send_and_wait(REQ_TOPIC, json.dumps(ev).encode("utf-8"))
    finally:
        await p.stop()

if __name__ == "__main__":
    asyncio.run(run())
