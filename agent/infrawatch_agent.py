#!/usr/bin/env python3
import os
import time
import sys
import psutil
import requests

API_URL = os.environ.get("INFRAWATCH_API_URL", "http://localhost:8000/api/v1")
SERVER_ID = int(os.environ.get("INFRAWATCH_SERVER_ID", "0"))
AGENT_TOKEN = os.environ.get("INFRAWATCH_AGENT_TOKEN", "")
INTERVAL = int(os.environ.get("INFRAWATCH_INTERVAL", "15"))


def collect_metrics():
    disk = psutil.disk_usage("/")
    network = psutil.net_io_counters()
    return {
        "server_id": SERVER_ID,
        "cpu_percent": round(psutil.cpu_percent(interval=1), 1),
        "memory_percent": round(psutil.virtual_memory().percent, 1),
        "disk_percent": round(disk.percent, 1),
        "network_latency_ms": round(max(0.0, network.packets_recv / 1000000), 2),
    }


def send_once():
    payload = collect_metrics()
    response = requests.post(
        f"{API_URL}/monitoring/metrics",
        json=payload,
        headers={"X-Agent-Token": AGENT_TOKEN},
        timeout=10,
    )
    response.raise_for_status()
    print(f"[infrawatch] métricas enviadas para o servidor {SERVER_ID}", flush=True)


def main():
    if SERVER_ID < 1 or not AGENT_TOKEN:
        print("Defina INFRAWATCH_SERVER_ID e INFRAWATCH_AGENT_TOKEN", file=sys.stderr)
        raise SystemExit(2)

    while True:
        try:
            send_once()
        except requests.RequestException as exc:
            print(f"[infrawatch] erro ao enviar métricas: {exc}", file=sys.stderr)
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
