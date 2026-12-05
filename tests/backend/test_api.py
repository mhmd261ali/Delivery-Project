import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select

from app.core.security import hash_password
from app.models import DeliveryAgent, FinancialTransaction, Order, SalaryPayment, User


def make_admin(db):
    user = User(
        email=f"admin-{uuid.uuid4().hex[:8]}@example.com",
        full_name="Test Admin",
        password_hash=hash_password("ChangeMe-Admin-2026"),
        role="admin",
        is_active=True,
    )
    db.add(user)
    db.commit()
    return user


def token_for(client, identifier):
    response = client.post("/api/v1/auth/login", json={"identifier": identifier, "password": "ChangeMe-Admin-2026"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["access_token"]
    return {"Authorization": f"Bearer {body['access_token']}"}


def register_and_approve(client, admin_headers, phone, name="Agent One"):
    created = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": name,
            "phone": phone,
            "password": "ChangeMe-Admin-2026",
            "password_confirmation": "ChangeMe-Admin-2026",
        },
    )
    assert created.status_code == 201, created.text
    pending = client.post("/api/v1/auth/login", json={"identifier": phone, "password": "ChangeMe-Admin-2026"})
    assert pending.status_code == 200
    assert pending.json()["access_token"] is None
    assert pending.json()["account_status"] == "pending"
    agents = client.get("/api/v1/agents", headers=admin_headers)
    agent = next(item for item in agents.json()["items"] if item["full_name"] == name)
    approved = client.post(f"/api/v1/agents/{agent['id']}/approve", headers=admin_headers)
    assert approved.status_code == 200, approved.text
    signed = client.post("/api/v1/auth/login", json={"identifier": phone, "password": "ChangeMe-Admin-2026"})
    assert signed.json()["access_token"]
    return {"Authorization": f"Bearer {signed.json()['access_token']}"}, agent["id"]


def order_body(**overrides):
    body = {
        "customer_phone": "03000011",
        "customer_name": "Rami Daher",
        "pickup_address": "Main road, Bazouriyeh",
        "pickup_lat": 33.25389,
        "pickup_lng": 35.27167,
        "delivery_address": "Ain Baal square",
        "delivery_lat": 33.236,
        "delivery_lng": 35.272,
        "delivery_date": "2026-12-05",
        "delivery_fee": "5.00",
        "delivery_fee_currency": "USD",
        "cod_amount": "20.00",
        "cod_currency": "USD",
        "payment_method": "cash",
        "priority": "normal",
        "description": "Documents",
        "instructions": "Call on arrival",
    }
    body.update(overrides)
    return body


def test_login_success_and_failure(client, db):
    admin = make_admin(db)
    ok = client.post("/api/v1/auth/login", json={"identifier": admin.email, "password": "ChangeMe-Admin-2026"})
    assert ok.status_code == 200
    assert ok.json()["user"]["role"] == "admin"
    bad = client.post("/api/v1/auth/login", json={"identifier": admin.email, "password": "wrong-password"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_login_rate_limit(client):
    for _ in range(5):
        response = client.post("/api/v1/auth/login", json={"identifier": "nobody@example.com", "password": "wrong-password"})
        assert response.status_code == 401
    blocked = client.post("/api/v1/auth/login", json={"identifier": "nobody@example.com", "password": "wrong-password"})
    assert blocked.status_code == 429


def test_registration_approval_and_agent_isolation(client, db):
    admin = make_admin(db)
    headers = token_for(client, admin.email)
    agent_a, agent_a_id = register_and_approve(client, headers, "70111001", "Layla Harb")
    agent_b, _agent_b_id = register_and_approve(client, headers, "70111002", "Nadim Saleh")
    created = client.post("/api/v1/orders", headers=headers, json=order_body(customer_phone="03000111", assigned_agent_id=agent_a_id))
    assert created.status_code == 201, created.text
    order_id = created.json()["id"]
    own = client.get(f"/api/v1/agent/orders/{order_id}", headers=agent_a)
    assert own.status_code == 200
    foreign = client.get(f"/api/v1/agent/orders/{order_id}", headers=agent_b)
    assert foreign.status_code == 404
    admin_only = client.get("/api/v1/orders", headers=agent_b)
    assert admin_only.status_code == 403


def test_order_flow_payments_and_currencies(client, db):
    admin = make_admin(db)
    headers = token_for(client, admin.email)
    agent_headers, agent_id = register_and_approve(client, headers, "70111003", "Hadi Khoury")
    created = client.post(
        "/api/v1/orders",
        headers=headers,
        json=order_body(customer_phone="03000112", assigned_agent_id=agent_id, delivery_fee="5.00", cod_amount="20.00"),
    )
    assert created.status_code == 201, created.text
    order_id = created.json()["id"]
    assert created.json()["status"] == "assigned"
    key = "delivery-key-1"
    for status in ("picked_up", "on_the_way"):
        moved = client.post(
            f"/api/v1/agent/orders/{order_id}/status",
            headers=agent_headers,
            json={"status": status, "idempotency_key": f"{key}-{status}"},
        )
        assert moved.status_code == 200, moved.text
    delivered = client.post(
        f"/api/v1/agent/orders/{order_id}/status",
        headers=agent_headers,
        json={"status": "delivered", "idempotency_key": key, "collect_fee": True, "collect_cod": True, "notes": "Left with customer"},
    )
    assert delivered.status_code == 200, delivered.text
    assert delivered.json()["confirmed"] is True
    replay = client.post(
        f"/api/v1/agent/orders/{order_id}/status",
        headers=agent_headers,
        json={"status": "delivered", "idempotency_key": key, "collect_fee": True, "collect_cod": True},
    )
    assert replay.status_code == 200
    assert replay.json()["created"] is False
    backward = client.post(
        f"/api/v1/agent/orders/{order_id}/status",
        headers=agent_headers,
        json={"status": "picked_up", "idempotency_key": "other-key"},
    )
    assert backward.status_code == 409
    again = client.post(
        f"/api/v1/orders/{order_id}/payments",
        headers=headers,
        json={"collect_fee": True, "collect_cod": True, "idempotency_key": "pay-again"},
    )
    assert again.status_code == 200
    fees = db.scalar(
        select(func.count()).select_from(FinancialTransaction).where(
            FinancialTransaction.order_id == uuid.UUID(order_id),
            FinancialTransaction.type == "delivery_fee",
            FinancialTransaction.status == "posted",
        )
    )
    assert fees == 1
    lbp = client.post(
        "/api/v1/orders",
        headers=headers,
        json=order_body(
            customer_phone="71000111",
            assigned_agent_id=agent_id,
            delivery_fee="250000",
            delivery_fee_currency="LBP",
            cod_amount=None,
            cod_currency=None,
            delivery_date="2026-12-05",
        ),
    )
    assert lbp.status_code == 201, lbp.text
    lbp_id = lbp.json()["id"]
    for status in ("picked_up", "on_the_way", "delivered"):
        moved = client.post(
            f"/api/v1/agent/orders/{lbp_id}/status",
            headers=agent_headers,
            json={"status": status, "idempotency_key": f"lbp-{status}", "collect_fee": status == "delivered"},
        )
        assert moved.status_code == 200, moved.text
    summary = client.get("/api/v1/dashboard/summary?date_from=2020-01-01&date_to=2035-12-31", headers=headers)
    assert summary.status_code == 200, summary.text
    income = {row["currency"]: Decimal(row["amount"]) for row in summary.json()["income"]}
    assert income["USD"] == Decimal("5.00")
    assert income["LBP"] == Decimal("250000.00")
    assert "USD+LBP" not in income
    assert Decimal("25.00") not in income.values()


def test_salary_partial_and_duplicate(client, db):
    admin = make_admin(db)
    headers = token_for(client, admin.email)
    _agent_headers, agent_id = register_and_approve(client, headers, "70111004", "Maya Nassar")
    db_agent = db.get(DeliveryAgent, uuid.UUID(agent_id))
    db_agent.salary_amount = Decimal("100.00")
    db_agent.salary_currency = "USD"
    db.commit()
    first = client.post(
        "/api/v1/outcome/payments",
        headers=headers,
        json={"agent_id": agent_id, "year": 2026, "month": 12, "amount": "40.00", "currency": "USD", "payment_method": "cash", "idempotency_key": "salary-a"},
    )
    assert first.status_code == 201, first.text
    replay = client.post(
        "/api/v1/outcome/payments",
        headers=headers,
        json={"agent_id": agent_id, "year": 2026, "month": 12, "amount": "40.00", "currency": "USD", "payment_method": "cash", "idempotency_key": "salary-a"},
    )
    assert replay.status_code == 201
    assert db.scalar(select(func.count()).select_from(SalaryPayment).where(SalaryPayment.idempotency_key == "salary-a")) == 1
    too_much = client.post(
        "/api/v1/outcome/payments",
        headers=headers,
        json={"agent_id": agent_id, "year": 2026, "month": 12, "amount": "70.00", "currency": "USD", "payment_method": "cash", "idempotency_key": "salary-b"},
    )
    assert too_much.status_code == 409
    outcome = client.get("/api/v1/outcome?year=2026&month=12", headers=headers)
    row = next(item for item in outcome.json()["rows"] if item["agent_id"] == agent_id)
    assert Decimal(row["amount_paid"]) == Decimal("40.00")
    assert Decimal(row["remaining"]) == Decimal("60.00")


def test_beirut_income_boundary_and_map_filter(client, db):
    admin = make_admin(db)
    headers = token_for(client, admin.email)
    near = client.post(
        "/api/v1/orders",
        headers=headers,
        json=order_body(customer_phone="03000113", delivery_date="2026-01-16", delivery_lat=33.254, delivery_lng=35.272, cod_amount=None, cod_currency=None),
    )
    far = client.post(
        "/api/v1/orders",
        headers=headers,
        json=order_body(customer_phone="03000114", customer_name="Far Customer", delivery_date="2026-01-16", delivery_lat=34.55, delivery_lng=36.20, delivery_address="Far away", cod_amount=None, cod_currency=None),
    )
    assert near.status_code == 201 and far.status_code == 201
    for order_id in (near.json()["id"], far.json()["id"]):
        assigned = client.post(f"/api/v1/orders/{order_id}/status", headers=headers, json={"status": "cancelled"})
        # Direct completion is not legal from pending. Mark delivered through the admin transitions after assignment is absent.
        assert assigned.status_code in (200, 409)
    for order_id, phone in ((near.json()["id"], "near"), (far.json()["id"], "far")):
        order = db.get(Order, uuid.UUID(order_id))
        order.status = "delivered"
        order.completed_at = datetime(2026, 1, 15, 22, 30, tzinfo=timezone.utc)
        order.fee_collected = True
        order.payment_status = "paid"
        db.add(
            FinancialTransaction(
                order_id=order.id,
                type="delivery_fee",
                direction="credit",
                amount=order.delivery_fee,
                currency=order.delivery_fee_currency,
                payment_method="cash",
                status="posted",
                occurred_at=datetime(2026, 1, 15, 22, 30, tzinfo=timezone.utc),
                idempotency_key=f"boundary-{phone}",
            )
        )
    db.commit()
    included = client.get("/api/v1/income/day?day=2026-01-16", headers=headers)
    excluded = client.get("/api/v1/income/day?day=2026-01-15", headers=headers)
    assert included.status_code == 200
    assert len(included.json()["items"]) == 2
    assert excluded.json()["items"] == []
    mapped = client.get(
        "/api/v1/map/deliveries?date_from=2026-01-01&date_to=2026-01-31&status=delivered&min_lng=35.20&min_lat=33.20&max_lng=35.35&max_lat=33.32",
        headers=headers,
    )
    assert mapped.status_code == 200, mapped.text
    references = {item["reference"] for item in mapped.json()["items"]}
    assert near.json()["reference"] in references
    assert far.json()["reference"] not in references


def test_failed_delivery_requires_reason(client, db):
    admin = make_admin(db)
    headers = token_for(client, admin.email)
    agent_headers, agent_id = register_and_approve(client, headers, "70111005", "Rana Wehbe")
    created = client.post("/api/v1/orders", headers=headers, json=order_body(customer_phone="03000115", assigned_agent_id=agent_id, cod_amount=None, cod_currency=None))
    missing = client.post(
        f"/api/v1/agent/orders/{created.json()['id']}/status",
        headers=agent_headers,
        json={"status": "failed", "idempotency_key": "fail-1"},
    )
    assert missing.status_code == 422
    failed = client.post(
        f"/api/v1/agent/orders/{created.json()['id']}/status",
        headers=agent_headers,
        json={"status": "failed", "failure_reason": "customer_unavailable", "idempotency_key": "fail-1"},
    )
    assert failed.status_code == 200, failed.text
    conflict = client.post(
        f"/api/v1/agent/orders/{created.json()['id']}/status",
        headers=agent_headers,
        json={"status": "picked_up", "idempotency_key": "fail-1"},
    )
    assert conflict.status_code == 409
