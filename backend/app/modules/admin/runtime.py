"""飞书推送的运行期配置：DB 覆盖环境变量，保存即生效。

env 值继续作为默认兜底（存量部署不改 .env 也能工作）；管理员在后台
保存过的字段写入 app_settings('feishu')，读取时逐字段覆盖。
webhook 与 secret 含凭证，只回掩码，不回明文。
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...core.exception import BadRequestError
from ..ingestion.models import Source
from .models import AppSetting

FEISHU_KEY = "feishu"
FEISHU_EDIT_LOCK = asyncio.Lock()
RULE_FIELDS = ("sources", "only_important", "all_sources")
CREDENTIAL_FIELDS = ("enabled", "webhook", "secret")
WEBHOOK_PATTERN = re.compile(r"https://open\.(?:feishu\.cn|larksuite\.com)/open-apis/bot/v2/hook/[A-Za-z0-9_-]+")



async def list_source_options(session: AsyncSession) -> list[dict[str, str]]:
    """推送配置的源字典：跨用户按原始源键去重，显示名取 sort 最小的行。

    推送是全局行为，源列表却按用户各存一份；这里还原成全局字典，
    让后台用勾选而不是手输源键。
    """
    rows = (await session.execute(select(Source.id, Source.name, Source.sort))).all()
    best: dict[str, tuple[int, str]] = {}
    for row_id, name, sort in rows:
        key = row_id.split(":", 1)[1] if ":" in row_id else row_id
        if key not in best or sort < best[key][0]:
            best[key] = (sort, name)
    return [
        {"key": key, "name": name}
        for key, (_sort, name) in sorted(best.items(), key=lambda kv: (kv[1][0], kv[0]))
    ]


def env_defaults() -> dict[str, Any]:
    """按环境变量构造一份默认配置。"""
    return {
        "enabled": bool(settings.feishu_webhook.strip()),
        "webhook": settings.feishu_webhook.strip(),
        "secret": settings.feishu_secret.strip(),
        "sources": settings.feishu_sources,
        "only_important": settings.feishu_only_important,
        "all_sources": settings.feishu_all_sources,
    }


async def load_feishu(session: AsyncSession) -> dict[str, Any]:
    """读取生效配置：DB 行逐字段覆盖 env 默认值。"""
    row = await session.get(AppSetting, FEISHU_KEY)
    config = env_defaults()
    if row and row.value:
        try:
            stored = json.loads(row.value)
        except json.JSONDecodeError:
            stored = {}
        if isinstance(stored, dict):
            config.update({k: v for k, v in stored.items() if k in config})
            if isinstance(stored.get("targets"), list):
                config["targets"] = stored["targets"]
    return config


def _targets(config: dict[str, Any]) -> list[dict[str, Any]]:
    if "targets" in config:
        return config["targets"]
    if not config["webhook"]:
        return []
    return [{
        "id": "legacy",
        "name": "原有飞书群",
        "inherit": True,
        **{key: config[key] for key in CREDENTIAL_FIELDS + RULE_FIELDS},
    }]


def _merge_target(
    targets: list[dict[str, Any]], patch: dict[str, Any],
) -> list[dict[str, Any]]:
    previous = next((target for target in targets if target["id"] == patch["id"]), {})
    target = {"webhook": "", "secret": "", **previous, **patch}
    target["name"] = target["name"].strip()
    target["webhook"] = target["webhook"].strip()
    target["secret"] = target["secret"].strip()
    if not target["name"]:
        raise BadRequestError("请填写飞书目标名称")
    if patch.get("webhook") and not WEBHOOK_PATTERN.fullmatch(target["webhook"]):
        raise BadRequestError("请填写飞书或 Lark 群自定义机器人的 Webhook 地址")
    if not target["webhook"] and (not previous or target["enabled"]):
        raise BadRequestError("请填写 Webhook 地址")
    for other in targets:
        if other["id"] != target["id"] and other["webhook"] == target["webhook"]:
            raise BadRequestError("此 Webhook 已用于另一个飞书目标")
    if previous:
        return [target if other["id"] == target["id"] else other for other in targets]
    return [*targets, target]


async def save_feishu(session: AsyncSession, patch: dict[str, Any]) -> dict[str, Any]:
    """合并补丁并落库（省略的字段保持原值），返回完整生效配置。"""
    current = await load_feishu(session)
    target_patch = patch.get("target")
    if target_patch is not None:
        current["targets"] = _merge_target(_targets(current), target_patch)
    current.update({k: v for k, v in patch.items() if k in RULE_FIELDS + CREDENTIAL_FIELDS})
    if "targets" in current:
        legacy_patch = {k: patch[k] for k in CREDENTIAL_FIELDS if k in patch}
        if legacy_patch:
            legacy = next((target for target in current["targets"] if target["id"] == "legacy"), None)
            if legacy is None:
                raise BadRequestError("请从飞书推送目标中修改机器人配置")
            current["targets"] = _merge_target(current["targets"], {**legacy, **legacy_patch})
        legacy = next((target for target in current["targets"] if target["id"] == "legacy"), None)
        if legacy is not None:
            current.update({key: legacy[key] for key in CREDENTIAL_FIELDS})
    row = await session.get(AppSetting, FEISHU_KEY)
    payload = json.dumps(current, ensure_ascii=False)
    if row is None:
        session.add(AppSetting(key=FEISHU_KEY, value=payload, updated_at=int(time.time())))
    else:
        row.value = payload
        row.updated_at = int(time.time())
    await session.commit()
    return current


def masked_view(config: dict[str, Any]) -> dict[str, Any]:
    """给前端的展示视图：凭证打码，另带是否已配置标记。"""
    webhook = str(config.get("webhook") or "")
    secret = str(config.get("secret") or "")
    return {
        "enabled": bool(config.get("enabled")),
        "webhook_masked": _mask(webhook),
        "has_webhook": bool(webhook),
        "has_secret": bool(secret),
        "sources": config.get("sources", ""),
        "only_important": bool(config.get("only_important")),
        "all_sources": config.get("all_sources", ""),
        "targets": [
            {
                "id": target["id"],
                "name": target["name"],
                "enabled": target["enabled"],
                "inherit": target["inherit"],
                "webhook_masked": _mask(target["webhook"]),
                "has_webhook": bool(target["webhook"]),
                "has_secret": bool(target["secret"]),
                **{key: target[key] for key in RULE_FIELDS},
            }
            for target in _targets(config)
        ],
    }


def apply_to_notifier(notifier: Any, config: dict[str, Any]) -> None:
    """按目标解析继承规则，热更新正在运行的发送器。"""
    targets = []
    for target in _targets(config):
        rules = config if target["inherit"] else target
        targets.append({
            **target,
            "sources": _split(rules["sources"]),
            "only_important": rules["only_important"],
            "all_sources": _split(rules["all_sources"]),
        })
    notifier.configure(targets)


def _split(value: Any) -> set[str] | None:
    keys = {k.strip() for k in str(value or "").split(",") if k.strip()}
    return keys or None


def _mask(value: str) -> str:
    if not value:
        return ""
    return "****" + value[-4:]


# ---------------------------------------------------------------- 系统参数

PARAMS_KEY = "params"

#: 可在线调整的参数：settings 属性名 -> (env 默认取法, 下限, 上限)
PARAM_SPEC: dict[str, tuple[str, int, int]] = {
    "retention_days": ("retention_days", 7, 3650),
    "visits_retention_days": ("visits_retention_days", 7, 3650),
    "page_size": ("page_size", 10, 500),
    "keepalive": ("keepalive", 5, 120),
}


def env_params() -> dict[str, int]:
    return {name: int(getattr(settings, attr)) for name, (attr, _lo, _hi) in PARAM_SPEC.items()}


async def load_params(session: AsyncSession) -> dict[str, int]:
    """生效参数：DB 行逐字段覆盖 env 默认值。"""
    row = await session.get(AppSetting, PARAMS_KEY)
    config = env_params()
    if row and row.value:
        try:
            stored = json.loads(row.value)
        except json.JSONDecodeError:
            stored = {}
        if isinstance(stored, dict):
            config.update({k: int(v) for k, v in stored.items() if k in config})
    return config


async def save_params(session: AsyncSession, patch: dict[str, Any]) -> dict[str, int]:
    """校验并落库，同时写回内存 settings 让后续读取即时生效。"""
    current = await load_params(session)
    for key, value in patch.items():
        spec = PARAM_SPEC.get(key)
        if spec is None:
            continue
        try:
            num = int(value)
        except (TypeError, ValueError):
            raise BadRequestError(f"参数 {key} 需要整数") from None
        _attr, lo, hi = spec
        current[key] = max(lo, min(hi, num))
    payload = json.dumps(current, ensure_ascii=False)
    row = await session.get(AppSetting, PARAMS_KEY)
    if row is None:
        session.add(AppSetting(key=PARAMS_KEY, value=payload, updated_at=int(time.time())))
    else:
        row.value = payload
        row.updated_at = int(time.time())
    await session.commit()
    apply_params(current)
    return current


def apply_params(config: dict[str, int]) -> None:
    """把生效值写回 settings 单例：各循环/连接按需读取，实现热生效。"""
    for key, (attr, _lo, _hi) in PARAM_SPEC.items():
        if key in config:
            setattr(settings, attr, int(config[key]))


__all__ = [
    "FEISHU_KEY",
    "PARAMS_KEY",
    "PARAM_SPEC",
    "apply_params",
    "apply_to_notifier",
    "env_defaults",
    "env_params",
    "load_feishu",
    "load_params",
    "masked_view",
    "save_feishu",
    "save_params",
]
