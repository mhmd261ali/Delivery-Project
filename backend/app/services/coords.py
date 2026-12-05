import re
from urllib.parse import parse_qs, unquote, urljoin, urlparse

import httpx

from app.core.errors import AppError

_PAIR = re.compile(r"(-?\d+(?:\.\d+)?)\s*[, ]\s*\+?(-?\d+(?:\.\d+)?)")
_AT = re.compile(r"@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)")
_BANG = re.compile(r"!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)")
_SEARCH = re.compile(r"/maps/search/(-?\d+(?:\.\d+)?),\s*\+?(-?\d+(?:\.\d+)?)")
_USER_AGENT = "Mozilla/5.0 (compatible; SwiftDeliver/1.0)"


def _valid(lat: float, lng: float) -> tuple[float, float]:
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise AppError("INVALID_COORDINATES", "Coordinates are out of range", 422)
    return lat, lng


def _decoded(raw: str) -> str:
    text = (raw or "").strip()
    try:
        return unquote(text)
    except ValueError:
        return text


def _from_patterns(text: str) -> tuple[float, float] | None:
    for pattern in (_AT, _BANG, _SEARCH):
        match = pattern.search(text)
        if match:
            return _valid(float(match.group(1)), float(match.group(2)))
    return None


def parse_coordinates(raw: str) -> tuple[float, float]:
    """Accept 'lat, lng' or a Google Maps URL containing coordinates."""
    text = _decoded(raw)
    if not text:
        raise AppError("INVALID_COORDINATES", "Paste coordinates or a map link", 422)

    if text.startswith("http://") or text.startswith("https://"):
        parsed = urlparse(text)
        query = parse_qs(parsed.query)
        for key in ("q", "query", "ll", "destination"):
            if key in query:
                try:
                    return parse_coordinates(query[key][0])
                except AppError:
                    continue
        found = _from_patterns(text)
        if found:
            return found

    match = _PAIR.search(text)
    if not match:
        raise AppError("INVALID_COORDINATES", "Could not read latitude and longitude", 422)
    return _valid(float(match.group(1)), float(match.group(2)))


def is_short_map_link(raw: str) -> bool:
    parsed = urlparse((raw or "").strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https":
        return False
    if host == "maps.app.goo.gl":
        return True
    return host == "goo.gl" and parsed.path.startswith("/maps/")


def _redirect_allowed(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host:
        return False
    if host in {"maps.app.goo.gl", "goo.gl", "maps.google.com", "www.google.com", "google.com"}:
        return True
    return host.endswith(".google.com")


def resolve_map_link(raw: str) -> tuple[float, float]:
    """Follow a maps.app.goo.gl (or goo.gl/maps) redirect, then read its coordinates."""
    current = (raw or "").strip()
    if not is_short_map_link(current):
        return parse_coordinates(current)
    try:
        with httpx.Client(timeout=8.0, follow_redirects=False) as client:
            for _ in range(6):
                response = client.get(current, headers={"User-Agent": _USER_AGENT})
                location = response.headers.get("location")
                if not location:
                    break
                next_url = urljoin(current, location)
                if not _redirect_allowed(next_url):
                    break
                try:
                    return parse_coordinates(next_url)
                except AppError:
                    current = next_url
    except httpx.HTTPError as exc:
        raise AppError("INVALID_COORDINATES", "Could not open that map link", 422) from exc
    raise AppError("INVALID_COORDINATES", "Could not read latitude and longitude", 422)
