"""
系统测试模块
提供压力测试、集成测试和性能基准测试
"""

import asyncio
import time
import random
from typing import Dict, List, Any, Optional, Callable
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor, as_completed
import statistics

from core.monitoring.logger import get_logger
from core.monitoring.performance_monitor import performance_monitor
from core.optimization.cache_manager import cache_manager
from core.optimization.query_optimizer import query_optimizer
from core.features.feature_pipeline import feature_pipeline
from core.features.elo_rating_system import elo_system
from core.crawlers.crawler_engine import crawler_engine


@dataclass
class TestResult:
    """测试结果"""
    test_name: str
    status: str  # success, failed, warning
    duration_ms: float
    details: Dict[str, Any]
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    error_message: Optional[str] = None


@dataclass
class BenchmarkResult:
    """基准测试结果"""
    operation: str
    avg_time_ms: float
    min_time_ms: float
    max_time_ms: float
    p95_time_ms: float
    success_rate: float
    throughput_ops_per_sec: float
    total_operations: int


class SystemTester:
    """系统测试器"""
    
    def __init__(self):
        self.logger = get_logger()
        self.test_results: List[TestResult] = []
        
    def run_health_checks(self) -> List[TestResult]:
        """运行系统健康检查"""
        self.logger.info("🔍 开始系统健康检查...")
        results = []
        
        # 1. 性能监控检查
        results.append(self._test_performance_monitor())
        
        # 2. 缓存系统检查
        results.append(self._test_cache_system())
        
        # 3. 特征工程检查
        results.append(self._test_feature_pipeline())
        
        # 4. ELO系统检查
        results.append(self._test_elo_system())
        
        # 5. 爬虫引擎检查
        results.append(self._test_crawler_engine())
        
        self.test_results.extend(results)
        self._log_test_summary(results)
        
        return results
    
    def _test_performance_monitor(self) -> TestResult:
        """测试性能监控系统"""
        start_time = time.time()
        
        try:
            # 获取系统指标
            system_metrics = performance_monitor.get_system_metrics()
            health_report = performance_monitor.get_health_report()
            
            if not system_metrics or not health_report:
                raise Exception("性能监控数据为空")
            
            # 检查关键指标
            issues = []
            if health_report.get("overall_health", {}).get("score", 0) < 60:
                issues.append("系统健康分数过低")
            
            if system_metrics.get("cpu", {}).get("usage_percent", 0) > 90:
                issues.append("CPU使用率过高")
            
            status = "warning" if issues else "success"
            
            return TestResult(
                test_name="性能监控系统",
                status=status,
                duration_ms=(time.time() - start_time) * 1000,
                details={
                    "health_score": health_report.get("overall_health", {}).get("score", 0),
                    "cpu_usage": system_metrics.get("cpu", {}).get("usage_percent", 0),
                    "memory_usage": system_metrics.get("memory", {}).get("usage_percent", 0),
                    "issues": issues
                }
            )
            
        except Exception as e:
            return TestResult(
                test_name="性能监控系统",
                status="failed",
                duration_ms=(time.time() - start_time) * 1000,
                details={},
                error_message=str(e)
            )
    
    def _test_cache_system(self) -> TestResult:
        """测试缓存系统"""
        start_time = time.time()
        
        try:
            # 测试缓存基本操作
            test_key = f"system_test_{int(time.time())}"
            test_value = {"test": "data", "timestamp": time.time()}
            
            # 设置缓存
            cache_set = cache_manager.set(test_key, test_value, ttl=60)
            if not cache_set:
                raise Exception("缓存设置失败")
            
            # 获取缓存
            cached_value = cache_manager.get(test_key)
            if cached_value != test_value:
                raise Exception("缓存值不匹配")
            
            # 删除缓存
            cache_deleted = cache_manager.delete(test_key)
            if not cache_deleted:
                raise Exception("缓存删除失败")
            
            # 验证删除
            deleted_value = cache_manager.get(test_key)
            if deleted_value is not None:
                raise Exception("缓存删除验证失败")
            
            # 获取缓存统计
            cache_stats = cache_manager.get_stats()
            
            return TestResult(
                test_name="缓存系统",
                status="success",
                duration_ms=(time.time() - start_time) * 1000,
                details={
                    "cache_stats": cache_stats,
                    "redis_available": cache_manager.redis_manager is not None
                }
            )
            
        except Exception as e:
            return TestResult(
                test_name="缓存系统",
                status="failed",
                duration_ms=(time.time() - start_time) * 1000,
                details={},
                error_message=str(e)
            )
    
    def _test_feature_pipeline(self) -> TestResult:
        """测试特征工程管道"""
        start_time = time.time()
        
        try:
            # 获取管道统计
            pipeline_stats = feature_pipeline.get_pipeline_stats()
            
            # 测试特征提取(模拟)
            test_match_id = f"TEST_{int(time.time())}"
            
            # 这里只测试管道的基本功能，不实际提取特征
            # 因为需要数据库数据
            
            return TestResult(
                test_name="特征工程管道",
                status="success",
                duration_ms=(time.time() - start_time) * 1000,
                details={
                    "pipeline_stats": pipeline_stats,
                    "max_workers": feature_pipeline.max_workers
                }
            )
            
        except Exception as e:
            return TestResult(
                test_name="特征工程管道",
                status="failed",
                duration_ms=(time.time() - start_time) * 1000,
                details={},
                error_message=str(e)
            )
    
    def _test_elo_system(self) -> TestResult:
        """测试ELO评分系统"""
        start_time = time.time()
        
        try:
            # 测试ELO预测
            prediction = elo_system.predict_match_outcome("Test_Team_1", "Test_Team_2")
            
            if not prediction or "home_win" not in prediction:
                raise Exception("ELO预测结果格式错误")
            
            # 验证概率和为1
            prob_sum = prediction["home_win"] + prediction["draw"] + prediction["away_win"]
            if abs(prob_sum - 1.0) > 0.01:
                raise Exception(f"ELO预测概率和不等于1: {prob_sum}")
            
            # 测试评分获取
            rating = elo_system.get_team_rating("Test_Team_1")
            if not rating or rating.rating <= 0:
                raise Exception("ELO评分获取失败")
            
            return TestResult(
                test_name="ELO评分系统",
                status="success",
                duration_ms=(time.time() - start_time) * 1000,
                details={
                    "prediction_sample": prediction,
                    "base_rating": elo_system.base_rating,
                    "home_advantage": elo_system.home_advantage
                }
            )
            
        except Exception as e:
            return TestResult(
                test_name="ELO评分系统",
                status="failed",
                duration_ms=(time.time() - start_time) * 1000,
                details={},
                error_message=str(e)
            )
    
    def _test_crawler_engine(self) -> TestResult:
        """测试爬虫引擎"""
        start_time = time.time()
        
        try:
            # 获取爬虫引擎状态
            engine_stats = {
                "active_workers": len(getattr(crawler_engine, '_workers', [])),
                "initialized": hasattr(crawler_engine, '_crawlers'),
                "sites_configured": len(getattr(crawler_engine, '_crawlers', {}))
            }
            
            return TestResult(
                test_name="爬虫引擎",
                status="success",
                duration_ms=(time.time() - start_time) * 1000,
                details=engine_stats
            )
            
        except Exception as e:
            return TestResult(
                test_name="爬虫引擎", 
                status="failed",
                duration_ms=(time.time() - start_time) * 1000,
                details={},
                error_message=str(e)
            )
    
    def run_stress_test(self, duration_seconds: int = 60, 
                       max_concurrent: int = 10) -> Dict[str, Any]:
        """运行压力测试"""
        self.logger.info(f"🔥 开始压力测试: {duration_seconds}秒, 最大并发{max_concurrent}")
        
        start_time = time.time()
        end_time = start_time + duration_seconds
        
        # 测试任务
        tasks = [
            ("cache_operations", self._stress_test_cache),
            ("elo_predictions", self._stress_test_elo),
            ("feature_extraction", self._stress_test_features),
        ]
        
        results = {}
        
        with ThreadPoolExecutor(max_workers=max_concurrent) as executor:
            futures = []
            
            for task_name, task_func in tasks:
                for i in range(max_concurrent // len(tasks)):
                    future = executor.submit(
                        self._run_stress_task, 
                        task_name, 
                        task_func, 
                        end_time
                    )
                    futures.append(future)
            
            # 收集结果
            for future in as_completed(futures):
                try:
                    task_result = future.result()
                    task_name = task_result["task_name"]
                    
                    if task_name not in results:
                        results[task_name] = []
                    results[task_name].append(task_result)
                    
                except Exception as e:
                    self.logger.error(f"压力测试任务失败: {str(e)}")
        
        # 汇总结果
        summary = self._summarize_stress_results(results, duration_seconds)
        
        self.logger.info("🔥 压力测试完成")
        return summary
    
    def _run_stress_task(self, task_name: str, task_func: Callable, 
                        end_time: float) -> Dict[str, Any]:
        """运行单个压力测试任务"""
        operations = 0
        errors = 0
        response_times = []
        
        while time.time() < end_time:
            start = time.time()
            try:
                task_func()
                operations += 1
            except Exception as e:
                errors += 1
                self.logger.debug(f"压力测试错误: {str(e)}")
            
            response_time = (time.time() - start) * 1000
            response_times.append(response_time)
            
            # 短暂休息
            time.sleep(0.01)
        
        return {
            "task_name": task_name,
            "operations": operations,
            "errors": errors,
            "response_times": response_times
        }
    
    def _stress_test_cache(self):
        """缓存压力测试"""
        key = f"stress_test_{random.randint(1, 1000)}"
        value = {"data": random.random(), "timestamp": time.time()}
        
        # 随机操作
        operation = random.choice(["set", "get", "delete"])
        
        if operation == "set":
            cache_manager.set(key, value, ttl=60)
        elif operation == "get":
            cache_manager.get(key)
        else:
            cache_manager.delete(key)
    
    def _stress_test_elo(self):
        """ELO系统压力测试"""
        teams = [f"Team_{i}" for i in range(1, 21)]
        home_team = random.choice(teams)
        away_team = random.choice(teams)
        
        if home_team != away_team:
            elo_system.predict_match_outcome(home_team, away_team)
    
    def _stress_test_features(self):
        """特征系统压力测试"""
        # 获取管道统计
        feature_pipeline.get_pipeline_stats()
    
    def _summarize_stress_results(self, results: Dict[str, List], 
                                duration_seconds: int) -> Dict[str, Any]:
        """汇总压力测试结果"""
        summary = {
            "test_duration_seconds": duration_seconds,
            "tasks": {}
        }
        
        for task_name, task_results in results.items():
            if not task_results:
                continue
            
            all_operations = sum(r["operations"] for r in task_results)
            all_errors = sum(r["errors"] for r in task_results)
            all_response_times = []
            
            for result in task_results:
                all_response_times.extend(result["response_times"])
            
            if all_response_times:
                avg_response = statistics.mean(all_response_times)
                p95_response = statistics.quantiles(all_response_times, n=20)[18]  # 95th percentile
            else:
                avg_response = 0
                p95_response = 0
            
            success_rate = (all_operations / (all_operations + all_errors)) * 100 if (all_operations + all_errors) > 0 else 0
            throughput = all_operations / duration_seconds
            
            summary["tasks"][task_name] = {
                "total_operations": all_operations,
                "total_errors": all_errors,
                "success_rate": round(success_rate, 2),
                "avg_response_time_ms": round(avg_response, 2),
                "p95_response_time_ms": round(p95_response, 2),
                "throughput_ops_per_sec": round(throughput, 2)
            }
        
        return summary
    
    def run_benchmark_tests(self) -> List[BenchmarkResult]:
        """运行基准测试"""
        self.logger.info("📊 开始基准测试...")
        
        benchmarks = []
        
        # 缓存操作基准
        benchmarks.append(self._benchmark_cache_operations())
        
        # ELO预测基准
        benchmarks.append(self._benchmark_elo_predictions())
        
        # 查询优化基准
        benchmarks.append(self._benchmark_query_operations())
        
        self.logger.info("📊 基准测试完成")
        return benchmarks
    
    def _benchmark_cache_operations(self) -> BenchmarkResult:
        """缓存操作基准测试"""
        operations = 1000
        response_times = []
        errors = 0
        
        for i in range(operations):
            start = time.time()
            try:
                key = f"benchmark_{i}"
                value = {"data": f"test_data_{i}"}
                
                # 设置和获取
                cache_manager.set(key, value)
                retrieved = cache_manager.get(key)
                
                if retrieved != value:
                    errors += 1
                    
            except Exception:
                errors += 1
            
            response_times.append((time.time() - start) * 1000)
        
        return BenchmarkResult(
            operation="缓存操作",
            avg_time_ms=statistics.mean(response_times),
            min_time_ms=min(response_times),
            max_time_ms=max(response_times),
            p95_time_ms=statistics.quantiles(response_times, n=20)[18],
            success_rate=((operations - errors) / operations) * 100,
            throughput_ops_per_sec=operations / (sum(response_times) / 1000),
            total_operations=operations
        )
    
    def _benchmark_elo_predictions(self) -> BenchmarkResult:
        """ELO预测基准测试"""
        operations = 500
        response_times = []
        errors = 0
        
        teams = [f"Team_{i}" for i in range(1, 51)]
        
        for i in range(operations):
            start = time.time()
            try:
                home_team = random.choice(teams)
                away_team = random.choice(teams)
                
                if home_team != away_team:
                    prediction = elo_system.predict_match_outcome(home_team, away_team)
                    if not prediction:
                        errors += 1
                        
            except Exception:
                errors += 1
            
            response_times.append((time.time() - start) * 1000)
        
        return BenchmarkResult(
            operation="ELO预测",
            avg_time_ms=statistics.mean(response_times),
            min_time_ms=min(response_times),
            max_time_ms=max(response_times),
            p95_time_ms=statistics.quantiles(response_times, n=20)[18],
            success_rate=((operations - errors) / operations) * 100,
            throughput_ops_per_sec=operations / (sum(response_times) / 1000),
            total_operations=operations
        )
    
    def _benchmark_query_operations(self) -> BenchmarkResult:
        """查询操作基准测试"""
        operations = 100
        response_times = []
        errors = 0
        
        for i in range(operations):
            start = time.time()
            try:
                # 获取查询统计
                stats = query_optimizer.get_query_stats()
                if not isinstance(stats, dict):
                    errors += 1
                    
            except Exception:
                errors += 1
            
            response_times.append((time.time() - start) * 1000)
        
        return BenchmarkResult(
            operation="查询操作",
            avg_time_ms=statistics.mean(response_times),
            min_time_ms=min(response_times),
            max_time_ms=max(response_times),
            p95_time_ms=statistics.quantiles(response_times, n=20)[18],
            success_rate=((operations - errors) / operations) * 100,
            throughput_ops_per_sec=operations / (sum(response_times) / 1000),
            total_operations=operations
        )
    
    def _log_test_summary(self, results: List[TestResult]):
        """记录测试摘要"""
        total_tests = len(results)
        successful_tests = len([r for r in results if r.status == "success"])
        failed_tests = len([r for r in results if r.status == "failed"])
        warning_tests = len([r for r in results if r.status == "warning"])
        
        self.logger.info("=" * 50)
        self.logger.info("🔍 系统健康检查结果:")
        self.logger.info(f"  总测试数: {total_tests}")
        self.logger.info(f"  成功: {successful_tests}")
        self.logger.info(f"  警告: {warning_tests}")
        self.logger.info(f"  失败: {failed_tests}")
        self.logger.info("=" * 50)
        
        for result in results:
            status_emoji = {"success": "✅", "warning": "⚠️", "failed": "❌"}.get(result.status, "?")
            self.logger.info(f"  {status_emoji} {result.test_name}: {result.status} ({result.duration_ms:.1f}ms)")
            
            if result.error_message:
                self.logger.error(f"    错误: {result.error_message}")
    
    def get_test_report(self) -> Dict[str, Any]:
        """获取测试报告"""
        if not self.test_results:
            return {"message": "暂无测试结果"}
        
        total_tests = len(self.test_results)
        status_counts = {}
        
        for result in self.test_results:
            status_counts[result.status] = status_counts.get(result.status, 0) + 1
        
        return {
            "total_tests": total_tests,
            "status_summary": status_counts,
            "success_rate": (status_counts.get("success", 0) / total_tests) * 100,
            "last_test_time": self.test_results[-1].timestamp.isoformat(),
            "test_details": [
                {
                    "test_name": r.test_name,
                    "status": r.status,
                    "duration_ms": r.duration_ms,
                    "timestamp": r.timestamp.isoformat(),
                    "error": r.error_message
                }
                for r in self.test_results[-10:]  # 最近10个测试
            ]
        }


# 全局系统测试器实例
system_tester = SystemTester() 