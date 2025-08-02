"""
球队分析器
分析球队的近期状态和历史表现
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass

from core.monitoring.logger import get_logger
from core.database.connection import get_db_session
from core.database.models import Match, MatchResult, TeamStats


@dataclass
class TeamForm:
    """球队近期状态"""
    team_id: str
    recent_matches: List[Dict[str, Any]]
    form_string: str  # 如"WWDWL"
    goals_for_avg: float
    goals_against_avg: float
    win_rate: float
    
    @property
    def form_trend(self) -> str:
        """形势趋势"""
        if len(self.form_string) < 3:
            return "insufficient_data"
        
        wins = self.form_string[:3].count('W')
        if wins >= 2:
            return "excellent" 
        elif wins == 1:
            return "good"
        else:
            return "poor"


class TeamAnalyzer:
    """球队分析器"""
    
    def __init__(self):
        self.logger = get_logger()
    
    def analyze_team_form(self, team_id: str, matches_count: int = 5) -> TeamForm:
        """分析球队近期状态"""
        try:
            with get_db_session() as session:
                # 获取最近的比赛
                recent_matches = session.query(Match, MatchResult).join(
                    MatchResult, Match.match_id == MatchResult.match_id
                ).filter(
                    (Match.home_team_id == team_id) | (Match.away_team_id == team_id),
                    Match.match_status == 'finished'
                ).order_by(Match.match_date.desc()).limit(matches_count).all()
                
                if not recent_matches:
                    return self._create_empty_form(team_id)
                
                match_results = []
                goals_for = 0
                goals_against = 0
                form_string = ""
                
                for match, result in recent_matches:
                    is_home = match.home_team_id == team_id
                    team_score = result.home_score if is_home else result.away_score
                    opponent_score = result.away_score if is_home else result.home_score
                    
                    # 判断比赛结果
                    if team_score > opponent_score:
                        match_result = "W"
                    elif team_score == opponent_score:
                        match_result = "D"
                    else:
                        match_result = "L"
                    
                    form_string += match_result
                    goals_for += team_score
                    goals_against += opponent_score
                    
                    match_results.append({
                        "match_id": match.match_id,
                        "opponent": match.away_team_id if is_home else match.home_team_id,
                        "is_home": is_home,
                        "team_score": team_score,
                        "opponent_score": opponent_score,
                        "result": match_result
                    })
                
                matches_played = len(recent_matches)
                win_count = form_string.count('W')
                
                return TeamForm(
                    team_id=team_id,
                    recent_matches=match_results,
                    form_string=form_string,
                    goals_for_avg=goals_for / matches_played,
                    goals_against_avg=goals_against / matches_played,
                    win_rate=win_count / matches_played
                )
                
        except Exception as e:
            self.logger.error(f"分析球队状态失败 {team_id}: {str(e)}")
            return self._create_empty_form(team_id)
    
    def _create_empty_form(self, team_id: str) -> TeamForm:
        """创建空的状态对象"""
        return TeamForm(
            team_id=team_id,
            recent_matches=[],
            form_string="",
            goals_for_avg=0.0,
            goals_against_avg=0.0,
            win_rate=0.0
        )
    
    def get_team_statistics(self, team_id: str, season: str = None) -> Dict[str, Any]:
        """获取球队统计数据"""
        try:
            with get_db_session() as session:
                query = session.query(TeamStats).filter(TeamStats.team_id == team_id)
                if season:
                    query = query.filter(TeamStats.season == season)
                
                team_stats = query.order_by(TeamStats.updated_at.desc()).first()
                
                if not team_stats:
                    return {}
                
                if team_stats.matches_played == 0:
                    return {"team_id": team_id, "matches_played": 0}
                
                return {
                    "team_id": team_id,
                    "season": team_stats.season,
                    "matches_played": team_stats.matches_played,
                    "wins": team_stats.wins,
                    "draws": team_stats.draws,
                    "losses": team_stats.losses,
                    "goals_for": team_stats.goals_for,
                    "goals_against": team_stats.goals_against,
                    "win_rate": team_stats.wins / team_stats.matches_played,
                    "points_per_game": (team_stats.wins * 3 + team_stats.draws) / team_stats.matches_played,
                    "goals_per_game": team_stats.goals_for / team_stats.matches_played,
                    "goals_conceded_per_game": team_stats.goals_against / team_stats.matches_played
                }
                
        except Exception as e:
            self.logger.error(f"获取球队统计失败 {team_id}: {str(e)}")
            return {}


# 全局球队分析器实例
team_analyzer = TeamAnalyzer() 