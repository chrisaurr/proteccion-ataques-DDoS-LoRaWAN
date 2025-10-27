"""
FastAPI Webhook with DDoS protection for LoRaWAN devices
Rate limiting by dev_eui with Redis + in-memory fallback
"""
import asyncio
import json
import logging
import time
from typing import Optional, Dict, Any
from datetime import datetime

from fastapi import FastAPI, Request, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import redis.asyncio as redis

from app.rate_limiter import RateLimiter
from app.circuit_breaker import CircuitBreaker
from app.config import settings
from app.worker import process_uplink_message

# Configure JSON logging
logging.basicConfig(
    level=logging.INFO,
    format='%(message)s'
)
logger = logging.getLogger(__name__)


class UplinkMessage(BaseModel):
    """LoRaWAN uplink message model"""
    f_port: Optional[int] = None
    frm_payload: Optional[str] = None
    decoded_payload: Optional[Dict[str, Any]] = None
    rx_metadata: Optional[list] = None
    settings: Optional[Dict[str, Any]] = None


class EndDeviceIds(BaseModel):
    """Device identifiers"""
    device_id: str
    application_ids: Dict[str, str]
    dev_eui: str
    join_eui: Optional[str] = None
    dev_addr: Optional[str] = None


class ApplicationUp(BaseModel):
    """TTN Application uplink"""
    end_device_ids: EndDeviceIds
    received_at: str
    uplink_message: UplinkMessage


class WebhookPayload(BaseModel):
    """Wrapper for TTN webhook payload"""
    name: Optional[str] = None
    time: Optional[str] = None
    identifiers: Optional[list] = None
    data: Optional[Dict[str, Any]] = None


app = FastAPI(title="LoRaWAN Webhook DDoS Protection")

# Global instances
rate_limiter: Optional[RateLimiter] = None
circuit_breaker: Optional[CircuitBreaker] = None
redis_client: Optional[redis.Redis] = None


@app.on_event("startup")
async def startup_event():
    """Initialize Redis and rate limiter on startup"""
    global rate_limiter, circuit_breaker, redis_client

    try:
        redis_client = redis.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            db=settings.REDIS_DB,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
        )
        await redis_client.ping()
        logger.info(json.dumps({
            "event": "redis_connected",
            "host": settings.REDIS_HOST,
            "port": settings.REDIS_PORT,
            "timestamp": datetime.utcnow().isoformat()
        }))
    except Exception as e:
        logger.warning(json.dumps({
            "event": "redis_connection_failed",
            "error": str(e),
            "fallback": "in_memory",
            "timestamp": datetime.utcnow().isoformat()
        }))
        redis_client = None

    rate_limiter = RateLimiter(
        redis_client=redis_client,
        max_requests=settings.MAX_REQUESTS_PER_WINDOW,
        window_seconds=settings.WINDOW_SECONDS,
        block_duration_seconds=settings.BLOCK_DURATION_SECONDS
    )

    circuit_breaker = CircuitBreaker(
        max_requests_per_second=settings.GLOBAL_MAX_RPS,
        window_seconds=60
    )

    logger.info(json.dumps({
        "event": "app_started",
        "config": {
            "max_requests": settings.MAX_REQUESTS_PER_WINDOW,
            "window_seconds": settings.WINDOW_SECONDS,
            "block_duration_seconds": settings.BLOCK_DURATION_SECONDS,
            "global_max_rps": settings.GLOBAL_MAX_RPS
        },
        "timestamp": datetime.utcnow().isoformat()
    }))


@app.on_event("shutdown")
async def shutdown_event():
    """Close Redis connection on shutdown"""
    global redis_client
    if redis_client:
        await redis_client.close()
        logger.info(json.dumps({
            "event": "redis_disconnected",
            "timestamp": datetime.utcnow().isoformat()
        }))


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    redis_status = "healthy"
    if redis_client:
        try:
            await redis_client.ping()
        except Exception:
            redis_status = "unhealthy"
    else:
        redis_status = "disabled"

    return {
        "status": "healthy",
        "redis": redis_status,
        "fallback_mode": redis_status != "healthy",
        "timestamp": datetime.utcnow().isoformat()
    }


def extract_dev_eui(payload: Dict[str, Any]) -> Optional[str]:
    """Extract dev_eui from different payload formats"""
    # Try wrapped format (data.@type)
    if "data" in payload:
        data = payload["data"]
        if isinstance(data, dict) and "end_device_ids" in data:
            return data["end_device_ids"].get("dev_eui")

    # Try direct format
    if "end_device_ids" in payload:
        return payload["end_device_ids"].get("dev_eui")

    return None


def validate_payload(payload: Dict[str, Any]) -> tuple[bool, Optional[str], Optional[str]]:
    """
    Validate payload structure
    Returns: (is_valid, dev_eui, error_message)
    """
    dev_eui = extract_dev_eui(payload)

    if not dev_eui:
        return False, None, "Missing dev_eui in payload"

    # Check for uplink_message
    has_uplink = False
    if "data" in payload and isinstance(payload["data"], dict):
        has_uplink = "uplink_message" in payload["data"]
    else:
        has_uplink = "uplink_message" in payload

    if not has_uplink:
        return False, dev_eui, "Missing uplink_message in payload"

    return True, dev_eui, None


@app.post("/webhook")
async def webhook_handler(
    request: Request,
    background_tasks: BackgroundTasks
):
    """
    Main webhook endpoint for LoRaWAN uplinks
    Implements rate limiting per dev_eui and global circuit breaker
    """
    start_time = time.time()

    try:
        payload = await request.json()
    except Exception as e:
        logger.error(json.dumps({
            "event": "invalid_json",
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }))
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    # Validate payload structure
    is_valid, dev_eui, error_msg = validate_payload(payload)
    if not is_valid:
        logger.warning(json.dumps({
            "event": "invalid_payload",
            "dev_eui": dev_eui,
            "error": error_msg,
            "timestamp": datetime.utcnow().isoformat()
        }))
        raise HTTPException(status_code=422, detail=error_msg)

    # Check global circuit breaker
    if not circuit_breaker.allow_request():
        logger.warning(json.dumps({
            "event": "circuit_breaker_triggered",
            "dev_eui": dev_eui,
            "message": "Global rate limit exceeded - system in degraded mode",
            "timestamp": datetime.utcnow().isoformat()
        }))
        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "message": "System under heavy load, request queued",
                "dev_eui": dev_eui
            }
        )

    # Check rate limit for this dev_eui
    allowed, reason = await rate_limiter.check_rate_limit(dev_eui)

    if not allowed:
        logger.warning(json.dumps({
            "event": "rate_limit_exceeded",
            "dev_eui": dev_eui,
            "reason": reason,
            "timestamp": datetime.utcnow().isoformat()
        }))

        return JSONResponse(
            status_code=429,
            content={
                "status": "blocked",
                "message": reason,
                "dev_eui": dev_eui,
                "retry_after": settings.BLOCK_DURATION_SECONDS
            },
            headers={"Retry-After": str(settings.BLOCK_DURATION_SECONDS)}
        )

    # Log accepted request
    logger.info(json.dumps({
        "event": "request_accepted",
        "dev_eui": dev_eui,
        "timestamp": datetime.utcnow().isoformat()
    }))

    # Queue background processing (intensive work)
    background_tasks.add_task(process_uplink_message, payload, dev_eui)

    elapsed = time.time() - start_time

    return {
        "status": "accepted",
        "dev_eui": dev_eui,
        "queued_for_processing": True,
        "processing_time_ms": round(elapsed * 1000, 2)
    }


@app.get("/metrics")
async def metrics():
    """Expose metrics for monitoring"""
    if rate_limiter:
        return {
            "rate_limiter": await rate_limiter.get_metrics(),
            "circuit_breaker": circuit_breaker.get_metrics() if circuit_breaker else {},
            "timestamp": datetime.utcnow().isoformat()
        }
    return {"error": "Rate limiter not initialized"}


@app.post("/admin/unblock/{dev_eui}")
async def unblock_device(dev_eui: str):
    """Manually unblock a device (admin endpoint)"""
    if rate_limiter:
        await rate_limiter.unblock_device(dev_eui)
        logger.info(json.dumps({
            "event": "manual_unblock",
            "dev_eui": dev_eui,
            "timestamp": datetime.utcnow().isoformat()
        }))
        return {"status": "unblocked", "dev_eui": dev_eui}
    return {"error": "Rate limiter not initialized"}