"""
高级重试处理器
支持指数退避、条件重试、失败回调等功能
"""

import time
import random
import asyncio
from typing import Callable, Optional, Type, Union, List, Any
from functools import wraps
from datetime import datetime, timedelta
import traceback

from core.monitoring.logger import get_logger
from core.database.connection import get_db_session
from core.database.models import CrawlerLog

logger = get_logger()


class RetryConfig:
    """重试配置类"""
    
    def __init__(
        self,
        max_attempts: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        backoff_factor: float = 2.0,
        jitter: bool = True,
        exponential: bool = True,
        retryable_exceptions: Optional[List[Type[Exception]]] = None,
        non_retryable_exceptions: Optional[List[Type[Exception]]] = None
    ):
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.backoff_factor = backoff_factor
        self.jitter = jitter
        self.exponential = exponential
        self.retryable_exceptions = retryable_exceptions or []
        self.non_retryable_exceptions = non_retryable_exceptions or []


class RetryStatistics:
    """重试统计信息"""
    
    def __init__(self):
        self.total_attempts = 0
        self.successful_attempts = 0
        self.failed_attempts = 0
        self.total_delay = 0.0
        self.last_success_time = None
        self.last_failure_time = None
        self.failure_reasons = {}


class RetryHandler:
    """重试处理器"""
    
    def __init__(self, config: RetryConfig):
        self.config = config
        self.stats = RetryStatistics()
    
    def should_retry(self, exception: Exception, attempt: int) -> bool:
        """判断是否应该重试"""
        # 检查重试次数限制
        if attempt >= self.config.max_attempts:
            return False
        
        # 检查非可重试异常
        if self.config.non_retryable_exceptions:
            for exc_type in self.config.non_retryable_exceptions:
                if isinstance(exception, exc_type):
                    return False
        
        # 检查可重试异常
        if self.config.retryable_exceptions:
            for exc_type in self.config.retryable_exceptions:
                if isinstance(exception, exc_type):
                    return True
            return False
        
        # 默认重试常见的网络异常
        retryable_types = (
            ConnectionError,
            TimeoutError,
            OSError,
        )
        
        return isinstance(exception, retryable_types)
    
    def calculate_delay(self, attempt: int) -> float:
        """计算延迟时间"""
        if self.config.exponential:
            delay = self.config.base_delay * (self.config.backoff_factor ** attempt)
        else:
            delay = self.config.base_delay
        
        # 应用最大延迟限制
        delay = min(delay, self.config.max_delay)
        
        # 添加随机抖动
        if self.config.jitter:
            jitter_range = delay * 0.1
            delay += random.uniform(-jitter_range, jitter_range)
        
        return max(0, delay)
    
    def record_attempt(self, success: bool, exception: Optional[Exception] = None):
        """记录重试尝试"""
        self.stats.total_attempts += 1
        
        if success:
            self.stats.successful_attempts += 1
            self.stats.last_success_time = datetime.now()
        else:
            self.stats.failed_attempts += 1
            self.stats.last_failure_time = datetime.now()
            
            if exception:
                exc_name = type(exception).__name__
                self.stats.failure_reasons[exc_name] = self.stats.failure_reasons.get(exc_name, 0) + 1
    
    def execute_with_retry(
        self,
        func: Callable,
        *args,
        task_name: str = "未知任务",
        on_retry: Optional[Callable] = None,
        on_failure: Optional[Callable] = None,
        **kwargs
    ) -> Any:
        """执行函数并应用重试机制"""
        last_exception = None
        
        for attempt in range(self.config.max_attempts):
            try:
                result = func(*args, **kwargs)
                self.record_attempt(success=True)
                
                if attempt > 0:
                    logger.info(f"重试成功 - {task_name}, 尝试次数: {attempt + 1}")
                
                return result
                
            except Exception as e:
                last_exception = e
                self.record_attempt(success=False, exception=e)
                
                # 检查是否应该重试
                if not self.should_retry(e, attempt):
                    logger.error(f"重试终止 - {task_name}, 异常不可重试: {type(e).__name__}")
                    break
                
                if attempt == self.config.max_attempts - 1:
                    logger.error(f"重试失败 - {task_name}, 已达最大重试次数: {self.config.max_attempts}")
                    break
                
                # 计算延迟时间
                delay = self.calculate_delay(attempt)
                self.stats.total_delay += delay
                
                logger.warning(
                    f"重试等待 - {task_name}, 尝试 {attempt + 1}/{self.config.max_attempts}, "
                    f"延迟 {delay:.1f}s, 错误: {str(e)}"
                )
                
                # 执行重试回调
                if on_retry:
                    try:
                        on_retry(attempt, e, delay)
                    except Exception as callback_e:
                        logger.error(f"重试回调失败: {str(callback_e)}")
                
                # 等待
                time.sleep(delay)
        
        # 执行失败回调
        if on_failure:
            try:
                on_failure(last_exception, self.stats)
            except Exception as callback_e:
                logger.error(f"失败回调执行失败: {str(callback_e)}")
        
        # 抛出最后的异常
        if last_exception:
            raise last_exception
    
    async def execute_with_retry_async(
        self,
        func: Callable,
        *args,
        task_name: str = "异步任务",
        **kwargs
    ) -> Any:
        """异步版本的重试执行"""
        last_exception = None
        
        for attempt in range(self.config.max_attempts):
            try:
                if asyncio.iscoroutinefunction(func):
                    result = await func(*args, **kwargs)
                else:
                    result = func(*args, **kwargs)
                
                self.record_attempt(success=True)
                return result
                
            except Exception as e:
                last_exception = e
                self.record_attempt(success=False, exception=e)
                
                if not self.should_retry(e, attempt) or attempt == self.config.max_attempts - 1:
                    break
                
                delay = self.calculate_delay(attempt)
                await asyncio.sleep(delay)
        
        if last_exception:
            raise last_exception


class CrawlerRetryHandler(RetryHandler):
    """爬虫专用重试处理器"""
    
    def __init__(self, site_name: str, config: Optional[RetryConfig] = None):
        if config is None:
            # 爬虫默认重试配置
            config = RetryConfig(
                max_attempts=3,
                base_delay=2.0,
                max_delay=30.0,
                backoff_factor=2.0,
                retryable_exceptions=[
                    ConnectionError,
                    TimeoutError,
                    OSError,
                ],
                non_retryable_exceptions=[
                    ValueError,
                    TypeError,
                    KeyError,
                ]
            )
        
        super().__init__(config)
        self.site_name = site_name
    
    def log_retry_to_database(self, task_id: str, url: str, attempt: int, exception: Exception):
        """记录重试信息到数据库"""
        try:
            with get_db_session() as session:
                log_entry = CrawlerLog(
                    task_id=f"{task_id}_retry_{attempt}",
                    site_name=self.site_name,
                    target_url=url,
                    status="retry",
                    error_message=f"重试尝试 {attempt}: {str(exception)}",
                    response_time=0
                )
                session.add(log_entry)
        except Exception as db_e:
            logger.error(f"记录重试日志失败: {str(db_e)}")
    
    def create_crawler_retry_callback(self, task_id: str, url: str):
        """创建爬虫重试回调函数"""
        def on_retry(attempt: int, exception: Exception, delay: float):
            self.log_retry_to_database(task_id, url, attempt + 1, exception)
        
        return on_retry


# 便捷装饰器
def retry_on_failure(
    max_attempts: int = 3,
    base_delay: float = 1.0,
    backoff_factor: float = 2.0,
    retryable_exceptions: Optional[List[Type[Exception]]] = None
):
    """重试装饰器"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            config = RetryConfig(
                max_attempts=max_attempts,
                base_delay=base_delay,
                backoff_factor=backoff_factor,
                retryable_exceptions=retryable_exceptions
            )
            handler = RetryHandler(config)
            return handler.execute_with_retry(func, *args, **kwargs)
        return wrapper
    return decorator


def crawler_retry(site_name: str, max_attempts: int = 3):
    """爬虫重试装饰器"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            handler = CrawlerRetryHandler(site_name)
            return handler.execute_with_retry(
                func, 
                *args, 
                task_name=f"{site_name}.{func.__name__}",
                **kwargs
            )
        return wrapper
    return decorator


# 预定义的重试配置
class RetryConfigs:
    """预定义重试配置"""
    
    # 网络请求重试配置
    NETWORK_REQUEST = RetryConfig(
        max_attempts=3,
        base_delay=1.0,
        max_delay=10.0,
        backoff_factor=2.0,
        retryable_exceptions=[ConnectionError, TimeoutError, OSError]
    )
    
    # 数据库操作重试配置
    DATABASE_OPERATION = RetryConfig(
        max_attempts=2,
        base_delay=0.5,
        max_delay=5.0,
        backoff_factor=2.0,
    )
    
    # 文件操作重试配置
    FILE_OPERATION = RetryConfig(
        max_attempts=2,
        base_delay=0.1,
        max_delay=1.0,
        backoff_factor=1.5,
    )
    
    # 爬虫操作重试配置
    CRAWLER_OPERATION = RetryConfig(
        max_attempts=4,
        base_delay=2.0,
        max_delay=30.0,
        backoff_factor=2.0,
        jitter=True,
        retryable_exceptions=[ConnectionError, TimeoutError, OSError]
    ) 