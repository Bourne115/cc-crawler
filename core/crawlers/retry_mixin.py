#!/usr/bin/env python3
"""
重试机制混入类
"""
import time
import random
from typing import Callable, Any, Optional
from functools import wraps

class RetryMixin:
    """重试机制混入类"""
    
    def retry_request(self, func: Callable, max_retries: int = 3, 
                     backoff_factor: float = 1.0, **kwargs) -> Optional[Any]:
        """带重试机制的请求执行"""
        last_exception = None
        
        for attempt in range(max_retries):
            try:
                return func(**kwargs)
            except Exception as e:
                last_exception = e
                
                if attempt < max_retries - 1:
                    # 计算延迟时间
                    delay = backoff_factor * (2 ** attempt) + random.uniform(0, 1)
                    time.sleep(delay)
                    continue
                else:
                    # 最后一次尝试失败
                    raise last_exception
        
        return None
    
    def retry_with_exponential_backoff(self, func: Callable, max_retries: int = 3,
                                      base_delay: float = 1.0, max_delay: float = 60.0,
                                      **kwargs) -> Optional[Any]:
        """指数退避重试"""
        last_exception = None
        
        for attempt in range(max_retries):
            try:
                return func(**kwargs)
            except Exception as e:
                last_exception = e
                
                if attempt < max_retries - 1:
                    # 指数退避延迟
                    delay = min(base_delay * (2 ** attempt), max_delay)
                    delay += random.uniform(0, 1)  # 添加随机抖动
                    time.sleep(delay)
                    continue
                else:
                    raise last_exception
        
        return None 