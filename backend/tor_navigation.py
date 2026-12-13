from __future__ import annotations

import os
import re
from urllib.parse import urljoin, urlsplit

import httpx

ONION_HOST_RE = re.compile(r"^[a-z2-7]{56}\\.onion$", re.IGNORECASE)
MAX_BYTES = 512 * 1024
ALLOWED_TYPES = {"text/html", "text/plain", "application/xhtml+xml", "application/json"}


class TorNavigationError(RuntimeError):
    """A controlled Tor navigation failure."""


def validate_onion_url(url: str) -> str:
    value = str(url or "").strip()
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"}:
        raise TorNavigationError("TOR_URL_SCHEME_BLOCKED")
    if parsed.username or parsed.password or not parsed.hostname:
        raise TorNavigationError("TOR_URL_AUTHORITY_INVALID")
    if not ONION_HOST_RE.fullmatch(parsed.hostname):
        raise TorNavigationError("TOR_ONION_HOST_REQUIRED")
    if parsed.port not in (None, 80, 443):
        raise TorNavigationError("TOR_PORT_BLOCKED")
    if parsed.scheme == "https" and parsed.port == 80:
        raise TorNavigationError("TOR_SCHEME_PORT_MISMATCH")
    return value


def _proxy_url() -> str:
    proxy = os.getenv("DEEP33_TOR_SOCKS_URL", "socks5h://127.0.0.1:9050").strip()
    if not proxy.startswith(("socks5h://", "socks5://")):
        raise TorNavigationError("TOR_PROXY_SCHEME_INVALID")
    return proxy


async def tor_status(timeout_seconds: float = 8.0) -> dict:
    """Verify the configured Tor SOCKS proxy using the Tor Project check API."""
    proxy = _proxy_url()
    try:
        async with httpx.AsyncClient(
            proxy=proxy,
            timeout=httpx.Timeout(max(1.0, min(12.0, timeout_seconds))),
            follow_redirects=False,
            trust_env=False,
        ) as client:
            response = await client.get("https://check.torproject.org/api/ip")
            response.raise_for_status()
            data = response.json()
            if data.get("IsTor") is not True:
                return {"ok": False, "tor": False, "error": "TOR_EXIT_NOT_CONFIRMED"}
            return {"ok": True, "tor": True, "exit_ip": data.get("IP")}
    except (httpx.HTTPError, ValueError, OSError) as exc:
        return {"ok": False, "tor": False, "error": type(exc).__name__}


async def fetch_onion(url: str, *, timeout_seconds: float = 15.0) -> dict:
    """Fetch a public v3 onion page only through the configured Tor SOCKS proxy."""
    current = validate_onion_url(url)
    proxy = _proxy_url()
    timeout = httpx.Timeout(max(2.0, min(30.0, timeout_seconds)))
    headers = {
        "User-Agent": "DEEP33-TorNavigator/1.0",
        "Accept": "text/html,application/xhtml+xml,text/plain,application/json",
    }
    try:
        async with httpx.AsyncClient(
            proxy=proxy,
            timeout=timeout,
            follow_redirects=False,
            trust_env=False,
            headers=headers,
        ) as client:
            for redirects in range(4):
                response = await client.get(current)
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location or redirects == 3:
                        raise TorNavigationError("TOR_REDIRECT_LIMIT")
                    current = validate_onion_url(urljoin(current, location))
                    continue
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
                if content_type not in ALLOWED_TYPES:
                    raise TorNavigationError("TOR_CONTENT_TYPE_BLOCKED")
                if len(response.content) > MAX_BYTES:
                    raise TorNavigationError("TOR_RESPONSE_TOO_LARGE")
                text = response.text[:50_000]
                return {
                    "ok": True,
                    "url": current,
                    "status_code": response.status_code,
                    "content_type": content_type,
                    "bytes": len(response.content),
                    "text": text,
                }
    except TorNavigationError:
        raise
    except httpx.HTTPError as exc:
        raise TorNavigationError(f"TOR_FETCH_FAILED:{type(exc).__name__}") from exc
    raise TorNavigationError("TOR_REDIRECT_LIMIT")
