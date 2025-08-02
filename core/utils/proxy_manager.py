"""
智能代理池管理系统
支持代理获取、验证、轮换、健康检查
"""

import asyncio
import aiohttp
import random
import time
import threading
from typing import List, Optional, Dict, Set, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from urllib.parse import urlparse
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed

from core.monitoring.logger import get_logger
from core.config.settings import get_settings
from core.database.connection import get_redis_client
from core.utils.retry_handler import RetryHandler, RetryConfigs

settings = get_settings()
logger = get_logger()


@dataclass
class ProxyInfo:
    """代理信息"""
    host: str
    port: int
    username: Optional[str] = None
    password: Optional[str] = None
    protocol: str = "http"
    country: Optional[str] = None
    anonymity_level: str = "unknown"
    
    # 状态信息
    is_active: bool = True
    success_count: int = 0
    failure_count: int = 0
    last_used: Optional[datetime] = None
    last_checked: Optional[datetime] = None
    avg_response_time: float = 0.0
    total_response_time: float = 0.0
    
    # 性能评分
    reliability_score: float = field(default=1.0, init=False)
    
    def __post_init__(self):
        self.update_reliability_score()
    
    @property
    def url(self) -> str:
        """构建代理URL"""
        if self.username and self.password:
            auth = f"{self.username}:{self.password}@"
        else:
            auth = ""
        return f"{self.protocol}://{auth}{self.host}:{self.port}"
    
    @property
    def proxy_dict(self) -> Dict[str, str]:
        """获取requests库格式的代理字典"""
        return {
            "http": self.url,
            "https": self.url
        }
    
    def record_success(self, response_time: float):
        """记录成功使用"""
        self.success_count += 1
        self.total_response_time += response_time
        self.avg_response_time = self.total_response_time / (self.success_count + self.failure_count)
        self.last_used = datetime.now()
        self.update_reliability_score()
    
    def record_failure(self):
        """记录失败使用"""
        self.failure_count += 1
        self.last_used = datetime.now()
        self.update_reliability_score()
    
    def update_reliability_score(self):
        """更新可靠性评分"""
        total_uses = self.success_count + self.failure_count
        if total_uses == 0:
            self.reliability_score = 1.0
        else:
            success_rate = self.success_count / total_uses
            # 考虑响应时间的影响
            time_factor = max(0.1, 1.0 - (self.avg_response_time / 10.0))
            self.reliability_score = success_rate * time_factor
    
    def should_retire(self, max_failures: int = 10, max_age_hours: int = 24) -> bool:
        """判断是否应该淘汰此代理"""
        # 失败次数过多
        if self.failure_count >= max_failures:
            return True
        
        # 成功率过低
        total_uses = self.success_count + self.failure_count
        if total_uses >= 5 and (self.success_count / total_uses) < 0.3:
            return True
        
        # 长时间未使用
        if self.last_used and (datetime.now() - self.last_used).total_seconds() > max_age_hours * 3600:
            return True
        
        return False


class ProxySource:
    """代理源基类"""
    
    def __init__(self, name: str):
        self.name = name
        self.logger = get_logger()
    
    async def fetch_proxies(self) -> List[ProxyInfo]:
        """获取代理列表 - 子类实现"""
        raise NotImplementedError


class FreeProxySource(ProxySource):
    """免费代理源"""
    
    def __init__(self):
        super().__init__("FreeProxy")
        self.sources = [
            "https://www.proxy-list.download/api/v1/get?type=http",
            "https://raw.githubusercontent.com/clarketm/proxy-list/master/proxy-list-raw.txt",
            "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt"
        ]
    
    async def fetch_proxies(self) -> List[ProxyInfo]:
        """获取免费代理"""
        proxies = []
        
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
            for source_url in self.sources:
                try:
                    async with session.get(source_url) as response:
                        if response.status == 200:
                            text = await response.text()
                            source_proxies = self._parse_proxy_text(text)
                            proxies.extend(source_proxies)
                            self.logger.info(f"从 {source_url} 获取到 {len(source_proxies)} 个代理")
                
                except Exception as e:
                    self.logger.warning(f"获取代理源失败 {source_url}: {str(e)}")
        
        return proxies
    
    def _parse_proxy_text(self, text: str) -> List[ProxyInfo]:
        """解析代理文本"""
        proxies = []
        
        for line in text.strip().split('\n'):
            line = line.strip()
            if ':' in line and not line.startswith('#'):
                try:
                    parts = line.split(':')
                    if len(parts) >= 2:
                        host = parts[0].strip()
                        port = int(parts[1].strip())
                        
                        proxy = ProxyInfo(
                            host=host,
                            port=port,
                            anonymity_level="unknown"
                        )
                        proxies.append(proxy)
                
                except ValueError:
                    continue
        
        return proxies


class ProxyValidator:
    """代理验证器"""
    
    def __init__(self, test_urls: Optional[List[str]] = None, timeout: int = 10):
        self.test_urls = test_urls or [
            "http://httpbin.org/ip",
            "https://httpbin.org/ip",
            "http://icanhazip.com",
        ]
        self.timeout = timeout
        self.logger = get_logger()
    
    async def validate_proxy_async(self, proxy: ProxyInfo) -> Tuple[bool, float]:
        """异步验证代理"""
        start_time = time.time()
        
        try:
            connector = aiohttp.TCPConnector()
            timeout_config = aiohttp.ClientTimeout(total=self.timeout)
            
            async with aiohttp.ClientSession(
                connector=connector,
                timeout=timeout_config
            ) as session:
                
                for test_url in self.test_urls:
                    try:
                        async with session.get(
                            test_url,
                            proxy=proxy.url
                        ) as response:
                            
                            if response.status == 200:
                                response_time = time.time() - start_time
                                return True, response_time
                    
                    except Exception:
                        continue
                
                return False, 0.0
        
        except Exception as e:
            self.logger.debug(f"代理验证失败 {proxy.host}:{proxy.port} - {str(e)}")
            return False, 0.0
    
    def validate_proxy_sync(self, proxy: ProxyInfo) -> Tuple[bool, float]:
        """同步验证代理"""
        start_time = time.time()
        
        try:
            for test_url in self.test_urls:
                try:
                    response = requests.get(
                        test_url,
                        proxies=proxy.proxy_dict,
                        timeout=self.timeout,
                        verify=False
                    )
                    
                    if response.status_code == 200:
                        response_time = time.time() - start_time
                        return True, response_time
                
                except Exception:
                    continue
            
            return False, 0.0
        
        except Exception:
            return False, 0.0
    
    async def validate_proxies_batch(self, proxies: List[ProxyInfo], max_concurrent: int = 50) -> List[ProxyInfo]:
        """批量验证代理"""
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def validate_with_semaphore(proxy):
            async with semaphore:
                is_valid, response_time = await self.validate_proxy_async(proxy)
                if is_valid:
                    proxy.record_success(response_time)
                    proxy.last_checked = datetime.now()
                    return proxy
                else:
                    proxy.record_failure()
                    return None
        
        tasks = [validate_with_semaphore(proxy) for proxy in proxies]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        valid_proxies = [result for result in results if isinstance(result, ProxyInfo)]
        self.logger.info(f"批量验证完成: {len(valid_proxies)}/{len(proxies)} 个代理可用")
        
        return valid_proxies


class ProxyPool:
    """代理池"""
    
    def __init__(self, max_size: int = 100, refresh_interval: int = 3600):
        self.max_size = max_size
        self.refresh_interval = refresh_interval
        self.proxies: List[ProxyInfo] = []
        self.used_proxies: Set[str] = set()
        self.lock = threading.RLock()
        self.logger = get_logger()
        
        # 组件
        self.sources: List[ProxySource] = [FreeProxySource()]
        self.validator = ProxyValidator()
        
        # 状态
        self.last_refresh = datetime.min
        self.is_refreshing = False
        
        # Redis存储
        self.redis_client = None
        try:
            self.redis_client = get_redis_client()
        except Exception:
            self.logger.warning("Redis不可用，代理池将仅使用内存存储")
    
    def add_proxy_source(self, source: ProxySource):
        """添加代理源"""
        self.sources.append(source)
    
    async def refresh_proxies(self, force: bool = False):
        """刷新代理池"""
        with self.lock:
            if self.is_refreshing and not force:
                return
            
            if not force and (datetime.now() - self.last_refresh).total_seconds() < self.refresh_interval:
                return
            
            self.is_refreshing = True
        
        try:
            self.logger.info("开始刷新代理池...")
            
            # 从所有源获取代理
            all_proxies = []
            for source in self.sources:
                try:
                    source_proxies = await source.fetch_proxies()
                    all_proxies.extend(source_proxies)
                except Exception as e:
                    self.logger.error(f"代理源 {source.name} 获取失败: {str(e)}")
            
            if not all_proxies:
                self.logger.warning("未获取到任何代理")
                return
            
            # 去重
            unique_proxies = self._deduplicate_proxies(all_proxies)
            self.logger.info(f"去重后代理数量: {len(unique_proxies)}")
            
            # 验证代理
            valid_proxies = await self.validator.validate_proxies_batch(unique_proxies)
            
            # 更新代理池
            with self.lock:
                # 保留表现良好的现有代理
                good_existing = [p for p in self.proxies if not p.should_retire() and p.reliability_score > 0.5]
                
                # 合并新旧代理
                all_valid = good_existing + valid_proxies
                
                # 按可靠性排序并限制数量
                all_valid.sort(key=lambda p: p.reliability_score, reverse=True)
                self.proxies = all_valid[:self.max_size]
                
                self.last_refresh = datetime.now()
                self.logger.info(f"代理池刷新完成: {len(self.proxies)} 个可用代理")
        
        finally:
            with self.lock:
                self.is_refreshing = False
    
    def _deduplicate_proxies(self, proxies: List[ProxyInfo]) -> List[ProxyInfo]:
        """代理去重"""
        seen = set()
        unique_proxies = []
        
        for proxy in proxies:
            key = f"{proxy.host}:{proxy.port}"
            if key not in seen:
                seen.add(key)
                unique_proxies.append(proxy)
        
        return unique_proxies
    
    def get_proxy(self, exclude_recent: bool = True) -> Optional[ProxyInfo]:
        """获取一个可用代理"""
        with self.lock:
            if not self.proxies:
                return None
            
            # 过滤条件
            available_proxies = []
            for proxy in self.proxies:
                # 排除最近使用过的
                if exclude_recent and proxy.last_used:
                    if (datetime.now() - proxy.last_used).total_seconds() < 60:
                        continue
                
                # 排除失效的
                if proxy.should_retire():
                    continue
                
                available_proxies.append(proxy)
            
            if not available_proxies:
                # 如果没有可用的，放宽条件
                available_proxies = [p for p in self.proxies if not p.should_retire()]
            
            if not available_proxies:
                return None
            
            # 根据可靠性权重选择
            weights = [p.reliability_score for p in available_proxies]
            if sum(weights) == 0:
                proxy = random.choice(available_proxies)
            else:
                proxy = random.choices(available_proxies, weights=weights)[0]
            
            return proxy
    
    def mark_proxy_used(self, proxy: ProxyInfo, success: bool, response_time: float = 0.0):
        """标记代理使用结果"""
        with self.lock:
            if success:
                proxy.record_success(response_time)
            else:
                proxy.record_failure()
            
            # 如果代理表现太差，移除它
            if proxy.should_retire():
                self.remove_proxy(proxy)
    
    def remove_proxy(self, proxy: ProxyInfo):
        """移除代理"""
        with self.lock:
            if proxy in self.proxies:
                self.proxies.remove(proxy)
                self.logger.debug(f"移除失效代理: {proxy.host}:{proxy.port}")
    
    def get_pool_stats(self) -> Dict:
        """获取代理池统计信息"""
        with self.lock:
            if not self.proxies:
                return {"total": 0, "active": 0, "avg_score": 0.0}
            
            active_count = len([p for p in self.proxies if not p.should_retire()])
            avg_score = sum(p.reliability_score for p in self.proxies) / len(self.proxies)
            
            return {
                "total": len(self.proxies),
                "active": active_count,
                "avg_score": round(avg_score, 3),
                "last_refresh": self.last_refresh.isoformat() if self.last_refresh != datetime.min else None
            }
    
    async def start_background_refresh(self):
        """启动后台刷新任务"""
        while True:
            try:
                await self.refresh_proxies()
                await asyncio.sleep(self.refresh_interval)
            except Exception as e:
                self.logger.error(f"后台代理刷新失败: {str(e)}")
                await asyncio.sleep(300)  # 出错时等待5分钟


class ProxyManager:
    """代理管理器"""
    
    def __init__(self):
        self.pool = ProxyPool(
            max_size=settings.crawler.proxy_pool_size,
            refresh_interval=3600
        )
        self.logger = get_logger()
        self._background_task = None
    
    async def initialize(self):
        """初始化代理管理器"""
        self.logger.info("初始化代理管理器...")
        
        # 首次刷新代理池
        await self.pool.refresh_proxies(force=True)
        
        # 启动后台刷新任务
        self._background_task = asyncio.create_task(self.pool.start_background_refresh())
        
        self.logger.info("代理管理器初始化完成")
    
    def get_proxy_for_request(self) -> Optional[Dict[str, str]]:
        """获取用于请求的代理字典"""
        proxy = self.pool.get_proxy()
        return proxy.proxy_dict if proxy else None
    
    def record_proxy_result(self, proxy_dict: Dict[str, str], success: bool, response_time: float = 0.0):
        """记录代理使用结果"""
        if not proxy_dict:
            return
        
        # 从代理字典解析代理信息
        proxy_url = proxy_dict.get("http", "")
        if not proxy_url:
            return
        
        try:
            parsed = urlparse(proxy_url)
            host = parsed.hostname
            port = parsed.port
            
            # 找到对应的代理对象
            with self.pool.lock:
                for proxy in self.pool.proxies:
                    if proxy.host == host and proxy.port == port:
                        self.pool.mark_proxy_used(proxy, success, response_time)
                        break
        
        except Exception as e:
            self.logger.debug(f"记录代理结果失败: {str(e)}")
    
    def get_stats(self) -> Dict:
        """获取代理管理器统计信息"""
        return self.pool.get_pool_stats()
    
    async def shutdown(self):
        """关闭代理管理器"""
        if self._background_task:
            self._background_task.cancel()
            try:
                await self._background_task
            except asyncio.CancelledError:
                pass


# 全局代理管理器实例
proxy_manager = ProxyManager() 