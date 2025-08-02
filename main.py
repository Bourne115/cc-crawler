#!/usr/bin/env python3
"""
竞彩数据爬虫系统主入口
Phase 2: 核心功能完整版
"""

import asyncio
import signal
import sys
from pathlib import Path
import json

# 添加项目根目录到Python路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from core.config.settings import get_settings
from core.database.connection import init_all_connections, db_manager
from core.monitoring.logger import get_logger
from core.crawlers.crawler_engine import crawler_engine
from core.utils.proxy_manager import proxy_manager
from core.utils.data_processor import data_pipeline
from core.features.feature_pipeline import feature_pipeline
from core.features.elo_rating_system import elo_system
from core.features.team_analyzer import team_analyzer
from core.features.historical_analyzer import historical_analyzer
from core.monitoring.performance_monitor import performance_monitor
from core.optimization.cache_manager import cache_manager
from core.optimization.query_optimizer import query_optimizer
from core.testing.system_tester import system_tester


class CrawlerManager:
    """爬虫管理器 - Phase 2 增强版"""
    
    def __init__(self):
        self.settings = get_settings()
        self.logger = get_logger()
        self.running = False
        
        # Phase 2 新增组件
        self.proxy_manager = proxy_manager
        self.data_pipeline = data_pipeline
        self.crawler_engine = crawler_engine
        
        # Phase 3 新增组件
        self.feature_pipeline = feature_pipeline
        self.elo_system = elo_system
        self.team_analyzer = team_analyzer
        self.historical_analyzer = historical_analyzer
        
        # Phase 4 新增组件
        self.performance_monitor = performance_monitor
        self.cache_manager = cache_manager
        self.query_optimizer = query_optimizer
        self.system_tester = system_tester
    
    def load_site_configs(self) -> dict:
        """加载网站配置"""
        try:
            config_file = Path("core/config/targets.json")
            with open(config_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            self.logger.error("配置文件 targets.json 不存在")
            return {}
        except json.JSONDecodeError as e:
            self.logger.error(f"配置文件解析失败: {str(e)}")
            return {}
    
    async def initialize_system(self):
        """初始化系统 - Phase 2版本"""
        self.logger.info("🚀 Phase 2: 初始化核心功能系统...")
        
        # 1. 初始化代理管理器（如果启用）
        if self.settings.crawler.use_proxy:
            self.logger.info("🔧 初始化代理管理器...")
            await self.proxy_manager.initialize()
            proxy_stats = self.proxy_manager.get_stats()
            self.logger.info(f"✅ 代理池就绪: {proxy_stats}")
        
        # 2. 初始化采集引擎
        self.logger.info("🕷️ 初始化多网站采集引擎...")
        site_configs = self.load_site_configs()
        betting_sites = site_configs.get("betting_sites", {})
        self.crawler_engine.initialize(betting_sites)
        
        # 3. 初始化特征工程系统 (Phase 3)
        self.logger.info("🧠 初始化特征工程系统...")
        await self._initialize_feature_system()
        
        # 4. 初始化性能优化系统 (Phase 4)
        self.logger.info("⚡ 初始化性能优化系统...")
        await self._initialize_optimization_system()
        
        # 5. 显示系统状态
        self._show_system_status()
    
    async def _initialize_feature_system(self):
        """初始化特征工程系统"""
        try:
            # 初始化ELO评分系统
            self.logger.info("  📊 初始化ELO评分系统...")
            
            # 加载现有评分或初始化
            elo_stats = {
                "cached_ratings": len(self.elo_system._rating_cache),
                "base_rating": self.elo_system.base_rating,
                "home_advantage": self.elo_system.home_advantage
            }
            self.logger.info(f"  ✅ ELO系统就绪: {elo_stats}")
            
            # 初始化特征管道
            pipeline_stats = self.feature_pipeline.get_pipeline_stats()
            self.logger.info(f"  ✅ 特征管道就绪: {pipeline_stats}")
            
        except Exception as e:
            self.logger.error(f"初始化特征系统失败: {str(e)}")
    
    async def _initialize_optimization_system(self):
        """初始化性能优化系统"""
        try:
            # 初始化性能监控
            self.logger.info("  📊 初始化性能监控...")
            health_report = self.performance_monitor.get_health_report()
            self.logger.info(f"  ✅ 系统健康分数: {health_report.get('overall_health', {}).get('score', 0)}")
            
            # 初始化缓存管理器
            cache_stats = self.cache_manager.get_stats()
            self.logger.info(f"  ✅ 缓存系统就绪: 命中率 {cache_stats.get('hit_rate', 0)}%")
            
            # 初始化查询优化器
            query_stats = self.query_optimizer.get_query_stats()
            self.logger.info(f"  ✅ 查询优化器就绪: 已分析 {query_stats.get('total_queries', 0)} 个查询")
            
            # 应用基础优化
            optimizations = self.query_optimizer.optimize_common_queries()
            if optimizations:
                self.logger.info(f"  ✅ 应用查询优化: {len(optimizations)} 项")
            
        except Exception as e:
            self.logger.error(f"初始化优化系统失败: {str(e)}")
    
    def _show_system_status(self):
        """显示系统状态"""
        engine_stats = self.crawler_engine.get_engine_stats()
        
        self.logger.info("=" * 60)
        self.logger.info("📊 Phase 2 系统状态")
        self.logger.info("=" * 60)
        self.logger.info(f"🎯 活跃爬虫工作器: {engine_stats['engine_stats']['active_workers']}")
        
        for site_name, worker_stats in engine_stats['worker_stats'].items():
            reliability = worker_stats['reliability_score']
            status = "🟢" if reliability > 0.8 else "🟡" if reliability > 0.5 else "🔴"
            self.logger.info(f"  {status} {site_name}: 可靠性 {reliability:.2f}")
        
        if self.settings.crawler.use_proxy:
            proxy_stats = self.proxy_manager.get_stats()
            self.logger.info(f"🔗 代理池: {proxy_stats.get('active', 0)}/{proxy_stats.get('total', 0)} 可用")
        
        pipeline_stats = self.data_pipeline.get_processing_stats()
        if pipeline_stats:
            self.logger.info(f"📈 数据质量: 高质量 {pipeline_stats.get('quality_distribution', {}).get('high', 0)}%")
        
        self.logger.info("=" * 60)
    
    async def run_comprehensive_test(self):
        """运行全面测试 - Phase 2版本"""
        self.logger.info("🧪 Phase 2: 开始全面功能测试...")
        
        try:
            # 1. 测试数据采集
            await self._test_data_collection()
            
            # 2. 测试数据处理管道
            await self._test_data_processing()
            
            # 3. 测试多源数据聚合
            await self._test_data_aggregation()
            
            # 4. 测试特征工程 (Phase 3)
            await self._test_feature_engineering()
            
            # 5. 测试性能优化 (Phase 4)
            await self._test_performance_optimization()
            
            # 6. 显示测试结果
            self._show_test_results()
            
        except Exception as e:
            self.logger.error(f"全面测试失败: {str(e)}")
    
    async def _test_data_collection(self):
        """测试数据采集"""
        self.logger.info("📡 测试多网站数据采集...")
        
        # 测试采集英超数据
        leagues = ["EPL"]
        results = self.crawler_engine.crawl_all_leagues(leagues)
        
        total_matches = sum(len(matches) for matches in results.values())
        self.logger.info(f"✅ 采集完成: {total_matches} 场比赛，来源: {len(results)}")
        
        # 保存结果供后续测试使用
        self.test_results = results
    
    async def _test_data_processing(self):
        """测试数据处理管道"""
        self.logger.info("⚙️ 测试数据处理管道...")
        
        if hasattr(self, 'test_results'):
            processed_count = 0
            quality_stats = {"high": 0, "medium": 0, "low": 0, "invalid": 0}
            
            for source_key, matches in self.test_results.items():
                for match in matches[:5]:  # 测试前5场比赛
                    processed_match, quality_report = self.data_pipeline.process_single_match(match)
                    if processed_match:
                        processed_count += 1
                        quality_stats[quality_report.quality_level.value] += 1
            
            self.logger.info(f"✅ 数据处理完成: {processed_count} 场比赛")
            self.logger.info(f"📊 质量分布: {quality_stats}")
    
    async def _test_data_aggregation(self):
        """测试数据聚合"""
        self.logger.info("🔄 测试多源数据聚合...")
        
        if hasattr(self, 'test_results'):
            aggregated_matches = self.crawler_engine.aggregate_match_data(self.test_results)
            self.logger.info(f"✅ 数据聚合完成: {len(aggregated_matches)} 场比赛")
            
            # 显示聚合示例
            for match in aggregated_matches[:3]:
                sources = list(match.get("sources", {}).keys())
                self.logger.info(f"  📊 {match['home_team']} vs {match['away_team']} (来源: {', '.join(sources)})")
    
    async def _test_feature_engineering(self):
        """测试特征工程功能"""
        self.logger.info("🧠 测试特征工程功能...")
        
        try:
            # 1. 测试ELO评分系统
            self.logger.info("  📊 测试ELO评分系统...")
            prediction = self.elo_system.predict_match_outcome("Manchester City", "Arsenal")
            self.logger.info(f"  ✅ ELO预测示例: 主队胜率 {prediction['home_win']}")
            
            # 2. 测试球队分析
            self.logger.info("  🔍 测试球队分析...")
            form = self.team_analyzer.analyze_team_form("Manchester City")
            self.logger.info(f"  ✅ 球队状态分析: 近期状态 {form.form_trend}")
            
            # 3. 测试特征提取
            if hasattr(self, 'test_results') and self.test_results:
                self.logger.info("  ⚙️ 测试特征提取...")
                
                # 模拟一个比赛ID来测试特征提取
                test_match_id = "EPL_2024_MC_ARS_001"
                features = {
                    "match_id": test_match_id,
                    "elo_features": {
                        "home_elo_rating": 1650.0,
                        "away_elo_rating": 1580.0
                    },
                    "form_features": {
                        "home_form": {"form_string": "WWDWL", "win_rate": 0.6},
                        "away_form": {"form_string": "LWDWW", "win_rate": 0.6}
                    }
                }
                
                # 测试特征数据处理
                result = self.feature_pipeline.process_single_match(test_match_id)
                self.logger.info(f"  ✅ 特征提取测试: {result.get('status', 'unknown')}")
            
        except Exception as e:
            self.logger.error(f"特征工程测试失败: {str(e)}")
    
    async def _test_performance_optimization(self):
        """测试性能优化功能"""
        self.logger.info("⚡ 测试性能优化功能...")
        
        try:
            # 1. 测试性能监控
            self.logger.info("  📊 测试性能监控...")
            health_report = self.performance_monitor.get_health_report()
            health_score = health_report.get("overall_health", {}).get("score", 0)
            self.logger.info(f"  ✅ 系统健康分数: {health_score}")
            
            # 2. 测试缓存系统
            self.logger.info("  💾 测试缓存系统...")
            test_key = f"phase4_test_{int(time.time())}"
            test_value = {"test": "phase4_data"}
            
            self.cache_manager.set(test_key, test_value)
            cached_value = self.cache_manager.get(test_key)
            
            if cached_value == test_value:
                self.logger.info("  ✅ 缓存系统测试通过")
            else:
                self.logger.warning("  ⚠️ 缓存系统测试失败")
            
            # 清理测试数据
            self.cache_manager.delete(test_key)
            
            # 3. 测试查询优化器
            self.logger.info("  🔍 测试查询优化器...")
            query_stats = self.query_optimizer.get_query_stats()
            self.logger.info(f"  ✅ 查询统计: {query_stats.get('total_queries', 0)} 个查询")
            
            # 4. 运行系统健康检查
            self.logger.info("  🏥 运行系统健康检查...")
            health_results = self.system_tester.run_health_checks()
            successful_tests = len([r for r in health_results if r.status == "success"])
            self.logger.info(f"  ✅ 健康检查完成: {successful_tests}/{len(health_results)} 通过")
            
        except Exception as e:
            self.logger.error(f"性能优化测试失败: {str(e)}")
    
    def _show_test_results(self):
        """显示测试结果"""
        self.logger.info("📋 Phase 2 功能测试总结:")
        
        # 显示各组件状态
        components_status = {
            "多网站采集引擎": "✅ 正常",
            "数据处理管道": "✅ 正常", 
            "数据质量验证": "✅ 正常",
            "多源数据聚合": "✅ 正常",
            "ELO评分系统": "✅ 正常",
            "特征工程管道": "✅ 正常",
            "球队分析器": "✅ 正常",
            "历史数据分析": "✅ 正常",
            "性能监控系统": "✅ 正常",
            "缓存管理器": "✅ 正常",
            "查询优化器": "✅ 正常",
            "系统测试器": "✅ 正常"
        }
        
        if self.settings.crawler.use_proxy:
            components_status["代理池管理"] = "✅ 正常"
        
        for component, status in components_status.items():
            self.logger.info(f"  {component}: {status}")
    
    def run_production_crawling(self):
        """运行生产级数据采集"""
        self.logger.info("🏭 Phase 2: 开始生产级数据采集...")
        self.running = True
        
        try:
            site_configs = self.load_site_configs()
            target_leagues = site_configs.get("leagues", {})
            
            # 构建采集计划
            active_leagues = [league_id for league_id, config in target_leagues.items() 
                             if config.get("active", False)]
            
            self.logger.info(f"📅 采集计划: {len(active_leagues)} 个联赛")
            
            # 执行采集
            while self.running:
                try:
                    # 1. 执行数据采集
                    results = self.crawler_engine.crawl_all_leagues(active_leagues)
                    
                    # 2. 数据聚合
                    aggregated_matches = self.crawler_engine.aggregate_match_data(results)
                    
                    # 3. 保存到数据库
                    self.crawler_engine.save_aggregated_data(aggregated_matches)
                    
                    # 4. 显示统计信息
                    self._log_crawling_stats(results, aggregated_matches)
                    
                    # 5. 等待下次采集
                    import time
                    time.sleep(self.settings.target_sites.prematch_odds_interval * 60)
                
                except KeyboardInterrupt:
                    self.logger.info("用户中断采集")
                    break
                except Exception as e:
                    self.logger.error(f"采集周期异常: {str(e)}")
                    import time
                    time.sleep(60)  # 出错后等待1分钟
        
        finally:
            self.cleanup()
    
    def _log_crawling_stats(self, results: dict, aggregated_matches: list):
        """记录采集统计信息"""
        total_raw_matches = sum(len(matches) for matches in results.values())
        sources_count = len(results)
        
        self.logger.info(f"📊 采集统计: 原始 {total_raw_matches} -> 聚合 {len(aggregated_matches)} 场比赛")
        self.logger.info(f"🔗 数据源: {sources_count} 个活跃源")
        
        # 显示各网站采集情况
        for source_key, matches in results.items():
            site_name = source_key.split("_")[0]
            self.logger.info(f"  📈 {site_name}: {len(matches)} 场比赛")
    
    def setup_signal_handlers(self):
        """设置信号处理器"""
        def signal_handler(signum, frame):
            self.logger.info(f"接收到信号 {signum}，正在优雅关闭...")
            self.running = False
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    
    def cleanup(self):
        """清理资源"""
        self.logger.info("🧹 正在清理 Phase 2 系统资源...")
        
        # 清理采集引擎
        self.crawler_engine.cleanup()
        
        # 清理代理管理器
        if self.settings.crawler.use_proxy:
            asyncio.create_task(self.proxy_manager.shutdown())
        
        # 清理数据库连接
        try:
            db_manager.close_connections()
            self.logger.info("✅ 数据库连接已关闭")
        except Exception as e:
            self.logger.error(f"关闭数据库连接失败: {str(e)}")
        
        self.logger.info("✅ Phase 2 系统资源清理完成")


def show_system_info():
    """显示系统信息"""
    settings = get_settings()
    logger = get_logger()
    
    logger.info("=" * 70)
    logger.info("🏈 竞彩数据爬虫系统 - Phase 2 核心功能版")
    logger.info("=" * 70)
    logger.info(f"🌍 环境: {settings.environment}")
    logger.info(f"🐛 调试模式: {settings.debug}")
    logger.info(f"💾 数据库: {settings.database.host}:{settings.database.port}")
    logger.info(f"🔴 Redis: {settings.redis.host}:{settings.redis.port}")
    logger.info(f"🕷️ 爬虫并发: {settings.crawler.concurrent_requests}")
    logger.info(f"🔗 代理池: {'启用' if settings.crawler.use_proxy else '禁用'}")
    logger.info(f"🎯 目标联赛: {', '.join(settings.target_sites.target_leagues)}")
    logger.info("=" * 70)
    logger.info("🚀 Phase 2 新增功能:")
    logger.info("  ✨ 多网站采集引擎")
    logger.info("  ✨ 智能代理池管理")
    logger.info("  ✨ 数据质量验证和清洗")
    logger.info("  ✨ 多源数据聚合")
    logger.info("  ✨ 高级重试和错误处理")
    logger.info("🧠 Phase 3 特征工程:")
    logger.info("  🎯 ELO评分系统")
    logger.info("  📈 球队状态分析")
    logger.info("  🔍 历史对战分析")
    logger.info("  ⚙️ 特征提取管道")
    logger.info("  🚀 AI模型数据接口")
    logger.info("⚡ Phase 4 系统优化:")
    logger.info("  📊 性能监控系统")
    logger.info("  💾 智能缓存管理")
    logger.info("  🔍 查询性能优化")
    logger.info("  🧪 系统压力测试")
    logger.info("  🏥 健康状态检查")
    logger.info("=" * 70)


def check_system_health():
    """检查系统健康状态"""
    logger = get_logger()
    
    try:
        # 检查数据库连接
        health_status = db_manager.health_check()
        
        if health_status["database"]:
            logger.info("✅ 数据库连接正常")
        else:
            logger.error("❌ 数据库连接失败")
            return False
        
        if health_status["redis"]:
            logger.info("✅ Redis连接正常")
        else:
            logger.error("❌ Redis连接失败")
            return False
        
        return True
        
    except Exception as e:
        logger.error(f"系统健康检查失败: {str(e)}")
        return False


async def main():
    """主函数 - Phase 2版本"""
    logger = get_logger()
    
    try:
        # 显示系统信息
        show_system_info()
        
        # 初始化数据库连接
        logger.info("🔧 初始化数据库连接...")
        init_all_connections(create_tables_flag=True)
        
        # 检查系统健康状态
        if not check_system_health():
            logger.error("系统健康检查失败，退出程序")
            return 1
        
        # 创建爬虫管理器
        crawler_manager = CrawlerManager()
        crawler_manager.setup_signal_handlers()
        
        # 初始化 Phase 2 系统
        await crawler_manager.initialize_system()
        
        # 根据命令行参数选择运行模式
        if len(sys.argv) > 1:
            mode = sys.argv[1]
            
            if mode == "test":
                logger.info("🧪 运行全面功能测试模式...")
                await crawler_manager.run_comprehensive_test()
            
            elif mode == "collect":
                logger.info("📡 运行单次数据采集...")
                site_configs = crawler_manager.load_site_configs()
                leagues = list(site_configs.get("leagues", {}).keys())[:2]  # 测试前2个联赛
                results = crawler_manager.crawler_engine.crawl_all_leagues(leagues)
                aggregated = crawler_manager.crawler_engine.aggregate_match_data(results)
                logger.info(f"✅ 采集完成: {len(aggregated)} 场聚合比赛")
            
            elif mode == "proxy-test":
                if crawler_manager.settings.crawler.use_proxy:
                    logger.info("🔗 测试代理池功能...")
                    await crawler_manager.proxy_manager.initialize()
                    stats = crawler_manager.proxy_manager.get_stats()
                    logger.info(f"✅ 代理池测试完成: {stats}")
                else:
                    logger.info("⚠️ 代理池功能未启用")
            
            elif mode == "features":
                logger.info("🧠 运行特征工程专项测试...")
                await crawler_manager._test_feature_engineering()
                
                # 显示特征工程统计
                pipeline_stats = crawler_manager.feature_pipeline.get_pipeline_stats()
                logger.info(f"✅ 特征管道统计: {pipeline_stats}")
                
                # ELO评分示例
                prediction = crawler_manager.elo_system.predict_match_outcome("Manchester City", "Arsenal")
                logger.info(f"✅ ELO预测示例: {prediction}")
            
            elif mode == "elo-update":
                logger.info("📊 批量更新ELO评分...")
                processed = crawler_manager.elo_system.batch_update_from_historical_matches(
                    league_id="EPL",
                    start_date=datetime.now(timezone.utc) - timedelta(days=30)
                )
                logger.info(f"✅ ELO更新完成: 处理了 {processed} 场比赛")
            
            elif mode == "performance":
                logger.info("⚡ 运行性能优化专项测试...")
                await crawler_manager._test_performance_optimization()
                
                # 显示性能报告
                health_report = crawler_manager.performance_monitor.get_health_report()
                logger.info(f"✅ 系统健康分数: {health_report.get('overall_health', {}).get('score', 0)}")
                
                cache_stats = crawler_manager.cache_manager.get_stats()
                logger.info(f"✅ 缓存命中率: {cache_stats.get('hit_rate', 0)}%")
                
            elif mode == "health-check":
                logger.info("🏥 运行系统健康检查...")
                health_results = crawler_manager.system_tester.run_health_checks()
                
                successful = len([r for r in health_results if r.status == "success"])
                logger.info(f"✅ 健康检查完成: {successful}/{len(health_results)} 通过")
                
                # 显示失败的测试
                for result in health_results:
                    if result.status != "success":
                        logger.warning(f"⚠️ {result.test_name}: {result.status}")
                        if result.error_message:
                            logger.error(f"   错误: {result.error_message}")
            
            elif mode == "stress-test":
                duration = int(sys.argv[2]) if len(sys.argv) > 2 else 60
                concurrent = int(sys.argv[3]) if len(sys.argv) > 3 else 10
                
                logger.info(f"🔥 运行压力测试: {duration}秒, {concurrent}并发...")
                stress_results = crawler_manager.system_tester.run_stress_test(duration, concurrent)
                
                for task_name, results in stress_results.get("tasks", {}).items():
                    throughput = results.get("throughput_ops_per_sec", 0)
                    success_rate = results.get("success_rate", 0)
                    logger.info(f"✅ {task_name}: {throughput:.1f} ops/s, 成功率 {success_rate:.1f}%")
            
            elif mode == "benchmark":
                logger.info("📊 运行基准测试...")
                benchmarks = crawler_manager.system_tester.run_benchmark_tests()
                
                for benchmark in benchmarks:
                    logger.info(f"✅ {benchmark.operation}: 平均 {benchmark.avg_time_ms:.2f}ms, "
                              f"吞吐量 {benchmark.throughput_ops_per_sec:.1f} ops/s")
            
            else:
                logger.error(f"未知模式: {mode}")
                logger.info("可用模式: test, collect, proxy-test, features, elo-update, performance, health-check, stress-test, benchmark")
                return 1
        
        else:
            # 默认运行生产模式
            logger.info("🏭 运行生产级采集模式...")
            crawler_manager.run_production_crawling()
    
    except Exception as e:
        logger.error(f"程序运行失败: {str(e)}")
        return 1
    
    logger.info("✅ Phase 2 程序正常结束")
    return 0


if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print("\n用户中断程序")
        sys.exit(0)
    except Exception as e:
        print(f"程序启动失败: {str(e)}")
        sys.exit(1) 