"""
竞彩爬虫系统配置模块
基于 Pydantic Settings 的配置管理
"""

from typing import List, Optional
from pydantic import Field
from pydantic_settings import BaseSettings
import os


class DatabaseConfig(BaseSettings):
    """数据库配置"""
    host: str = Field(default="localhost", env="DB_HOST")
    port: int = Field(default=5432, env="DB_PORT")
    name: str = Field(default="cc_crawler", env="DB_NAME")
    user: str = Field(default="postgres", env="DB_USER")
    password: str = Field(default="", env="DB_PASSWORD")
    
    @property
    def url(self) -> str:
        """构建数据库连接URL"""
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.name}"


class RedisConfig(BaseSettings):
    """Redis配置"""
    host: str = Field(default="localhost", env="REDIS_HOST")
    port: int = Field(default=6379, env="REDIS_PORT")
    db: int = Field(default=0, env="REDIS_DB")
    password: Optional[str] = Field(default=None, env="REDIS_PASSWORD")
    
    @property
    def url(self) -> str:
        """构建Redis连接URL"""
        auth = f":{self.password}@" if self.password else ""
        return f"redis://{auth}{self.host}:{self.port}/{self.db}"


class CrawlerConfig(BaseSettings):
    """爬虫配置"""
    # 并发设置
    concurrent_requests: int = Field(default=16, env="CRAWLER_CONCURRENT_REQUESTS")
    download_delay: float = Field(default=2.0, env="CRAWLER_DOWNLOAD_DELAY")
    
    # 重试设置
    retry_times: int = Field(default=3, env="CRAWLER_RETRY_TIMES")
    retry_http_codes: List[int] = Field(default=[500, 502, 503, 504, 408, 429])
    
    # User-Agent轮换
    randomize_download_delay: bool = Field(default=True, env="CRAWLER_RANDOMIZE_DELAY")
    
    # 超时设置
    download_timeout: int = Field(default=30, env="CRAWLER_DOWNLOAD_TIMEOUT")
    
    # 代理设置
    use_proxy: bool = Field(default=False, env="CRAWLER_USE_PROXY")
    proxy_pool_size: int = Field(default=50, env="CRAWLER_PROXY_POOL_SIZE")


class APIConfig(BaseSettings):
    """API服务配置"""
    host: str = Field(default="0.0.0.0", env="API_HOST")
    port: int = Field(default=8000, env="API_PORT")
    debug: bool = Field(default=False, env="API_DEBUG")
    
    # JWT设置
    secret_key: str = Field(default="your-secret-key", env="API_SECRET_KEY")
    access_token_expire_minutes: int = Field(default=30, env="API_TOKEN_EXPIRE")


class MonitoringConfig(BaseSettings):
    """监控配置"""
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    log_rotation: str = Field(default="1 day", env="LOG_ROTATION")
    log_retention: str = Field(default="30 days", env="LOG_RETENTION")
    
    # Prometheus指标
    enable_metrics: bool = Field(default=True, env="ENABLE_METRICS")
    metrics_port: int = Field(default=8001, env="METRICS_PORT")


class TargetSitesConfig(BaseSettings):
    """目标网站配置"""
    # 主要目标网站
    bet365_enabled: bool = Field(default=True, env="BET365_ENABLED")
    williamhill_enabled: bool = Field(default=True, env="WILLIAMHILL_ENABLED")
    pinnacle_enabled: bool = Field(default=True, env="PINNACLE_ENABLED")
    leisu_enabled: bool = Field(default=True, env="LEISU_ENABLED")
    
    # 数据采集频率(分钟)
    live_odds_interval: int = Field(default=5, env="LIVE_ODDS_INTERVAL")
    prematch_odds_interval: int = Field(default=60, env="PREMATCH_ODDS_INTERVAL")
    
    # 目标联赛ID
    target_leagues: List[str] = Field(
        default=["EPL", "LA_LIGA", "BUNDESLIGA", "SERIE_A", "LIGUE_1"],
        env="TARGET_LEAGUES"
    )


class Settings(BaseSettings):
    """主配置类"""
    # 环境设置
    environment: str = Field(default="development", env="ENVIRONMENT")
    debug: bool = Field(default=True, env="DEBUG")
    
    # 数据库配置直接嵌入
    db_host: str = Field(default="localhost", env="DB_HOST")
    db_port: int = Field(default=5432, env="DB_PORT")
    db_name: str = Field(default="cc_crawler", env="DB_NAME")
    db_user: str = Field(default="postgres", env="DB_USER")
    db_password: str = Field(default="", env="DB_PASSWORD")
    
    # Redis配置直接嵌入
    redis_host: str = Field(default="localhost", env="REDIS_HOST")
    redis_port: int = Field(default=6379, env="REDIS_PORT")
    redis_db: int = Field(default=0, env="REDIS_DB")
    redis_password: Optional[str] = Field(default=None, env="REDIS_PASSWORD")
    
    # 爬虫配置
    crawler_concurrent_requests: int = Field(default=16, env="CRAWLER_CONCURRENT_REQUESTS")
    crawler_download_delay: float = Field(default=2.0, env="CRAWLER_DOWNLOAD_DELAY")
    crawler_retry_times: int = Field(default=3, env="CRAWLER_RETRY_TIMES")
    crawler_randomize_delay: bool = Field(default=True, env="CRAWLER_RANDOMIZE_DELAY")
    crawler_download_timeout: int = Field(default=30, env="CRAWLER_DOWNLOAD_TIMEOUT")
    crawler_use_proxy: bool = Field(default=False, env="CRAWLER_USE_PROXY")
    crawler_proxy_pool_size: int = Field(default=50, env="CRAWLER_PROXY_POOL_SIZE")
    
    # API配置
    api_host: str = Field(default="0.0.0.0", env="API_HOST")
    api_port: int = Field(default=8000, env="API_PORT")
    api_debug: bool = Field(default=False, env="API_DEBUG")
    api_secret_key: str = Field(default="your-secret-key", env="API_SECRET_KEY")
    api_token_expire: int = Field(default=30, env="API_TOKEN_EXPIRE")
    
    # 监控配置
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    log_rotation: str = Field(default="1 day", env="LOG_ROTATION")
    log_retention: str = Field(default="30 days", env="LOG_RETENTION")
    enable_metrics: bool = Field(default=True, env="ENABLE_METRICS")
    metrics_port: int = Field(default=8001, env="METRICS_PORT")
    
    # 目标网站配置
    bet365_enabled: bool = Field(default=True, env="BET365_ENABLED")
    williamhill_enabled: bool = Field(default=True, env="WILLIAMHILL_ENABLED")
    pinnacle_enabled: bool = Field(default=True, env="PINNACLE_ENABLED")
    leisu_enabled: bool = Field(default=True, env="LEISU_ENABLED")
    live_odds_interval: int = Field(default=5, env="LIVE_ODDS_INTERVAL")
    prematch_odds_interval: int = Field(default=60, env="PREMATCH_ODDS_INTERVAL")
    target_leagues: List[str] = Field(
        default=["EPL", "LA_LIGA", "BUNDESLIGA", "SERIE_A", "LIGUE_1"],
        env="TARGET_LEAGUES"
    )
    
    @property
    def database(self) -> DatabaseConfig:
        """向后兼容的数据库配置属性"""
        return DatabaseConfig(
            host=self.db_host,
            port=self.db_port,
            name=self.db_name,
            user=self.db_user,
            password=self.db_password
        )
    
    @property
    def redis(self) -> RedisConfig:
        """向后兼容的Redis配置属性"""
        return RedisConfig(
            host=self.redis_host,
            port=self.redis_port,
            db=self.redis_db,
            password=self.redis_password
        )
    
    @property
    def crawler(self) -> CrawlerConfig:
        """向后兼容的爬虫配置属性"""
        return CrawlerConfig(
            concurrent_requests=self.crawler_concurrent_requests,
            download_delay=self.crawler_download_delay,
            retry_times=self.crawler_retry_times,
            randomize_download_delay=self.crawler_randomize_delay,
            download_timeout=self.crawler_download_timeout,
            use_proxy=self.crawler_use_proxy,
            proxy_pool_size=self.crawler_proxy_pool_size
        )
    
    @property
    def api(self) -> APIConfig:
        """向后兼容的API配置属性"""
        return APIConfig(
            host=self.api_host,
            port=self.api_port,
            debug=self.api_debug,
            secret_key=self.api_secret_key,
            access_token_expire_minutes=self.api_token_expire
        )
    
    @property
    def monitoring(self) -> MonitoringConfig:
        """向后兼容的监控配置属性"""
        return MonitoringConfig(
            log_level=self.log_level,
            log_rotation=self.log_rotation,
            log_retention=self.log_retention,
            enable_metrics=self.enable_metrics,
            metrics_port=self.metrics_port
        )
    
    @property
    def target_sites(self) -> TargetSitesConfig:
        """向后兼容的目标网站配置属性"""
        return TargetSitesConfig(
            bet365_enabled=self.bet365_enabled,
            williamhill_enabled=self.williamhill_enabled,
            pinnacle_enabled=self.pinnacle_enabled,
            live_odds_interval=self.live_odds_interval,
            prematch_odds_interval=self.prematch_odds_interval,
            target_leagues=self.target_leagues
        )
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


# 全局配置实例
settings = Settings()


def get_settings() -> Settings:
    """获取配置实例"""
    return settings


def load_config_from_file(config_path: str) -> Settings:
    """从文件加载配置"""
    if os.path.exists(config_path):
        return Settings(_env_file=config_path)
    return settings 