"""URL 安全校验：拦截指向内网/回环/元数据的订阅地址（SSRF 防护）。

RSS 预览与新增订阅都让用户填 URL，服务端会代发 GET。若不校验，
登录用户可让服务器访问 127.0.0.1 或 169.254.169.254（云元数据），
把内网资源当订阅源探测。这里在发请求前统一拦截。
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

from .exception import BadRequestError

_ALLOWED_SCHEMES = {"http", "https"}


def _is_forbidden_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """回环/私有/链路本地/保留/组播/未指定地址一律拒绝。"""
    return any(
        (
            ip.is_loopback,
            ip.is_private,
            ip.is_link_local,
            ip.is_reserved,
            ip.is_multicast,
            ip.is_unspecified,
        )
    )


def _check_literal(host: str) -> None:
    """host 是字面 IP 时直接判断。"""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return
    if _is_forbidden_ip(ip):
        raise BadRequestError("订阅地址不能指向内网或本地地址")


def _resolve_and_check(hostname: str) -> list[str]:
    """域名解析出的每个 IP 都必须是公网地址，防 DNS 指向内网。

    DNS 解析是阻塞调用，调用方需放到线程里执行（asyncio.to_thread）。
    """
    try:
        infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise BadRequestError(f"无法解析订阅地址域名：{hostname}") from exc
    addresses = []
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if _is_forbidden_ip(ip):
            raise BadRequestError("订阅地址的域名不能解析到内网或本地地址")
        addresses.append(str(ip))
    return list(dict.fromkeys(addresses))


def validate_public_url(url: str) -> str:
    return resolve_public_url(url)[0]


def resolve_public_url(url: str) -> tuple[str, list[str]]:
    """校验并返回规范化后的 URL；非公网地址抛 BadRequestError。

    Args:
        url: 用户填写的订阅地址。

    Returns:
        去掉首尾空白的 URL 和通过校验的 IP 地址。
    """
    value = (url or "").strip()
    if len(value) < 8:
        raise BadRequestError("订阅地址不合法")
    try:
        parts = urlsplit(value)
    except ValueError as exc:
        raise BadRequestError("订阅地址格式错误") from exc

    if parts.scheme.lower() not in _ALLOWED_SCHEMES:
        raise BadRequestError("订阅地址必须以 http:// 或 https:// 开头")
    # user:pass@host 会混淆 host 解析，且常被用来绕过简单前缀判断
    if parts.username is not None or parts.password is not None:
        raise BadRequestError("订阅地址不能包含用户名或密码")
    if not parts.hostname:
        raise BadRequestError("订阅地址缺少主机名")

    # 字面 IP 直接判断；域名解析后逐 IP 判断（防解析到内网）。
    # 注意 urlsplit.hostname 对 IPv6 字面量已去掉括号，如 "::1"。
    if _looks_like_ip(parts.hostname):
        _check_literal(parts.hostname)
        return value, [parts.hostname]
    return value, _resolve_and_check(parts.hostname)


def _looks_like_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


__all__ = ["resolve_public_url", "validate_public_url"]
