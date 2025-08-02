"""
数据库连接管理模块
支持连接池、事务管理、异步操作
"""

from sqlalchemy import create_engine, pool, text
from sqlalchemy.orm import sessionmaker, scoped_session
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from contextlib import contextmanager
from typing import Generator, Optional
import redis
from loguru import logger

from core.config.settings import get_settings
from core.database.models import Base, create_tables

settings = get_settings()


class DatabaseManager:
    """数据库管理器"""
    
    def __init__(self):
        self.engine = None
        self.async_engine = None
        self.session_factory = None
        self.async_session_factory = None
        self._redis_client = None
    
    def init_database(self, create_db_tables: bool = False):
        """初始化数据库连接"""
        try:
            # 创建同步引擎
            self.engine = create_engine(
                settings.database.url,
                pool_pre_ping=True,
                pool_recycle=3600,
                poolclass=pool.QueuePool,
                pool_size=10,
                max_overflow=20,
                echo=settings.debug
            )
            
            # 创建会话工厂
            self.session_factory = scoped_session(
                sessionmaker(
                    bind=self.engine,
                    autocommit=False,
                    autoflush=False
                )
            )
            
            # 创建异步引擎
            async_url = settings.database.url.replace("postgresql://", "postgresql+asyncpg://")
            self.async_engine = create_async_engine(
                async_url,
                pool_pre_ping=True,
                pool_recycle=3600,
                echo=settings.debug
            )
            
            # 创建异步会话工厂
            self.async_session_factory = sessionmaker(
                bind=self.async_engine,
                class_=AsyncSession,
                autocommit=False,
                autoflush=False
            )
            
            # 创建数据表
            if create_db_tables:
                create_tables(self.engine)
                logger.info("数据库表创建成功")
            
            logger.info(f"数据库连接初始化成功: {settings.database.host}:{settings.database.port}")
            
        except Exception as e:
            logger.error(f"数据库初始化失败: {str(e)}")
            raise
    
    def init_redis(self):
        """初始化Redis连接"""
        try:
            self._redis_client = redis.Redis(
                host=settings.redis.host,
                port=settings.redis.port,
                db=settings.redis.db,
                password=settings.redis.password,
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=5,
                health_check_interval=30
            )
            
            # 测试连接
            self._redis_client.ping()
            logger.info(f"Redis连接初始化成功: {settings.redis.host}:{settings.redis.port}")
            
        except Exception as e:
            logger.warning(f"Redis初始化失败: {str(e)}，将使用内存存储")
            self._redis_client = None
    
    @contextmanager
    def get_session(self) -> Generator:
        """获取数据库会话（同步）"""
        if not self.session_factory:
            raise RuntimeError("数据库未初始化")
        
        session = self.session_factory()
        try:
            yield session
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(f"数据库操作失败: {str(e)}")
            raise
        finally:
            session.close()
    
    async def get_async_session(self) -> AsyncSession:
        """获取异步数据库会话"""
        if not self.async_session_factory:
            raise RuntimeError("异步数据库未初始化")
        
        return self.async_session_factory()
    
    def get_redis(self) -> redis.Redis:
        """获取Redis客户端"""
        if not self._redis_client:
            raise RuntimeError("Redis未初始化")
        return self._redis_client
    
    def close_connections(self):
        """关闭所有连接"""
        if self.session_factory:
            self.session_factory.remove()
        
        if self.engine:
            self.engine.dispose()
            
        if self.async_engine:
            # 异步引擎需要在异步上下文中关闭
            pass
        
        if self._redis_client:
            self._redis_client.close()
        
        logger.info("数据库连接已关闭")
    
    def health_check(self) -> dict:
        """健康检查"""
        status = {
            "database": False,
            "redis": False
        }
        
        try:
            # 检查数据库
            if self.engine:
                with self.get_session() as session:
                    session.execute(text("SELECT 1"))
                status["database"] = True
        except Exception as e:
            logger.error(f"数据库健康检查失败: {str(e)}")
        
        try:
            # 检查Redis
            if self._redis_client:
                self._redis_client.ping()
                status["redis"] = True
        except Exception as e:
            logger.error(f"Redis健康检查失败: {str(e)}")
        
        return status


# 全局数据库管理器实例
db_manager = DatabaseManager()


def init_all_connections(create_tables_flag: bool = False):
    """初始化所有数据库连接"""
    db_manager.init_database(create_db_tables=create_tables_flag)
    db_manager.init_redis()


def get_db_session():
    """获取数据库会话的便捷函数"""
    return db_manager.get_session()


async def get_async_db_session():
    """获取异步数据库会话的便捷函数"""
    return await db_manager.get_async_session()


def get_redis_client():
    """获取Redis客户端的便捷函数"""
    return db_manager.get_redis()


class RedisManager:
    """Redis操作管理器"""
    
    def __init__(self):
        self.redis = None
    
    def _ensure_redis(self):
        """确保Redis客户端已初始化"""
        if self.redis is None:
            try:
                self.redis = get_redis_client()
            except RuntimeError:
                # Redis未初始化，返回None
                return False
        return True
    
    def set_cache(self, key: str, value: str, ttl: int = 3600):
        """设置缓存"""
        if not self._ensure_redis():
            return False
        return self.redis.setex(key, ttl, value)
    
    def get_cache(self, key: str) -> Optional[str]:
        """获取缓存"""
        if not self._ensure_redis():
            return None
        return self.redis.get(key)
    
    def delete_cache(self, key: str):
        """删除缓存"""
        if not self._ensure_redis():
            return False
        return self.redis.delete(key)
    
    def set_crawler_lock(self, site_name: str, ttl: int = 300) -> bool:
        """设置爬虫锁"""
        if not self._ensure_redis():
            return False
        lock_key = f"crawler_lock:{site_name}"
        return self.redis.set(lock_key, "1", nx=True, ex=ttl)
    
    def release_crawler_lock(self, site_name: str):
        """释放爬虫锁"""
        if not self._ensure_redis():
            return False
        lock_key = f"crawler_lock:{site_name}"
        return self.redis.delete(lock_key)
    
    def push_task(self, queue_name: str, task_data: str):
        """推送任务到队列"""
        if not self._ensure_redis():
            return False
        return self.redis.lpush(queue_name, task_data)
    
    def pop_task(self, queue_name: str, timeout: int = 0):
        """从队列弹出任务"""
        if not self._ensure_redis():
            return None
        result = self.redis.brpop(queue_name, timeout)
        return result[1] if result else None
    
    def get_queue_size(self, queue_name: str) -> int:
        """获取队列大小"""
        if not self._ensure_redis():
            return 0
        return self.redis.llen(queue_name)


# 全局Redis管理器实例 - 延迟初始化
redis_manager = None

def get_redis_manager():
    """获取Redis管理器实例（延迟初始化）"""
    global redis_manager
    if redis_manager is None:
        redis_manager = RedisManager()
    return redis_manager 