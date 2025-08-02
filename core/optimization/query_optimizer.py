"""
数据库查询优化器
提供查询性能分析和优化建议
"""

import time
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timezone
from dataclasses import dataclass
from sqlalchemy import text
from sqlalchemy.engine import Result

from core.monitoring.logger import get_logger
from core.database.connection import get_db_session
from core.optimization.cache_manager import cache_result, cache_manager


@dataclass
class QueryMetrics:
    """查询性能指标"""
    query_sql: str
    execution_time_ms: float
    result_count: int
    timestamp: datetime
    explain_plan: Optional[str] = None
    optimization_suggestions: List[str] = None


class QueryOptimizer:
    """查询优化器"""
    
    def __init__(self):
        self.logger = get_logger()
        self.query_metrics: List[QueryMetrics] = []
        self.slow_query_threshold_ms = 1000  # 慢查询阈值
    
    def execute_with_metrics(self, query: str, params: Dict = None) -> Tuple[Any, QueryMetrics]:
        """执行查询并收集性能指标"""
        start_time = time.time()
        
        try:
            with get_db_session() as session:
                if params:
                    result = session.execute(text(query), params)
                else:
                    result = session.execute(text(query))
                
                # 获取结果
                if result.returns_rows:
                    rows = result.fetchall()
                    result_count = len(rows)
                    result_data = rows
                else:
                    result_count = result.rowcount
                    result_data = result_count
                
                execution_time = (time.time() - start_time) * 1000
                
                # 获取执行计划
                explain_plan = self._get_explain_plan(query, params, session)
                
                # 生成优化建议
                suggestions = self._analyze_query_performance(query, execution_time, explain_plan)
                
                # 记录指标
                metrics = QueryMetrics(
                    query_sql=query,
                    execution_time_ms=execution_time,
                    result_count=result_count,
                    timestamp=datetime.now(timezone.utc),
                    explain_plan=explain_plan,
                    optimization_suggestions=suggestions
                )
                
                self.query_metrics.append(metrics)
                
                # 记录慢查询
                if execution_time > self.slow_query_threshold_ms:
                    self.logger.warning(
                        f"慢查询检测: {execution_time:.2f}ms, SQL: {query[:100]}..."
                    )
                
                return result_data, metrics
                
        except Exception as e:
            execution_time = (time.time() - start_time) * 1000
            self.logger.error(f"查询执行失败 ({execution_time:.2f}ms): {str(e)}")
            raise
    
    def _get_explain_plan(self, query: str, params: Dict, session) -> Optional[str]:
        """获取查询执行计划"""
        try:
            # PostgreSQL的EXPLAIN ANALYZE
            explain_query = f"EXPLAIN ANALYZE {query}"
            if params:
                explain_result = session.execute(text(explain_query), params)
            else:
                explain_result = session.execute(text(explain_query))
            
            plan_rows = explain_result.fetchall()
            return '\n'.join([row[0] for row in plan_rows])
            
        except Exception as e:
            self.logger.debug(f"获取执行计划失败: {str(e)}")
            return None
    
    def _analyze_query_performance(self, query: str, execution_time: float, 
                                 explain_plan: Optional[str]) -> List[str]:
        """分析查询性能并提供优化建议"""
        suggestions = []
        
        # 基于执行时间的建议
        if execution_time > 5000:  # 5秒
            suggestions.append("查询执行时间过长，考虑添加索引或重构查询")
        elif execution_time > 1000:  # 1秒
            suggestions.append("查询较慢，建议检查索引使用情况")
        
        # 基于SQL语句分析
        query_lower = query.lower().strip()
        
        # 检查SELECT *
        if 'select *' in query_lower:
            suggestions.append("避免使用SELECT *，指定具体字段")
        
        # 检查缺少WHERE子句的UPDATE/DELETE
        if ('update ' in query_lower and 'where' not in query_lower) or \
           ('delete ' in query_lower and 'where' not in query_lower):
            suggestions.append("UPDATE/DELETE语句缺少WHERE条件，可能影响整表")
        
        # 检查ORDER BY未使用索引
        if 'order by' in query_lower and explain_plan:
            if 'sort' in explain_plan.lower():
                suggestions.append("ORDER BY可能未使用索引，考虑添加相应索引")
        
        # 检查大量JOIN
        join_count = query_lower.count('join')
        if join_count >= 5:
            suggestions.append(f"查询包含{join_count}个JOIN，考虑优化表关联")
        
        # 检查子查询
        if 'select' in query_lower[query_lower.find('select') + 6:]:
            suggestions.append("包含子查询，考虑使用JOIN替代")
        
        # 基于执行计划分析
        if explain_plan:
            explain_lower = explain_plan.lower()
            
            if 'seq scan' in explain_lower:
                suggestions.append("检测到全表扫描，建议添加索引")
            
            if 'nested loop' in explain_lower and execution_time > 1000:
                suggestions.append("嵌套循环连接可能影响性能，检查JOIN条件")
            
            if 'hash join' in explain_lower and 'memory' not in explain_lower:
                suggestions.append("哈希连接可能使用磁盘，考虑增加work_mem")
        
        return suggestions
    
    @cache_result(ttl=300)  # 缓存5分钟
    def get_slow_queries(self, threshold_ms: float = None) -> List[QueryMetrics]:
        """获取慢查询列表"""
        threshold = threshold_ms or self.slow_query_threshold_ms
        
        slow_queries = [
            metric for metric in self.query_metrics
            if metric.execution_time_ms > threshold
        ]
        
        # 按执行时间排序
        slow_queries.sort(key=lambda x: x.execution_time_ms, reverse=True)
        
        return slow_queries[:20]  # 返回最慢的20个查询
    
    @cache_result(ttl=300)
    def get_query_stats(self) -> Dict[str, Any]:
        """获取查询统计信息"""
        if not self.query_metrics:
            return {"total_queries": 0}
        
        execution_times = [m.execution_time_ms for m in self.query_metrics]
        slow_query_count = len([t for t in execution_times if t > self.slow_query_threshold_ms])
        
        return {
            "total_queries": len(self.query_metrics),
            "slow_queries": slow_query_count,
            "avg_execution_time_ms": sum(execution_times) / len(execution_times),
            "max_execution_time_ms": max(execution_times),
            "min_execution_time_ms": min(execution_times),
            "slow_query_rate": (slow_query_count / len(self.query_metrics)) * 100
        }
    
    def get_optimization_report(self) -> Dict[str, Any]:
        """生成优化报告"""
        slow_queries = self.get_slow_queries()
        stats = self.get_query_stats()
        
        # 汇总所有优化建议
        all_suggestions = []
        for metric in self.query_metrics:
            if metric.optimization_suggestions:
                all_suggestions.extend(metric.optimization_suggestions)
        
        # 统计建议频率
        suggestion_counts = {}
        for suggestion in all_suggestions:
            suggestion_counts[suggestion] = suggestion_counts.get(suggestion, 0) + 1
        
        # 排序建议
        top_suggestions = sorted(
            suggestion_counts.items(), 
            key=lambda x: x[1], 
            reverse=True
        )[:10]
        
        return {
            "query_statistics": stats,
            "top_slow_queries": [
                {
                    "sql": q.query_sql[:200] + "..." if len(q.query_sql) > 200 else q.query_sql,
                    "execution_time_ms": q.execution_time_ms,
                    "result_count": q.result_count,
                    "suggestions": q.optimization_suggestions
                }
                for q in slow_queries[:5]
            ],
            "top_optimization_suggestions": [
                {"suggestion": suggestion, "frequency": count}
                for suggestion, count in top_suggestions
            ],
            "cache_stats": cache_manager.get_stats()
        }
    
    def optimize_common_queries(self):
        """应用常见查询优化"""
        optimizations_applied = []
        
        try:
            with get_db_session() as session:
                # 1. 检查并创建常用索引
                index_queries = [
                    "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_matches_date ON matches(match_date)",
                    "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_matches_teams ON matches(home_team_id, away_team_id)",
                    "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_odds_match ON odds_data(match_id)",
                    "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_features_computed ON match_features(computed_at)",
                    "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_team_stats_season ON team_stats(team_id, season)"
                ]
                
                for index_sql in index_queries:
                    try:
                        session.execute(text(index_sql))
                        session.commit()
                        optimizations_applied.append(f"创建索引: {index_sql.split()[-1]}")
                    except Exception as e:
                        if "already exists" not in str(e):
                            self.logger.warning(f"索引创建失败: {str(e)}")
                
                # 2. 更新表统计信息
                try:
                    session.execute(text("ANALYZE"))
                    session.commit()
                    optimizations_applied.append("更新表统计信息")
                except Exception as e:
                    self.logger.warning(f"ANALYZE失败: {str(e)}")
                
        except Exception as e:
            self.logger.error(f"查询优化失败: {str(e)}")
        
        return optimizations_applied
    
    def clear_metrics(self):
        """清空查询指标"""
        self.query_metrics.clear()
        self.logger.info("查询指标已清空")


# 全局查询优化器实例
query_optimizer = QueryOptimizer() 