"""
统一的多网站采集引擎
协调管理所有爬虫，实现并发采集和数据聚合
"""

import asyncio
import json
from typing import Dict, List, Any, Optional, Type, Tuple
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
from collections import defaultdict

from core.crawlers.base_crawler import BaseCrawler
from core.crawlers.bet365_crawler import Bet365Crawler
from core.crawlers.williamhill_crawler import WilliamHillCrawler
from core.crawlers.pinnacle_crawler import PinnacleCrawler
from core.crawlers.leisu_crawler import LeisuCrawler
from core.monitoring.logger import get_logger, log_performance
from core.config.settings import get_settings
from core.utils.proxy_manager import proxy_manager
from core.utils.data_processor import data_pipeline
from core.database.connection import get_db_session
from core.database.models import Match, OddsData, Bookmaker, CrawlerLog

settings = get_settings()
logger = get_logger()


class CrawlerRegistry:
    """爬虫注册表"""
    
    def __init__(self):
        self.crawlers: Dict[str, Type[BaseCrawler]] = {
            "bet365": Bet365Crawler,
            "williamhill": WilliamHillCrawler,
            "pinnacle": PinnacleCrawler,
            "leisu": LeisuCrawler
        }
    
    def register_crawler(self, name: str, crawler_class: Type[BaseCrawler]):
        """注册新的爬虫类"""
        self.crawlers[name] = crawler_class
    
    def get_crawler_class(self, name: str) -> Optional[Type[BaseCrawler]]:
        """获取爬虫类"""
        return self.crawlers.get(name)
    
    def list_available_crawlers(self) -> List[str]:
        """列出可用的爬虫"""
        return list(self.crawlers.keys())


class CrawlerTask:
    """爬虫任务"""
    
    def __init__(self, site_name: str, league_id: str, task_type: str = "matches"):
        self.task_id = f"{site_name}_{int(time.time())}"
        self.site_name = site_name
        self.league_id = league_id
        self.task_type = task_type  # matches, odds, live_scores
        self.created_at = datetime.now(timezone.utc)
        self.status = "pending"  # pending, running, completed, failed
        self.result = None
        self.error = None
        self.duration = 0.0
        self.items_scraped = 0
    
    def __str__(self):
        return f"{self.site_name}_{self.league_id}_{self.task_type}"


class CrawlerWorker:
    """爬虫工作器"""
    
    def __init__(self, site_name: str, site_config: Dict[str, Any], crawler_class: Type[BaseCrawler]):
        self.site_name = site_name
        self.site_config = site_config
        self.crawler_class = crawler_class
        self.crawler_instance = None
        self.is_busy = False
        self.last_used = None
        self.success_count = 0
        self.error_count = 0
        
    def initialize(self):
        """初始化爬虫实例"""
        try:
            self.crawler_instance = self.crawler_class(self.site_config)
            logger.info(f"爬虫工作器初始化成功: {self.site_name}")
        except Exception as e:
            logger.error(f"爬虫工作器初始化失败 {self.site_name}: {str(e)}")
            raise
    
    def execute_task(self, task: CrawlerTask) -> CrawlerTask:
        """执行爬虫任务"""
        if not self.crawler_instance:
            task.status = "failed"
            task.error = "爬虫实例未初始化"
            return task
        
        self.is_busy = True
        start_time = datetime.now(timezone.utc)
        task.status = "running"
        
        # 导入数据保存器
        from core.data.saver import DataSaver
        data_saver = DataSaver()
        
        try:
            with log_performance(f"crawler_task_{task.task_type}", site=self.site_name, league=task.league_id):
                if task.task_type == "matches":
                    result = self.crawler_instance.get_matches(task.league_id)
                    
                    # 保存数据到数据库
                    if result and isinstance(result, list):
                        save_stats = data_saver.save_matches(result, self.site_name)
                        task.items_scraped = save_stats.get("saved", 0)
                        logger.info(f"保存数据完成: {save_stats}")
                    else:
                        task.items_scraped = 0
                        
                elif task.task_type == "live_scores":
                    result = self.crawler_instance.get_live_scores()
                elif task.task_type == "odds":
                    # 需要额外的match_id参数
                    match_id = getattr(task, 'match_id', None)
                    if match_id:
                        result = self.crawler_instance.get_odds(match_id)
                    else:
                        raise ValueError("获取详细赔率需要match_id参数")
                else:
                    raise ValueError(f"不支持的任务类型: {task.task_type}")
                
                task.result = result
                task.status = "completed"
                self.success_count += 1
                
                # 记录爬虫操作日志
                data_saver.log_crawler_operation(
                    task_id=task.task_id,
                    site_name=self.site_name,
                    target_url=f"league:{task.league_id}",
                    status="success",
                    response_time=task.duration,
                    items_scraped=task.items_scraped
                )
                
        except Exception as e:
            task.status = "failed"
            task.error = str(e)
            self.error_count += 1
            logger.error(f"爬虫任务执行失败 {task}: {str(e)}")
            
            # 记录错误日志
            data_saver.log_crawler_operation(
                task_id=task.task_id,
                site_name=self.site_name,
                target_url=f"league:{task.league_id}",
                status="failed",
                error_message=str(e)
            )
        
        finally:
            self.is_busy = False
            self.last_used = datetime.now(timezone.utc)
            task.duration = (self.last_used - start_time).total_seconds()
        
        return task
    
    def cleanup(self):
        """清理资源"""
        if self.crawler_instance:
            try:
                self.crawler_instance.close()
            except Exception as e:
                logger.error(f"清理爬虫实例失败 {self.site_name}: {str(e)}")
    
    @property
    def reliability_score(self) -> float:
        """可靠性评分"""
        total_tasks = self.success_count + self.error_count
        if total_tasks == 0:
            return 1.0
        return self.success_count / total_tasks


class CrawlerEngine:
    """多网站采集引擎"""
    
    def __init__(self):
        self.logger = get_logger()
        self.registry = CrawlerRegistry()
        self.workers: Dict[str, CrawlerWorker] = {}
        self.task_queue: List[CrawlerTask] = []
        self.completed_tasks: List[CrawlerTask] = []
        self.executor = ThreadPoolExecutor(max_workers=5)
        
        # 配置
        self.max_concurrent_tasks = settings.crawler.concurrent_requests
        self.task_timeout = 300  # 5分钟超时
        
        # 状态
        self.is_running = False
        self.stats = {
            "total_tasks": 0,
            "completed_tasks": 0,
            "failed_tasks": 0,
            "active_workers": 0
        }
    
    def initialize(self, site_configs: Dict[str, Any]):
        """初始化采集引擎"""
        self.logger.info("初始化多网站采集引擎...")
        
        # 初始化爬虫工作器
        for site_name, site_config in site_configs.items():
            if not site_config.get("enabled", False):
                continue
            
            crawler_class = self.registry.get_crawler_class(site_name)
            if not crawler_class:
                self.logger.warning(f"未找到爬虫实现: {site_name}")
                continue
            
            try:
                worker = CrawlerWorker(site_name, site_config, crawler_class)
                worker.initialize()
                self.workers[site_name] = worker
                self.logger.info(f"工作器初始化成功: {site_name}")
            except Exception as e:
                self.logger.error(f"工作器初始化失败 {site_name}: {str(e)}")
        
        self.stats["active_workers"] = len(self.workers)
        self.logger.info(f"采集引擎初始化完成，活跃工作器: {self.stats['active_workers']}")
    
    def add_crawling_task(self, site_name: str, league_id: str, task_type: str = "matches"):
        """添加爬虫任务"""
        if site_name not in self.workers:
            self.logger.warning(f"网站 {site_name} 没有可用的工作器")
            return
        
        task = CrawlerTask(site_name, league_id, task_type)
        self.task_queue.append(task)
        self.stats["total_tasks"] += 1
        
        self.logger.debug(f"添加爬虫任务: {task}")
    
    def add_batch_tasks(self, tasks_config: List[Dict[str, str]]):
        """批量添加任务"""
        for task_config in tasks_config:
            self.add_crawling_task(
                task_config.get("site_name"),
                task_config.get("league_id"),
                task_config.get("task_type", "matches")
            )
    
    def execute_tasks_parallel(self, max_workers: Optional[int] = None) -> List[CrawlerTask]:
        """并行执行任务"""
        if not self.task_queue:
            self.logger.info("没有待执行的任务")
            return []
        
        max_workers = max_workers or min(len(self.task_queue), self.max_concurrent_tasks)
        
        self.logger.info(f"开始并行执行 {len(self.task_queue)} 个任务，最大并发: {max_workers}")
        
        completed_tasks = []
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # 提交所有任务
            future_to_task = {}
            
            for task in self.task_queue:
                worker = self.workers.get(task.site_name)
                if worker and not worker.is_busy:
                    future = executor.submit(worker.execute_task, task)
                    future_to_task[future] = task
            
            # 收集结果
            for future in as_completed(future_to_task, timeout=self.task_timeout):
                try:
                    completed_task = future.result()
                    completed_tasks.append(completed_task)
                    
                    if completed_task.status == "completed":
                        self.stats["completed_tasks"] += 1
                    else:
                        self.stats["failed_tasks"] += 1
                    
                    self.logger.info(f"任务完成: {completed_task}, 状态: {completed_task.status}")
                    
                except Exception as e:
                    task = future_to_task[future]
                    task.status = "failed"
                    task.error = f"执行异常: {str(e)}"
                    completed_tasks.append(task)
                    self.stats["failed_tasks"] += 1
                    self.logger.error(f"任务执行异常 {task}: {str(e)}")
        
        # 清空任务队列
        self.task_queue.clear()
        self.completed_tasks.extend(completed_tasks)
        
        return completed_tasks
    
    def crawl_all_leagues(self, leagues: List[str], sites: Optional[List[str]] = None) -> Dict[str, List[Dict[str, Any]]]:
        """爬取所有联赛的数据"""
        if sites is None:
            sites = list(self.workers.keys())
        
        # 构建任务列表
        tasks = []
        for site_name in sites:
            for league_id in leagues:
                tasks.append({
                    "site_name": site_name,
                    "league_id": league_id,
                    "task_type": "matches"
                })
        
        self.add_batch_tasks(tasks)
        
        # 执行任务
        completed_tasks = self.execute_tasks_parallel()
        
        # 聚合结果
        results = defaultdict(list)
        
        for task in completed_tasks:
            if task.status == "completed" and task.result:
                key = f"{task.site_name}_{task.league_id}"
                results[key] = task.result
        
        return dict(results)
    
    def aggregate_match_data(self, crawl_results: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
        """聚合多源比赛数据"""
        aggregated_matches = {}
        
        for source_key, matches in crawl_results.items():
            site_name, league_id = source_key.split("_", 1)
            
            for match in matches:
                # 使用球队名称和日期作为聚合键
                home_team = match.get("home_team", "").lower().strip()
                away_team = match.get("away_team", "").lower().strip()
                match_date = match.get("match_date", "")
                
                if not all([home_team, away_team, match_date]):
                    continue
                
                # 创建聚合键
                agg_key = f"{league_id}_{home_team}_{away_team}_{match_date[:10]}"
                
                if agg_key not in aggregated_matches:
                    # 创建聚合的比赛记录
                    aggregated_matches[agg_key] = {
                        "league_id": league_id,
                        "home_team": match["home_team"],
                        "away_team": match["away_team"],
                        "match_date": match_date,
                        "sources": {},
                        "aggregated_odds": {},
                        "extracted_at": datetime.now(timezone.utc).isoformat()
                    }
                
                # 添加来源数据
                aggregated_matches[agg_key]["sources"][site_name] = {
                    "odds": match.get("odds", {}),
                    "extracted_at": match.get("extracted_at")
                }
        
        # 计算聚合赔率
        for match_data in aggregated_matches.values():
            match_data["aggregated_odds"] = self._calculate_aggregated_odds(match_data["sources"])
        
        return list(aggregated_matches.values())
    
    def _calculate_aggregated_odds(self, sources: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        """计算聚合赔率"""
        aggregated = {}
        
        # 收集所有市场的赔率
        all_markets = defaultdict(list)
        
        for site_name, source_data in sources.items():
            odds = source_data.get("odds", {})
            for market_type, market_odds in odds.items():
                if isinstance(market_odds, dict):
                    all_markets[market_type].append((site_name, market_odds))
        
        # 计算每个市场的平均赔率
        for market_type, market_data_list in all_markets.items():
            if market_type == "match_winner":
                aggregated[market_type] = self._average_match_winner_odds(market_data_list)
            elif market_type == "total_goals":
                aggregated[market_type] = self._average_total_goals_odds(market_data_list)
            elif market_type == "both_teams_score":
                aggregated[market_type] = self._average_btts_odds(market_data_list)
        
        return aggregated
    
    def _average_match_winner_odds(self, market_data_list: List[Tuple[str, Dict[str, float]]]) -> Dict[str, Any]:
        """计算胜平负平均赔率"""
        home_odds = []
        draw_odds = []
        away_odds = []
        
        for site_name, odds in market_data_list:
            if all(key in odds for key in ["home", "draw", "away"]):
                home_odds.append(odds["home"])
                draw_odds.append(odds["draw"])
                away_odds.append(odds["away"])
        
        if not home_odds:
            return {}
        
        avg_home = sum(home_odds) / len(home_odds)
        avg_draw = sum(draw_odds) / len(draw_odds)
        avg_away = sum(away_odds) / len(away_odds)
        
        return {
            "home": round(avg_home, 3),
            "draw": round(avg_draw, 3),
            "away": round(avg_away, 3),
            "sources_count": len(home_odds)
        }
    
    def _average_total_goals_odds(self, market_data_list: List[Tuple[str, Dict[str, float]]]) -> Dict[str, Any]:
        """计算大小球平均赔率"""
        over_odds = []
        under_odds = []
        
        for site_name, odds in market_data_list:
            if "over_2_5" in odds and "under_2_5" in odds:
                over_odds.append(odds["over_2_5"])
                under_odds.append(odds["under_2_5"])
        
        if not over_odds:
            return {}
        
        return {
            "over_2_5": round(sum(over_odds) / len(over_odds), 3),
            "under_2_5": round(sum(under_odds) / len(under_odds), 3),
            "sources_count": len(over_odds)
        }
    
    def _average_btts_odds(self, market_data_list: List[Tuple[str, Dict[str, float]]]) -> Dict[str, Any]:
        """计算双方进球平均赔率"""
        yes_odds = []
        no_odds = []
        
        for site_name, odds in market_data_list:
            if "yes" in odds and "no" in odds:
                yes_odds.append(odds["yes"])
                no_odds.append(odds["no"])
        
        if not yes_odds:
            return {}
        
        return {
            "yes": round(sum(yes_odds) / len(yes_odds), 3),
            "no": round(sum(no_odds) / len(no_odds), 3),
            "sources_count": len(yes_odds)
        }
    
    def save_aggregated_data(self, aggregated_matches: List[Dict[str, Any]]):
        """保存聚合数据到数据库"""
        saved_count = 0
        
        try:
            with get_db_session() as session:
                for match_data in aggregated_matches:
                    try:
                        # 检查是否已存在
                        existing_match = session.query(Match).filter(
                            Match.match_id == match_data.get("match_id")
                        ).first()
                        
                        if existing_match:
                            # 更新现有记录
                            self._update_existing_match(session, existing_match, match_data)
                        else:
                            # 创建新记录
                            self._create_new_match(session, match_data)
                        
                        saved_count += 1
                    
                    except Exception as e:
                        self.logger.error(f"保存比赛数据失败: {str(e)}")
                        continue
            
            self.logger.info(f"成功保存 {saved_count}/{len(aggregated_matches)} 场比赛数据")
            
        except Exception as e:
            self.logger.error(f"保存聚合数据失败: {str(e)}")
    
    def _create_new_match(self, session, match_data: Dict[str, Any]):
        """创建新的比赛记录"""
        # 实现具体的数据库保存逻辑
        pass
    
    def _update_existing_match(self, session, existing_match, match_data: Dict[str, Any]):
        """更新现有比赛记录"""
        # 实现具体的数据库更新逻辑
        pass
    
    def get_engine_stats(self) -> Dict[str, Any]:
        """获取引擎统计信息"""
        worker_stats = {}
        
        for site_name, worker in self.workers.items():
            worker_stats[site_name] = {
                "is_busy": worker.is_busy,
                "success_count": worker.success_count,
                "error_count": worker.error_count,
                "reliability_score": worker.reliability_score,
                "last_used": worker.last_used.isoformat() if worker.last_used else None
            }
        
        return {
            "engine_stats": self.stats,
            "worker_stats": worker_stats,
            "task_queue_size": len(self.task_queue),
            "completed_tasks": len(self.completed_tasks)
        }
    
    def cleanup(self):
        """清理资源"""
        self.logger.info("清理采集引擎资源...")
        
        # 清理所有工作器
        for worker in self.workers.values():
            worker.cleanup()
        
        # 关闭线程池
        self.executor.shutdown(wait=True)
        
        self.logger.info("采集引擎资源清理完成")


# 全局采集引擎实例
crawler_engine = CrawlerEngine() 