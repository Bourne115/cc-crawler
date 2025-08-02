"""
性能监控模块
监控系统各组件的性能指标和健康状态
"""

import time
import psutil
import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, field
from threading import Lock
import statistics

from core.monitoring.logger import get_logger
from core.database.connection import get_db_session, db_manager
from core.config.settings import get_settings

settings = get_settings()
logger = get_logger()


@dataclass
class MetricPoint:
    """性能指标数据点"""
    timestamp: datetime
    value: float
    metric_name: str
    component: str
    labels: Dict[str, str] = field(default_factory=dict)


@dataclass
class PerformanceStats:
    """性能统计"""
    avg: float
    min: float
    max: float
    p50: float
    p95: float
    p99: float
    count: int
    period: str


class MetricsCollector:
    """指标收集器"""
    
    def __init__(self, max_points: int = 10000):
        self.metrics: Dict[str, List[MetricPoint]] = {}
        self.max_points = max_points
        self.lock = Lock()
        self.logger = get_logger()
    
    def record_metric(self, name: str, value: float, component: str = "system", 
                     labels: Dict[str, str] = None):
        """记录性能指标"""
        with self.lock:
            if name not in self.metrics:
                self.metrics[name] = []
            
            point = MetricPoint(
                timestamp=datetime.now(timezone.utc),
                value=value,
                metric_name=name,
                component=component,
                labels=labels or {}
            )
            
            self.metrics[name].append(point)
            
            # 保持数据点数量在限制内
            if len(self.metrics[name]) > self.max_points:
                self.metrics[name] = self.metrics[name][-self.max_points:]
    
    def get_stats(self, metric_name: str, period_minutes: int = 60) -> Optional[PerformanceStats]:
        """获取指标统计"""
        with self.lock:
            if metric_name not in self.metrics:
                return None
            
            cutoff_time = datetime.now(timezone.utc) - timedelta(minutes=period_minutes)
            recent_points = [
                p for p in self.metrics[metric_name] 
                if p.timestamp >= cutoff_time
            ]
            
            if not recent_points:
                return None
            
            values = [p.value for p in recent_points]
            values.sort()
            
            def percentile(data, p):
                if not data:
                    return 0
                index = (len(data) - 1) * p
                lower = int(index)
                upper = min(lower + 1, len(data) - 1)
                weight = index - lower
                return data[lower] * (1 - weight) + data[upper] * weight
            
            return PerformanceStats(
                avg=statistics.mean(values),
                min=min(values),
                max=max(values),
                p50=percentile(values, 0.5),
                p95=percentile(values, 0.95),
                p99=percentile(values, 0.99),
                count=len(values),
                period=f"{period_minutes}分钟"
            )
    
    def get_all_metrics(self) -> Dict[str, PerformanceStats]:
        """获取所有指标统计"""
        stats = {}
        for metric_name in self.metrics.keys():
            stat = self.get_stats(metric_name)
            if stat:
                stats[metric_name] = stat
        return stats


class SystemMonitor:
    """系统资源监控器"""
    
    def __init__(self):
        self.logger = get_logger()
        self.metrics_collector = MetricsCollector()
        self.monitoring = False
        
    def get_system_metrics(self) -> Dict[str, Any]:
        """获取系统资源指标"""
        try:
            # CPU使用率
            cpu_percent = psutil.cpu_percent(interval=1)
            
            # 内存使用
            memory = psutil.virtual_memory()
            
            # 磁盘使用
            disk = psutil.disk_usage('/')
            
            # 网络统计
            network = psutil.net_io_counters()
            
            metrics = {
                "cpu": {
                    "usage_percent": cpu_percent,
                    "count": psutil.cpu_count()
                },
                "memory": {
                    "total_gb": round(memory.total / (1024**3), 2),
                    "used_gb": round(memory.used / (1024**3), 2),
                    "available_gb": round(memory.available / (1024**3), 2),
                    "usage_percent": memory.percent
                },
                "disk": {
                    "total_gb": round(disk.total / (1024**3), 2),
                    "used_gb": round(disk.used / (1024**3), 2),
                    "free_gb": round(disk.free / (1024**3), 2),
                    "usage_percent": round((disk.used / disk.total) * 100, 2)
                },
                "network": {
                    "bytes_sent": network.bytes_sent,
                    "bytes_recv": network.bytes_recv,
                    "packets_sent": network.packets_sent,
                    "packets_recv": network.packets_recv
                }
            }
            
            # 记录关键指标
            self.metrics_collector.record_metric("cpu_usage", cpu_percent, "system")
            self.metrics_collector.record_metric("memory_usage", memory.percent, "system")
            self.metrics_collector.record_metric("disk_usage", (disk.used / disk.total) * 100, "system")
            
            return metrics
            
        except Exception as e:
            self.logger.error(f"获取系统指标失败: {str(e)}")
            return {}
    
    def get_database_metrics(self) -> Dict[str, Any]:
        """获取数据库性能指标"""
        try:
            start_time = time.time()
            
            # 测试数据库连接
            try:
                with get_db_session() as session:
                    result = session.execute("SELECT 1")
                    result.fetchone()
                db_healthy = True
                connection_time = time.time() - start_time
            except Exception as e:
                db_healthy = False
                connection_time = time.time() - start_time
                self.logger.error(f"数据库连接测试失败: {str(e)}")
            
            # 连接池状态
            if hasattr(db_manager, 'engine') and db_manager.engine:
                pool = db_manager.engine.pool
                pool_status = {
                    "size": pool.size(),
                    "checked_in": pool.checkedin(),
                    "checked_out": pool.checkedout(),
                    "overflow": pool.overflow(),
                    "invalidated": pool.invalid()
                }
            else:
                pool_status = {"status": "未初始化"}
            
            metrics = {
                "healthy": db_healthy,
                "connection_time_ms": round(connection_time * 1000, 2),
                "pool_status": pool_status
            }
            
            # 记录数据库指标
            self.metrics_collector.record_metric("db_connection_time", connection_time * 1000, "database")
            self.metrics_collector.record_metric("db_healthy", 1 if db_healthy else 0, "database")
            
            return metrics
            
        except Exception as e:
            self.logger.error(f"获取数据库指标失败: {str(e)}")
            return {"healthy": False, "error": str(e)}
    
    def get_application_metrics(self) -> Dict[str, Any]:
        """获取应用程序指标"""
        try:
            # 获取各组件统计
            metrics = {
                "uptime_seconds": time.time() - getattr(self, '_start_time', time.time()),
                "components": {
                    "crawler_engine": "healthy",
                    "feature_pipeline": "healthy", 
                    "proxy_manager": "healthy",
                    "data_processor": "healthy"
                },
                "performance_stats": self.metrics_collector.get_all_metrics()
            }
            
            return metrics
            
        except Exception as e:
            self.logger.error(f"获取应用指标失败: {str(e)}")
            return {}
    
    def start_monitoring(self, interval_seconds: int = 60):
        """启动监控"""
        self.monitoring = True
        self._start_time = time.time()
        self.logger.info(f"启动性能监控，间隔 {interval_seconds} 秒")
        
        async def monitor_loop():
            while self.monitoring:
                try:
                    # 收集系统指标
                    system_metrics = self.get_system_metrics()
                    db_metrics = self.get_database_metrics()
                    
                    # 检查告警条件
                    self._check_alerts(system_metrics, db_metrics)
                    
                    await asyncio.sleep(interval_seconds)
                    
                except Exception as e:
                    self.logger.error(f"监控循环错误: {str(e)}")
                    await asyncio.sleep(interval_seconds)
        
        return monitor_loop()
    
    def stop_monitoring(self):
        """停止监控"""
        self.monitoring = False
        self.logger.info("停止性能监控")
    
    def _check_alerts(self, system_metrics: Dict, db_metrics: Dict):
        """检查告警条件"""
        try:
            # CPU告警
            if system_metrics.get("cpu", {}).get("usage_percent", 0) > 80:
                self.logger.warning(f"CPU使用率过高: {system_metrics['cpu']['usage_percent']}%")
            
            # 内存告警
            if system_metrics.get("memory", {}).get("usage_percent", 0) > 85:
                self.logger.warning(f"内存使用率过高: {system_metrics['memory']['usage_percent']}%")
            
            # 磁盘告警
            if system_metrics.get("disk", {}).get("usage_percent", 0) > 90:
                self.logger.warning(f"磁盘使用率过高: {system_metrics['disk']['usage_percent']}%")
            
            # 数据库告警
            if not db_metrics.get("healthy", True):
                self.logger.error("数据库连接异常")
            
            if db_metrics.get("connection_time_ms", 0) > 1000:
                self.logger.warning(f"数据库连接延迟过高: {db_metrics['connection_time_ms']}ms")
                
        except Exception as e:
            self.logger.error(f"告警检查失败: {str(e)}")
    
    def get_health_report(self) -> Dict[str, Any]:
        """获取健康报告"""
        try:
            system_metrics = self.get_system_metrics()
            db_metrics = self.get_database_metrics()
            app_metrics = self.get_application_metrics()
            
            # 计算整体健康分数
            health_score = 100
            issues = []
            
            # 系统健康检查
            if system_metrics.get("cpu", {}).get("usage_percent", 0) > 80:
                health_score -= 20
                issues.append("CPU使用率过高")
            
            if system_metrics.get("memory", {}).get("usage_percent", 0) > 85:
                health_score -= 20
                issues.append("内存使用率过高")
            
            if system_metrics.get("disk", {}).get("usage_percent", 0) > 90:
                health_score -= 15
                issues.append("磁盘空间不足")
            
            # 数据库健康检查
            if not db_metrics.get("healthy", True):
                health_score -= 30
                issues.append("数据库连接异常")
            
            if db_metrics.get("connection_time_ms", 0) > 1000:
                health_score -= 10
                issues.append("数据库连接延迟高")
            
            health_status = "healthy" if health_score >= 80 else "warning" if health_score >= 60 else "critical"
            
            return {
                "overall_health": {
                    "status": health_status,
                    "score": max(0, health_score),
                    "issues": issues
                },
                "system": system_metrics,
                "database": db_metrics,
                "application": app_metrics,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            
        except Exception as e:
            self.logger.error(f"生成健康报告失败: {str(e)}")
            return {
                "overall_health": {
                    "status": "error",
                    "score": 0,
                    "issues": [f"监控系统错误: {str(e)}"]
                },
                "timestamp": datetime.now(timezone.utc).isoformat()
            }


# 全局性能监控实例
performance_monitor = SystemMonitor() 