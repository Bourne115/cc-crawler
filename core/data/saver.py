#!/usr/bin/env python3
"""
数据保存器 - 将抓取的数据保存到数据库
"""
import sys
import os
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

# 添加项目路径
sys.path.append('.')

from core.database.connection import get_db_session
from core.database.models import League, Team, Match, Bookmaker, OddsData, CrawlerLog
from core.monitoring.logger import get_logger

class DataSaver:
    """数据保存器"""
    
    def __init__(self):
        self.logger = get_logger("data.saver")
    
    def save_matches(self, matches: List[Dict[str, Any]], site_name: str) -> Dict[str, int]:
        """保存比赛数据到数据库"""
        stats = {"saved": 0, "updated": 0, "errors": 0}
        
        try:
            with get_db_session() as session:
                for match_data in matches:
                    try:
                        # 保存或更新比赛数据
                        match_id = self._save_match(session, match_data, site_name)
                        if match_id:
                            stats["saved"] += 1
                            
                            # 保存赔率数据
                            if "odds" in match_data and match_data["odds"]:
                                self._save_odds(session, match_id, match_data["odds"], site_name)
                                
                    except Exception as e:
                        self.logger.error(f"保存比赛数据失败: {str(e)}")
                        stats["errors"] += 1
                        continue
                
                session.commit()
                self.logger.info(f"保存比赛数据完成: 新增 {stats['saved']} 条, 错误 {stats['errors']} 条")
                
        except Exception as e:
            self.logger.error(f"保存比赛数据失败: {str(e)}")
            stats["errors"] = len(matches)
        
        return stats
    
    def _save_match(self, session: Session, match_data: Dict[str, Any], site_name: str) -> Optional[int]:
        """保存单个比赛数据"""
        try:
            # 提取比赛信息
            match_id = match_data.get("match_id")
            home_team_name = match_data.get("home_team")
            away_team_name = match_data.get("away_team")
            league_id = match_data.get("league")
            match_time = match_data.get("match_time")
            
            if not all([match_id, home_team_name, away_team_name, league_id]):
                self.logger.warning(f"比赛数据不完整: {match_data}")
                return None
            
            # 确保联赛存在
            league = self._get_or_create_league(session, league_id)
            
            # 确保球队存在
            home_team = self._get_or_create_team(session, home_team_name, league.id)
            away_team = self._get_or_create_team(session, away_team_name, league.id)
            
            # 检查比赛是否已存在
            existing_match = session.query(Match).filter(
                Match.external_id == match_id
            ).first()
            
            if existing_match:
                # 更新现有比赛
                existing_match.home_score = match_data.get("home_score")
                existing_match.away_score = match_data.get("away_score")
                existing_match.status = match_data.get("status", "upcoming")
                existing_match.updated_at = datetime.now(timezone.utc)
                return existing_match.id
            else:
                # 创建新比赛
                new_match = Match(
                    external_id=match_id,
                    league_id=league.id,
                    home_team_id=home_team.id,
                    away_team_id=away_team.id,
                    match_date=match_time if isinstance(match_time, datetime) else datetime.now(timezone.utc),
                    status=match_data.get("status", "upcoming"),
                    home_score=match_data.get("home_score"),
                    away_score=match_data.get("away_score"),
                    season=league.season,
                    round=match_data.get("round"),
                    venue=match_data.get("venue"),
                    source=site_name,
                    metadata=match_data.get("metadata", {})
                )
                
                session.add(new_match)
                session.flush()  # 获取ID
                return new_match.id
                
        except Exception as e:
            self.logger.error(f"保存比赛失败: {str(e)}")
            return None
    
    def _save_odds(self, session: Session, match_id: int, odds_data: Dict[str, Any], site_name: str) -> bool:
        """保存赔率数据"""
        try:
            # 确保博彩公司存在
            bookmaker = self._get_or_create_bookmaker(session, site_name)
            
            # 创建赔率记录
            odds_record = OddsData(
                match_id=match_id,
                bookmaker_id=bookmaker.id,
                market_type="match_winner",
                odds_type="1x2",
                home_odds=odds_data.get("win"),
                draw_odds=odds_data.get("draw"),
                away_odds=odds_data.get("lose"),
                handicap_line=odds_data.get("handicap_line"),
                over_under_line=odds_data.get("over_under_line"),
                odds_format="decimal",
                timestamp=datetime.now(timezone.utc),
                source=site_name
            )
            
            session.add(odds_record)
            return True
            
        except Exception as e:
            self.logger.error(f"保存赔率失败: {str(e)}")
            return False
    
    def _get_or_create_league(self, session: Session, league_id: str) -> League:
        """获取或创建联赛"""
        league = session.query(League).filter(League.external_id == league_id).first()
        
        if not league:
            league_names = {
                "EPL": "Premier League",
                "LA_LIGA": "La Liga", 
                "BUNDESLIGA": "Bundesliga",
                "SERIE_A": "Serie A",
                "LIGUE_1": "Ligue 1"
            }
            
            league = League(
                external_id=league_id,
                name=league_names.get(league_id, league_id),
                country=self._get_country_by_league(league_id),
                season="2023-24",
                active=True
            )
            session.add(league)
            session.flush()
        
        return league
    
    def _get_or_create_team(self, session: Session, team_name: str, league_id: int) -> Team:
        """获取或创建球队"""
        team = session.query(Team).filter(
            Team.name == team_name,
            Team.league_id == league_id
        ).first()
        
        if not team:
            team = Team(
                name=team_name,
                code=team_name[:3].upper(),
                league_id=league_id,
                country=self._get_country_by_league(league_id)
            )
            session.add(team)
            session.flush()
        
        return team
    
    def _get_or_create_bookmaker(self, session: Session, bookmaker_name: str) -> Bookmaker:
        """获取或创建博彩公司"""
        bookmaker = session.query(Bookmaker).filter(Bookmaker.name == bookmaker_name).first()
        
        if not bookmaker:
            bookmaker = Bookmaker(
                name=bookmaker_name,
                code=bookmaker_name.upper(),
                website=f"https://www.{bookmaker_name.lower()}.com",
                active=True
            )
            session.add(bookmaker)
            session.flush()
        
        return bookmaker
    
    def _get_country_by_league(self, league_id: str) -> str:
        """根据联赛ID获取国家"""
        country_map = {
            "EPL": "England",
            "LA_LIGA": "Spain", 
            "BUNDESLIGA": "Germany",
            "SERIE_A": "Italy",
            "LIGUE_1": "France"
        }
        return country_map.get(league_id, "Unknown")
    
    def log_crawler_operation(self, task_id: str, site_name: str, target_url: str, 
                             status: str, response_code: int = None, response_time: float = None,
                             items_scraped: int = 0, error_message: str = None):
        """记录爬虫操作日志"""
        try:
            with get_db_session() as session:
                log_entry = CrawlerLog(
                    task_id=task_id,
                    site_name=site_name,
                    target_url=target_url,
                    status=status,
                    response_code=response_code,
                    response_time=response_time,
                    items_scraped=items_scraped,
                    error_message=error_message,
                    user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                    proxy_used=None
                )
                
                session.add(log_entry)
                session.commit()
                
        except Exception as e:
            self.logger.error(f"记录爬虫日志失败: {str(e)}") 