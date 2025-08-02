#!/bin/bash

echo "🚀 竞彩爬虫系统启动脚本"
echo "========================"

# 确保Docker服务运行
echo "1. 检查Docker服务..."
if ! docker info >/dev/null 2>&1; then
    echo "❌ Docker未运行，请启动Docker"
    exit 1
fi

# 启动数据库和Redis
echo "2. 启动基础服务..."
docker compose up -d postgres redis

# 等待服务就绪
echo "3. 等待服务启动..."
sleep 10

# 检查服务健康状态
echo "4. 检查服务状态..."
docker compose ps

# 设置环境变量并运行应用
echo "5. 启动爬虫应用..."
export DB_HOST=localhost
export DB_PORT=5432
export DB_NAME=cc_crawler
export DB_USER=cc_user
export DB_PASSWORD=cc_secure_password
export REDIS_HOST=localhost
export REDIS_PORT=6379
export REDIS_PASSWORD=redis_secure_password
export ENVIRONMENT=development
export DEBUG=true
export TARGET_LEAGUES='["EPL","LA_LIGA","BUNDESLIGA","SERIE_A","LIGUE_1"]'

# 爬虫网站开关
export BET365_ENABLED=false
export WILLIAMHILL_ENABLED=false
export PINNACLE_ENABLED=false
export LEISU_ENABLED=true

echo "✅ 环境变量设置完成"
echo "🎯 启动爬虫系统..."

# 运行应用
poetry run python main.py "$@" 