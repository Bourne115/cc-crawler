# 使用官方Python 3.11运行时作为基础镜像
FROM python:3.11-slim

# 设置环境变量
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# 安装系统依赖
RUN apt-get update && apt-get install -y \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 安装Poetry
RUN pip install poetry

# 设置工作目录
WORKDIR /app

# 复制Poetry配置文件
COPY pyproject.toml poetry.lock* ./

# 配置Poetry
RUN poetry config virtualenvs.create false

# 安装Python依赖
RUN poetry install --only=main --no-interaction --no-ansi

# 复制应用代码
COPY . .

# 创建必要的目录
RUN mkdir -p logs data/raw data/processed

# 设置权限
RUN chmod +x scripts/*.py 2>/dev/null || true

# 暴露端口
EXPOSE 8000 8001

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python -c "from core.monitoring.performance_monitor import performance_monitor; print('healthy')" || exit 1

# 默认命令
CMD ["python", "main.py", "test"] 