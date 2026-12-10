"""URL 安全校验：SSRF 内网地址拦截，含字面 IP 与域名解析两类。"""
from __future__ import annotations

import socket

import pytest

from app.core.exception import BadRequestError
from app.core.url_guard import validate_public_url


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/admin",
        "http://localhost:8000/healthz",
        "http://10.0.0.1/feed",
        "http://192.168.1.1/feed.xml",
        "http://172.16.5.4/feed",
        "http://169.254.169.254/latest/meta-data/",
        "http://0.0.0.0/feed",
        "http://[::1]/feed",
        "https://user:pass@example.com/feed",
        "ftp://example.com/feed",
        "file:///etc/passwd",
        "not a url",
    ],
)
def test_rejects_unsafe_urls(url: str):
    with pytest.raises(BadRequestError):
        validate_public_url(url)


def test_allows_public_url():
    url = "https://example.com/feed.xml"
    assert validate_public_url(f"  {url}  ") == url


def test_rejects_domain_resolving_to_private_ip(monkeypatch: pytest.MonkeyPatch):
    """域名解析到内网也要拒绝，防 DNS 指向内网绕过字面量判断。"""

    def fake_getaddrinfo(host, port, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(BadRequestError):
        validate_public_url("http://evil.example.com/feed")


def test_allows_domain_resolving_to_public_ip(monkeypatch: pytest.MonkeyPatch):
    def fake_getaddrinfo(host, port, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    assert validate_public_url("http://good.example.com/feed") == "http://good.example.com/feed"
