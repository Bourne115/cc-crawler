"""
ELO评分系统
实现足球队伍的动态实力评分
"""

import math
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass
from enum import Enum

from core.monitoring.logger import get_logger
from core.database.connection import get_db_session
from core.database.models import Match, MatchResult, TeamStats

logger = get_logger()


class MatchResultEnum(Enum):
    """比赛结果类型"""
    HOME_WIN = "home_win"
    DRAW = "draw"
    AWAY_WIN = "away_win"


@dataclass
class ELOMatchData:
    """ELO计算所需的比赛数据"""
    home_team: str
    away_team: str
    home_score: int
    away_score: int
    match_date: datetime
    match_result: MatchResultEnum
    is_neutral_venue: bool = False
    importance_factor: float = 1.0  # 比赛重要性系数


@dataclass
class ELORating:
    """ELO评分数据"""
    team_id: str
    rating: float
    matches_played: int
    last_updated: datetime
    confidence: float = 1.0  # 评分可信度
    
    def __post_init__(self):
        """计算评分可信度"""
        self.confidence = min(1.0, self.matches_played / 30.0)


class ELORatingSystem:
    """ELO评分系统核心实现"""
    
    def __init__(self, 
                 base_rating: float = 1500.0,
                 k_factor: float = 32.0,
                 home_advantage: float = 100.0):
        """初始化ELO评分系统"""
        self.base_rating = base_rating
        self.k_factor = k_factor
        self.home_advantage = home_advantage
        self.logger = get_logger()
        
        # 评分缓存
        self._rating_cache: Dict[str, ELORating] = {}
        self._cache_timestamp = datetime.min
        self._cache_ttl = timedelta(hours=1)
    
    def get_team_rating(self, team_id: str, force_refresh: bool = False) -> ELORating:
        """获取球队ELO评分"""
        # 检查缓存
        if (not force_refresh and 
            team_id in self._rating_cache and 
            datetime.now() - self._cache_timestamp < self._cache_ttl):
            return self._rating_cache[team_id]
        
        # 从数据库加载或初始化
        rating = self._load_team_rating_from_db(team_id)
        if rating is None:
            rating = ELORating(
                team_id=team_id,
                rating=self.base_rating,
                matches_played=0,
                last_updated=datetime.now(timezone.utc)
            )
        
        # 更新缓存
        self._rating_cache[team_id] = rating
        self._cache_timestamp = datetime.now()
        
        return rating
    
    def _load_team_rating_from_db(self, team_id: str) -> Optional[ELORating]:
        """从数据库加载球队评分"""
        try:
            with get_db_session() as session:
                team_stats = session.query(TeamStats).filter(
                    TeamStats.team_id == team_id
                ).order_by(TeamStats.updated_at.desc()).first()
                
                if team_stats:
                    initial_rating = self._calculate_initial_rating(team_stats)
                    return ELORating(
                        team_id=team_id,
                        rating=initial_rating,
                        matches_played=team_stats.matches_played,
                        last_updated=team_stats.updated_at
                    )
                return None
        except Exception as e:
            self.logger.error(f"加载球队评分失败 {team_id}: {str(e)}")
            return None
    
    def _calculate_initial_rating(self, team_stats: TeamStats) -> float:
        """基于历史战绩计算初始评分"""
        if team_stats.matches_played == 0:
            return self.base_rating
        
        win_rate = team_stats.wins / team_stats.matches_played
        goal_difference = team_stats.goals_for - team_stats.goals_against
        goal_diff_per_match = goal_difference / team_stats.matches_played
        
        performance_factor = (win_rate - 0.33) * 200
        goal_factor = goal_diff_per_match * 20
        
        initial_rating = self.base_rating + performance_factor + goal_factor
        return max(800, min(2500, initial_rating))
    
    def calculate_expected_scores(self, 
                                home_rating: float, 
                                away_rating: float,
                                is_neutral_venue: bool = False) -> Tuple[float, float]:
        """计算预期得分"""
        if not is_neutral_venue:
            effective_home_rating = home_rating + self.home_advantage
        else:
            effective_home_rating = home_rating
        
        rating_diff = effective_home_rating - away_rating
        home_expected = 1 / (1 + 10 ** (-rating_diff / 400))
        away_expected = 1 - home_expected
        
        return home_expected, away_expected
    
    def predict_match_outcome(self, home_team: str, away_team: str) -> Dict[str, float]:
        """预测比赛结果概率"""
        home_rating = self.get_team_rating(home_team)
        away_rating = self.get_team_rating(away_team)
        
        home_expected, away_expected = self.calculate_expected_scores(
            home_rating.rating, away_rating.rating
        )
        
        # 简化的概率转换
        rating_diff = (home_rating.rating + self.home_advantage) - away_rating.rating
        
        home_win_prob = 1 / (1 + math.exp(-rating_diff / 200))
        away_win_prob = 1 / (1 + math.exp(rating_diff / 200))
        draw_prob = max(0.15, 1 - home_win_prob - away_win_prob)
        
        total_prob = home_win_prob + draw_prob + away_win_prob
        
        return {
            "home_win": round(home_win_prob / total_prob, 4),
            "draw": round(draw_prob / total_prob, 4),
            "away_win": round(away_win_prob / total_prob, 4),
            "home_rating": home_rating.rating,
            "away_rating": away_rating.rating,
            "confidence": min(home_rating.confidence, away_rating.confidence)
        }


# 全局ELO评分系统实例
elo_system = ELORatingSystem() 