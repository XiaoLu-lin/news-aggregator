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
        secret_key: JWT 签名密钥，生产环境务必用 NEWS_SECRET_KEY 覆盖。
        token_expire_hours: 访问凭证有效时长（小时）。
        refresh_expire_days: 每次续期后可再次刷新的天数。
        feishu_webhook: 飞书群自定义机器人 webhook 地址，空串表示不推送。
        feishu_secret: 飞书机器人签名校验密钥，未开启签名校验时留空。
        feishu_sources: 允许推送的源键，逗号分隔；留空表示不限源。
        feishu_only_important: 是否只推送加红（important）条目。
        feishu_all_sources: 不受「仅加红」限制、全部条目都推的源键，逗号分隔。
        hithink_api_key: 同花顺金融数据 API Key，空串表示市场情绪抓取不可用。
        admin_username: 首次启动 seed 的管理员用户名。
        admin_password: 管理员初始密码；留空则随机生成并打印一次日志。
        visits_retention_days: 访问流水保留天数，0 表示不清理。
    """

    model_config = SettingsConfigDict(env_prefix="NEWS_", env_file=".env", extra="ignore")

    host: str = "0.0.0.0"
    port: int = 8000
    db_url: str = "sqlite+aiosqlite:///./data/news.db"
    keepalive: float = 20.0
    page_size: int = 60
    retention_days: int = 45
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # 仅用于本地开发；部署时务必用 NEWS_SECRET_KEY 覆盖（HS256 要求至少 32 字节）
    secret_key: str = "dev-only-secret-change-me-before-production-123456"
    token_expire_hours: int = 7 * 24
    refresh_expire_days: int = 30
    # 本地开发走 HTTP；部署到 HTTPS 后用 NEWS_COOKIE_SECURE=true 打开
    cookie_secure: bool = False
    # 飞书群机器人推送：webhook 留空即关闭；地址内含凭证，勿提交到仓库
    feishu_webhook: str = ""
    feishu_secret: str = ""
    # 只推东方财富、财联社、金十数据、同花顺、华尔街见闻的加红条目；
    # 其中财联社（cls）加红与不加红全部推送
    feishu_sources: str = "eastmoney,cls,jin10,ths,wscn"
    feishu_only_important: bool = True
    feishu_all_sources: str = "cls"
    # 同花顺金融数据 REST API（市场情绪数据源）；Key 由用户账号签发，勿提交明文
    hithink_api_key: str = ""
    # Admin 后台：首次启动没有任何管理员时用它 seed 一个账号。
    # 密码留空则随机生成并只在日志打印一次；已有管理员后这两个配置不再起作用。
    admin_username: str = "admin"
    admin_password: str = ""
    # 访问流水保留天数，清理任务每天执行一次
    visits_retention_days: int = 180


settings = Settings()
