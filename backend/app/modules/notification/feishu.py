"""飞书群机器人推送。

新快讯入库后，由独立协程经群自定义机器人 webhook 发到飞书群。
只做出站 POST（不需要公网回调）；发送失败重试、限速都在这里做，
任何异常都不向上抛，避免拖垮采集循环。
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import logging
import time
from collections import deque
from collections.abc import Callable
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_WEBHOOK_REQUEST: ContextVar[bool] = ContextVar("feishu_webhook_request", default=False)


class WebhookLogFilter(logging.Filter):
    """保留飞书请求的 HTTP 状态，避免日志记录 Webhook 凭证。"""

    def filter(self, record: logging.LogRecord) -> bool:
        if _WEBHOOK_REQUEST.get() and record.name == "httpx":
            if isinstance(record.args, tuple) and len(record.args) == 5:
                method, _, version, status, reason = record.args
                record.args = (method, "[飞书 Webhook]", version, status, reason)
            else:
                record.msg, record.args = "飞书 Webhook HTTP 请求已完成", ()
        return True


#: 北京时间固定 UTC+8（无夏令时），不依赖系统 tzdata
SHANGHAI = timezone(timedelta(hours=8))

#: 卡片摘要截断长度，保证整个请求体远小于飞书 20KB 上限
MAX_CONTENT = 240
#: 卡片标题截断长度，避免长标题把卡片头撑爆
MAX_HEADLINE = 40

#: 两次发送的最小间隔（秒）。飞书限 5 次/秒，留余量按 4 次/秒收敛
MIN_INTERVAL = 0.25
#: 每分钟发送上限。飞书限 100 次/分钟，留出重试余量
MAX_PER_MINUTE = 90


def sign_request(timestamp: int, secret: str) -> str:
    """按飞书自定义机器人规则计算签名。

    ``timestamp + "\\n" + secret`` 作为 HmacSHA256 的 key，对空串求摘要后 Base64。

    Args:
        timestamp: 秒级时间戳，距当前时间不能超过 1 小时。
        secret: 机器人「签名校验」里复制的密钥。

    Returns:
        Base64 编码的签名字符串。
    """
    key = f"{timestamp}\n{secret}".encode()
    digest = hmac.new(key, b"", hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


def _format_time(ctime: Any) -> str:
    """unix 秒转北京时间 HH:MM，非法值返回空串。"""
    try:
        return datetime.fromtimestamp(int(ctime), SHANGHAI).strftime("%H:%M")
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def _stocks_line(stocks: Any) -> str:
    """关联个股，红涨绿跌。"""
    if not isinstance(stocks, list):
        return ""
    parts: list[str] = []
    for stock in stocks:
        if not isinstance(stock, dict):
            continue
        name = str(stock.get("name") or "").strip()
        if not name:
            continue
        try:
            change = float(stock.get("change"))
        except (TypeError, ValueError):
            parts.append(name)
            continue
        color = "red" if change > 0 else "green" if change < 0 else "grey"
        parts.append(f"{name} <font color='{color}'>{change:+.2f}%</font>")
    return "　".join(parts)


def _truncate(text: str, limit: int) -> str:
    """超长文本截断并加省略号。"""
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _headline(item: dict[str, Any]) -> str:
    """取卡片标题：优先快讯标题，其次正文开头的【标题】，再次正文第一行。"""
    title = str(item.get("title") or "").strip()
    if title:
        return title
    content = str(item.get("content") or "").strip()
    if content.startswith("【"):
        end = content.find("】")
        if end > 1:
            extracted = content[1:end].strip()
            if extracted:
                return extracted
    first_line = content.splitlines()[0].strip() if content else ""
    return first_line


def _strip_heading(content: str, headings: list[str]) -> str:
    """去掉正文开头与标题重复的【标题】前缀，避免卡片头尾说两遍。"""
    for heading in headings:
        if not heading:
            continue
        prefix = f"【{heading}】"
        if content.startswith(prefix):
            return content[len(prefix):].lstrip()
    return content


def build_card(item: dict[str, Any]) -> dict[str, Any]:
    """把一条快讯组装成卡片 JSON 2.0（不含 msg_type 外层）。

    卡片头：新闻标题（空标题从正文【】或首行兜底提取，截 40 字）+
            副标题「来源 · 北京时间」；重要条目用红色卡片头区分。
    卡片体：约 240 字摘要（去掉与标题重复的【标题】前缀）、关联个股
            （红涨绿跌）、「查看原文」跳转按钮；不再单独展示标签行。

    Args:
        item: 快讯字典（news.serializers.to_dict 的形状）。

    Returns:
        飞书卡片 JSON 2.0 对象。
    """
    important = bool(item.get("important"))
    source_name = str(item.get("source_name") or "").strip()
    title = str(item.get("title") or "").strip()
    content = str(item.get("content") or "").strip()
    headline = _headline(item)
    content = _strip_heading(content, [title, headline])
    if len(content) > MAX_CONTENT:
        content = content[:MAX_CONTENT].rstrip() + "…"

    elements: list[dict[str, Any]] = []
    if content:
        elements.append(
            {"tag": "markdown", "content": content, "text_size": "normal_v2"}
        )

    stocks = _stocks_line(item.get("stocks"))
    if stocks:
        elements.append(
            {
                "tag": "markdown",
                "content": "关联：" + stocks,
                "text_size": "normal_v2",
            }
        )

    url = str(item.get("url") or "").strip()
    if url.startswith(("http://", "https://")):
        elements.append(
            {
                "tag": "button",
                "text": {"tag": "plain_text", "content": "查看原文"},
                "type": "default",
                "width": "default",
                "size": "medium",
                "behaviors": [{"type": "open_url", "default_url": url}],
            }
        )

    subtitle = " · ".join(
        part for part in (source_name, _format_time(item.get("ctime"))) if part
    )
    header: dict[str, Any] = {
        "template": "red" if important else "blue",
        "title": {
            "tag": "plain_text",
            "content": _truncate(headline or source_name or "快讯", MAX_HEADLINE),
        },
    }
    if subtitle:
        header["subtitle"] = {"tag": "plain_text", "content": subtitle}

    return {
        "schema": "2.0",
        "header": header,
        "body": {
            "direction": "vertical",
            "padding": "12px 12px 12px 12px",
            "elements": elements,
        },
    }


def build_payload(item: dict[str, Any], secret: str = "") -> dict[str, Any]:
    """组装 webhook 请求体，配置了密钥时附上当前时间戳与签名。"""
    payload: dict[str, Any] = {"msg_type": "interactive", "card": build_card(item)}
    if secret:
        timestamp = int(time.time())
        payload["timestamp"] = str(timestamp)
        payload["sign"] = sign_request(timestamp, secret)
    return payload


class FeishuNotifier:
    """新快讯的飞书群推送器。

    采集侧调用 ``publish()`` 只是入队；发送由独立协程 ``run()`` 串行完成，
    所以飞书慢或不可用都不会阻塞采集。
    """

    def __init__(
        self,
        webhook: str,
        secret: str = "",
        *,
        client: httpx.AsyncClient,
        queue_size: int = 500,
        min_interval: float = MIN_INTERVAL,
        max_per_minute: int = MAX_PER_MINUTE,
        retries: int = 3,
        retry_delay: float = 1.0,
        sources: set[str] | None = None,
        only_important: bool = False,
        all_sources: set[str] | None = None,
        enabled: bool = True,
    ) -> None:
        """初始化。

        Args:
            webhook: 群自定义机器人 webhook 地址；空串表示不推送。
            secret: 签名校验密钥；机器人未开启签名校验时留空。
            client: 共享的异步 HTTP 客户端（由应用 lifespan 创建和关闭）。
            queue_size: 待发队列容量，满了丢最旧一条并记日志。
            min_interval: 两次发送的最小间隔（秒）。
            max_per_minute: 任意 60 秒窗口内的发送上限。
            retries: 单条最多尝试次数（含首次）。
            retry_delay: 重试退避基数（秒），第 n 次失败后等 retry_delay * n。
            sources: 只推送这些源键的条目；None 表示不限源。
            only_important: 未列入 all_sources 的源是否只推送加红条目。
            all_sources: 这些源键的条目（加红与不加红）全部推送；None 表示无豁免。
            enabled: 推送总开关；False 时即使配置了 webhook 也不发送。
        """
        self.webhook = webhook.strip()
        self.secret = secret.strip()
        self._enabled = enabled
        self.client = client
        self.min_interval = min_interval
        self.max_per_minute = max_per_minute
        self.retries = max(1, retries)
        self.retry_delay = retry_delay
        self.sources = sources
        self.only_important = only_important
        self.all_sources = all_sources
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=queue_size)
        self._task: asyncio.Task[None] | None = None
        self._last_sent: float | None = None
        self._window: deque[float] = deque()
        self._dropped = 0
        # 投递结果回调 (item, ok, error)：由装配方接推送流水，异常自行吞掉
        self.on_result: Callable[[dict[str, Any], bool, str], None] | None = None

    @property
    def enabled(self) -> bool:
        """总开关打开且配置了 webhook 才推送。"""
        return self._enabled and bool(self.webhook)

    def configure(
        self,
        *,
        enabled: bool,
        webhook: str,
        secret: str,
        sources: set[str] | None,
        only_important: bool,
        all_sources: set[str] | None,
    ) -> None:
        """Admin 后台热更新：改完立即生效，首次启用时拉起发送协程。"""
        self._enabled = enabled
        self.webhook = webhook.strip()
        self.secret = secret.strip()
        self.sources = sources
        self.only_important = only_important
        self.all_sources = all_sources
        if self.enabled:
            self.start()

    @property
    def pending(self) -> int:
        """队列里尚未发送的条数。"""
        return self.queue.qsize()

    def _accepts(self, item: dict[str, Any]) -> bool:
        """判断一条快讯是否满足推送条件（源范围 + 加红/全量规则）。"""
        keys = {str(item.get("source") or ""), *item.get("source_aliases", ())}
        if self.sources is not None and not keys.intersection(self.sources):
            return False
        if self.only_important and not item.get("important"):
            return bool(self.all_sources and keys.intersection(self.all_sources))
        return True

    def publish(self, items: list[dict[str, Any]]) -> None:
        """把一批新快讯按条件过滤后放入发送队列（非阻塞，满了丢最旧）。

        Args:
            items: 本批真正新增的快讯字典列表。
        """
        if not self.enabled:
            return
        for item in items:
            if not self._accepts(item):
                continue
            try:
                self.queue.put_nowait(item)
            except asyncio.QueueFull:
                self._dropped += 1
                try:
                    self.queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                try:
                    self.queue.put_nowait(item)
                except asyncio.QueueFull:
                    self._dropped += 1
        if self._dropped:
            logger.warning("飞书推送队列已满，丢弃 %d 条积压消息", self._dropped)
            self._dropped = 0

    def start(self) -> None:
        """启动后台发送协程；未配置 webhook 或已启动时不做任何事。"""
        if not self.enabled or self._task is not None:
            return
        self._task = asyncio.create_task(self.run(), name="feishu-push")

    async def stop(self) -> None:
        """停止后台发送协程。"""
        task = self._task
        self._task = None
        if task is None:
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        backlog = self.queue.qsize()
        if backlog:
            logger.info("飞书推送已停止，队列中 %d 条未发送", backlog)

    async def run(self) -> None:
        """串行消费队列，直到被取消。"""
        while True:
            item = await self.queue.get()
            try:
                ok, error = await self.deliver(item)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - 推送异常不能拖垮后台任务
                logger.error("飞书推送异常 id=%s：%s", item.get("id"), type(exc).__name__)
                ok, error = False, type(exc).__name__
            if self.on_result is not None:
                try:
                    self.on_result(item, ok, error)
                except Exception:  # noqa: BLE001 - 流水记录失败不影响推送
                    logger.exception("推送结果回调异常")

    async def _throttle(self) -> None:
        """按最小间隔与每分钟上限收敛发送节奏。"""
        now = time.monotonic()
        if self._last_sent is not None and self.min_interval > 0:
            wait = self.min_interval - (now - self._last_sent)
            if wait > 0:
                await asyncio.sleep(wait)
                now = time.monotonic()

        while self._window and now - self._window[0] >= 60.0:
            self._window.popleft()
        if len(self._window) >= self.max_per_minute:
            wait = 60.0 - (now - self._window[0]) + 0.01
            await asyncio.sleep(max(wait, 0))
            now = time.monotonic()
            while self._window and now - self._window[0] >= 60.0:
                self._window.popleft()

        self._last_sent = now
        self._window.append(now)

    async def deliver(self, item: dict[str, Any]) -> tuple[bool, str]:
        """发送单条快讯，失败按次数重试。返回 (是否成功, 失败原因)。"""
        error = ""
        for attempt in range(1, self.retries + 1):
            await self._throttle()
            if not self.enabled or not self._accepts(item):
                return False, "推送配置已变更，跳过此条"
            try:
                token = _WEBHOOK_REQUEST.set(True)
                try:
                    resp = await self.client.post(
                        self.webhook, json=build_payload(item, self.secret), follow_redirects=False
                    )
                finally:
                    _WEBHOOK_REQUEST.reset(token)
                resp.raise_for_status()
                body = resp.json()
                code = body.get("code") if isinstance(body, dict) else None
                if code == 0:
                    return True, ""
                error = f"飞书错误码 {code}" if isinstance(code, int) else "飞书返回格式异常"
            except (httpx.HTTPError, ValueError) as exc:
                error = f"{type(exc).__name__}"
                if isinstance(exc, httpx.HTTPStatusError):
                    error = f"HTTP {exc.response.status_code}"
            if attempt < self.retries:
                await asyncio.sleep(self.retry_delay * attempt)
        logger.warning(
            "飞书推送失败（已尝试 %d 次）id=%s：%s",
            self.retries,
            item.get("id"),
            error,
        )
        return False, error


__all__ = ["FeishuNotifier", "build_card", "build_payload", "sign_request"]
