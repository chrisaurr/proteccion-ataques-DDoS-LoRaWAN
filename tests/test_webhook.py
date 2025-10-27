"""
Integration tests for webhook endpoint
"""
import pytest
from fastapi.testclient import TestClient
from app.main import app


# Sample payloads
VALID_PAYLOAD_WRAPPED = {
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
            "settings": {"data_rate": {"lora": {"spreading_factor": 7}}, "frequency": "904900000"}
        }
    }
}

VALID_PAYLOAD_DIRECT = {
    "end_device_ids": {
        "device_id": "test-lora32-v3",
        "application_ids": {"application_id": "basura-monitor"},
        "dev_eui": "70B3D57ED0070407"
    },
    "uplink_message": {
        "f_port": 2,
        "frm_payload": "AAECAw==",
        "decoded_payload": {"byte0": 0}
    }
}


client = TestClient(app)


class TestWebhookEndpoint:
    """Test webhook endpoint functionality"""

    def test_health_check(self):
        """Test health check endpoint"""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert data["status"] == "healthy"

    def test_valid_payload_wrapped_format(self):
        """Test webhook with valid wrapped payload"""
        response = client.post("/webhook", json=VALID_PAYLOAD_WRAPPED)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "accepted"
        assert data["dev_eui"] == "70B3D57ED0070407"

    def test_valid_payload_direct_format(self):
        """Test webhook with valid direct payload"""
        response = client.post("/webhook", json=VALID_PAYLOAD_DIRECT)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "accepted"
        assert data["dev_eui"] == "70B3D57ED0070407"

    def test_missing_dev_eui(self):
        """Test webhook with missing dev_eui"""
        invalid_payload = {"uplink_message": {"f_port": 2}}
        response = client.post("/webhook", json=invalid_payload)
        assert response.status_code == 422
        data = response.json()
        assert "dev_eui" in data["detail"]

    def test_missing_uplink_message(self):
        """Test webhook with missing uplink_message"""
        invalid_payload = {
            "end_device_ids": {"dev_eui": "70B3D57ED0070407"}
        }
        response = client.post("/webhook", json=invalid_payload)
        assert response.status_code == 422
        data = response.json()
        assert "uplink_message" in data["detail"]

    def test_invalid_json(self):
        """Test webhook with invalid JSON"""
        response = client.post(
            "/webhook",
            content="not valid json",
            headers={"Content-Type": "application/json"}
        )
        assert response.status_code == 400

    def test_metrics_endpoint(self):
        """Test metrics endpoint"""
        response = client.get("/metrics")
        assert response.status_code == 200
        data = response.json()
        assert "rate_limiter" in data
        assert "circuit_breaker" in data


class TestRateLimitingIntegration:
    """Test rate limiting in webhook"""

    def test_rate_limiting_blocks_excess_requests(self):
        """Test that excessive requests get blocked"""
        # Use a unique dev_eui for this test
        test_payload = VALID_PAYLOAD_DIRECT.copy()
        test_payload["end_device_ids"]["dev_eui"] = "TEST123456789ABC"

        # Note: This test depends on configuration
        # With default config (15 requests / 10 min), would need 16 requests
        # For faster testing, you might want to use a test config with lower limits

        responses = []
        for i in range(20):  # Try 20 requests
            response = client.post("/webhook", json=test_payload)
            responses.append(response.status_code)

        # Should have some 200s followed by 429s
        assert 200 in responses
        assert 429 in responses

        # First requests should be accepted
        assert responses[0] == 200

    def test_different_devices_independent_limits(self):
        """Test that different devices have independent limits"""
        payload1 = VALID_PAYLOAD_DIRECT.copy()
        payload1["end_device_ids"]["dev_eui"] = "DEVICE11111111111"

        payload2 = VALID_PAYLOAD_DIRECT.copy()
        payload2["end_device_ids"]["dev_eui"] = "DEVICE22222222222"

        # Both should be accepted initially
        response1 = client.post("/webhook", json=payload1)
        response2 = client.post("/webhook", json=payload2)

        assert response1.status_code == 200
        assert response2.status_code == 200


class TestAdminEndpoints:
    """Test admin endpoints"""

    def test_unblock_device(self):
        """Test manual device unblocking"""
        dev_eui = "70B3D57ED0070407"
        response = client.post(f"/admin/unblock/{dev_eui}")
        assert response.status_code == 200
        data = response.json()
        assert data["dev_eui"] == dev_eui


if __name__ == "__main__":
    pytest.main([__file__, "-v"])