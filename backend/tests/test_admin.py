"""Admin 后台回归：补列迁移、管理员 seed、权限依赖、用户接口、访问统计、飞书热配置。

沿用临时 SQLite + ASGI transport 模式，不接触真实库。
"""
from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import httpx
from fastapi import FastAPI
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.exception import register_exception_handlers
from app.infra.database import Base
from app.infra.hub import Hub
from app.modules.admin import dependencies as admin_deps
from app.modules.admin import router as admin_router_module
from app.modules.admin import runtime, service, visits
from app.modules.admin.models import AppSetting, Visit
from app.modules.admin.router import router as admin_router
from app.modules.auth import dependencies as auth_deps
from app.modules.auth import router as auth_router_module
from app.modules.auth import schema as auth_schema
from app.modules.auth import sessions as auth_sessions
from app.modules.auth.models import LoginSession, User
from app.modules.auth.router import router as auth_router
from app.modules.notification.feishu import FeishuNotifier

CST = timezone(timedelta(hours=8))


def _make_app(monkeypatch, factory):
    for module in (auth_deps, auth_router_module, auth_sessions, admin_router_module):
        monkeypatch.setattr(module, "SessionLocal", factory)
    monkeypatch.setattr(auth_router_module, "seed_builtin", AsyncMock())
    app = FastAPI()
    app.state.manager = AsyncMock()
    app.state.notifier = None
    # 用真 Hub：subscriber_count 是 property，mock 会掩盖误当方法调用的回归
    hub = Hub()
    hub.subscribe()
    app.state.hub = hub
    register_exception_handlers(app)
    app.include_router(auth_router)
    app.include_router(admin_router)
    return app


async def _client_options(app):
    return dict(transport=httpx.ASGITransport(app=app), base_url="https://test")


async def _register(client, username: str, password = "fixture-only") -> dict:
    resp = await client.post(
        "/api/auth/register", json={"username": username, "password": password}
    )
    assert resp.json()["success"], resp.text
    return resp.json()


async def _login(client, username: str, password: str = "fixture-only") -> None:
    """同一 client 会话内重登，用于换角色/权限后刷新登录态。"""
    resp = await client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )
    assert resp.json()["success"], resp.text


# ---------------------------------------------------------------- 迁移与 seed


def test_ensure_user_role_columns_backfills_old_db(tmp_path):
    """老库（无 role/permissions 列）补列后，旧账号默认普通用户，重复执行幂等。"""

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'legacy.db'}")
        try:
            async with engine.begin() as conn:
                await conn.exec_driver_sql(
                    "CREATE TABLE users (id VARCHAR(36) PRIMARY KEY,"
                    " username VARCHAR(32) UNIQUE, password_hash VARCHAR(100),"
                    " created_at DATETIME)"
                )
                await conn.exec_driver_sql(
                    "INSERT INTO users VALUES ('u1', 'old-user', 'hash',"
                    " '2026-01-01 00:00:00')"
                )
            async with engine.begin() as conn:
                await auth_schema.ensure_user_role_columns(conn)
                await auth_schema.ensure_user_role_columns(conn)  # 幂等
            async with engine.connect() as conn:
                row = (
                    await conn.execute(
                        text("SELECT role, permissions FROM users WHERE id='u1'")
                    )
                ).one()
            assert row.role == "user"
            assert json.loads(row.permissions) == []
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_ensure_admin_account(tmp_path, monkeypatch):
    """无管理员时 seed 超级管理员；已有 super 后不再动作。"""

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'seed.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        try:
            monkeypatch.setattr(settings, "admin_username", "root")
            monkeypatch.setattr(settings, "admin_password", "root-pass-123")
            await service.ensure_admin_account(factory)
            async with factory() as db:
                user = await db.scalar(select(User).where(User.username == "root"))
                assert user is not None and user.role == "super"
                first_hash = user.password_hash

            # 幂等：再跑一次不新增、不重置
            await service.ensure_admin_account(factory)
            async with factory() as db:
                count = len((await db.scalars(select(User))).all())
                user = await db.scalar(select(User).where(User.username == "root"))
                assert count == 1 and user.password_hash == first_hash

            # 已有 super 后，别的账号再成为 admin 也不触发迁移/补种
            async with factory() as db:
                db.add(User(id="u2", username="other", password_hash="x", role="admin"))
                await db.commit()
            await service.ensure_admin_account(factory)
            async with factory() as db:
                assert len((await db.scalars(select(User))).all()) == 2
                other = await db.scalar(select(User).where(User.id == "u2"))
                assert other.role == "admin"
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_ensure_admin_account_promotes_name_collision(tmp_path, monkeypatch):
    """seed 用户名撞既有普通账号时提权而不是报错。"""

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'collision.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        try:
            monkeypatch.setattr(settings, "admin_username", "alice")
            monkeypatch.setattr(settings, "admin_password", "p123456")
            async with factory() as db:
                db.add(User(id="a1", username="alice", password_hash="old"))
                await db.commit()
            await service.ensure_admin_account(factory)
            async with factory() as db:
                alice = await db.scalar(select(User).where(User.id == "a1"))
                assert alice.role == "super"
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_ensure_admin_account_does_not_promote_existing_admins(tmp_path, monkeypatch):
    """没有 super 时直接 seed 配置的超管账号，存量管理员不被转正。"""

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'noseed.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        try:
            monkeypatch.setattr(settings, "admin_username", "root")
            monkeypatch.setattr(settings, "admin_password", "root-pass-123")
            async with factory() as db:
                db.add(User(id="old", username="old-admin", password_hash="x", role="admin"))
                await db.commit()
            await service.ensure_admin_account(factory)
            async with factory() as db:
                old = await db.get(User, "old")
                root = await db.scalar(select(User).where(User.username == "root"))
                assert old.role == "admin"
                assert root is not None and root.role == "super"
            # 幂等：已有 super 后不再新增
            await service.ensure_admin_account(factory)
            async with factory() as db:
                assert len((await db.scalars(select(User))).all()) == 2
        finally:
            await engine.dispose()

    asyncio.run(scenario())


# ---------------------------------------------------------------- 接口权限


def test_admin_endpoints_require_role(tmp_path, monkeypatch):
    """未登录 401；普通用户 300；admin 放行；me 带 role/permissions。"""

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'perm.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        app = _make_app(monkeypatch, factory)
        options = dict(transport=httpx.ASGITransport(app=app), base_url="https://test")
        try:
            async with httpx.AsyncClient(**options) as anon:
                assert (await anon.get("/api/admin/users")).status_code == 401
                await _register(anon, "normie-01")
                body = (await anon.get("/api/admin/users")).json()
                assert body["success"] is False and body["statusCode"] == 300
                me = (await anon.get("/api/auth/me")).json()["data"]
                assert me["role"] == "user" and me["permissions"] == []

                async with factory() as db:
                    admin = User(id="boss", username="boss-01", password_hash="x", role="admin")
                    db.add(admin)
                    await db.commit()
                # 直接改库里角色后，通过登录拿 cookie 太绕：mock get_current_user 之外
                # 这里用第二个客户端注册后再把库里 role 改掉
                await _register(anon, "boss-02")
                async with factory() as db:
                    u = await db.scalar(select(User).where(User.username == "boss-02"))
                    u.role = "admin"
                    await db.commit()
                ok_body = (await anon.get("/api/admin/permissions")).json()
                assert ok_body["success"]
                assert any(i["key"] == "users:manage" for i in ok_body["data"])
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_permission_grant_flow(tmp_path, monkeypatch):
    """admin 授权普通用户权限键：被授权者可访问对应接口，改权限会撤销其会话。"""

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'grant.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        app = _make_app(monkeypatch, factory)
        options = dict(transport=httpx.ASGITransport(app=app), base_url="https://test")
        try:
            async with httpx.AsyncClient(**options) as admin, httpx.AsyncClient(**options) as member:
                await _register(admin, "the-admin")
                async with factory() as db:
                    u = await db.scalar(select(User).where(User.username == "the-admin"))
                    u.role = "admin"
                    await db.commit()
                await _register(member, "team-mate")
                listed = (await admin.get("/api/admin/users")).json()["data"]
                target = next(i for i in listed["items"] if i["username"] == "team-mate")

                # 未授权：visits:view 拒绝
                denied = (await member.get("/api/admin/visits/overview")).json()
                assert denied["success"] is False
                # 普通用户不能访问 admin-only 的设置读取
                denied2 = (await member.get("/api/admin/settings/feishu")).json()
                assert denied2["success"] is False

                saved = await admin.put(
                    f"/api/admin/users/{target['id']}/permissions",
                    json={"permissions": ["visits:view", "not:registered"]},
                )
                assert saved.json()["data"]["permissions"] == ["visits:view"]
                # 授权后旧会话被撤销，member 掉线
                assert (await member.get("/api/auth/me")).status_code == 401

                await _register(member, "team-mate2")
                async with factory() as db:
                    u2 = await db.scalar(select(User).where(User.username == "team-mate2"))
                    u2.permissions = '["visits:view"]'
                    await db.commit()
                data = (await member.get("/api/admin/visits/overview")).json()
                assert data["success"] and data["data"]["current"]["pv"] == 0
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_super_admin_role_guard(tmp_path, monkeypatch):
    """只有超级管理员能任命/取消管理员；不能改自己，super 只能本人调整。"""

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'super.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        app = _make_app(monkeypatch, factory)
        options = await _client_options(app)
        try:
            async with (
                httpx.AsyncClient(**options) as super_c,
                httpx.AsyncClient(**options) as admin_c,
                httpx.AsyncClient(**options) as member_c,
            ):
                await _register(super_c, "the-super")
                async with factory() as db:
                    s = await db.scalar(select(User).where(User.username == "the-super"))
                    s.role = "super"
                    await db.commit()
                super_id = s.id

                await _register(admin_c, "second-admin")
                await _register(member_c, "plain-user")
                listed = (await super_c.get("/api/admin/users")).json()["data"]
                admin_id = next(i for i in listed["items"] if i["username"] == "second-admin")["id"]
                member_id = next(i for i in listed["items"] if i["username"] == "plain-user")["id"]

                # super 任命管理员成功（被任命者旧会话被撤销，需重登）
                resp = await super_c.put(f"/api/admin/users/{admin_id}/role", json={"role": "admin"})
                assert resp.json()["success"]
                await _login(admin_c, "second-admin")

                # 普通管理员不能任命他人
                denied = await admin_c.put(f"/api/admin/users/{member_id}/role", json={"role": "admin"})
                assert denied.json()["success"] is False
                assert "超级管理员" in denied.json()["alertMsg"]
                # 普通管理员更不能取消 super
                denied2 = await admin_c.put(f"/api/admin/users/{super_id}/role", json={"role": "user"})
                assert denied2.json()["success"] is False
                # super 也不能改自己（防止唯一 super 自锁）
                denied3 = await super_c.put(f"/api/admin/users/{super_id}/role", json={"role": "user"})
                assert denied3.json()["success"] is False
                assert "自己的角色" in denied3.json()["alertMsg"]

                # super 取消管理员可行
                ok = await super_c.put(f"/api/admin/users/{admin_id}/role", json={"role": "user"})
                assert ok.json()["success"]
        finally:
            await engine.dispose()

    asyncio.run(scenario())


# ---------------------------------------------------------------- 访问统计


def test_visits_record_filters_and_aggregates(tmp_path, monkeypatch):
    """埋点白名单/bot/限流过滤，overview 的 PV、UV 与新访客口径。"""

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'visits.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        app = _make_app(monkeypatch, factory)
        options = dict(transport=httpx.ASGITransport(app=app), base_url="https://test")
        try:
            async with httpx.AsyncClient(**options) as client:
                await _register(client, "visitor-01")

                async def report(path: str, ua: str = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Safari/604.1"):
                    return await client.post("/api/visits", json={"path": path, "visitor_id": "anon-abc"}, headers={"user-agent": ua})

                assert (await report("/")).json()["success"]
                assert (await report("/")).json()["success"]
                assert (await report("/admin")).json()["success"]  # 白名单外，静默丢弃
                assert (await report("/", ua="python-requests/2.31")).json()["success"]  # bot 丢弃

                async with factory() as db:
                    rows = (await db.scalars(select(Visit))).all()
                    assert len(rows) == 2
                    assert all(v.path == "/" for v in rows)
                    assert all(v.visitor_key.startswith("u:") for v in rows)
                    assert all(v.device_type == "mobile" for v in rows)

                data = (await client.get("/api/admin/visits/overview", params={"range": "today"})).json()
                # 普通用户没有 visits:view
                assert data["success"] is False
                async with factory() as db:
                    u = await db.scalar(select(User).where(User.username == "visitor-01"))
                    u.role = "admin"
                    await db.commit()
                # 角色是登录时快照进不了旧 JWT？不会——get_current_user 每次查库，直接生效
                overview = (await client.get("/api/admin/visits/overview", params={"range": "today"})).json()
                assert overview["success"]
                assert overview["data"]["current"] == {"pv": 2, "uv": 1, "new_visitors": 1}
                today = datetime.now(CST).date().isoformat()
                assert overview["data"]["series"][-1] == {"date": today, "pv": 2, "uv": 1}

                stats = (await client.get("/api/admin/visits/stats", params={"range": "today"})).json()["data"]
                assert stats["paths"][0] == {"name": "/", "pv": 2, "uv": 1}

                records = (await client.get("/api/admin/visits/records", params={"date": today})).json()["data"]
                assert records["total"] == 1
                assert records["items"][0]["username"] == "visitor-01"
                assert records["items"][0]["pv"] == 2
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_visits_rate_limit_and_purge(tmp_path):
    """同 IP 每分钟限流；清理按保留天数删除过期流水。"""

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'purge.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        try:
            visits._rate_buckets.clear()
            ip = "1.2.3.4"
            for i in range(visits._RATE_LIMIT_PER_MINUTE):
                assert visits.allow_report(ip)
            assert not visits.allow_report(ip)

            now = int(time.time())
            old_date = (datetime.now(CST).date() - timedelta(days=200)).isoformat()
            async with factory() as db:
                db.add_all(
                    [
                        Visit(created_at=now, visit_date=visits.today_cst(now), visitor_key="a:x", path="/"),
                        Visit(created_at=now - 200 * 86400, visit_date=old_date, visitor_key="a:y", path="/"),
                    ]
                )
                await db.commit()
            deleted = await visits.purge_once(factory, days=180)
            assert deleted == 1
            async with factory() as db:
                assert len((await db.scalars(select(Visit))).all()) == 1
        finally:
            await engine.dispose()

    asyncio.run(scenario())


# ---------------------------------------------------------------- 系统配置


def test_runtime_feishu_config_merge_and_mask(tmp_path, monkeypatch):
    """DB 覆盖 env、掩码不回显明文、未编辑字段保持原值。"""

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'cfg.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        monkeypatch.setattr(settings, "feishu_webhook", "https://open.feishu.cn/env-hook")
        try:
            async with factory() as db:
                cfg = await runtime.load_feishu(db)
                assert cfg["enabled"] is True
                assert cfg["webhook"].endswith("env-hook")

            async with factory() as db:
                await runtime.save_feishu(
                    db, {"enabled": False, "webhook": "https://open.feishu.cn/db-hook-9999"}
                )
            async with factory() as db:
                cfg = await runtime.load_feishu(db)
                assert cfg["enabled"] is False
                assert cfg["webhook"].endswith("db-hook-9999")
                # env 里没被覆盖的字段照旧
                assert cfg["sources"] == settings.feishu_sources

            async with factory() as db:
                cfg = await runtime.load_feishu(db)
                view = runtime.masked_view(cfg)
                assert view["webhook_masked"].startswith("****")
                assert "db-hook" not in view["webhook_masked"]
                assert view["has_secret"] is False

                # 只改 enabled，webhook 不被省略字段清空
                await runtime.save_feishu(db, {"enabled": True})
                after = await runtime.load_feishu(db)
                assert after["enabled"] is True
                assert after["webhook"].endswith("db-hook-9999")
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_list_source_options_dedupes_across_users(tmp_path):
    """源字典跨用户按原始键去重，显示名取 sort 最小行，顺序按 sort。"""
    from app.modules.ingestion.models import Source

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'src.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with factory() as db:
            db.add_all([
                Source(id="u1:cls", user_id="u1", type="cls", name="财联社", sort=0),
                # 另一用户给同名源改了名、排更前——应取这行的名字
                Source(id="u2:cls", user_id="u2", type="cls", name="财联社快讯", sort=-5),
                Source(id="u1:jin10", user_id="u1", type="jin10", name="金十数据", sort=-1),
                Source(id="u2:rss:ab12", user_id="u2", type="rss", name="美联储", sort=9),
            ])
            await db.commit()
            options = await runtime.list_source_options(db)
        await engine.dispose()
        assert [(o["key"], o["name"]) for o in options] == [
            ("cls", "财联社快讯"),
            ("jin10", "金十数据"),
            ("rss:ab12", "美联储"),
        ]

    asyncio.run(scenario())


def test_notifier_configure_hot_update():
    """FeishuNotifier.configure 热开关与源变更。"""
    notifier = FeishuNotifier("", client=AsyncMock())
    notifier.start = lambda: None  # 无事件循环环境下跳过真实协程
    assert notifier.enabled is False

    notifier.configure(
        enabled=True,
        webhook="https://open.feishu.cn/hook",
        secret="sec",
        sources={"cls"},
        only_important=True,
        all_sources=None,
    )
    assert notifier.enabled is True
    assert notifier._accepts({"source": "cls", "important": True})
    assert not notifier._accepts({"source": "eastmoney", "important": True})

    notifier.configure(
        enabled=False,
        webhook="https://open.feishu.cn/hook",
        secret="",
        sources=None,
        only_important=False,
        all_sources=None,
    )
    assert notifier.enabled is False
    assert notifier.pending == 0


def test_visits_public_report_never_fails(tmp_path, monkeypatch):
    """上报接口对非法 path/超长参数也返回 success，不泄露过滤结果。"""

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'pub.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        app = _make_app(monkeypatch, factory)
        options = dict(transport=httpx.ASGITransport(app=app), base_url="https://test")
        try:
            async with httpx.AsyncClient(**options) as client:
                resp = await client.post("/api/visits", json={"path": "javascript:alert(1)", "visitor_id": "x"})
                assert resp.json()["success"]
                async with factory() as db:
                    assert len((await db.scalars(select(Visit))).all()) == 0
        finally:
            await engine.dispose()

    asyncio.run(scenario())


# ---------------------------------------------------------------- 系统运维


async def _user_id(factory, username: str) -> str:
    async with factory() as db:
        u = await db.scalar(select(User).where(User.username == username))
        return u.id


def test_ops_endpoints_sources_and_audit(tmp_path, monkeypatch):
    """源健康聚合取最差代表行；全局停用同步所有用户；写操作落审计。"""
    from app.modules.ingestion.models import Source

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'ops.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        app = _make_app(monkeypatch, factory)
        try:
            async with httpx.AsyncClient(**await _client_options(app)) as client:
                await _register(client, "rootops")
                admin_id = await _user_id(factory, "rootops")
                async with factory() as db:
                    u = await db.scalar(select(User).where(User.id == admin_id))
                    u.role = "admin"
                    db.add_all([
                        Source(id=f"{admin_id}:cls", user_id=admin_id, type="cls",
                               name="财联社", sort=0, fail_count=2, last_error="boom", last_ok=111),
                        Source(id="other:cls", user_id="other", type="cls",
                               name="财联社", sort=0, fail_count=0, last_ok=222),
                    ])
                    await db.commit()

                stats = (await client.get("/api/admin/ops/stats")).json()["data"]
                assert stats["user_count"] == 1
                assert stats["collecting_sources"] == 0
                assert stats["sse_clients"] == 1

                srcs = (await client.get("/api/admin/ops/sources")).json()["data"]
                assert len(srcs) == 1
                cls = srcs[0]
                assert cls["key"] == "cls" and cls["users"] == 2
                assert cls["fail_count"] == 2 and cls["last_error"] == "boom"
                assert cls["last_ok"] == 222 and cls["status"] == "retrying"

                tasks = (await client.get("/api/admin/ops/tasks")).json()["data"]
                assert any(t["name"] == "news-retention" for t in tasks)

                # 全局停用：两行都关，审计落一条
                off = await client.put("/api/admin/ops/sources/cls/enabled", json={"enabled": False})
                assert off.json()["data"]["users"] == 2
                async with factory() as db:
                    rows = (await db.execute(select(Source))).scalars().all()
                    assert all(not r.enabled for r in rows)

                audit = (await client.get("/api/admin/audit")).json()["data"]
                assert audit[0]["action"] == "source_enabled"
                assert audit[0]["admin_name"] == "rootops"
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_runtime_params_clamp_and_hot_apply(tmp_path, monkeypatch):
    """参数保存夹紧越界值，写回 settings 后 load 以 DB 为准。"""

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'params.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        monkeypatch.setattr(settings, "retention_days", 45)
        monkeypatch.setattr(settings, "page_size", 60)
        try:
            async with factory() as db:
                base = await runtime.load_params(db)
                assert base["retention_days"] == 45
                saved = await runtime.save_params(db, {"retention_days": 999999})
                assert saved["retention_days"] == 3650
            assert settings.retention_days == 3650  # 热生效
            async with factory() as db:
                again = await runtime.load_params(db)
                assert again["retention_days"] == 3650
                assert again["page_size"] == 60  # 未动的字段仍跟 env
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_admin_sessions_and_locks(tmp_path, monkeypatch):
    """会话按用户汇总、可整户撤销；锁定记录可查可解，均落审计。"""
    from app.modules.security.models import SecurityRecord

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'sess.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        app = _make_app(monkeypatch, factory)
        try:
            async with httpx.AsyncClient(**await _client_options(app)) as client:
                await _register(client, "rootsl")
                admin_id = await _user_id(factory, "rootsl")
                await _register(client, "member-sl")
                member_id = await _user_id(factory, "member-sl")
                async with factory() as db:
                    u = await db.scalar(select(User).where(User.id == admin_id))
                    u.role = "admin"
                    db.add(SecurityRecord(id="r1", kind="login_fail", ip="9.9.9.9",
                                          username="member-sl", count=3,
                                          locked_until=int(time.time()) + 600))
                    await db.commit()

                # member 注册顶掉了管理员 cookie，重新登录回 admin
                await client.post("/api/auth/login", json={"username": "rootsl", "password": "fixture-only"})
                sessions = (await client.get("/api/admin/sessions")).json()["data"]
                by_user = {s["user_id"]: s for s in sessions}
                assert by_user[member_id]["sessions"] >= 1
                assert by_user[member_id]["username"] == "member-sl"

                await client.delete(f"/api/admin/sessions/{member_id}")
                after = (await client.get("/api/admin/sessions")).json()["data"]
                assert all(s["user_id"] != member_id for s in after)

                locks = (await client.get("/api/admin/security/locks")).json()["data"]
                assert len(locks) == 1 and locks[0]["kind"] == "login_fail"
                await client.post("/api/admin/security/locks/r1/unlock")
                assert (await client.get("/api/admin/security/locks")).json()["data"] == []

                actions = [a["action"] for a in (await client.get("/api/admin/audit")).json()["data"]]
                assert "sessions_revoke" in actions and "unlock" in actions
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_push_log_writer_records_result(tmp_path):
    """on_result 回调把投递结果落进 push_logs。"""
    from app.modules.notification import push_log
    from app.modules.notification.models import PushLog

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'push.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        try:
            writer = push_log.make_writer(factory)
            writer({"id": "n1", "source": "cls", "title": "某条快讯"}, False, "code=19021 sign fail")
            await asyncio.sleep(0.1)  # 等落库任务跑完
            async with factory() as db:
                rows = (await db.execute(select(PushLog))).scalars().all()
            assert len(rows) == 1
            assert rows[0].status == "fail" and "19021" in rows[0].reason
            assert rows[0].source_key == "cls" and rows[0].headline == "某条快讯"
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_ops_refresh_pushes_and_params_endpoints(tmp_path, monkeypatch):
    """重采触发 manager.sync；推送流水接口回读落库行；参数端点级夹紧、空补丁拒绝、审计齐全。"""
    from app.modules.notification.models import PushLog

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'ops2.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        app = _make_app(monkeypatch, factory)
        monkeypatch.setattr(settings, "retention_days", 45)
        monkeypatch.setattr(settings, "keepalive", 20.0)
        try:
            async with httpx.AsyncClient(**await _client_options(app)) as client:
                await _register(client, "root-ep")
                admin_id = await _user_id(factory, "root-ep")
                async with factory() as db:
                    u = await db.scalar(select(User).where(User.id == admin_id))
                    u.role = "admin"
                    db.add(PushLog(created_at=int(time.time()), source_key="cls",
                                   status="fail", reason="code=19021 sign fail", headline="测试快讯"))
                    await db.commit()

                refreshed = (await client.post("/api/admin/ops/sources/cls/refresh")).json()
                assert refreshed["success"], refreshed
                app.state.manager.sync.assert_awaited_once_with("cls")

                pushes = (await client.get("/api/admin/ops/pushes")).json()["data"]
                assert len(pushes) == 1
                assert pushes[0]["status"] == "fail" and "19021" in pushes[0]["reason"]

                got = (await client.get("/api/admin/settings/params")).json()["data"]
                assert set(got) == {"retention_days", "visits_retention_days", "page_size", "keepalive"}
                assert got["retention_days"] == 45  # 未保存过时回落到 env 默认

                upd = await client.put(
                    "/api/admin/settings/params", json={"retention_days": 1, "page_size": 99999}
                )
                data = upd.json()["data"]
                assert data["retention_days"] == 7 and data["page_size"] == 500
                assert settings.retention_days == 7  # 热生效

                empty = (await client.put("/api/admin/settings/params", json={})).json()
                assert empty["success"] is False and "没有需要保存" in empty["alertMsg"]

                actions = [a["action"] for a in (await client.get("/api/admin/audit")).json()["data"]]
                assert "source_refresh" in actions and "params" in actions
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_scoped_user_can_list_permissions(tmp_path, monkeypatch):
    """users:manage 权限键可读取权限注册表（与用户列表接口口径一致）；admin-only 接口仍 300。"""

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'scoped-perm.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        app = _make_app(monkeypatch, factory)
        options = dict(transport=httpx.ASGITransport(app=app), base_url="https://test")
        try:
            async with httpx.AsyncClient(**options) as admin, httpx.AsyncClient(**options) as member:
                await _register(admin, "root-sp")
                async with factory() as db:
                    u = await db.scalar(select(User).where(User.username == "root-sp"))
                    u.role = "admin"
                    await db.commit()
                await _register(member, "helper-sp")
                async with factory() as db:
                    h = await db.scalar(select(User).where(User.username == "helper-sp"))
                    h.permissions = '["users:manage"]'
                    await db.commit()
                await _login(member, "helper-sp")

                body = (await member.get("/api/admin/permissions")).json()
                assert body["success"] and any(i["key"] == "visits:view" for i in body["data"])
                # 未授予 admin-only 的运维统计仍拒绝
                denied = (await member.get("/api/admin/ops/stats")).json()
                assert denied["success"] is False and denied["statusCode"] == 300
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_feishu_targets_inherit_rules_or_use_own_sources(tmp_path, monkeypatch):
    from app.modules.notification.targets import FeishuTargets

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'targets.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        base_url = "https://open.feishu.cn/open-apis/bot/v2/hook/"
        monkeypatch.setattr(settings, "feishu_webhook", base_url + "legacy-credential")
        monkeypatch.setattr(settings, "feishu_secret", "legacy-secret")
        monkeypatch.setattr(settings, "feishu_sources", "cls")
        monkeypatch.setattr(settings, "feishu_all_sources", "cls")
        monkeypatch.setattr(settings, "feishu_only_important", True)
        delivered = asyncio.Queue()

        async def post(request):
            return httpx.Response(200, json={"code": 0})

        def writer(name):
            return lambda item, ok, error: delivered.put_nowait((name, item["source"], ok))

        try:
            async with factory() as db:
                await runtime.save_feishu(db, {"target": {
                    "id": "review", "name": "复盘群", "enabled": True, "inherit": False,
                    "webhook": base_url + "review-credential", "sources": "jin10",
                    "only_important": False, "all_sources": "",
                }})
            async with factory() as db:
                config = await runtime.load_feishu(db)
                view = runtime.masked_view(config)
                assert [target["id"] for target in view["targets"]] == ["legacy", "review"]
                assert view["targets"][0]["has_secret"]
                assert "legacy-credential" not in str(view)
                assert "review-credential" not in str(view)
                assert "legacy-secret" not in str(view)

                async with httpx.AsyncClient(transport=httpx.MockTransport(post)) as client:
                    notifier = FeishuTargets(client, writer)
                    try:
                        runtime.apply_to_notifier(notifier, config)
                        notifier.publish([{"source": key} for key in ("cls", "jin10", "wscn")])
                        results = [await asyncio.wait_for(delivered.get(), timeout=2) for _ in range(2)]
                        assert set(results) == {("原有飞书群", "cls", True), ("复盘群", "jin10", True)}
                        assert delivered.empty()

                        updated = await runtime.save_feishu(db, {"sources": "wscn", "only_important": False})
                        runtime.apply_to_notifier(notifier, updated)
                        notifier.publish([{"source": key} for key in ("cls", "jin10", "wscn")])
                        results = [await asyncio.wait_for(delivered.get(), timeout=2) for _ in range(2)]
                        assert set(results) == {("原有飞书群", "wscn", True), ("复盘群", "jin10", True)}
                        assert delivered.empty()
                    finally:
                        await notifier.stop()
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_ops_groups_legacy_and_current_rss_keys_for_the_same_url(tmp_path, monkeypatch):
    from app.modules.ingestion.models import Source
    from app.modules.ingestion.scheduler import _record_health

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'rss-ops.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        app = _make_app(monkeypatch, factory)
        try:
            async with httpx.AsyncClient(**await _client_options(app)) as client:
                await _register(client, "rss-ops")
                admin_id = await _user_id(factory, "rss-ops")
                config = json.dumps({"url": "https://example.org/rss"})
                async with factory() as db:
                    user = await db.get(User, admin_id)
                    user.role = "admin"
                    db.add_all([
                        Source(id="abc123", user_id=admin_id, name="订阅源", type="rss",
                               config=config, enabled=False, fail_count=9, last_error="旧错误"),
                        Source(id=f"{admin_id}:rss:abc123", user_id=admin_id, name="订阅源", type="rss",
                               config=config, enabled=True),
                        Source(id="other:rss:abc123", user_id="other", name="订阅源", type="rss",
                               config=config, enabled=True),
                    ])
                    await db.commit()

                rows = (await client.get("/api/admin/ops/sources")).json()["data"]
                assert len(rows) == 1
                assert rows[0]["key"] == "rss:abc123"
                assert rows[0]["users"] == rows[0]["enabled"] == 2
                assert rows[0]["status"] == "idle"
                assert rows[0]["fail_count"] == 0

                await _record_health(factory, "rss:abc123", ok=True)
                rows = (await client.get("/api/admin/ops/sources")).json()["data"]
                assert rows[0]["status"] == "ok"
                assert rows[0]["last_ok"] > 0

                assert (await client.post("/api/admin/ops/sources/rss:abc123/refresh")).json()["success"]
                app.state.manager.sync.assert_awaited_once_with("rss:abc123")
                assert (await client.put("/api/admin/ops/sources/rss:abc123/enabled", json={"enabled": False})).json()["success"]
                async with factory() as db:
                    assert all(not row.enabled for row in (await db.scalars(select(Source))).all())
        finally:
            await engine.dispose()

    asyncio.run(scenario())
