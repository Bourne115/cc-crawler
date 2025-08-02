"""
统一日志系统
基于 Loguru 的高性能日志管理
"""

import sys
import os
from pathlib import Path
from loguru import logger
from datetime import datetime
from typing import Optional

from core.config.settings import get_settings

settings = get_settings()


class LogManager:
    """日志管理器"""
    
    def __init__(self):
        self.logger = logger
        self._setup_logger()
    
    def _setup_logger(self):
        """配置日志系统"""
        # 移除默认处理器
        self.logger.remove()
        
        # 确保日志目录存在
        log_dir = Path("logs")
        log_dir.mkdir(exist_ok=True)
        
        # 控制台输出
        self.logger.add(
            sys.stdout,
            level=settings.monitoring.log_level,
            format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
                   "<level>{level: <8}</level> | "
                   "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
                   "<level>{message}</level>",
            colorize=True
        )
        
        # 主日志文件 - 滚动
        self.logger.add(
            log_dir / "app_{time:YYYY-MM-DD}.log",
            level="INFO",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}",
            rotation=settings.monitoring.log_rotation,
            retention=settings.monitoring.log_retention,
            compression="zip",
            encoding="utf-8"
        )
        
        # 错误日志文件
        self.logger.add(
            log_dir / "error_{time:YYYY-MM-DD}.log",
            level="ERROR",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message} | {extra}",
            rotation="1 day",
            retention="30 days",
            compression="zip",
            encoding="utf-8"
        )
        
        # 爬虫专用日志
        self.logger.add(
            log_dir / "crawler_{time:YYYY-MM-DD}.log",
            level="DEBUG",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {extra[site]} | {message}",
            rotation="1 day", 
            retention="7 days",
            filter=lambda record: "crawler" in record["extra"],
            encoding="utf-8"
        )
        
        # 性能日志
        self.logger.add(
            log_dir / "performance_{time:YYYY-MM-DD}.log",
            level="INFO",
            format="{time:YYYY-MM-DD HH:mm:ss} | {message}",
            rotation="1 day",
            retention="7 days",
            filter=lambda record: "performance" in record["extra"],
            encoding="utf-8"
        )
    
    def get_crawler_logger(self, site_name: str):
        """获取爬虫专用日志器"""
        return self.logger.bind(crawler=True, site=site_name)
    
    def get_performance_logger(self):
        """获取性能日志器"""
        return self.logger.bind(performance=True)
    
    def log_crawler_start(self, site_name: str, task_id: str, target_url: str):
        """记录爬虫开始"""
        crawler_logger = self.get_crawler_logger(site_name)
        crawler_logger.info(f"爬虫任务开始 - 任务ID: {task_id}, 目标: {target_url}")
    
    def log_crawler_success(self, site_name: str, task_id: str, items_count: int, duration: float):
        """记录爬虫成功"""
        crawler_logger = self.get_crawler_logger(site_name)
        crawler_logger.info(f"爬虫任务成功 - 任务ID: {task_id}, 获取条目: {items_count}, 耗时: {duration:.2f}s")
    
    def log_crawler_error(self, site_name: str, task_id: str, error_msg: str, **extra):
        """记录爬虫错误"""
        crawler_logger = self.get_crawler_logger(site_name)
        crawler_logger.error(f"爬虫任务失败 - 任务ID: {task_id}, 错误: {error_msg}", **extra)
    
    def log_performance(self, operation: str, duration: float, **metrics):
        """记录性能指标"""
        perf_logger = self.get_performance_logger()
        perf_logger.info(f"PERF | {operation} | 耗时: {duration:.3f}s | {metrics}")


# 全局日志管理器
log_manager = LogManager()

# 导出常用的日志函数
def get_logger():
    """获取默认日志器"""
    return log_manager.logger

def get_crawler_logger(site_name: str):
    """获取爬虫日志器"""
    return log_manager.get_crawler_logger(site_name)

def get_performance_logger():
    """获取性能日志器"""
    return log_manager.get_performance_logger()


class CrawlerLogger:
    """爬虫日志上下文管理器"""
    
    def __init__(self, site_name: str, task_id: str, target_url: str):
        self.site_name = site_name
        self.task_id = task_id
        self.target_url = target_url
        self.logger = get_crawler_logger(site_name)
        self.start_time = None
    
    def __enter__(self):
        self.start_time = datetime.now()
        log_manager.log_crawler_start(self.site_name, self.task_id, self.target_url)
        return self.logger
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = (datetime.now() - self.start_time).total_seconds()
        
        if exc_type is None:
            log_manager.log_crawler_success(self.site_name, self.task_id, 0, duration)
        else:
            log_manager.log_crawler_error(
                self.site_name, 
                self.task_id, 
                str(exc_val),
                exception_type=exc_type.__name__,
                duration=duration
            )


class PerformanceLogger:
    """性能监控上下文管理器"""
    
    def __init__(self, operation: str, **extra_metrics):
        self.operation = operation
        self.extra_metrics = extra_metrics
        self.start_time = None
        self.logger = get_performance_logger()
    
    def __enter__(self):
        self.start_time = datetime.now()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = (datetime.now() - self.start_time).total_seconds()
        log_manager.log_performance(self.operation, duration, **self.extra_metrics)
    
    def add_metric(self, key: str, value):
        """添加额外指标"""
        self.extra_metrics[key] = value


# 便捷函数
def log_crawler_operation(site_name: str, task_id: str, target_url: str):
    """爬虫操作日志装饰器"""
    return CrawlerLogger(site_name, task_id, target_url)

def log_performance(operation: str, **metrics):
    """性能监控装饰器"""
    return PerformanceLogger(operation, **metrics) 