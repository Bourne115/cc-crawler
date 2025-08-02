#!/bin/bash

set -e

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 日志函数
log_info() {
    echo -e "${BLUE}ℹ️  $1${NC}"
}

log_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

log_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

log_error() {
    echo -e "${RED}❌ $1${NC}"
}

# 显示帮助信息
show_help() {
    echo "🐳 CC-Crawler Docker 管理脚本"
    echo ""
    echo "用法: $0 <命令> [选项]"
    echo ""
    echo "命令:"
    echo "  up          启动所有服务"
    echo "  down        停止所有服务"
    echo "  restart     重启所有服务"
    echo "  logs        查看日志"
    echo "  status      查看服务状态"
    echo "  init        初始化数据库"
    echo "  test        运行系统测试"
    echo "  shell       进入应用容器"
    echo "  clean       清理未使用的资源"
    echo "  rebuild     重新构建并启动"
    echo ""
    echo "选项:"
    echo "  --dev       开发模式 (包含代码热重载)"
    echo "  --prod      生产模式"
    echo "  --api       启动API服务"
    echo ""
    echo "例子:"
    echo "  $0 up --dev"
    echo "  $0 logs app"
    echo "  $0 test"
    echo "  $0 shell"
}

# 检查Docker和Docker Compose
check_docker() {
    if ! command -v docker &> /dev/null; then
        log_error "Docker 未安装，请先安装 Docker"
        exit 1
    fi

    # 检查新版本的 docker compose 或旧版本的 docker-compose
    if docker compose version &> /dev/null; then
        DOCKER_COMPOSE_CMD="docker compose"
        log_info "使用 Docker Compose 插件"
    elif command -v docker-compose &> /dev/null; then
        DOCKER_COMPOSE_CMD="docker-compose"
        log_info "使用传统 docker-compose 命令"
    else
        log_error "Docker Compose 未安装，请先安装 Docker Compose"
        exit 1
    fi
}

# 启动服务
start_services() {
    local mode=$1
    local compose_file="docker-compose.yml"
    local env_file="docker.env"
    
    log_info "启动 CC-Crawler 服务..."
    
    # 检查环境文件
    if [ ! -f "$env_file" ]; then
        log_warning "环境文件 $env_file 不存在，使用默认配置"
        env_file=""
    fi
    
    # 构建参数
    local compose_args=""
    if [ -n "$env_file" ]; then
        compose_args="--env-file $env_file"
    fi
    
    if [ "$mode" == "dev" ]; then
        log_info "使用开发模式启动"
    elif [ "$mode" == "prod" ]; then
        log_info "使用生产模式启动" 
    fi
    
    # 启动基础服务
    $DOCKER_COMPOSE_CMD $compose_args up -d postgres redis
    
    log_info "等待数据库启动..."
    sleep 15
    
    # 启动应用服务
    $DOCKER_COMPOSE_CMD $compose_args up -d app
    
    if [ "$2" == "api" ]; then
        log_info "启动API服务..."
        $DOCKER_COMPOSE_CMD $compose_args --profile api up -d api
    fi
    
    log_success "服务启动完成"
    show_status
}

# 停止服务
stop_services() {
    log_info "停止 CC-Crawler 服务..."
    $DOCKER_COMPOSE_CMD --env-file docker.env down 2>/dev/null || $DOCKER_COMPOSE_CMD down
    log_success "服务已停止"
}

# 重启服务
restart_services() {
    log_info "重启 CC-Crawler 服务..."
    stop_services
    sleep 2
    start_services $1 $2
}

# 查看日志
show_logs() {
    local service=$1
    local env_file="docker.env"
    
    if [ ! -f "$env_file" ]; then
        env_file=""
    fi
    
    if [ -z "$service" ]; then
        if [ -n "$env_file" ]; then
            $DOCKER_COMPOSE_CMD --env-file $env_file logs -f
        else
            $DOCKER_COMPOSE_CMD logs -f
        fi
    else
        if [ -n "$env_file" ]; then
            $DOCKER_COMPOSE_CMD --env-file $env_file logs -f $service
        else
            $DOCKER_COMPOSE_CMD logs -f $service
        fi
    fi
}

# 查看状态
show_status() {
    log_info "服务状态:"
    $DOCKER_COMPOSE_CMD --env-file docker.env ps 2>/dev/null || $DOCKER_COMPOSE_CMD ps
    
    echo ""
    log_info "容器健康状态:"
    docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}" | grep cc_crawler || echo "没有运行的容器"
    
    echo ""
    log_info "访问地址:"
    echo "  📊 应用监控: http://localhost:8001"
    echo "  🚀 API服务: http://localhost:8080 (如果启用)"
    echo "  🐘 PostgreSQL: localhost:5432"
    echo "  🔴 Redis: localhost:6379"
}

# 初始化数据库
init_database() {
    log_info "初始化数据库..."
    
    # 确保数据库服务运行
    $DOCKER_COMPOSE_CMD --env-file docker.env up -d postgres 2>/dev/null || $DOCKER_COMPOSE_CMD up -d postgres
    sleep 15
    
    # 运行数据库初始化
    $DOCKER_COMPOSE_CMD --env-file docker.env exec app python -c "
from core.database.connection import init_all_connections
from core.database.models import create_tables
from core.config.settings import get_settings
from sqlalchemy import create_engine
settings = get_settings()
engine = create_engine(settings.database.url)
create_tables(engine)
print('✅ 数据库表创建成功')
" 2>/dev/null || $DOCKER_COMPOSE_CMD exec app python -c "
from core.database.connection import init_all_connections
from core.database.models import create_tables
from core.config.settings import get_settings
from sqlalchemy import create_engine
settings = get_settings()
engine = create_engine(settings.database.url)
create_tables(engine)
print('✅ 数据库表创建成功')
"
    
    log_success "数据库初始化完成"
}

# 运行测试
run_tests() {
    log_info "运行系统测试..."
    
    # 确保所有服务运行
    $DOCKER_COMPOSE_CMD --env-file docker.env up -d postgres redis app 2>/dev/null || $DOCKER_COMPOSE_CMD up -d postgres redis app
    sleep 20
    
    # 运行测试
    $DOCKER_COMPOSE_CMD --env-file docker.env exec app python main.py test 2>/dev/null || $DOCKER_COMPOSE_CMD exec app python main.py test
    
    log_success "测试完成"
}

# 进入应用容器
enter_shell() {
    log_info "进入应用容器..."
    $DOCKER_COMPOSE_CMD --env-file docker.env exec app bash 2>/dev/null || $DOCKER_COMPOSE_CMD exec app bash
}

# 清理资源
clean_resources() {
    log_info "清理Docker资源..."
    
    # 停止并删除容器
    $DOCKER_COMPOSE_CMD --env-file docker.env down --remove-orphans 2>/dev/null || $DOCKER_COMPOSE_CMD down --remove-orphans
    
    # 清理未使用的镜像
    docker image prune -f
    
    # 清理未使用的网络
    docker network prune -f
    
    log_success "清理完成"
}

# 重新构建
rebuild_services() {
    log_info "重新构建服务..."
    
    # 停止服务
    stop_services
    
    # 删除应用镜像
    $DOCKER_COMPOSE_CMD --env-file docker.env build --no-cache app 2>/dev/null || $DOCKER_COMPOSE_CMD build --no-cache app
    
    # 重新启动
    start_services $1 $2
    
    log_success "重新构建完成"
}

# 主函数
main() {
    check_docker
    
    case $1 in
        up)
            start_services $2 $3
            ;;
        down)
            stop_services
            ;;
        restart)
            restart_services $2 $3
            ;;
        logs)
            show_logs $2
            ;;
        status)
            show_status
            ;;
        init)
            init_database
            ;;
        test)
            run_tests
            ;;
        shell)
            enter_shell
            ;;
        clean)
            clean_resources
            ;;
        rebuild)
            rebuild_services $2 $3
            ;;
        help|--help|-h)
            show_help
            ;;
        *)
            log_error "未知命令: $1"
            show_help
            exit 1
            ;;
    esac
}

# 执行主函数
main "$@" 