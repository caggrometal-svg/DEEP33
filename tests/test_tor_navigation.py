from __future__ import annotations

import pytest

from backend.tor_navigation import TorNavigationError, validate_onion_url


VALID_ONION = "a" * 56 + ".onion"


def test_accepts_v3_onion_http_and_https_urls():
    assert validate_onion_url(f"http://{VALID_ONION}/") == f"http://{VALID_ONION}/"
    assert validate_onion_url(f"https://{VALID_ONION}/page") == f"https://{VALID_ONION}/page"


@pytest.mark.parametrize("url", [
    "https://example.com/",
    "http://localhost/",
    "http://127.0.0.1/",
    "file:///etc/passwd",
    f"http://{VALID_ONION}:8080/",
    f"http://user:pass@{VALID_ONION}/",
    "http://short.onion/",
])
def test_rejects_non_onion_or_unsafe_urls(url):
    with pytest.raises(TorNavigationError):
        validate_onion_url(url)
