import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


Currency = Literal["USD", "LBP"]
PayMethod = Literal["cash", "card", "transfer", "whish", "omt"]
Priority = Literal["low", "normal", "high"]
Vehicle = Literal["motorcycle", "car", "van", "bicycle"]
Failure = Literal["customer_unavailable", "customer_refused", "incorrect_address", "vehicle_issue", "other"]
OrderStatusName = Literal["pending", "assigned", "picked_up", "on_the_way", "delivered", "failed", "cancelled"]


class LoginIn(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=200)


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    phone: str = Field(min_length=6, max_length=32)
    password: str = Field(min_length=10, max_length=200)
    password_confirmation: str = Field(min_length=10, max_length=200)


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=200)
    new_password_confirmation: str = Field(min_length=10, max_length=200)


class PasswordResetIn(BaseModel):
    new_password: str = Field(min_length=10, max_length=200)


class LocaleIn(BaseModel):
    locale: Literal["en", "ar"]


class OrderIn(BaseModel):
    customer_phone: str
    customer_name: str | None = None
    pickup_address: str = Field(min_length=2)
    pickup_lat: float | None = None
    pickup_lng: float | None = None
    delivery_address: str = Field(min_length=2)
    delivery_lat: float | None = None
    delivery_lng: float | None = None
    delivery_date: date
    assigned_agent_id: uuid.UUID | None = None
    delivery_fee: Decimal
    delivery_fee_currency: Currency
    cod_amount: Decimal | None = None
    cod_currency: Currency | None = None
    payment_method: PayMethod
    description: str | None = None
    instructions: str | None = None
    priority: Priority = "normal"
    save_addresses: bool = True


class AssignIn(BaseModel):
    agent_id: uuid.UUID


class StatusIn(BaseModel):
    status: Literal["picked_up", "on_the_way", "delivered", "failed", "cancelled"]
    failure_reason: Failure | None = None
    notes: str | None = None
    lat: float | None = None
    lng: float | None = None
    idempotency_key: str | None = Field(default=None, max_length=80)
    collect_fee: bool = False
    collect_cod: bool = False


class PaymentIn(BaseModel):
    collect_fee: bool = False
    collect_cod: bool = False
    idempotency_key: str = Field(min_length=8, max_length=80)


class CallIn(BaseModel):
    phone: str
    name: str | None = None
    notes: str | None = None
    customer_id: uuid.UUID | None = None


class AgentIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    phone: str
    password: str | None = None
    employment_start_date: date | None = None
    vehicle_type: Vehicle = "motorcycle"
    vehicle_registration: str | None = None
    address: str | None = None
    salary_amount: Decimal = Decimal("0")
    salary_currency: Currency = "USD"
    approve: bool = True


class SalaryPayIn(BaseModel):
    agent_id: uuid.UUID | None = None
    salary_record_id: uuid.UUID | None = None
    year: int | None = None
    month: int | None = None
    amount: Decimal
    currency: Currency
    payment_method: PayMethod
    paid_at: datetime | None = None
    notes: str | None = None
    idempotency_key: str = Field(min_length=8, max_length=80)


class SettingsIn(BaseModel):
    company_name: str = Field(min_length=2, max_length=120)
    colors: dict
    map_center_lat: Decimal
    map_center_lng: Decimal
    map_zoom: int = Field(ge=3, le=19)
    timezone: str = "Asia/Beirut"
    navigation_url_template: str = Field(min_length=8)
