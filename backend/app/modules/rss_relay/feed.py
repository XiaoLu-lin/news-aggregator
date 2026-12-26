"""拉取公网订阅地址并复用 RSS / Atom 解析。"""
import asyncio
from ipaddress import ip_address

import httpx

from ...core.exception import BadRequestError
from ...core.url_guard import resolve_public_url
from ..ingestion.adapters.base import RawNews
from ..ingestion.adapters.rss import ACCEPT, RssSource, _decode

MAX_BYTES = 2 * 1024 * 1024
REDIRECTS = {301, 302, 303, 307, 308}


async def fetch_feed(url: str) -> list[RawNews]:
    try:
        async with asyncio.timeout(15), httpx.AsyncClient(
            trust_env=False, limits=httpx.Limits(max_keepalive_connections=0)
        ) as client:
            for _ in range(5):
                current, addresses = await asyncio.to_thread(resolve_public_url, url)
                if not addresses or any(not ip_address(ip).is_global for ip in addresses):
                    raise BadRequestError("订阅地址必须解析到公网")
                original = httpx.URL(current)
                # 直接连接已校验的地址，TLS 仍校验原域名，跳转前重新校验。
                address = next((ip for ip in addresses if ":" not in ip), addresses[0])
                connection = original.copy_with(host=address)
                async with client.stream(
                    "GET", connection,
                    headers={"Accept": ACCEPT, "Host": original.netloc.decode("ascii")},
                    extensions={"sni_hostname": original.host},
                ) as response:
                    if response.status_code in REDIRECTS and response.headers.get("location"):
                        url = str(original.join(response.headers["location"]))
                        continue
                    response.raise_for_status()
                    raw = bytearray()
                    async for part in response.aiter_bytes():
                        raw.extend(part)
                        if len(raw) > MAX_BYTES:
                            raise BadRequestError("订阅内容超过 2 MB")
                    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
                        text = raw.decode("utf-16")
                    else:
                        text = _decode(httpx.Response(
                            200, headers={"content-type": response.headers.get("content-type", "")}, content=bytes(raw),
                        ))
                    if "\x00" in text or "<!DOCTYPE" in text.upper():
                        raise BadRequestError("订阅内容包含不支持的 XML 声明")
                    items = RssSource()._parse(text, stable_undated=True)
                    for item in items:
                        if item.url:
                            try:
                                link = original.join(item.url)
                                item.url = str(link)[:2048] if link.scheme in {"http", "https"} else None
                            except (httpx.InvalidURL, ValueError):
                                item.url = None
                    return items
        raise BadRequestError("订阅地址跳转次数过多")
    except httpx.HTTPStatusError as exc:
        raise BadRequestError(f"订阅源返回 HTTP {exc.response.status_code}") from exc
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError, ValueError) as exc:
        raise BadRequestError("无法连接订阅源，请检查地址和网络") from exc
    except RuntimeError as exc:
        raise BadRequestError("订阅内容不是可解析的 RSS 或 Atom") from exc
