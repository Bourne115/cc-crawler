#!/usr/bin/env python3
"""
性能监控模块
"""
import time
import functools
from contextlib import contextmanager
from typing import Dict, Any, Optional
from datetime import datetime, timezone

from core.monitoring.logger import get_logger

logger = get_logger("monitoring.performance")

@contextmanager
def log_performance(operation_name: str, **context):
    """性能监控上下文管理器"""
    start_time = time.time()
    start_datetime = datetime.now(timezone.utc)
    
    try:
        yield
        success = True
    except Exception as e:
        success = False
        raise
    finally:
        end_time = time.time()
        duration = end_time - start_time
        
        # 记录性能日志
        logger.info(
            f"性能监控 - {operation_name}: "
            f"耗时 {duration:.3f}秒, "
            f"成功: {success}, "
            f"上下文: {context}"
        )

def performance_monitor(operation_name: Optional[str] = None):
    """性能监控装饰器"""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            op_name = operation_name or f"{func.__module__}.{func.__name__}"
            
            with log_performance(op_name):
                return func(*args, **kwargs)
        
        return wrapper
    return decorator 