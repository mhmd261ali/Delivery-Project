"""Development-only demonstration records. Refuses to run outside development."""

import os
import random
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOTS = [Path("/app"), Path(__file__).resolve().parents[1] / "backend"]
for root in ROOTS:
    if (root / "app").exists():
        sys.path.insert(0, str(root))
        break

if os.environ.get("ENVIRONMENT") != "development":
    raise SystemExit("Refusing to seed because ENVIRONMENT is not development.")

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.core.time import beirut_today
from app.models import (
    Customer,
    CustomerAddress,
    CustomerCall,
    DeliveryAgent,
    FinancialTransaction,
    Order,
    OrderAssignment,
    OrderStatusHistory,
    SalaryPayment,
    SalaryRecord,
    User,
)
from app.services.geo import point
from app.services.orders import next_reference

PLACES = [
    ("Bazouriyeh main road", 33.25389, 35.27167),
    ("Ain Baal", 33.2361, 35.2704),
    ("Borj el-Chemali", 33.2614, 35.2438),
    ("Abbasiyeh", 33.2882, 35.2831),
    ("Qana", 33.2094, 35.2992),
    ("Maarakeh", 33.2718, 35.3076),
    ("Deir Qanoun", 33.2215, 35.2478),
    ("Burj Rahhal", 33.2824, 35.2412),
    ("Tyre / Sour", 33.2704, 35.2038),
    ("Jouaiya", 33.2388, 35.3364),
]
FIRST = ["Rami", "Nour", "Hiba", "Karim", "Sara", "Fadi", "Lina", "Omar", "Dalia", "Youssef", "Mira", "Tarek", "Zeina", "Bilal", "Jana"]
LAST = ["Daher", "Khalil", "Saab", "Nasr", "Hammoud", "Fakih", "Sabra", "Moussa", "Khatib", "Darwish"]
AGENTS = [
    ("Layla Harb", "70100001", "motorcycle", "B 10001", "Bazouriyeh", Decimal("450.00"), "USD"),
    ("Nadim Saleh", "70100002", "motorcycle", "B 10002", "Ain Baal", Decimal("12000000"), "LBP"),
    ("Hadi Khoury", "70100003", "car", "S 22013", "Tyre", Decimal("500.00"), "USD"),
    ("Maya Nassar", "70100004", "van", "S 33021", "Abbasiyeh", Decimal("15000000"), "LBP"),
    ("Rana Wehbe", "70100005", "motorcycle", "B 10005", "Maarakeh", Decimal("420.00"), "USD"),
]
STATUSES = ["delivered"] * 8 + ["delivered"] * 2 + ["failed", "on_the_way", "picked_up", "assigned", "pending", "cancelled"]


def main() -> None:
    rng = random.Random(7)
    db = SessionLocal()
    try:
        if db.scalar(select(User).where(User.phone == "+96170100001")):
            print("Demonstration agents already exist. Nothing was added.")
            return
        password_hash = hash_password("Demo-Agent-2026")
        agents = []
        today = beirut_today()
        for name, phone, vehicle, plate, address, salary, currency in AGENTS:
            user = User(full_name=name, phone=f"+961{phone}", password_hash=password_hash, role="agent", is_active=True)
            db.add(user)
            db.flush()
            agent = DeliveryAgent(
                user_id=user.id,
                employment_start_date=date(2024, 3, 1),
                vehicle_type=vehicle,
                vehicle_registration=plate,
                address=address,
                salary_amount=salary,
                salary_currency=currency,
                approval_status="approved",
            )
            db.add(agent)
            db.flush()
            agents.append(agent)
        customers = []
        for index in range(30):
            phone = f"+96170{index + 1:06d}"
            customer = Customer(phone=phone, name=f"{FIRST[index % len(FIRST)]} {LAST[index % len(LAST)]}")
            db.add(customer)
            db.flush()
            place, lat, lng = PLACES[index % len(PLACES)]
            db.add(
                CustomerAddress(
                    customer_id=customer.id,
                    label="home",
                    address_line=f"{place}, house {index + 3}",
                    location=point(lat + rng.uniform(-0.004, 0.004), lng + rng.uniform(-0.004, 0.004)),
                    is_default=True,
                )
            )
            if index % 2 == 0:
                db.add(
                    CustomerCall(
                        customer_id=customer.id,
                        phone=phone,
                        customer_name_snapshot=customer.name,
                        notes="Manual demonstration call",
                        called_at=datetime.now(timezone.utc) - timedelta(days=rng.randint(0, 40)),
                        source="manual",
                    )
                )
            customers.append(customer)
        for index in range(160):
            customer = customers[index % len(customers)]
            place, lat, lng = PLACES[index % len(PLACES)]
            status = STATUSES[index % len(STATUSES)]
            delivery_day = today - timedelta(days=rng.randint(0, 170))
            agent = None if status == "pending" else agents[index % len(agents)]
            currency = "LBP" if index % 3 == 0 else "USD"
            fee = Decimal("150000.00") if currency == "LBP" else Decimal(rng.choice(["3.00", "4.00", "5.00", "7.00"]))
            has_cod = index % 4 == 0
            cod_currency = currency if has_cod else None
            cod_amount = (Decimal("400000.00") if currency == "LBP" else Decimal("25.00")) if has_cod else None
            paid = status == "delivered" and index % 5 != 0
            cod_paid = paid and has_cod and index % 2 == 0
            occurred = datetime.combine(delivery_day, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=10)
            order = Order(
                reference=next_reference(db, delivery_day),
                customer_id=customer.id,
                customer_name_snapshot=customer.name,
                customer_phone_snapshot=customer.phone,
                pickup_address="Bazouriyeh shop, main road",
                pickup_location=point(33.25389, 35.27167),
                delivery_address=f"{place}, house {index + 3}",
                delivery_location=None if status == "pending" else point(lat + rng.uniform(-0.006, 0.006), lng + rng.uniform(-0.006, 0.006)),
                delivery_date=delivery_day,
                assigned_agent_id=agent.id if agent else None,
                delivery_fee=fee,
                delivery_fee_currency=currency,
                cod_amount=cod_amount,
                cod_currency=cod_currency,
                payment_method="cash" if index % 5 else "whish",
                payment_status="paid" if paid else "unpaid",
                status=status,
                description="Demonstration delivery",
                instructions="Fictional customer. Do not contact.",
                priority="high" if index % 11 == 0 else "normal",
                failure_reason="customer_unavailable" if status == "failed" else None,
                fee_collected=paid,
                cod_collected=cod_paid,
                completed_at=occurred if status in ("delivered", "failed") else None,
                cancelled_at=occurred if status == "cancelled" else None,
            )
            db.add(order)
            db.flush()
            db.add(OrderStatusHistory(order_id=order.id, from_status=None, to_status=status, note="Seeded demonstration record"))
            if agent is not None:
                db.add(OrderAssignment(order_id=order.id, agent_id=agent.id))
            if paid:
                db.add(
                    FinancialTransaction(
                        order_id=order.id,
                        type="delivery_fee",
                        direction="credit",
                        amount=fee,
                        currency=currency,
                        payment_method=order.payment_method,
                        status="posted",
                        occurred_at=occurred,
                        idempotency_key=f"seed-fee-{order.id}",
                    )
                )
            if cod_paid:
                db.add(
                    FinancialTransaction(
                        order_id=order.id,
                        type="cod_collection",
                        direction="credit",
                        amount=cod_amount,
                        currency=cod_currency,
                        payment_method="cash",
                        status="posted",
                        occurred_at=occurred,
                        idempotency_key=f"seed-cod-{order.id}",
                        notes="Cash on delivery collected for the sender. Not company income.",
                    )
                )
        for agent in agents:
            for offset in range(3):
                cursor = today.replace(day=1)
                for _ in range(offset):
                    cursor = (cursor - timedelta(days=1)).replace(day=1)
                record = SalaryRecord(
                    agent_id=agent.id,
                    year=cursor.year,
                    month=cursor.month,
                    agreed_amount=agent.salary_amount,
                    currency=agent.salary_currency,
                )
                db.add(record)
                db.flush()
                if offset == 0:
                    paid_amount = (agent.salary_amount / 2).quantize(Decimal("0.01"))
                else:
                    paid_amount = agent.salary_amount
                if paid_amount <= 0:
                    continue
                tx = FinancialTransaction(
                    type="salary_payment",
                    direction="debit",
                    amount=paid_amount,
                    currency=agent.salary_currency,
                    payment_method="cash",
                    status="posted",
                    occurred_at=datetime.now(timezone.utc) - timedelta(days=20 * offset),
                    idempotency_key=f"seed-salary-{record.id}",
                )
                db.add(tx)
                db.flush()
                db.add(
                    SalaryPayment(
                        salary_record_id=record.id,
                        amount=paid_amount,
                        currency=agent.salary_currency,
                        paid_at=tx.occurred_at,
                        payment_method="cash",
                        idempotency_key=f"seed-salary-pay-{record.id}",
                        financial_transaction_id=tx.id,
                    )
                )
        db.commit()
        print("Seeded 5 agents, 30 customers, and 160 orders.")
        print("Development agent password: Demo-Agent-2026")
        print("Example agent phone: +96170100001")
    finally:
        db.close()


if __name__ == "__main__":
    main()
