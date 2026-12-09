"""应用配置：全部通过环境变量覆盖，前缀 NEWS_。"""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """应用配置。

    Attributes:
        host: 监听地址，容器内用 0.0.0.0。
        port: 监听端口。
        db_url: SQLAlchemy 异步连接串。
        keepalive: SSE 心跳间隔（秒）。
        page_size: 单次查询返回条数上限。
        retention_days: 历史保留天数。
        cors_origins: 允许跨域的前端地址，逗号分隔。
    """

    model_config = SettingsConfigDict(env_prefix="NEWS_", env_file=".env", extra="ignore")

    host: str = "0.0.0.0"
    port: int = 8000
    db_url: str = "sqlite+aiosqlite:///./data/news.db"
    keepalive: float = 20.0
    page_size: int = 60
    retention_days: int = 45
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"


settings = Settings()
