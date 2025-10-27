#!/usr/bin/env python3
"""
DDoS Attack Simulator for LoRaWAN Webhook
Simulates rapid uplink messages from a single device to test rate limiting
"""
import requests
import time
import json
from datetime import datetime
import sys


# Webhook URL
WEBHOOK_URL = "http://localhost:8000/webhook"

# Test payload (using real TTN format)
TEST_PAYLOAD = {
    "name": "as.up.data.forward",
    "time": "2025-10-04T09:29:27.143022636Z",
    "identifiers": [
        {
            "device_ids": {
                "device_id": "test-lora32-v3",
                "application_ids": {"application_id": "basura-monitor"},
                "dev_eui": "70B3D57ED0070407",
                "join_eui": "4D324D325ADF3423",
                "dev_addr": "260C0F33"
            }
        }
    ],
    "data": {
        "@type": "type.googleapis.com/ttn.lorawan.v3.ApplicationUp",
        "end_device_ids": {
            "device_id": "test-lora32-v3",
            "application_ids": {"application_id": "basura-monitor"},
            "dev_eui": "70B3D57ED0070407",
            "join_eui": "4D324D325ADF3423",
            "dev_addr": "260C0F33"
        },
        "received_at": "2025-10-04T09:29:27.140406923Z",
        "uplink_message": {
            "f_port": 2,
            "frm_payload": "AAECAw==",
            "decoded_payload": {"byte0": 0, "byte1": 1, "byte2": 2, "byte3": 3},
            "rx_metadata": [
                {
                    "gateway_ids": {"gateway_id": "sensecap-m2-gt", "eui": "2CF7F111629000CE"},
                    "rssi": -14,
                    "snr": 13.2,
                    "received_at": "2025-10-04T09:29:26.866218238Z"
                }
            ],
            "settings": {
                "data_rate": {"lora": {"spreading_factor": 7}},
                "frequency": "904900000"
            }
        }
    }
}


def print_banner():
    """Print attack simulation banner"""
    print("=" * 70)
    print("  LoRaWAN Webhook DDoS Protection - Attack Simulation")
    print("=" * 70)
    print(f"Target: {WEBHOOK_URL}")
    print(f"Device: {TEST_PAYLOAD['data']['end_device_ids']['dev_eui']}")
    print("=" * 70)
    print()


def send_request(request_num: int) -> dict:
    """Send a single request and return response info"""
    try:
        response = requests.post(
            WEBHOOK_URL,
            json=TEST_PAYLOAD,
            timeout=5,
            headers={"Content-Type": "application/json"}
        )

        return {
            "request_num": request_num,
            "status_code": response.status_code,
            "response": response.json() if response.headers.get('content-type') == 'application/json' else {},
            "timestamp": datetime.utcnow().isoformat()
        }
    except requests.exceptions.RequestException as e:
        return {
            "request_num": request_num,
            "status_code": 0,
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }


def print_result(result: dict):
    """Print request result with color coding"""
    status = result["status_code"]

    if status == 200:
        status_icon = "✓"
        color = "\033[92m"  # Green
    elif status == 429:
        status_icon = "✗"
        color = "\033[91m"  # Red
    elif status == 503:
        status_icon = "⚠"
        color = "\033[93m"  # Yellow
    else:
        status_icon = "?"
        color = "\033[90m"  # Gray

    reset = "\033[0m"

    print(f"{color}[{status_icon}] Request #{result['request_num']:02d} | "
          f"Status: {status:3d} | "
          f"Time: {result['timestamp'].split('T')[1][:12]}{reset}")

    # Print additional info for blocked/degraded requests
    if status == 429:
        response = result.get("response", {})
        message = response.get("message", "Rate limited")
        print(f"    └─ {message}")
    elif status == 503:
        response = result.get("response", {})
        message = response.get("message", "Service degraded")
        print(f"    └─ {message}")


def check_redis_blocked_key(dev_eui: str):
    """Check if device is blocked in Redis"""
    try:
        import redis
        r = redis.Redis(host='localhost', port=6379, db=0, decode_responses=True)
        block_key = f"blocked:{dev_eui}"
        exists = r.exists(block_key)
        if exists:
            ttl = r.ttl(block_key)
            print(f"\n\033[91m[REDIS] Device {dev_eui} is BLOCKED\033[0m")
            print(f"        TTL: {ttl} seconds ({ttl/60:.1f} minutes)")
            return True
        else:
            print(f"\n\033[92m[REDIS] Device {dev_eui} is NOT blocked\033[0m")
            return False
    except Exception as e:
        print(f"\n\033[93m[REDIS] Could not check Redis: {e}\033[0m")
        return None


def run_simulation(num_requests: int = 30, delay_seconds: float = 2.0):
    """
    Run the attack simulation

    Args:
        num_requests: Number of requests to send (default: 30)
        delay_seconds: Delay between requests in seconds (default: 2.0)
    """
    print_banner()

    print(f"Configuration:")
    print(f"  - Total requests: {num_requests}")
    print(f"  - Delay between requests: {delay_seconds}s")
    print(f"  - Expected duration: ~{num_requests * delay_seconds:.0f}s")
    print(f"  - Rate limit threshold: 15 requests / 10 minutes")
    print()
    print("Starting attack simulation...\n")

    results = []
    start_time = time.time()

    for i in range(1, num_requests + 1):
        result = send_request(i)
        results.append(result)
        print_result(result)

        # Check for first block
        if result["status_code"] == 429 and len([r for r in results if r["status_code"] == 429]) == 1:
            print("\n" + "!" * 70)
            print("  RATE LIMIT TRIGGERED - Device is now blocked!")
            print("!" * 70 + "\n")

        # Don't sleep after last request
        if i < num_requests:
            time.sleep(delay_seconds)

    end_time = time.time()
    duration = end_time - start_time

    # Print summary
    print("\n" + "=" * 70)
    print("  SIMULATION COMPLETE - Summary")
    print("=" * 70)

    status_counts = {}
    for result in results:
        status = result["status_code"]
        status_counts[status] = status_counts.get(status, 0) + 1

    print(f"\nTotal requests sent: {num_requests}")
    print(f"Duration: {duration:.1f}s")
    print(f"\nStatus code distribution:")
    for status, count in sorted(status_counts.items()):
        percentage = (count / num_requests) * 100
        print(f"  {status}: {count:2d} requests ({percentage:5.1f}%)")

    # Find when blocking started
    blocked_at = None
    for i, result in enumerate(results, 1):
        if result["status_code"] == 429:
            blocked_at = i
            break

    if blocked_at:
        print(f"\n✓ Rate limiting activated after request #{blocked_at}")
        print(f"  ({blocked_at - 1} requests were accepted before blocking)")
    else:
        print(f"\n✗ Rate limiting was NOT triggered (all requests accepted)")

    # Check Redis
    print()
    dev_eui = TEST_PAYLOAD['data']['end_device_ids']['dev_eui']
    check_redis_blocked_key(dev_eui)

    print("\n" + "=" * 70)
    print("\nTo unblock the device manually, run:")
    print(f"  curl -X POST http://localhost:8000/admin/unblock/{dev_eui}")
    print("\nTo check current metrics:")
    print(f"  curl http://localhost:8000/metrics")
    print()


if __name__ == "__main__":
    # Parse command line arguments
    num_requests = 30
    delay = 2.0

    if len(sys.argv) > 1:
        try:
            num_requests = int(sys.argv[1])
        except ValueError:
            print(f"Invalid number of requests: {sys.argv[1]}")
            sys.exit(1)

    if len(sys.argv) > 2:
        try:
            delay = float(sys.argv[2])
        except ValueError:
            print(f"Invalid delay: {sys.argv[2]}")
            sys.exit(1)

    run_simulation(num_requests, delay)