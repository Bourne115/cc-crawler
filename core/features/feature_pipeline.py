"""
特征处理管道
批量处理比赛特征和API接口
"""

import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor
import json

from core.monitoring.logger import get_logger, log_performance
from core.database.connection import get_db_session
from core.database.models import Match, MatchFeatures
from core.features.feature_extractor import feature_extractor


class FeaturePipeline:
    """特征处理管道"""
    
    def __init__(self, max_workers: int = 4):
        self.logger = get_logger()
        self.feature_extractor = feature_extractor
        self.max_workers = max_workers
        self.executor = ThreadPoolExecutor(max_workers=max_workers)
    
    def process_single_match(self, match_id: str) -> Dict[str, Any]:
        """处理单场比赛的特征"""
        try:
            self.logger.info(f"开始处理比赛特征: {match_id}")
            
            # 提取特征
            features = self.feature_extractor.extract_match_features(match_id)
            
            if not features:
                self.logger.warning(f"未能提取特征: {match_id}")
                return {"match_id": match_id, "status": "failed", "reason": "feature_extraction_failed"}
            
            # 保存到数据库
            saved = self.feature_extractor.save_features_to_database(match_id, features)
            
            result = {
                "match_id": match_id,
                "status": "success" if saved else "partial",
                "features_count": len(features),
                "processed_at": datetime.now(timezone.utc).isoformat()
            }
            
            if saved:
                self.logger.info(f"比赛特征处理完成: {match_id}")
            else:
                self.logger.warning(f"特征保存失败: {match_id}")
            
            return result
            
        except Exception as e:
            self.logger.error(f"处理比赛特征失败 {match_id}: {str(e)}")
            return {"match_id": match_id, "status": "error", "error": str(e)}
    
    def process_matches_batch(self, match_ids: List[str]) -> Dict[str, Any]:
        """批量处理比赛特征"""
        try:
            with log_performance("batch_feature_processing", batch_size=len(match_ids)):
                self.logger.info(f"开始批量处理 {len(match_ids)} 场比赛的特征")
                
                # 使用线程池并行处理
                futures = []
                for match_id in match_ids:
                    future = self.executor.submit(self.process_single_match, match_id)
                    futures.append(future)
                
                # 收集结果
                results = []
                for future in futures:
                    try:
                        result = future.result(timeout=300)  # 5分钟超时
                        results.append(result)
                    except Exception as e:
                        self.logger.error(f"处理任务失败: {str(e)}")
                        results.append({"status": "timeout", "error": str(e)})
                
                # 统计结果
                success_count = sum(1 for r in results if r.get("status") == "success")
                failed_count = len(results) - success_count
                
                summary = {
                    "total_matches": len(match_ids),
                    "success_count": success_count,
                    "failed_count": failed_count,
                    "success_rate": round(success_count / len(match_ids) * 100, 1),
                    "processed_at": datetime.now(timezone.utc).isoformat(),
                    "results": results
                }
                
                self.logger.info(f"批量处理完成: {success_count}/{len(match_ids)} 成功")
                return summary
                
        except Exception as e:
            self.logger.error(f"批量处理失败: {str(e)}")
            return {"status": "error", "error": str(e)}
    
    def process_league_matches(self, league_id: str, 
                             start_date: Optional[datetime] = None,
                             end_date: Optional[datetime] = None) -> Dict[str, Any]:
        """处理指定联赛的所有比赛特征"""
        try:
            with get_db_session() as session:
                # 构建查询
                query = session.query(Match).filter(Match.league_id == league_id)
                
                if start_date:
                    query = query.filter(Match.match_date >= start_date)
                if end_date:
                    query = query.filter(Match.match_date <= end_date)
                
                # 只处理已完成或即将开始的比赛
                query = query.filter(Match.match_status.in_(['finished', 'scheduled']))
                
                matches = query.all()
                match_ids = [match.match_id for match in matches]
                
                if not match_ids:
                    return {"league_id": league_id, "message": "没有找到符合条件的比赛"}
                
                self.logger.info(f"联赛 {league_id} 找到 {len(match_ids)} 场比赛待处理")
                
                # 批量处理
                result = self.process_matches_batch(match_ids)
                result["league_id"] = league_id
                
                return result
                
        except Exception as e:
            self.logger.error(f"处理联赛比赛失败 {league_id}: {str(e)}")
            return {"league_id": league_id, "status": "error", "error": str(e)}
    
    def get_match_features(self, match_id: str) -> Optional[Dict[str, Any]]:
        """获取比赛特征数据"""
        try:
            with get_db_session() as session:
                features = session.query(MatchFeatures).filter(
                    MatchFeatures.match_id == match_id
                ).first()
                
                if not features:
                    return None
                
                # 构建特征字典
                feature_data = {
                    "match_id": match_id,
                    "elo_features": {
                        "home_team_rating": float(features.home_team_rating) if features.home_team_rating else None,
                        "away_team_rating": float(features.away_team_rating) if features.away_team_rating else None,
                        "home_advantage": float(features.home_advantage) if features.home_advantage else None
                    },
                    "form_features": {
                        "home_team_form": json.loads(features.home_team_form) if features.home_team_form else {},
                        "away_team_form": json.loads(features.away_team_form) if features.away_team_form else {}
                    },
                    "head_to_head": json.loads(features.head_to_head) if features.head_to_head else {},
                    "odds_features": json.loads(features.odds_features) if features.odds_features else {},
                    "contextual_features": json.loads(features.contextual_features) if features.contextual_features else {},
                    "predictions": {
                        "home_win_prob": float(features.win_probability_home) if features.win_probability_home else None,
                        "draw_prob": float(features.win_probability_draw) if features.win_probability_draw else None,
                        "away_win_prob": float(features.win_probability_away) if features.win_probability_away else None,
                        "total_goals_expected": float(features.total_goals_expected) if features.total_goals_expected else None
                    },
                    "computed_at": features.computed_at.isoformat() if features.computed_at else None
                }
                
                return feature_data
                
        except Exception as e:
            self.logger.error(f"获取比赛特征失败 {match_id}: {str(e)}")
            return None
    
    def get_league_features_summary(self, league_id: str, limit: int = 100) -> Dict[str, Any]:
        """获取联赛特征数据摘要"""
        try:
            with get_db_session() as session:
                # 获取最近的比赛特征
                features_query = session.query(MatchFeatures, Match).join(
                    Match, MatchFeatures.match_id == Match.match_id
                ).filter(
                    Match.league_id == league_id
                ).order_by(Match.match_date.desc()).limit(limit)
                
                features_data = features_query.all()
                
                if not features_data:
                    return {"league_id": league_id, "message": "没有找到特征数据"}
                
                # 统计信息
                total_matches = len(features_data)
                avg_home_rating = sum(float(f.home_team_rating) for f, m in features_data if f.home_team_rating) / total_matches
                avg_away_rating = sum(float(f.away_team_rating) for f, m in features_data if f.away_team_rating) / total_matches
                
                # 预测准确性统计（需要结合实际结果）
                prediction_stats = self._calculate_prediction_accuracy(features_data)
                
                summary = {
                    "league_id": league_id,
                    "total_matches_with_features": total_matches,
                    "average_elo_ratings": {
                        "home_teams": round(avg_home_rating, 1),
                        "away_teams": round(avg_away_rating, 1)
                    },
                    "prediction_accuracy": prediction_stats,
                    "last_updated": features_data[0][0].computed_at.isoformat() if features_data else None
                }
                
                return summary
                
        except Exception as e:
            self.logger.error(f"获取联赛特征摘要失败 {league_id}: {str(e)}")
            return {"league_id": league_id, "status": "error", "error": str(e)}
    
    def _calculate_prediction_accuracy(self, features_data: List) -> Dict[str, Any]:
        """计算预测准确性（简化版本）"""
        try:
            # 这里需要结合实际比赛结果来计算
            # 现在返回模拟数据
            return {
                "total_predictions": len(features_data),
                "home_win_accuracy": 0.65,  # 模拟数据
                "draw_accuracy": 0.25,
                "away_win_accuracy": 0.58,
                "overall_accuracy": 0.62
            }
        except Exception:
            return {}
    
    def export_features_for_training(self, 
                                   league_id: str = None,
                                   start_date: datetime = None,
                                   end_date: datetime = None,
                                   format: str = "json") -> Any:
        """导出特征数据用于模型训练"""
        try:
            with get_db_session() as session:
                # 构建查询
                query = session.query(MatchFeatures, Match).join(
                    Match, MatchFeatures.match_id == Match.match_id
                )
                
                if league_id:
                    query = query.filter(Match.league_id == league_id)
                if start_date:
                    query = query.filter(Match.match_date >= start_date)
                if end_date:
                    query = query.filter(Match.match_date <= end_date)
                
                features_data = query.all()
                
                # 转换为训练格式
                training_data = []
                for features, match in features_data:
                    try:
                        record = {
                            "match_id": features.match_id,
                            "league_id": match.league_id,
                            "match_date": match.match_date.isoformat(),
                            "home_team": match.home_team_id,
                            "away_team": match.away_team_id,
                            
                            # 特征数据
                            "home_elo_rating": float(features.home_team_rating) if features.home_team_rating else None,
                            "away_elo_rating": float(features.away_team_rating) if features.away_team_rating else None,
                            "home_advantage": float(features.home_advantage) if features.home_advantage else None,
                            
                            # 预测概率
                            "predicted_home_win": float(features.win_probability_home) if features.win_probability_home else None,
                            "predicted_draw": float(features.win_probability_draw) if features.win_probability_draw else None,
                            "predicted_away_win": float(features.win_probability_away) if features.win_probability_away else None,
                            
                            # JSON字段解析
                            "form_features": {
                                "home_form": json.loads(features.home_team_form) if features.home_team_form else {},
                                "away_form": json.loads(features.away_team_form) if features.away_team_form else {}
                            },
                            "head_to_head": json.loads(features.head_to_head) if features.head_to_head else {},
                            "odds_features": json.loads(features.odds_features) if features.odds_features else {},
                            "contextual_features": json.loads(features.contextual_features) if features.contextual_features else {}
                        }
                        training_data.append(record)
                    except Exception as e:
                        self.logger.warning(f"跳过异常记录 {features.match_id}: {str(e)}")
                        continue
                
                # 根据格式返回数据
                if format == "json":
                    return json.dumps(training_data, indent=2, ensure_ascii=False)
                elif format == "csv":
                    import pandas as pd
                    df = pd.json_normalize(training_data)
                    return df.to_csv(index=False)
                else:
                    return training_data
                    
        except Exception as e:
            self.logger.error(f"导出训练数据失败: {str(e)}")
            return None
    
    def get_pipeline_stats(self) -> Dict[str, Any]:
        """获取管道统计信息"""
        try:
            with get_db_session() as session:
                # 统计特征数据
                total_features = session.query(MatchFeatures).count()
                
                # 最近处理的特征
                recent_features = session.query(MatchFeatures).filter(
                    MatchFeatures.computed_at >= datetime.now(timezone.utc) - timedelta(days=7)
                ).count()
                
                return {
                    "total_matches_with_features": total_features,
                    "features_processed_last_7_days": recent_features,
                    "max_workers": self.max_workers,
                    "pipeline_status": "active"
                }
                
        except Exception as e:
            self.logger.error(f"获取管道统计失败: {str(e)}")
            return {"status": "error", "error": str(e)}
    
    def cleanup(self):
        """清理资源"""
        self.executor.shutdown(wait=True)


# 全局特征管道实例
feature_pipeline = FeaturePipeline() 