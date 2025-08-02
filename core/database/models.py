"""
竞彩爬虫系统数据库模型
基于 SQLAlchemy ORM
"""

from sqlalchemy import (
    Column, String, Integer, DateTime, Boolean, 
    Numeric, Text, ForeignKey, Index, JSON
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from datetime import datetime
from typing import Optional, Dict, Any

Base = declarative_base()


class League(Base):
    """联赛信息表"""
    __tablename__ = "leagues"
    
    id = Column(String(20), primary_key=True)  # EPL, LA_LIGA等
    name = Column(String(100), nullable=False)  # Premier League
    country = Column(String(50), nullable=False)  # England
    season = Column(String(10), nullable=False)  # 2023-24
    active = Column(Boolean, default=True)
    priority = Column(Integer, default=1)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # 关联关系
    matches = relationship("Match", back_populates="league")


class Team(Base):
    """球队信息表"""
    __tablename__ = "teams"
    
    id = Column(String(20), primary_key=True)  # MC, ARS等
    name = Column(String(100), nullable=False)  # Manchester City
    short_name = Column(String(20), nullable=False)  # City
    country = Column(String(50))
    founded_year = Column(Integer)
    logo_url = Column(String(255))
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # 关联关系
    home_matches = relationship("Match", foreign_keys="Match.home_team_id", back_populates="home_team")
    away_matches = relationship("Match", foreign_keys="Match.away_team_id", back_populates="away_team")
    team_stats = relationship("TeamStats", back_populates="team")


class Match(Base):
    """比赛基础信息表"""
    __tablename__ = "matches"
    
    match_id = Column(String(50), primary_key=True)  # EPL_2024_MC_ARS_001
    match_date = Column(DateTime, nullable=False)
    league_id = Column(String(20), ForeignKey("leagues.id"), nullable=False)
    season = Column(String(10), nullable=False)
    home_team_id = Column(String(20), ForeignKey("teams.id"), nullable=False)
    away_team_id = Column(String(20), ForeignKey("teams.id"), nullable=False)
    match_status = Column(String(20), default='scheduled')  # scheduled, live, finished, cancelled
    venue = Column(String(100))
    referee = Column(String(50))
    round_number = Column(Integer)
    week_number = Column(Integer)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # 关联关系
    league = relationship("League", back_populates="matches")
    home_team = relationship("Team", foreign_keys=[home_team_id], back_populates="home_matches")
    away_team = relationship("Team", foreign_keys=[away_team_id], back_populates="away_matches")
    odds_data = relationship("OddsData", back_populates="match")
    match_features = relationship("MatchFeatures", back_populates="match", uselist=False)
    match_result = relationship("MatchResult", back_populates="match", uselist=False)
    
    # 索引
    __table_args__ = (
        Index('idx_match_date', 'match_date'),
        Index('idx_league_season', 'league_id', 'season'),
        Index('idx_teams', 'home_team_id', 'away_team_id'),
    )


class Bookmaker(Base):
    """博彩公司信息表"""
    __tablename__ = "bookmakers"
    
    id = Column(String(20), primary_key=True)  # bet365, williamhill等
    name = Column(String(100), nullable=False)  # Bet365
    base_url = Column(String(255))
    country = Column(String(50))
    active = Column(Boolean, default=True)
    priority = Column(Integer, default=1)
    reliability_score = Column(Numeric(3, 2), default=1.0)  # 可靠性评分
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # 关联关系
    odds_data = relationship("OddsData", back_populates="bookmaker")


class OddsData(Base):
    """赔率数据表"""
    __tablename__ = "odds_data"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    match_id = Column(String(50), ForeignKey("matches.match_id"), nullable=False)
    bookmaker_id = Column(String(20), ForeignKey("bookmakers.id"), nullable=False)
    market_type = Column(String(20), nullable=False)  # match_winner, total_goals, etc.
    odds_type = Column(String(20), nullable=False)   # home, draw, away, over, under
    odds_value = Column(Numeric(6, 3), nullable=False)
    implied_probability = Column(Numeric(5, 4))  # 隐含概率
    timestamp = Column(DateTime, nullable=False)
    is_closing = Column(Boolean, default=False)  # 是否为封盘赔率
    volume_indicator = Column(String(10))  # low, medium, high
    created_at = Column(DateTime, default=func.now())
    
    # 关联关系
    match = relationship("Match", back_populates="odds_data")
    bookmaker = relationship("Bookmaker", back_populates="odds_data")
    
    # 索引
    __table_args__ = (
        Index('idx_match_bookmaker', 'match_id', 'bookmaker_id'),
        Index('idx_market_type', 'market_type', 'odds_type'),
        Index('idx_timestamp', 'timestamp'),
    )


class TeamStats(Base):
    """球队统计表"""
    __tablename__ = "team_stats"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    team_id = Column(String(20), ForeignKey("teams.id"), nullable=False)
    season = Column(String(10), nullable=False)
    league_id = Column(String(20), ForeignKey("leagues.id"), nullable=False)
    
    # 基础统计
    matches_played = Column(Integer, default=0)
    wins = Column(Integer, default=0)
    draws = Column(Integer, default=0)
    losses = Column(Integer, default=0)
    goals_for = Column(Integer, default=0)
    goals_against = Column(Integer, default=0)
    
    # 主客场统计
    home_matches = Column(Integer, default=0)
    home_wins = Column(Integer, default=0)
    home_draws = Column(Integer, default=0)
    home_losses = Column(Integer, default=0)
    away_matches = Column(Integer, default=0)
    away_wins = Column(Integer, default=0)
    away_draws = Column(Integer, default=0)
    away_losses = Column(Integer, default=0)
    
    # 进阶统计
    clean_sheets = Column(Integer, default=0)
    failed_to_score = Column(Integer, default=0)
    avg_goals_for = Column(Numeric(4, 2))
    avg_goals_against = Column(Numeric(4, 2))
    
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # 关联关系
    team = relationship("Team", back_populates="team_stats")
    league = relationship("League")
    
    # 索引
    __table_args__ = (
        Index('idx_team_season', 'team_id', 'season'),
        Index('idx_team_league_season', 'league_id', 'season'),
    )


class MatchFeatures(Base):
    """AI特征数据表"""
    __tablename__ = "match_features"
    
    match_id = Column(String(50), ForeignKey("matches.match_id"), primary_key=True)
    
    # 球队状态特征
    home_team_form = Column(JSON)  # 最近5场比赛结果
    away_team_form = Column(JSON)
    home_team_rating = Column(Numeric(5, 2))  # ELO评分
    away_team_rating = Column(Numeric(5, 2))
    
    # 历史对战特征
    head_to_head = Column(JSON)  # 历史对战记录
    home_advantage = Column(Numeric(4, 2))  # 主场优势指数
    
    # 赔率特征
    odds_features = Column(JSON)  # 赔率统计和变化趋势
    market_consensus = Column(JSON)  # 市场一致性
    
    # 上下文特征
    contextual_features = Column(JSON)  # 天气、伤病、休息时间等
    injury_impact = Column(Numeric(3, 2))  # 伤病影响评分
    rest_days_home = Column(Integer)
    rest_days_away = Column(Integer)
    
    # 派生特征
    win_probability_home = Column(Numeric(5, 4))  # 主队胜率预测
    win_probability_draw = Column(Numeric(5, 4))  # 平局概率
    win_probability_away = Column(Numeric(5, 4))  # 客队胜率
    total_goals_expected = Column(Numeric(4, 2))  # 预期总进球数
    
    computed_at = Column(DateTime, default=func.now())
    
    # 关联关系
    match = relationship("Match", back_populates="match_features")


class MatchResult(Base):
    """比赛结果表"""
    __tablename__ = "match_results"
    
    match_id = Column(String(50), ForeignKey("matches.match_id"), primary_key=True)
    home_score = Column(Integer, nullable=False)
    away_score = Column(Integer, nullable=False)
    result = Column(String(10), nullable=False)  # home_win, draw, away_win
    total_goals = Column(Integer, nullable=False)
    both_teams_scored = Column(Boolean, nullable=False)
    
    # 半场结果
    home_score_ht = Column(Integer)  # 半场比分
    away_score_ht = Column(Integer)
    
    # 比赛统计
    possession_home = Column(Integer)  # 控球率
    possession_away = Column(Integer)
    shots_home = Column(Integer)  # 射门次数
    shots_away = Column(Integer)
    shots_on_target_home = Column(Integer)
    shots_on_target_away = Column(Integer)
    
    # 牌数统计
    yellow_cards_home = Column(Integer, default=0)
    yellow_cards_away = Column(Integer, default=0)
    red_cards_home = Column(Integer, default=0)
    red_cards_away = Column(Integer, default=0)
    
    confirmed_at = Column(DateTime, default=func.now())
    
    # 关联关系
    match = relationship("Match", back_populates="match_result")


class CrawlerLog(Base):
    """爬虫日志表"""
    __tablename__ = "crawler_logs"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(String(50))  # 任务ID
    site_name = Column(String(50), nullable=False)  # 网站名称
    target_url = Column(String(500))  # 目标URL
    status = Column(String(20), nullable=False)  # success, failed, retry
    response_code = Column(Integer)  # HTTP响应码
    response_time = Column(Numeric(6, 3))  # 响应时间(秒)
    items_scraped = Column(Integer, default=0)  # 抓取条目数
    error_message = Column(Text)  # 错误信息
    user_agent = Column(String(255))  # 使用的User-Agent
    proxy_used = Column(String(100))  # 使用的代理
    created_at = Column(DateTime, default=func.now())
    
    # 索引
    __table_args__ = (
        Index('idx_site_status', 'site_name', 'status'),
        Index('idx_created_at', 'created_at'),
        Index('idx_task_id', 'task_id'),
    )


# 数据库初始化函数
def create_tables(engine):
    """创建所有数据表"""
    Base.metadata.create_all(bind=engine)


def drop_tables(engine):
    """删除所有数据表"""
    Base.metadata.drop_all(bind=engine) 