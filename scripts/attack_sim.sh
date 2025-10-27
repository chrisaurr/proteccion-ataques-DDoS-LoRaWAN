#!/bin/bash
# Simple bash-based attack simulator using curl
# Sends 30 requests over 60 seconds (1 request every 2 seconds)

WEBHOOK_URL="http://localhost:8000/webhook"
DEV_EUI="70B3D57ED0070407"
NUM_REQUESTS=30
DELAY=2

# Test payload
PAYLOAD='{
  "name": "as.up.data.forward",
  "time": "2025-10-04T09:29:27.143022636Z",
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
      "rx_metadata": [{
        "gateway_ids": {"gateway_id": "sensecap-m2-gt", "eui": "2CF7F111629000CE"},
        "rssi": -14,
        "snr": 13.2,
        "received_at": "2025-10-04T09:29:26.866218238Z"
      }],
      "settings": {
        "data_rate": {"lora": {"spreading_factor": 7}},
        "frequency": "904900000"
      }
    }
  }
}'

echo "======================================================================"
echo "  LoRaWAN Webhook DDoS Attack Simulation"
echo "======================================================================"
echo "Target: $WEBHOOK_URL"
echo "Device: $DEV_EUI"
echo "Requests: $NUM_REQUESTS"
echo "Delay: ${DELAY}s"
echo "======================================================================"
echo ""

accepted=0
blocked=0

for i in $(seq 1 $NUM_REQUESTS); do
    echo -n "[Request $i] "

    response=$(curl -s -w "\n%{http_code}" -X POST "$WEBHOOK_URL" \
        -H "Content-Type: application/json" \
        -d "$PAYLOAD")

    http_code=$(echo "$response" | tail -n1)

    if [ "$http_code" = "200" ]; then
        echo "✓ ACCEPTED (200)"
        ((accepted++))
    elif [ "$http_code" = "429" ]; then
        echo "✗ BLOCKED (429) - Rate limit exceeded"
        ((blocked++))
    elif [ "$http_code" = "503" ]; then
        echo "⚠ DEGRADED (503) - Circuit breaker triggered"
    else
        echo "? UNKNOWN ($http_code)"
    fi

    # Don't sleep after last request
    if [ $i -lt $NUM_REQUESTS ]; then
        sleep $DELAY
    fi
done

echo ""
echo "======================================================================"
echo "  SUMMARY"
echo "======================================================================"
echo "Total requests: $NUM_REQUESTS"
echo "Accepted (200): $accepted"
echo "Blocked (429):  $blocked"
echo ""

if [ $blocked -gt 0 ]; then
    echo "✓ Rate limiting is working!"
    echo ""
    echo "Check Redis for blocked device:"
    echo "  redis-cli GET blocked:$DEV_EUI"
    echo "  redis-cli TTL blocked:$DEV_EUI"
    echo ""
    echo "Unblock device:"
    echo "  curl -X POST http://localhost:8000/admin/unblock/$DEV_EUI"
else
    echo "✗ No requests were blocked (unexpected)"
fi

echo "======================================================================"