from datetime import datetime, timedelta, timezone

import pytest

from app.core.time import to_beirut
from app.services.coords import parse_coordinates, resolve_map_link
from app.services.geo import totals_net
from app.services.phones import normalize_lb_phone
from app.services.state import assert_transition
from app.core.errors import AppError
from decimal import Decimal
from zoneinfo import ZoneInfo


def test_lebanese_phone_numbers():
    assert normalize_lb_phone("03 000 001") == "+9613000001"
    assert normalize_lb_phone("+961 70 000 001") == "+96170000001"
    assert normalize_lb_phone("0096171000002") == "+96171000002"
    with pytest.raises(AppError):
        normalize_lb_phone("123")


def test_coordinate_paste():
    assert parse_coordinates("33.25389, 35.27167") == (33.25389, 35.27167)
    parsed = parse_coordinates("https://www.google.com/maps/@33.25389,35.27167,15z")
    assert parsed[0] == pytest.approx(33.25389)
    assert parsed[1] == pytest.approx(35.27167)
    search = parse_coordinates("https://www.google.com/maps/search/33.368351,+35.465876?entry=tts")
    assert search[0] == pytest.approx(33.368351)
    assert search[1] == pytest.approx(35.465876)


def test_short_map_link_follows_google_redirect(monkeypatch):
    class _Response:
        headers = {"location": "https://www.google.com/maps/search/33.368351,+35.465876?entry=tts"}

    class _Client:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, headers=None):
            assert url == "https://maps.app.goo.gl/dX4LuVSFRDUhh9Vb8"
            return _Response()

    monkeypatch.setattr("app.services.coords.httpx.Client", _Client)
    lat, lng = resolve_map_link("https://maps.app.goo.gl/dX4LuVSFRDUhh9Vb8")
    assert lat == pytest.approx(33.368351)
    assert lng == pytest.approx(35.465876)


def test_status_machine_blocks_reverse_moves():
    assert_transition("agent", "assigned", "picked_up")
    assert_transition("admin", "pending", "cancelled")
    with pytest.raises(AppError) as caught:
        assert_transition("agent", "delivered", "picked_up")
    assert caught.value.status_code == 409
    with pytest.raises(AppError):
        assert_transition("agent", "assigned", "cancelled")


def test_currencies_are_not_added_together():
    net = totals_net({"USD": Decimal("10.00"), "LBP": Decimal("50000")}, {"USD": Decimal("4.00")})
    assert net["USD"] == Decimal("6.00")
    assert net["LBP"] == Decimal("50000")
    assert "ALL" not in net


def test_beirut_date_boundary():
    winter = datetime(2026, 1, 15, 22, 30, tzinfo=timezone.utc)
    local = to_beirut(winter)
    assert local.date().isoformat() == "2026-01-16"
    assert local.utcoffset() == timedelta(hours=2)
    summer = datetime(2026, 7, 15, 21, 0, tzinfo=timezone.utc)
    assert to_beirut(summer).utcoffset() == ZoneInfo("Asia/Beirut").utcoffset(summer)
