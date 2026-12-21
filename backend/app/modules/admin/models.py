"""Admin 域的表：系统配置 KV 与访问流水。

users 表的 role/permissions 列仍归 auth 域模型，补列迁移在 schema.py。
"""
from __future__ import annotations

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ...infra.database import Base


class AppSetting(Base):
    """运行期可改的系统配置，一行一个配置域，value 存 JSON 文本。"""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="{}")
    updated_at: Mapped[int] = mapped_column(Integer, default=0)


class Visit(Base):
    """一次页面浏览流水。UV 按 visitor_key 去重，日界用 visit_date。"""

    __tablename__ = "visits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Unix 秒，遵循项目内时间戳用整数秒的约定
    created_at: Mapped[int] = mapped_column(Integer, index=True)
    # YYYY-MM-DD，按北京时间计算，避免读回时区丢失
    visit_date: Mapped[str] = mapped_column(String(10))
    # 登录用户 u:{user_id}，游客 a:{前端匿名 id}
    visitor_key: Mapped[str] = mapped_column(String(64))
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    path: Mapped[str] = mapped_column(String(200))
    device_type: Mapped[str] = mapped_column(String(16), default="")
    browser: Mapped[str] = mapped_column(String(32), default="")
    os: Mapped[str] = mapped_column(String(32), default="")
    # 来源归类：direct / internal / external
    referrer_class: Mapped[str] = mapped_column(String(16), default="direct")
    # 不落明文 IP，仅用于同 IP 关联分析
    ip_hash: Mapped[str] = mapped_column(String(16), default="")


Index("ix_visits_date_visitor", Visit.visit_date, Visit.visitor_key)
Index("ix_visits_visitor", Visit.visitor_key)


class AdminAudit(Base):
    """管理操作流水：谁在什么时候改了什么，只增不改。"""

    __tablename__ = "admin_audit"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[int] = mapped_column(Integer, index=True)
    admin_id: Mapped[str] = mapped_column(String(36))
    admin_name: Mapped[str] = mapped_column(String(32), default="")
    # 动作标识：role / permissions / feishu / params / sessions / unlock / source ...
    action: Mapped[str] = mapped_column(String(32))
    detail: Mapped[str] = mapped_column(String(300), default="")


__all__ = ["AppSetting", "Visit", "AdminAudit"]
