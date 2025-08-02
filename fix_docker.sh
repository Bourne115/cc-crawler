#!/bin/bash

echo "🔧 修复Docker容器内的SQLAlchemy代码..."

# 等待容器启动
echo "等待服务启动..."
sleep 5

# 修复connection.py中的健康检查
echo "修复数据库健康检查代码..."
docker exec cc_crawler_app sed -i 's/session\.execute("SELECT 1")/session.execute(text("SELECT 1"))/g' /app/core/database/connection.py

# 添加text导入
echo "添加text导入..."
docker exec cc_crawler_app sed -i '6s/from sqlalchemy import create_engine, pool$/from sqlalchemy import create_engine, pool, text/' /app/core/database/connection.py

echo "✅ 修复完成！重启容器..."

# 重启应用容器
docker restart cc_crawler_app

echo "�� 修复完成！系统应该可以正常运行了！" 