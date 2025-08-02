"""
历史数据分析器
分析球队历史对战记录和数据趋势
"""

from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass
import statistics

from core.monitoring.logger import get_logger
from core.database.connection import get_db_session
from core.database.models import Match, MatchResult, TeamStats


@dataclass
class HistoricalMatchRecord:
    """历史比赛记录"""
    match_id: str
    match_date: datetime
    home_team: str
    away_team: str
    home_score: int
    away_score: int
    result: str  # home_win, draw, away_win
    total_goals: int
    goal_difference: int


class HistoricalAnalyzer:
    """历史数据分析器"""
    
    def __init__(self):
        self.logger = get_logger()
    
    def analyze_head_to_head_detailed(self, team1: str, team2: str, years: int = 5) -> Dict[str, Any]:
        """详细分析两队历史对战"""
        try:
            # 获取历史对战数据
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=years * 365)
            h2h_records = self._get_historical_matches(team1, team2, cutoff_date)
            
            if not h2h_records:
                return {"message": "没有找到历史对战记录"}
            
            # 基础统计
            total_matches = len(h2h_records)
            team1_wins = sum(1 for r in h2h_records if r.result == "home_win" and r.home_team == team1 or 
                            r.result == "away_win" and r.away_team == team1)
            draws = sum(1 for r in h2h_records if r.result == "draw")
            team2_wins = total_matches - team1_wins - draws
            
            # 进球统计
            total_goals = sum(r.total_goals for r in h2h_records)
            avg_goals = total_goals / total_matches
            
            # 最近趋势
            recent_trend = self._analyze_recent_trend(h2h_records[:5])  # 最近5场
            
            # 主客场分析
            home_away_analysis = self._analyze_home_away_performance(h2h_records, team1, team2)
            
            # 时间趋势分析
            temporal_analysis = self._analyze_temporal_trends(h2h_records)
            
            return {
                "teams": [team1, team2],
                "analysis_period": f"最近{years}年",
                "total_matches": total_matches,
                "results": {
                    f"{team1}_wins": team1_wins,
                    "draws": draws,
                    f"{team2}_wins": team2_wins,
                    f"{team1}_win_rate": round(team1_wins / total_matches, 3),
                    f"{team2}_win_rate": round(team2_wins / total_matches, 3)
                },
                "scoring": {
                    "total_goals": total_goals,
                    "avg_goals_per_match": round(avg_goals, 2),
                    "highest_scoring": max(r.total_goals for r in h2h_records),
                    "most_common_result": self._find_most_common_scoreline(h2h_records)
                },
                "recent_trend": recent_trend,
                "home_away_analysis": home_away_analysis,
                "temporal_analysis": temporal_analysis
            }
            
        except Exception as e:
            self.logger.error(f"分析历史对战失败 {team1} vs {team2}: {str(e)}")
            return {"error": str(e)}
    
    def _get_historical_matches(self, team1: str, team2: str, cutoff_date: datetime) -> List[HistoricalMatchRecord]:
        """获取历史比赛记录"""
        try:
            with get_db_session() as session:
                matches = session.query(Match, MatchResult).join(
                    MatchResult, Match.match_id == MatchResult.match_id
                ).filter(
                    ((Match.home_team_id == team1) & (Match.away_team_id == team2)) |
                    ((Match.home_team_id == team2) & (Match.away_team_id == team1)),
                    Match.match_status == 'finished',
                    Match.match_date >= cutoff_date
                ).order_by(Match.match_date.desc()).all()
                
                records = []
                for match, result in matches:
                    # 确定比赛结果
                    if result.home_score > result.away_score:
                        match_result = "home_win"
                    elif result.home_score == result.away_score:
                        match_result = "draw"
                    else:
                        match_result = "away_win"
                    
                    record = HistoricalMatchRecord(
                        match_id=match.match_id,
                        match_date=match.match_date,
                        home_team=match.home_team_id,
                        away_team=match.away_team_id,
                        home_score=result.home_score,
                        away_score=result.away_score,
                        result=match_result,
                        total_goals=result.home_score + result.away_score,
                        goal_difference=abs(result.home_score - result.away_score)
                    )
                    records.append(record)
                
                return records
                
        except Exception:
            return []
    
    def _analyze_recent_trend(self, recent_matches: List[HistoricalMatchRecord]) -> Dict[str, Any]:
        """分析最近趋势"""
        if not recent_matches:
            return {"trend": "no_data"}
        
        # 分析最近比赛的特点
        avg_goals = statistics.mean(r.total_goals for r in recent_matches)
        high_scoring_count = sum(1 for r in recent_matches if r.total_goals >= 3)
        
        # 结果分布
        results = [r.result for r in recent_matches]
        home_wins = results.count("home_win")
        draws = results.count("draw")
        away_wins = results.count("away_win")
        
        trend_description = "balanced"
        if home_wins > away_wins + 1:
            trend_description = "home_dominant"
        elif away_wins > home_wins + 1:
            trend_description = "away_dominant"
        
        return {
            "matches_analyzed": len(recent_matches),
            "avg_goals": round(avg_goals, 2),
            "high_scoring_rate": round(high_scoring_count / len(recent_matches), 2),
            "trend": trend_description,
            "recent_results": results
        }
    
    def _analyze_home_away_performance(self, records: List[HistoricalMatchRecord], 
                                     team1: str, team2: str) -> Dict[str, Any]:
        """分析主客场表现"""
        # team1主场对team2
        team1_home = [r for r in records if r.home_team == team1]
        # team1客场对team2  
        team1_away = [r for r in records if r.away_team == team1]
        
        def calculate_performance(matches: List[HistoricalMatchRecord], is_team1_home: bool) -> Dict[str, Any]:
            if not matches:
                return {"matches": 0, "wins": 0, "draws": 0, "losses": 0}
            
            wins = 0
            draws = 0
            losses = 0
            
            for match in matches:
                if is_team1_home:
                    if match.result == "home_win":
                        wins += 1
                    elif match.result == "draw":
                        draws += 1
                    else:
                        losses += 1
                else:
                    if match.result == "away_win":
                        wins += 1
                    elif match.result == "draw":
                        draws += 1
                    else:
                        losses += 1
            
            return {
                "matches": len(matches),
                "wins": wins,
                "draws": draws,
                "losses": losses,
                "win_rate": round(wins / len(matches), 3) if matches else 0
            }
        
        return {
            f"{team1}_at_home": calculate_performance(team1_home, True),
            f"{team1}_away": calculate_performance(team1_away, False)
        }
    
    def _analyze_temporal_trends(self, records: List[HistoricalMatchRecord]) -> Dict[str, Any]:
        """分析时间趋势"""
        if len(records) < 5:
            return {"trend": "insufficient_data"}
        
        # 按年份分组
        yearly_stats = {}
        for record in records:
            year = record.match_date.year
            if year not in yearly_stats:
                yearly_stats[year] = {"matches": 0, "total_goals": 0}
            
            yearly_stats[year]["matches"] += 1
            yearly_stats[year]["total_goals"] += record.total_goals
        
        # 计算每年平均进球数
        yearly_avg_goals = {}
        for year, stats in yearly_stats.items():
            yearly_avg_goals[year] = round(stats["total_goals"] / stats["matches"], 2)
        
        # 判断趋势
        years = sorted(yearly_avg_goals.keys())
        if len(years) >= 3:
            recent_avg = statistics.mean([yearly_avg_goals[y] for y in years[-2:]])
            early_avg = statistics.mean([yearly_avg_goals[y] for y in years[:2]])
            
            if recent_avg > early_avg + 0.5:
                trend = "increasing_goals"
            elif recent_avg < early_avg - 0.5:
                trend = "decreasing_goals"
            else:
                trend = "stable"
        else:
            trend = "stable"
        
        return {
            "yearly_stats": yearly_avg_goals,
            "goal_trend": trend,
            "years_analyzed": len(years)
        }
    
    def _find_most_common_scoreline(self, records: List[HistoricalMatchRecord]) -> str:
        """找到最常见的比分"""
        scorelines = {}
        for record in records:
            scoreline = f"{record.home_score}-{record.away_score}"
            scorelines[scoreline] = scorelines.get(scoreline, 0) + 1
        
        if not scorelines:
            return "N/A"
        
        most_common = max(scorelines.items(), key=lambda x: x[1])
        return f"{most_common[0]} (出现{most_common[1]}次)"
    
    def analyze_team_seasonal_trends(self, team_id: str, seasons: List[str] = None) -> Dict[str, Any]:
        """分析球队跨赛季趋势"""
        try:
            with get_db_session() as session:
                query = session.query(TeamStats).filter(TeamStats.team_id == team_id)
                if seasons:
                    query = query.filter(TeamStats.season.in_(seasons))
                
                stats = query.order_by(TeamStats.season).all()
                
                if not stats:
                    return {"message": "没有找到球队数据"}
                
                # 分析趋势
                seasonal_data = []
                for stat in stats:
                    if stat.matches_played > 0:
                        seasonal_data.append({
                            "season": stat.season,
                            "matches_played": stat.matches_played,
                            "win_rate": round(stat.wins / stat.matches_played, 3),
                            "points_per_game": round((stat.wins * 3 + stat.draws) / stat.matches_played, 2),
                            "goals_per_game": round(stat.goals_for / stat.matches_played, 2),
                            "goals_conceded_per_game": round(stat.goals_against / stat.matches_played, 2),
                            "goal_difference": stat.goals_for - stat.goals_against
                        })
                
                # 计算改进趋势
                trend_analysis = self._calculate_team_trends(seasonal_data)
                
                return {
                    "team_id": team_id,
                    "seasons_analyzed": len(seasonal_data),
                    "seasonal_data": seasonal_data,
                    "trend_analysis": trend_analysis
                }
                
        except Exception as e:
            self.logger.error(f"分析球队趋势失败 {team_id}: {str(e)}")
            return {"error": str(e)}
    
    def _calculate_team_trends(self, seasonal_data: List[Dict[str, Any]]) -> Dict[str, str]:
        """计算球队趋势"""
        if len(seasonal_data) < 2:
            return {"trend": "insufficient_data"}
        
        # 比较最近两个赛季
        recent = seasonal_data[-1]
        previous = seasonal_data[-2]
        
        trends = {}
        
        # 胜率趋势
        win_rate_change = recent["win_rate"] - previous["win_rate"]
        if win_rate_change > 0.05:
            trends["win_rate"] = "improving"
        elif win_rate_change < -0.05:
            trends["win_rate"] = "declining"
        else:
            trends["win_rate"] = "stable"
        
        # 进球趋势
        goals_change = recent["goals_per_game"] - previous["goals_per_game"]
        if goals_change > 0.2:
            trends["attack"] = "improving"
        elif goals_change < -0.2:
            trends["attack"] = "declining"
        else:
            trends["attack"] = "stable"
        
        # 防守趋势
        defense_change = recent["goals_conceded_per_game"] - previous["goals_conceded_per_game"]
        if defense_change < -0.2:
            trends["defense"] = "improving"
        elif defense_change > 0.2:
            trends["defense"] = "declining"
        else:
            trends["defense"] = "stable"
        
        return trends


# 全局历史分析器实例
historical_analyzer = HistoricalAnalyzer() 