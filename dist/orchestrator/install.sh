#!/usr/bin/env bash
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
sudo mkdir -p /usr/local/lib/orchestrator
sudo install -m 0644 "$DIR/consumer.py" /usr/local/lib/orchestrator/consumer.py
sudo install -m 0644 "$DIR/rule_distributor.py" /usr/local/lib/orchestrator/rule_distributor.py
sudo python3 -m venv /usr/local/lib/orchestrator/venv
sudo /usr/local/lib/orchestrator/venv/bin/pip install --upgrade pip
sudo /usr/local/lib/orchestrator/venv/bin/pip install aiokafka requests
sudo install -m 0755 "$DIR/orchestrator-consumer" /usr/local/bin/orchestrator-consumer
sudo install -m 0755 "$DIR/rule-distributor" /usr/local/bin/rule-distributor
sudo install -m 0644 "$DIR/orchestrator-consumer.service" /etc/systemd/system/orchestrator-consumer.service
sudo install -m 0644 "$DIR/rule-distributor.service" /etc/systemd/system/rule-distributor.service
if [ -f "$DIR/orchestrator.env" ]; then
  sudo install -m 0644 "$DIR/orchestrator.env" /etc/default/orchestrator
fi
sudo install -m 0644 "$DIR/calibration.json" /usr/local/lib/orchestrator/calibration.json
sudo systemctl daemon-reload
sudo systemctl enable orchestrator-consumer
sudo systemctl enable rule-distributor
echo "Installed. Edit /etc/default/orchestrator and run: sudo systemctl start orchestrator-consumer; sudo systemctl start rule-distributor"
