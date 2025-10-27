"""
Background worker for processing uplink messages
Simulates intensive processing that should not block webhook response
"""
import asyncio
import logging
import json
from datetime import datetime
from typing import Dict, Any


logger = logging.getLogger(__name__)


async def process_uplink_message(payload: Dict[str, Any], dev_eui: str):
    """
    Process uplink message in background
    This simulates intensive processing (DB writes, analytics, etc.)
    """
    logger.info(json.dumps({
        "event": "processing_started",
        "dev_eui": dev_eui,
        "timestamp": datetime.utcnow().isoformat()
    }))

    # Simulate processing delay
    await asyncio.sleep(0.1)

    # Extract useful info for logging
    decoded_payload = None
    rssi = None
    snr = None

    try:
        # Handle wrapped format
        if "data" in payload and isinstance(payload["data"], dict):
            uplink = payload["data"].get("uplink_message", {})
        else:
            uplink = payload.get("uplink_message", {})

        decoded_payload = uplink.get("decoded_payload")

        # Get first gateway metadata
        rx_metadata = uplink.get("rx_metadata", [])
        if rx_metadata and len(rx_metadata) > 0:
            rssi = rx_metadata[0].get("rssi")
            snr = rx_metadata[0].get("snr")

    except Exception as e:
        logger.error(json.dumps({
            "event": "processing_error",
            "dev_eui": dev_eui,
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }))

    logger.info(json.dumps({
        "event": "processing_completed",
        "dev_eui": dev_eui,
        "decoded_payload": decoded_payload,
        "rssi": rssi,
        "snr": snr,
        "timestamp": datetime.utcnow().isoformat()
    }))