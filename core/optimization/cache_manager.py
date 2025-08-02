"""
智能缓存管理器
提供多级缓存策略和缓存优化
"""

import json
import pickle
import hashlib
from typing import Any, Optional, Dict, List, Callable
from datetime import datetime, timezone, timedelta
from functools import wraps
import time
from threading import Lock

from core.monitoring.logger import get_logger
from core.database.connection import get_redis_manager
from core.config.settings import get_settings

settings = get_settings()
logger = get_logger()


class MemoryCache:
    """内存缓存实现"""
    
    def __init__(self, max_size: int = 1000, default_ttl: int = 3600):
        self.cache: Dict[str, Dict[str, Any]] = {}
        self.max_size = max_size
        self.default_ttl = default_ttl
        self.access_times: Dict[str, float] = {}
        self.lock = Lock()
        self.logger = get_logger()
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存值"""
        with self.lock:
            if key not in self.cache:
                return None
            
            entry = self.cache[key]
            
            # 检查是否过期
            if self._is_expired(entry):
                del self.cache[key]
                if key in self.access_times:
                    del self.access_times[key]
                return None
            
            # 更新访问时间
            self.access_times[key] = time.time()
            return entry['value']
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        """设置缓存值"""
        with self.lock:
            # 检查缓存大小限制
            if len(self.cache) >= self.max_size and key not in self.cache:
                self._evict_lru()
            
            ttl = ttl or self.default_ttl
            expiry = datetime.now(timezone.utc) + timedelta(seconds=ttl)
            
            self.cache[key] = {
                'value': value,
                'expiry': expiry,
                'created_at': datetime.now(timezone.utc)
            }
            self.access_times[key] = time.time()
            
            return True
    
    def delete(self, key: str) -> bool:
        """删除缓存值"""
        with self.lock:
            if key in self.cache:
                del self.cache[key]
                if key in self.access_times:
                    del self.access_times[key]
                return True
            return False
    
    def clear(self):
        """清空缓存"""
        with self.lock:
            self.cache.clear()
            self.access_times.clear()
    
    def stats(self) -> Dict[str, Any]:
        """获取缓存统计"""
        with self.lock:
            total_keys = len(self.cache)
            expired_keys = sum(1 for entry in self.cache.values() if self._is_expired(entry))
            
            return {
                "total_keys": total_keys,
                "active_keys": total_keys - expired_keys,
                "expired_keys": expired_keys,
                "max_size": self.max_size,
                "hit_rate": getattr(self, '_hit_rate', 0.0)
            }
    
    def _is_expired(self, entry: Dict[str, Any]) -> bool:
        """检查条目是否过期"""
        return datetime.now(timezone.utc) > entry['expiry']
    
    def _evict_lru(self):
        """驱逐最近最少使用的条目"""
        if not self.access_times:
            return
        
        # 找到最久未访问的键
        lru_key = min(self.access_times.items(), key=lambda x: x[1])[0]
        
        if lru_key in self.cache:
            del self.cache[lru_key]
        del self.access_times[lru_key]


class CacheManager:
    """多级缓存管理器"""
    
    def __init__(self):
        self.memory_cache = MemoryCache()
        self.redis_manager = None
        self.logger = get_logger()
        
        # 统计信息
        self._hits = 0
        self._misses = 0
        
        # 尝试初始化Redis
        try:
            self.redis_manager = get_redis_manager()
        except Exception as e:
            self.logger.warning(f"Redis缓存不可用，仅使用内存缓存: {str(e)}")
    
    def get(self, key: str, use_redis: bool = True) -> Optional[Any]:
        """获取缓存值，支持多级缓存"""
        # 1. 先查内存缓存
        value = self.memory_cache.get(key)
        if value is not None:
            self._hits += 1
            return value
        
        # 2. 查Redis缓存
        if use_redis and self.redis_manager:
            try:
                redis_value = self.redis_manager.get_cache(key)
                if redis_value:
                    # 反序列化
                    value = self._deserialize(redis_value)
                    # 回写到内存缓存
                    self.memory_cache.set(key, value)
                    self._hits += 1
                    return value
            except Exception as e:
                self.logger.warning(f"Redis缓存读取失败: {str(e)}")
        
        self._misses += 1
        return None
    
    def set(self, key: str, value: Any, ttl: int = 3600, use_redis: bool = True) -> bool:
        """设置缓存值到多级缓存"""
        try:
            # 1. 设置到内存缓存
            memory_success = self.memory_cache.set(key, value, ttl)
            
            # 2. 设置到Redis缓存
            redis_success = True
            if use_redis and self.redis_manager:
                try:
                    serialized_value = self._serialize(value)
                    redis_success = self.redis_manager.set_cache(key, serialized_value, ttl)
                except Exception as e:
                    self.logger.warning(f"Redis缓存写入失败: {str(e)}")
                    redis_success = False
            
            return memory_success
            
        except Exception as e:
            self.logger.error(f"缓存设置失败 {key}: {str(e)}")
            return False
    
    def delete(self, key: str, use_redis: bool = True) -> bool:
        """删除缓存值"""
        memory_success = self.memory_cache.delete(key)
        
        redis_success = True
        if use_redis and self.redis_manager:
            try:
                redis_success = self.redis_manager.delete_cache(key)
            except Exception as e:
                self.logger.warning(f"Redis缓存删除失败: {str(e)}")
                redis_success = False
        
        return memory_success
    
    def clear_all(self):
        """清空所有缓存"""
        self.memory_cache.clear()
        
        if self.redis_manager:
            try:
                # Redis清空需要更谨慎，这里只清空有前缀的键
                pass  # 暂不实现全量清空
            except Exception as e:
                self.logger.warning(f"Redis缓存清空失败: {str(e)}")
    
    def get_stats(self) -> Dict[str, Any]:
        """获取缓存统计信息"""
        total_requests = self._hits + self._misses
        hit_rate = (self._hits / total_requests * 100) if total_requests > 0 else 0
        
        memory_stats = self.memory_cache.stats()
        
        stats = {
            "hit_rate": round(hit_rate, 2),
            "total_hits": self._hits,
            "total_misses": self._misses,
            "total_requests": total_requests,
            "memory_cache": memory_stats,
            "redis_available": self.redis_manager is not None
        }
        
        return stats
    
    def _serialize(self, value: Any) -> str:
        """序列化值"""
        try:
            # 尝试JSON序列化
            return json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError):
            # 回退到pickle + base64
            import base64
            pickled = pickle.dumps(value)
            return base64.b64encode(pickled).decode('ascii')
    
    def _deserialize(self, value: str) -> Any:
        """反序列化值"""
        try:
            # 尝试JSON反序列化
            return json.loads(value)
        except (json.JSONDecodeError, ValueError):
            # 回退到base64 + pickle
            import base64
            try:
                pickled = base64.b64decode(value.encode('ascii'))
                return pickle.loads(pickled)
            except Exception as e:
                self.logger.error(f"反序列化失败: {str(e)}")
                return None


def cache_result(ttl: int = 3600, use_redis: bool = True, 
                key_func: Optional[Callable] = None):
    """缓存装饰器"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # 生成缓存键
            if key_func:
                cache_key = key_func(*args, **kwargs)
            else:
                # 基于函数名和参数生成键
                func_name = f"{func.__module__}.{func.__name__}"
                args_str = str(args) + str(sorted(kwargs.items()))
                cache_key = f"{func_name}:{hashlib.md5(args_str.encode()).hexdigest()}"
            
            # 尝试从缓存获取
            cached_value = cache_manager.get(cache_key, use_redis)
            if cached_value is not None:
                return cached_value
            
            # 执行函数并缓存结果
            result = func(*args, **kwargs)
            cache_manager.set(cache_key, result, ttl, use_redis)
            
            return result
        
        return wrapper
    return decorator


def cache_async_result(ttl: int = 3600, use_redis: bool = True,
                      key_func: Optional[Callable] = None):
    """异步缓存装饰器"""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # 生成缓存键
            if key_func:
                cache_key = key_func(*args, **kwargs)
            else:
                func_name = f"{func.__module__}.{func.__name__}"
                args_str = str(args) + str(sorted(kwargs.items()))
                cache_key = f"{func_name}:{hashlib.md5(args_str.encode()).hexdigest()}"
            
            # 尝试从缓存获取
            cached_value = cache_manager.get(cache_key, use_redis)
            if cached_value is not None:
                return cached_value
            
            # 执行异步函数并缓存结果
            result = await func(*args, **kwargs)
            cache_manager.set(cache_key, result, ttl, use_redis)
            
            return result
        
        return wrapper
    return decorator


# 全局缓存管理器实例
cache_manager = CacheManager() 