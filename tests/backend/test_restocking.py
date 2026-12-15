"""
Tests for restocking order API endpoints.
"""
from datetime import date, timedelta

import pytest

import main


@pytest.fixture(autouse=True)
def reset_restocking_orders():
    """Clear the in-memory order store so each test starts empty and stays independent."""
    main.restocking_orders.clear()
    yield
    main.restocking_orders.clear()


class TestRestockingEndpoints:
    """Test suite for restocking-related endpoints."""

    def test_demand_forecasts_include_cost_and_lead_time(self, client):
        """Test that demand forecasts expose the fields restocking needs."""
        response = client.get("/api/demand")
        assert response.status_code == 200

        data = response.json()
        assert len(data) > 0
        for forecast in data:
            assert isinstance(forecast["unit_cost"], (int, float))
            assert forecast["unit_cost"] > 0
            assert isinstance(forecast["lead_time_days"], int)
            assert forecast["lead_time_days"] > 0

    def test_get_restocking_orders_empty(self, client):
        """Test that no orders exist before any are submitted."""
        response = client.get("/api/restocking-orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_restocking_order(self, client):
        """Test submitting a valid order computes totals, lead time and delivery date."""
        forecasts = {f["item_sku"]: f for f in client.get("/api/demand").json()}
        payload = {
            "budget": 50000,
            "items": [{"sku": "WDG-001", "quantity": 100}, {"sku": "MTR-304", "quantity": 10}],
        }

        response = client.post("/api/restocking-orders", json=payload)
        assert response.status_code == 201

        order = response.json()
        assert order["order_number"] == "RST-0001"
        assert order["status"] == "Submitted"
        assert order["budget"] == 50000
        assert len(order["items"]) == 2

        expected_total = 100 * forecasts["WDG-001"]["unit_cost"] + 10 * forecasts["MTR-304"]["unit_cost"]
        assert abs(order["total_cost"] - expected_total) < 0.01

        expected_lead = max(forecasts["WDG-001"]["lead_time_days"], forecasts["MTR-304"]["lead_time_days"])
        assert order["lead_time_days"] == expected_lead
        assert order["submitted_date"] == date.today().isoformat()
        assert order["expected_delivery"] == (date.today() + timedelta(days=expected_lead)).isoformat()

    def test_create_restocking_order_ignores_client_prices(self, client):
        """Test that prices come from server data even if the client sends its own."""
        forecasts = {f["item_sku"]: f for f in client.get("/api/demand").json()}
        payload = {"budget": 100000, "items": [{"sku": "VLV-506", "quantity": 10, "unit_cost": 0.01}]}

        response = client.post("/api/restocking-orders", json=payload)
        assert response.status_code == 201

        item = response.json()["items"][0]
        assert item["unit_cost"] == forecasts["VLV-506"]["unit_cost"]
        assert abs(item["line_total"] - 10 * forecasts["VLV-506"]["unit_cost"]) < 0.01

    def test_create_restocking_order_over_budget(self, client):
        """Test that an order costing more than the budget is rejected."""
        payload = {"budget": 100, "items": [{"sku": "MTR-304", "quantity": 10}]}

        response = client.post("/api/restocking-orders", json=payload)
        assert response.status_code == 400
        assert "exceeds budget" in response.json()["detail"].lower()
        assert client.get("/api/restocking-orders").json() == []

    def test_create_restocking_order_unknown_sku(self, client):
        """Test that SKUs outside the demand forecast are rejected."""
        payload = {"budget": 10000, "items": [{"sku": "NOPE-999", "quantity": 1}]}

        response = client.post("/api/restocking-orders", json=payload)
        assert response.status_code == 400
        assert "unknown sku" in response.json()["detail"].lower()

    @pytest.mark.parametrize("quantity", [0, -5])
    def test_create_restocking_order_non_positive_quantity(self, client, quantity):
        """Test that zero or negative quantities are rejected."""
        payload = {"budget": 10000, "items": [{"sku": "WDG-001", "quantity": quantity}]}

        response = client.post("/api/restocking-orders", json=payload)
        assert response.status_code == 400
        assert "quantity" in response.json()["detail"].lower()

    def test_create_restocking_order_empty_items(self, client):
        """Test that an order with no items is rejected."""
        response = client.post("/api/restocking-orders", json={"budget": 10000, "items": []})
        assert response.status_code == 400
        assert "at least one item" in response.json()["detail"].lower()

    def test_create_restocking_order_duplicate_sku(self, client):
        """Test that the same SKU cannot appear twice in one order."""
        payload = {
            "budget": 10000,
            "items": [{"sku": "WDG-001", "quantity": 5}, {"sku": "WDG-001", "quantity": 5}],
        }

        response = client.post("/api/restocking-orders", json=payload)
        assert response.status_code == 400
        assert "duplicate sku" in response.json()["detail"].lower()

    def test_create_restocking_order_negative_budget(self, client):
        """Test that a negative budget is rejected."""
        payload = {"budget": -1, "items": [{"sku": "WDG-001", "quantity": 1}]}

        response = client.post("/api/restocking-orders", json=payload)
        assert response.status_code == 400
        assert "negative" in response.json()["detail"].lower()

    def test_create_restocking_order_missing_fields(self, client):
        """Test that a malformed request fails Pydantic validation."""
        response = client.post("/api/restocking-orders", json={"items": [{"sku": "WDG-001"}]})
        assert response.status_code == 422

    def test_get_restocking_orders_newest_first(self, client):
        """Test that submitted orders are listed newest first."""
        for qty in (1, 2, 3):
            response = client.post(
                "/api/restocking-orders",
                json={"budget": 10000, "items": [{"sku": "GSK-203", "quantity": qty}]},
            )
            assert response.status_code == 201

        response = client.get("/api/restocking-orders")
        assert response.status_code == 200

        numbers = [o["order_number"] for o in response.json()]
        assert numbers == ["RST-0003", "RST-0002", "RST-0001"]
