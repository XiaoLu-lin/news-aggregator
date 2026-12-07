# 多源财经快讯聚合 · 后端镜像
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 国内服务器拉取依赖慢时可覆盖：
#   docker compose build --build-arg PIP_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple
ARG PIP_INDEX=https://pypi.org/simple

# 依赖先单独装，命中镜像层缓存。
#
# 版本由 uv.lock 锁定：原来这里是一串手写的 "xxx>=..." 范围，
# 同一份 Dockerfile 隔一个月构建可能装到不同版本，出了问题也无法复现。
# uv 只在这一层用来把锁文件导出成 requirements，装完就卸掉，不进最终镜像。
#
# quickjs 是 C 扩展，slim 镜像里没有编译器，装完再把工具链卸掉。
COPY pyproject.toml uv.lock ./

RUN apt-get update && \
    apt-get install -y --no-install-recommends build-essential && \
    pip install --upgrade pip -i "$PIP_INDEX" && \
    pip install -i "$PIP_INDEX" uv && \
    uv export --frozen --no-dev --no-emit-project -o /tmp/requirements.txt && \
    pip install -i "$PIP_INDEX" -r /tmp/requirements.txt && \
    pip uninstall -y uv && \
    apt-get purge -y --auto-remove build-essential && \
    rm -rf /var/lib/apt/lists/* /tmp/requirements.txt

COPY app ./app

RUN mkdir -p /app/data

EXPOSE 8000

# 必须单 worker：多 worker 会让每个进程各起一套采集协程，重复请求源站且状态分裂
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
