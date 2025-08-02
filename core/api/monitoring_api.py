"""
监控和管理API接口
提供系统监控、性能分析、健康检查等API
"""

from typing import Dict, List, Any, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from core.monitoring.performance_monitor import performance_monitor
from core.optimization.cache_manager import cache_manager
from core.optimization.query_optimizer import query_optimizer
from core.testing.system_tester import system_tester
from core.monitoring.logger import get_logger

logger = get_logger()

# 创建API路由器
monitoring_router = APIRouter(prefix="/api/v1/monitoring", tags=["系统监控"])


# Pydantic模型定义
class HealthCheckResponse(BaseModel):
    """健康检查响应模型"""
    overall_health: Dict[str, Any]
    system: Dict[str, Any]
    database: Dict[str, Any]
    application: Dict[str, Any]
    timestamp: str


class PerformanceMetricsResponse(BaseModel):
    """性能指标响应模型"""
    cpu: Dict[str, Any]
    memory: Dict[str, Any]
    disk: Dict[str, Any]
    network: Dict[str, Any]
    timestamp: str


class CacheStatsResponse(BaseModel):
    """缓存统计响应模型"""
    hit_rate: float
    total_hits: int
    total_misses: int
    total_requests: int
    memory_cache: Dict[str, Any]
    redis_available: bool


class TestResultResponse(BaseModel):
    """测试结果响应模型"""
    total_tests: int
    status_summary: Dict[str, int]
    success_rate: float
    last_test_time: str
    test_details: List[Dict[str, Any]]


# API端点实现
@monitoring_router.get("/health", response_model=HealthCheckResponse)
async def get_health_status():
    """获取系统健康状态"""
    try:
        health_report = performance_monitor.get_health_report()
        return HealthCheckResponse(**health_report)
        
    except Exception as e:
        logger.error(f"获取健康状态失败: {str(e)}")
        raise HTTPException(status_code=500, detail="健康检查失败")


@monitoring_router.get("/metrics/system", response_model=PerformanceMetricsResponse)
async def get_system_metrics():
    """获取系统性能指标"""
    try:
        metrics = performance_monitor.get_system_metrics()
        metrics["timestamp"] = datetime.now(timezone.utc).isoformat()
        return PerformanceMetricsResponse(**metrics)
        
    except Exception as e:
        logger.error(f"获取系统指标失败: {str(e)}")
        raise HTTPException(status_code=500, detail="系统指标获取失败")


@monitoring_router.get("/metrics/database")
async def get_database_metrics():
    """获取数据库性能指标"""
    try:
        metrics = performance_monitor.get_database_metrics()
        return metrics
        
    except Exception as e:
        logger.error(f"获取数据库指标失败: {str(e)}")
        raise HTTPException(status_code=500, detail="数据库指标获取失败")


@monitoring_router.get("/cache/stats", response_model=CacheStatsResponse)
async def get_cache_stats():
    """获取缓存统计信息"""
    try:
        stats = cache_manager.get_stats()
        return CacheStatsResponse(**stats)
        
    except Exception as e:
        logger.error(f"获取缓存统计失败: {str(e)}")
        raise HTTPException(status_code=500, detail="缓存统计获取失败")


@monitoring_router.post("/cache/clear")
async def clear_cache():
    """清空缓存"""
    try:
        cache_manager.clear_all()
        return {"message": "缓存已清空", "timestamp": datetime.now(timezone.utc).isoformat()}
        
    except Exception as e:
        logger.error(f"清空缓存失败: {str(e)}")
        raise HTTPException(status_code=500, detail="缓存清空失败")


@monitoring_router.get("/query/stats")
async def get_query_stats():
    """获取查询统计信息"""
    try:
        stats = query_optimizer.get_query_stats()
        return stats
        
    except Exception as e:
        logger.error(f"获取查询统计失败: {str(e)}")
        raise HTTPException(status_code=500, detail="查询统计获取失败")


@monitoring_router.get("/query/slow-queries")
async def get_slow_queries(
    threshold_ms: Optional[float] = Query(None, description="慢查询阈值(毫秒)")
):
    """获取慢查询列表"""
    try:
        slow_queries = query_optimizer.get_slow_queries(threshold_ms)
        
        # 转换为可序列化格式
        serializable_queries = []
        for query in slow_queries:
            serializable_queries.append({
                "sql": query.query_sql[:200] + "..." if len(query.query_sql) > 200 else query.query_sql,
                "execution_time_ms": query.execution_time_ms,
                "result_count": query.result_count,
                "timestamp": query.timestamp.isoformat(),
                "suggestions": query.optimization_suggestions or []
            })
        
        return {"slow_queries": serializable_queries}
        
    except Exception as e:
        logger.error(f"获取慢查询失败: {str(e)}")
        raise HTTPException(status_code=500, detail="慢查询获取失败")


@monitoring_router.get("/query/optimization-report")
async def get_optimization_report():
    """获取查询优化报告"""
    try:
        report = query_optimizer.get_optimization_report()
        return report
        
    except Exception as e:
        logger.error(f"获取优化报告失败: {str(e)}")
        raise HTTPException(status_code=500, detail="优化报告获取失败")


@monitoring_router.post("/query/optimize")
async def optimize_queries():
    """应用查询优化"""
    try:
        optimizations = query_optimizer.optimize_common_queries()
        return {
            "message": "查询优化完成",
            "optimizations_applied": optimizations,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"查询优化失败: {str(e)}")
        raise HTTPException(status_code=500, detail="查询优化失败")


@monitoring_router.post("/tests/health-check")
async def run_health_checks():
    """运行系统健康检查"""
    try:
        results = system_tester.run_health_checks()
        
        # 转换为可序列化格式
        serializable_results = []
        for result in results:
            serializable_results.append({
                "test_name": result.test_name,
                "status": result.status,
                "duration_ms": result.duration_ms,
                "details": result.details,
                "timestamp": result.timestamp.isoformat(),
                "error_message": result.error_message
            })
        
        return {"test_results": serializable_results}
        
    except Exception as e:
        logger.error(f"健康检查测试失败: {str(e)}")
        raise HTTPException(status_code=500, detail="健康检查测试失败")


@monitoring_router.post("/tests/stress-test")
async def run_stress_test(
    duration_seconds: int = Query(60, ge=10, le=300, description="测试持续时间(秒)"),
    max_concurrent: int = Query(10, ge=1, le=50, description="最大并发数")
):
    """运行压力测试"""
    try:
        results = system_tester.run_stress_test(duration_seconds, max_concurrent)
        return results
        
    except Exception as e:
        logger.error(f"压力测试失败: {str(e)}")
        raise HTTPException(status_code=500, detail="压力测试失败")


@monitoring_router.post("/tests/benchmark")
async def run_benchmark_tests():
    """运行基准测试"""
    try:
        benchmarks = system_tester.run_benchmark_tests()
        
        # 转换为可序列化格式
        serializable_benchmarks = []
        for benchmark in benchmarks:
            serializable_benchmarks.append({
                "operation": benchmark.operation,
                "avg_time_ms": benchmark.avg_time_ms,
                "min_time_ms": benchmark.min_time_ms,
                "max_time_ms": benchmark.max_time_ms,
                "p95_time_ms": benchmark.p95_time_ms,
                "success_rate": benchmark.success_rate,
                "throughput_ops_per_sec": benchmark.throughput_ops_per_sec,
                "total_operations": benchmark.total_operations
            })
        
        return {"benchmarks": serializable_benchmarks}
        
    except Exception as e:
        logger.error(f"基准测试失败: {str(e)}")
        raise HTTPException(status_code=500, detail="基准测试失败")


@monitoring_router.get("/tests/report", response_model=TestResultResponse)
async def get_test_report():
    """获取测试报告"""
    try:
        report = system_tester.get_test_report()
        return TestResultResponse(**report)
        
    except Exception as e:
        logger.error(f"获取测试报告失败: {str(e)}")
        raise HTTPException(status_code=500, detail="测试报告获取失败")


@monitoring_router.get("/logs/recent")
async def get_recent_logs(
    level: str = Query("INFO", regex="^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$", description="日志级别"),
    lines: int = Query(100, ge=1, le=1000, description="返回行数")
):
    """获取最近的日志"""
    try:
        # 这里简化实现，实际应该读取日志文件
        return {
            "message": "日志查看功能暂未实现",
            "level": level,
            "lines": lines,
            "logs": []
        }
        
    except Exception as e:
        logger.error(f"获取日志失败: {str(e)}")
        raise HTTPException(status_code=500, detail="日志获取失败")


@monitoring_router.get("/status/overview")
async def get_system_overview():
    """获取系统概览"""
    try:
        # 获取各模块状态
        health_report = performance_monitor.get_health_report()
        cache_stats = cache_manager.get_stats()
        query_stats = query_optimizer.get_query_stats()
        
        overview = {
            "system_health": {
                "status": health_report.get("overall_health", {}).get("status", "unknown"),
                "score": health_report.get("overall_health", {}).get("score", 0),
                "issues": health_report.get("overall_health", {}).get("issues", [])
            },
            "performance": {
                "cpu_usage": health_report.get("system", {}).get("cpu", {}).get("usage_percent", 0),
                "memory_usage": health_report.get("system", {}).get("memory", {}).get("usage_percent", 0),
                "disk_usage": health_report.get("system", {}).get("disk", {}).get("usage_percent", 0)
            },
            "cache": {
                "hit_rate": cache_stats.get("hit_rate", 0),
                "total_requests": cache_stats.get("total_requests", 0)
            },
            "database": {
                "healthy": health_report.get("database", {}).get("healthy", False),
                "connection_time_ms": health_report.get("database", {}).get("connection_time_ms", 0)
            },
            "queries": {
                "total_queries": query_stats.get("total_queries", 0),
                "slow_queries": query_stats.get("slow_queries", 0),
                "avg_execution_time_ms": query_stats.get("avg_execution_time_ms", 0)
            },
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
        return overview
        
    except Exception as e:
        logger.error(f"获取系统概览失败: {str(e)}")
        raise HTTPException(status_code=500, detail="系统概览获取失败") 