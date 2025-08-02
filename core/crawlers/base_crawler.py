"""
基础爬虫类
提供通用的爬虫功能和反爬虫机制
"""

import time
import random
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import requests
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException
from fake_useragent import UserAgent
from bs4 import BeautifulSoup

from core.config.settings import get_settings
from core.monitoring.logger import get_crawler_logger, log_crawler_operation, log_performance
from core.database.connection import get_db_session
from core.database.models import CrawlerLog

settings = get_settings()


class BaseCrawler(ABC):
    """基础爬虫类"""
    
    def __init__(self, site_name: str, site_config: Dict[str, Any]):
        self.site_name = site_name
        self.site_config = site_config
        self.logger = get_crawler_logger(site_name)
        self.session = None
        self.driver = None
        self.ua = UserAgent()
        
        # 从配置获取设置
        self.base_url = site_config.get("base_url", "")
        self.rate_limit = site_config.get("rate_limit", {})
        self.anti_bot_config = site_config.get("anti_bot", {})
        self.data_mapping = site_config.get("data_mapping", {})
        
        # 初始化请求会话
        self._init_session()
    
    def _init_session(self):
        """初始化请求会话"""
        self.session = requests.Session()
        
        # 设置默认headers
        self.session.headers.update({
            'User-Agent': self.ua.random,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        })
        
        # 设置超时
        self.session.timeout = settings.crawler.download_timeout
    
    def _init_selenium_driver(self) -> webdriver.Chrome:
        """初始化Selenium WebDriver"""
        chrome_options = Options()
        
        if self.anti_bot_config.get("headless", True):
            chrome_options.add_argument("--headless")
        
        # 反检测设置
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        # 设置User-Agent
        chrome_options.add_argument(f'--user-agent={self.ua.random}')
        
        # 禁用图片加载以提高速度
        prefs = {"profile.managed_default_content_settings.images": 2}
        chrome_options.add_experimental_option("prefs", prefs)
        
        try:
            driver = webdriver.Chrome(options=chrome_options)
            driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            return driver
        except Exception as e:
            self.logger.error(f"Chrome WebDriver初始化失败: {str(e)}")
            return None
    
    def _apply_rate_limit(self):
        """应用访问频率限制"""
        delay_range = self.rate_limit.get("delay_range", [1, 3])
        delay = random.uniform(delay_range[0], delay_range[1])
        
        if settings.crawler.randomize_download_delay:
            delay *= random.uniform(0.5, 1.5)
        
        time.sleep(delay)
    
    def _get_random_headers(self) -> Dict[str, str]:
        """获取随机headers"""
        headers = {
            'User-Agent': self.ua.random,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': random.choice([
                'en-US,en;q=0.9',
                'en-GB,en;q=0.9', 
                'en-CA,en;q=0.9',
                'en-AU,en;q=0.9'
            ]),
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Cache-Control': 'max-age=0'
        }
        return headers
    
    def make_request(self, url: str, method: str = "GET", **kwargs) -> Optional[requests.Response]:
        """发起HTTP请求"""
        task_id = f"{self.site_name}_{int(time.time())}"
        
        try:
            # 应用频率限制
            self._apply_rate_limit()
            
            # 更新headers
            if 'headers' not in kwargs:
                kwargs['headers'] = self._get_random_headers()
            
            # 发起请求
            response = self.session.request(method, url, **kwargs)
            response.raise_for_status()
            
            # 记录成功日志
            self._log_request_success(task_id, url, response)
            return response
            
        except requests.RequestException as e:
            self._log_request_error(task_id, url, str(e))
            return None
    
    def selenium_get(self, url: str, wait_element: Optional[str] = None, timeout: int = 10) -> Optional[str]:
        """使用Selenium获取页面内容"""
        task_id = f"{self.site_name}_selenium_{int(time.time())}"
        
        try:
            if not self.driver:
                self.driver = self._init_selenium_driver()
                if not self.driver:
                    return None
            
            # 应用频率限制
            self._apply_rate_limit()
            
            self.driver.get(url)
            
            # 等待特定元素加载
            if wait_element:
                wait = WebDriverWait(self.driver, timeout)
                wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, wait_element)))
            
            page_source = self.driver.page_source
            self.logger.info(f"Selenium成功获取页面: {url}")
            return page_source
            
        except (TimeoutException, WebDriverException) as e:
            self._log_request_error(task_id, url, str(e))
            return None
    
    def parse_html(self, html_content: str, parser: str = "lxml") -> BeautifulSoup:
        """解析HTML内容"""
        return BeautifulSoup(html_content, parser)
    
    def extract_data_by_selector(self, soup: BeautifulSoup, selector: str, 
                                 attribute: Optional[str] = None, multiple: bool = False) -> Union[str, List[str], None]:
        """通过CSS选择器提取数据"""
        try:
            if multiple:
                elements = soup.select(selector)
                if attribute:
                    return [elem.get(attribute, "").strip() for elem in elements]
                else:
                    return [elem.get_text().strip() for elem in elements]
            else:
                element = soup.select_one(selector)
                if element:
                    if attribute:
                        return element.get(attribute, "").strip()
                    else:
                        return element.get_text().strip()
                return None
        except Exception as e:
            self.logger.error(f"数据提取失败 - 选择器: {selector}, 错误: {str(e)}")
            return None
    
    def clean_text(self, text: str) -> str:
        """清理文本数据"""
        if not text:
            return ""
        
        # 去除多余空白
        text = " ".join(text.split())
        # 去除特殊字符
        text = text.replace("\n", " ").replace("\t", " ").replace("\r", " ")
        return text.strip()
    
    def extract_odds_value(self, odds_text: str) -> Optional[float]:
        """提取并验证赔率值"""
        try:
            # 清理文本
            odds_text = self.clean_text(odds_text)
            
            # 移除非数字字符（除了小数点）
            import re
            cleaned_odds = re.sub(r'[^\d\.]', '', odds_text)
            
            if not cleaned_odds:
                return None
            
            # 尝试转换为浮点数
            odds_value = float(cleaned_odds)
            
            # 验证赔率范围
            if 1.01 <= odds_value <= 1000.0:
                return round(odds_value, 3)
            else:
                self.logger.warning(f"赔率值超出正常范围: {odds_value}")
                return None
                
        except (ValueError, TypeError):
            self.logger.warning(f"无法解析赔率值: {odds_text}")
            return None
    
    def _log_request_success(self, task_id: str, url: str, response: requests.Response):
        """记录请求成功日志"""
        try:
            with get_db_session() as session:
                log_entry = CrawlerLog(
                    task_id=task_id,
                    site_name=self.site_name,
                    target_url=url,
                    status="success",
                    response_code=response.status_code,
                    response_time=response.elapsed.total_seconds(),
                    user_agent=response.request.headers.get('User-Agent', ''),
                    proxy_used=""  # 后续添加代理支持
                )
                session.add(log_entry)
        except Exception as e:
            self.logger.debug(f"记录请求日志失败: {str(e)}")
    
    def _log_request_error(self, task_id: str, url: str, error_msg: str):
        """记录请求错误日志"""
        try:
            with get_db_session() as session:
                log_entry = CrawlerLog(
                    task_id=task_id,
                    site_name=self.site_name,
                    target_url=url,
                    status="failed",
                    error_message=error_msg,
                    user_agent=self.session.headers.get('User-Agent', '') if self.session else '',
                )
                session.add(log_entry)
        except Exception as e:
            self.logger.debug(f"记录错误日志失败: {str(e)}")
    
    def close(self):
        """清理资源"""
        if self.session:
            self.session.close()
        
        if self.driver:
            try:
                self.driver.quit()
            except:
                pass
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
    
    @abstractmethod
    def get_matches(self, league_id: str) -> List[Dict[str, Any]]:
        """获取比赛列表 - 子类必须实现"""
        pass
    
    @abstractmethod  
    def get_odds(self, match_id: str) -> Dict[str, Any]:
        """获取比赛赔率 - 子类必须实现"""
        pass
    
    @abstractmethod
    def get_live_scores(self) -> List[Dict[str, Any]]:
        """获取实时比分 - 子类必须实现"""
        pass


class RetryMixin:
    """重试机制混入类"""
    
    def retry_request(self, func, max_retries: int = 3, backoff_factor: float = 1.0, **kwargs):
        """带重试的请求执行"""
        last_exception = None
        
        for attempt in range(max_retries + 1):
            try:
                return func(**kwargs)
            except Exception as e:
                last_exception = e
                if attempt < max_retries:
                    wait_time = backoff_factor * (2 ** attempt) + random.uniform(0, 1)
                    self.logger.warning(f"请求失败，{wait_time:.1f}秒后重试 (尝试 {attempt + 1}/{max_retries}): {str(e)}")
                    time.sleep(wait_time)
                else:
                    self.logger.error(f"请求最终失败，已重试{max_retries}次: {str(e)}")
        
        raise last_exception 