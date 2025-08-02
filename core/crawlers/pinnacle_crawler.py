"""
Pinnacle 竞彩数据爬虫
专注于API接口采集，反爬虫压力较小
"""

import json
from typing import Dict, List, Any, Optional
from datetime import datetime, timezone, timedelta
from urllib.parse import urljoin

from core.crawlers.base_crawler import BaseCrawler
from core.monitoring.logger import log_performance
from core.utils.data_processor import data_pipeline


class PinnacleCrawler(BaseCrawler):
    """Pinnacle爬虫实现"""
    
    def __init__(self, site_config: Dict[str, Any]):
        super().__init__("pinnacle", site_config)
        
        # Pinnacle API配置
        self.api_base = "https://guest.api.arcadia.pinnacle.com"
        self.sports_id = 29  # 足球的sport_id
        
        # 联赛ID映射
        self.league_mapping = {
            "EPL": 1980,        # Premier League
            "LA_LIGA": 2196,    # La Liga
            "BUNDESLIGA": 1842, # Bundesliga
            "SERIE_A": 2436,    # Serie A
            "LIGUE_1": 2036,    # Ligue 1
            "UCL": 2627,        # Champions League
        }
    
    def get_matches(self, league_id: str) -> List[Dict[str, Any]]:
        """获取指定联赛的比赛列表"""
        matches = []
        
        try:
            with log_performance("pinnacle_get_matches", league=league_id):
                pinnacle_league_id = self.league_mapping.get(league_id)
                if not pinnacle_league_id:
                    self.logger.warning(f"Pinnacle不支持联赛: {league_id}")
                    return matches
                
                # 获取比赛数据
                fixtures = self._fetch_fixtures(pinnacle_league_id)
                odds_data = self._fetch_odds(pinnacle_league_id)
                
                # 合并数据
                matches = self._merge_fixtures_and_odds(fixtures, odds_data, league_id)
                
                # 数据标准化
                processed_matches = []
                for match in matches:
                    standardized_match, quality_report = data_pipeline.process_single_match(match)
                    if standardized_match:
                        processed_matches.append(standardized_match)
                
                self.logger.info(f"Pinnacle {league_id}: 原始 {len(matches)} -> 处理后 {len(processed_matches)} 场比赛")
                
        except Exception as e:
            self.logger.error(f"Pinnacle获取比赛列表失败 - 联赛: {league_id}, 错误: {str(e)}")
        
        return processed_matches
    
    def _fetch_fixtures(self, league_id: int) -> List[Dict[str, Any]]:
        """获取赛程数据"""
        fixtures = []
        
        try:
            # Pinnacle fixtures API
            url = f"{self.api_base}/v1/fixtures"
            params = {
                "sportId": self.sports_id,
                "leagueIds": [league_id],
                "since": int((datetime.now() - timedelta(days=1)).timestamp() * 1000),
                "isLive": False
            }
            
            response = self.make_request(url, params=params)
            if response and response.status_code == 200:
                data = response.json()
                fixtures = data.get("fixtures", [])
                self.logger.info(f"Pinnacle获取到 {len(fixtures)} 场比赛赛程")
            
        except Exception as e:
            self.logger.error(f"获取Pinnacle赛程失败: {str(e)}")
        
        return fixtures
    
    def _fetch_odds(self, league_id: int) -> Dict[int, Dict[str, Any]]:
        """获取赔率数据"""
        odds_map = {}
        
        try:
            # Pinnacle odds API
            url = f"{self.api_base}/v1/odds"
            params = {
                "sportId": self.sports_id,
                "leagueIds": [league_id],
                "oddsFormat": "DECIMAL",
                "isLive": False
            }
            
            response = self.make_request(url, params=params)
            if response and response.status_code == 200:
                data = response.json()
                
                # 处理赔率数据
                for league in data.get("leagues", []):
                    for event in league.get("events", []):
                        event_id = event.get("id")
                        if event_id:
                            odds_map[event_id] = self._parse_pinnacle_odds(event)
                
                self.logger.info(f"Pinnacle获取到 {len(odds_map)} 场比赛的赔率")
            
        except Exception as e:
            self.logger.error(f"获取Pinnacle赔率失败: {str(e)}")
        
        return odds_map
    
    def _parse_pinnacle_odds(self, event_data: Dict[str, Any]) -> Dict[str, Any]:
        """解析Pinnacle赔率数据"""
        odds_data = {}
        
        try:
            periods = event_data.get("periods", [])
            
            for period in periods:
                period_number = period.get("number")
                if period_number != 0:  # 只处理全场数据
                    continue
                
                # 胜平负市场
                moneyline = period.get("moneyline")
                if moneyline:
                    home_odds = moneyline.get("home")
                    draw_odds = moneyline.get("draw")
                    away_odds = moneyline.get("away")
                    
                    if all([home_odds, draw_odds, away_odds]):
                        odds_data["match_winner"] = {
                            "home": home_odds,
                            "draw": draw_odds,
                            "away": away_odds
                        }
                
                # 大小球市场
                totals = period.get("totals", [])
                for total in totals:
                    points = total.get("points")
                    if points == 2.5:  # 2.5球大小球
                        over_odds = total.get("over")
                        under_odds = total.get("under")
                        
                        if over_odds and under_odds:
                            odds_data["total_goals"] = {
                                "over_2_5": over_odds,
                                "under_2_5": under_odds
                            }
                        break
                
                # 让球市场
                spreads = period.get("spreads", [])
                if spreads:
                    spread = spreads[0]  # 取第一个让球盘
                    home_spread = spread.get("home")
                    away_spread = spread.get("away")
                    handicap = spread.get("hdp")
                    
                    if home_spread and away_spread and handicap is not None:
                        odds_data["asian_handicap"] = {
                            "home_handicap": home_spread,
                            "away_handicap": away_spread,
                            "handicap_value": handicap
                        }
        
        except Exception as e:
            self.logger.debug(f"解析Pinnacle赔率失败: {str(e)}")
        
        return odds_data
    
    def _merge_fixtures_and_odds(self, fixtures: List[Dict], odds_map: Dict, league_id: str) -> List[Dict[str, Any]]:
        """合并赛程和赔率数据"""
        matches = []
        
        for fixture in fixtures:
            try:
                event_id = fixture.get("id")
                if not event_id:
                    continue
                
                # 提取比赛基本信息
                home_team = fixture.get("home")
                away_team = fixture.get("away")
                start_time = fixture.get("starts")
                
                if not all([home_team, away_team, start_time]):
                    continue
                
                # 解析时间
                match_date = self._parse_pinnacle_time(start_time)
                
                # 获取对应的赔率
                odds_data = odds_map.get(event_id, {})
                
                # 构建比赛数据
                match_info = {
                    "league_id": league_id,
                    "home_team": home_team,
                    "away_team": away_team,
                    "match_date": match_date.isoformat() if match_date else None,
                    "odds": odds_data,
                    "pinnacle_event_id": event_id,
                    "source": self.site_name,
                    "extracted_at": datetime.now(timezone.utc).isoformat()
                }
                
                matches.append(match_info)
            
            except Exception as e:
                self.logger.warning(f"处理Pinnacle比赛数据失败: {str(e)}")
        
        return matches
    
    def _parse_pinnacle_time(self, time_str: str) -> Optional[datetime]:
        """解析Pinnacle时间格式"""
        try:
            # Pinnacle使用ISO格式的时间戳
            return datetime.fromisoformat(time_str.replace('Z', '+00:00'))
        except Exception:
            return None
    
    def get_odds(self, match_id: str) -> Dict[str, Any]:
        """获取指定比赛的详细赔率"""
        odds_data = {}
        
        try:
            with log_performance("pinnacle_get_detailed_odds", match_id=match_id):
                # 从match_id中提取Pinnacle event_id
                pinnacle_event_id = self._extract_pinnacle_event_id(match_id)
                if not pinnacle_event_id:
                    return odds_data
                
                # 获取详细赔率
                url = f"{self.api_base}/v1/odds"
                params = {
                    "sportId": self.sports_id,
                    "eventIds": [pinnacle_event_id],
                    "oddsFormat": "DECIMAL",
                    "isLive": False
                }
                
                response = self.make_request(url, params=params)
                if response and response.status_code == 200:
                    data = response.json()
                    
                    # 解析详细赔率
                    for league in data.get("leagues", []):
                        for event in league.get("events", []):
                            if event.get("id") == pinnacle_event_id:
                                odds_data = self._parse_detailed_pinnacle_odds(event)
                                break
                
                odds_data["extracted_at"] = datetime.now(timezone.utc).isoformat()
                odds_data["source"] = self.site_name
                
        except Exception as e:
            self.logger.error(f"Pinnacle获取详细赔率失败 - 比赛ID: {match_id}, 错误: {str(e)}")
        
        return odds_data
    
    def _extract_pinnacle_event_id(self, match_id: str) -> Optional[int]:
        """从match_id中提取Pinnacle event_id"""
        # 这里需要根据实际的match_id格式来实现
        # 可能需要查询数据库或使用其他方式关联
        return None
    
    def _parse_detailed_pinnacle_odds(self, event_data: Dict[str, Any]) -> Dict[str, Any]:
        """解析详细的Pinnacle赔率"""
        detailed_odds = {}
        
        try:
            periods = event_data.get("periods", [])
            
            for period in periods:
                period_number = period.get("number")
                if period_number != 0:
                    continue
                
                # 胜平负
                moneyline = period.get("moneyline")
                if moneyline:
                    detailed_odds["match_winner"] = {
                        "home": moneyline.get("home"),
                        "draw": moneyline.get("draw"),
                        "away": moneyline.get("away")
                    }
                
                # 所有大小球选项
                totals = period.get("totals", [])
                if totals:
                    goals_markets = {}
                    for total in totals:
                        points = total.get("points")
                        over_odds = total.get("over")
                        under_odds = total.get("under")
                        
                        if over_odds and under_odds:
                            goals_markets[f"over_{points}"] = over_odds
                            goals_markets[f"under_{points}"] = under_odds
                    
                    if goals_markets:
                        detailed_odds["total_goals"] = goals_markets
                
                # 所有让球选项
                spreads = period.get("spreads", [])
                if spreads:
                    handicap_markets = {}
                    for i, spread in enumerate(spreads):
                        home_odds = spread.get("home")
                        away_odds = spread.get("away")
                        handicap = spread.get("hdp")
                        
                        if home_odds and away_odds and handicap is not None:
                            handicap_markets[f"handicap_{i}"] = {
                                "home": home_odds,
                                "away": away_odds,
                                "handicap": handicap
                            }
                    
                    if handicap_markets:
                        detailed_odds["asian_handicap"] = handicap_markets
        
        except Exception as e:
            self.logger.error(f"解析Pinnacle详细赔率失败: {str(e)}")
        
        return detailed_odds
    
    def get_live_scores(self) -> List[Dict[str, Any]]:
        """获取实时比分"""
        live_scores = []
        
        try:
            with log_performance("pinnacle_get_live_scores"):
                # Pinnacle live API
                url = f"{self.api_base}/v1/fixtures"
                params = {
                    "sportId": self.sports_id,
                    "isLive": True
                }
                
                response = self.make_request(url, params=params)
                if response and response.status_code == 200:
                    data = response.json()
                    fixtures = data.get("fixtures", [])
                    
                    for fixture in fixtures:
                        score_data = self._parse_live_fixture(fixture)
                        if score_data:
                            live_scores.append(score_data)
                
        except Exception as e:
            self.logger.error(f"Pinnacle获取实时比分失败: {str(e)}")
        
        return live_scores
    
    def _parse_live_fixture(self, fixture: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """解析实时比赛数据"""
        try:
            # 提取比分信息
            home_score = 0
            away_score = 0
            match_time = ""
            
            # Pinnacle的实时数据结构
            live_score = fixture.get("liveScore")
            if live_score:
                home_score = live_score.get("home", 0)
                away_score = live_score.get("away", 0)
            
            period_scores = fixture.get("periodScores", [])
            if period_scores:
                # 取当前半场的比分
                current_period = period_scores[-1]
                match_time = f"{current_period.get('periodNumber', '')}'"
            
            score_data = {
                "match_id": f"pinnacle_{fixture.get('id')}",
                "home_team": fixture.get("home", ""),
                "away_team": fixture.get("away", ""),
                "home_score": home_score,
                "away_score": away_score,
                "match_time": match_time,
                "status": "live",
                "source": self.site_name,
                "extracted_at": datetime.now(timezone.utc).isoformat()
            }
            
            return score_data
            
        except Exception as e:
            self.logger.debug(f"解析Pinnacle实时比赛失败: {str(e)}")
            return None
    
    def get_market_coverage(self) -> Dict[str, Any]:
        """获取市场覆盖信息"""
        coverage = {}
        
        try:
            # 获取所有联赛信息
            url = f"{self.api_base}/v1/leagues"
            params = {"sportId": self.sports_id}
            
            response = self.make_request(url, params=params)
            if response and response.status_code == 200:
                data = response.json()
                leagues = data.get("leagues", [])
                
                coverage = {
                    "total_leagues": len(leagues),
                    "supported_leagues": list(self.league_mapping.keys()),
                    "available_markets": [
                        "match_winner",
                        "total_goals", 
                        "asian_handicap"
                    ]
                }
                
        except Exception as e:
            self.logger.error(f"获取Pinnacle市场覆盖信息失败: {str(e)}")
        
        return coverage 