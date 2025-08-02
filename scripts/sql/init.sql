-- 数据库初始化脚本
-- 设置数据库编码和时区
SET timezone = 'UTC';
SET client_encoding = 'UTF8';

-- 创建扩展
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";

-- 设置连接限制
ALTER DATABASE cc_crawler SET max_connections = 200;

-- 创建索引优化
-- 这些索引会在应用启动时由SQLAlchemy创建，这里只是预设置

-- 性能优化设置
ALTER DATABASE cc_crawler SET shared_preload_libraries = 'pg_stat_statements';
ALTER DATABASE cc_crawler SET log_statement = 'mod';
ALTER DATABASE cc_crawler SET log_min_duration_statement = 1000;

-- 用户权限设置
GRANT ALL PRIVILEGES ON DATABASE cc_crawler TO cc_user;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO cc_user;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO cc_user;

-- 默认权限设置
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO cc_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO cc_user;

-- 完成提示
\echo '✅ 数据库初始化完成'; 