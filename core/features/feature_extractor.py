"""
特征提取模块
为AI模型生成完整的特征数据
"""

from typing import Dict, List, Any, Optional
from datetime import datetime, timezone
import json

from core.monitoring.logger import get_logger
from core.database.connection import get_db_session
from core.database.models import Match, MatchFeatures
from core.features.elo_rating_system import elo_system
from core.features.team_analyzer import team_analyzer


class FeatureExtractor:
    """特征提取器核心类"""
    
    def __init__(self):
        self.logger = get_logger()
        self.elo_system = elo_system
        self.team_analyzer = team_analyzer
    
    def extract_basic_features(self, home_team: str, away_team: str) -> Dict[str, Any]:
        """提取基础特征"""
        try:
            # ELO评分特征
            home_rating = self.elo_system.get_team_rating(home_team)
            away_rating = self.elo_system.get_team_rating(away_team)
            prediction = self.elo_system.predict_match_outcome(home_team, away_team)
            
            # 球队状态特征
            home_form = self.team_analyzer.analyze_team_form(home_team)
            away_form = self.team_analyzer.analyze_team_form(away_team)
            
            features = {
                "elo_features": {
                    "home_rating": round(home_rating.rating, 1),
                    "away_rating": round(away_rating.rating, 1),
                    "rating_difference": round(home_rating.rating - away_rating.rating, 1),
                    "prediction": prediction
                },
                "form_features": {
                    "home_form": {
                        "form_string": home_form.form_string,
                        "win_rate": home_form.win_rate,
                        "trend": home_form.form_trend
                    },
                    "away_form": {
                        "form_string": away_form.form_string,
                        "win_rate": away_form.win_rate,
                        "trend": away_form.form_trend
                    }
                },
                "extracted_at": datetime.now(timezone.utc).isoformat()
            }
            
            return features
            
        except Exception as e:
            self.logger.error(f"提取特征失败 {home_team} vs {away_team}: {str(e)}")
            return {}


# 全局特征提取器实例
feature_extractor = FeatureExtractor() 