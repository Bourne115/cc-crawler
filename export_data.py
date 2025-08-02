#!/usr/bin/env python3
"""
导出爬取数据到项目根目录
"""
import sys
import os
import json
import pandas as pd
from datetime import datetime
from sqlalchemy import create_engine, text

# 添加项目路径
sys.path.append('.')

from core.config.settings import get_settings
from core.database.connection import get_db_session

def export_all_data():
    """导出所有爬取的数据"""
    settings = get_settings()
    engine = create_engine(settings.database.url)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    print("🚀 开始导出爬取数据...")
    
    # 1. 导出爬虫日志
    print("📋 导出爬虫日志...")
    crawler_logs_query = """
    SELECT 
        id, task_id, site_name, target_url, status,
        response_code, response_time, items_scraped,
        error_message, user_agent, proxy_used, created_at
    FROM crawler_logs 
    ORDER BY created_at DESC
    """
    crawler_logs_df = pd.read_sql(crawler_logs_query, engine)
    crawler_logs_file = f"crawler_logs_{timestamp}.csv"
    crawler_logs_df.to_csv(crawler_logs_file, index=False, encoding='utf-8')
    print(f"✅ 爬虫日志已导出到: {crawler_logs_file} ({len(crawler_logs_df)} 条记录)")
    
    # 2. 导出比赛数据
    print("⚽ 导出比赛数据...")
    matches_query = """
    SELECT 
        m.id, m.external_id, m.match_date, m.status,
        m.home_score, m.away_score, m.season, m.round, m.venue,
        ht.name as home_team, ht.code as home_team_code,
        at.name as away_team, at.code as away_team_code,
        l.name as league_name, l.external_id as league_id,
        m.created_at, m.updated_at
    FROM matches m
    LEFT JOIN teams ht ON m.home_team_id = ht.id
    LEFT JOIN teams at ON m.away_team_id = at.id
    LEFT JOIN leagues l ON m.league_id = l.id
    ORDER BY m.match_date DESC
    """
    matches_df = pd.read_sql(matches_query, engine)
    matches_file = f"matches_data_{timestamp}.csv"
    matches_df.to_csv(matches_file, index=False, encoding='utf-8')
    print(f"✅ 比赛数据已导出到: {matches_file} ({len(matches_df)} 场比赛)")
    
    # 3. 导出赔率数据
    print("💰 导出赔率数据...")
    odds_query = """
    SELECT 
        o.id, o.match_id, o.market_type, o.odds_type,
        o.home_odds, o.draw_odds, o.away_odds,
        o.handicap_line, o.over_under_line, o.odds_format,
        o.timestamp, o.created_at,
        b.name as bookmaker_name, b.code as bookmaker_code,
        m.external_id as match_external_id
    FROM odds_data o
    LEFT JOIN bookmakers b ON o.bookmaker_id = b.id
    LEFT JOIN matches m ON o.match_id = m.id
    ORDER BY o.timestamp DESC
    LIMIT 10000
    """
    odds_df = pd.read_sql(odds_query, engine)
    odds_file = f"odds_data_{timestamp}.csv"
    odds_df.to_csv(odds_file, index=False, encoding='utf-8')
    print(f"✅ 赔率数据已导出到: {odds_file} ({len(odds_df)} 条记录)")
    
    # 4. 导出球队数据
    print("🏆 导出球队数据...")
    teams_query = """
    SELECT 
        id, name, code, country, city, founded_year,
        stadium, capacity, manager, website,
        created_at, updated_at
    FROM teams
    ORDER BY name
    """
    teams_df = pd.read_sql(teams_query, engine)
    teams_file = f"teams_data_{timestamp}.csv"
    teams_df.to_csv(teams_file, index=False, encoding='utf-8')
    print(f"✅ 球队数据已导出到: {teams_file} ({len(teams_df)} 支球队)")
    
    # 5. 导出特征数据（用于AI）
    print("🧠 导出AI特征数据...")
    features_query = """
    SELECT 
        mf.match_id,
        mf.home_team_form, mf.away_team_form,
        mf.home_team_rating, mf.away_team_rating,
        mf.head_to_head, mf.home_advantage,
        mf.odds_features, mf.market_consensus,
        mf.contextual_features, mf.injury_impact,
        mf.rest_days_home, mf.rest_days_away,
        mf.win_probability_home, mf.win_probability_draw, mf.win_probability_away,
        mf.total_goals_expected, mf.computed_at,
        m.external_id as match_external_id,
        m.match_date, m.status
    FROM match_features mf
    LEFT JOIN matches m ON mf.match_id = m.id
    ORDER BY mf.computed_at DESC
    """
    features_df = pd.read_sql(features_query, engine)
    features_file = f"match_features_{timestamp}.csv"
    features_df.to_csv(features_file, index=False, encoding='utf-8')
    print(f"✅ AI特征数据已导出到: {features_file} ({len(features_df)} 条记录)")
    
    # 6. 创建数据摘要
    print("📊 创建数据摘要...")
    summary = {
        "export_time": datetime.now().isoformat(),
        "data_files": {
            "crawler_logs": {
                "filename": crawler_logs_file,
                "records": len(crawler_logs_df),
                "latest_crawl": str(crawler_logs_df['created_at'].max()) if len(crawler_logs_df) > 0 else None
            },
            "matches": {
                "filename": matches_file,
                "records": len(matches_df),
                "latest_match": str(matches_df['match_date'].max()) if len(matches_df) > 0 else None
            },
            "odds": {
                "filename": odds_file,
                "records": len(odds_df),
                "latest_odds": str(odds_df['timestamp'].max()) if len(odds_df) > 0 else None
            },
            "teams": {
                "filename": teams_file,
                "records": len(teams_df)
            },
            "features": {
                "filename": features_file,
                "records": len(features_df),
                "latest_computation": str(features_df['computed_at'].max()) if len(features_df) > 0 else None
            }
        },
        "crawlers_summary": crawler_logs_df.groupby('site_name').agg({
            'id': 'count',
            'items_scraped': 'sum',
            'created_at': 'max'
        }).rename(columns={
            'id': 'total_crawls',
            'items_scraped': 'total_items',
            'created_at': 'latest_crawl'
        }).to_dict() if len(crawler_logs_df) > 0 else {}
    }
    
    summary_file = f"data_export_summary_{timestamp}.json"
    with open(summary_file, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, default=str)
    print(f"✅ 数据摘要已导出到: {summary_file}")
    
    print("\n🎉 所有数据导出完成！")
    print(f"\n📁 导出的文件列表：")
    print(f"  1. {crawler_logs_file} - 爬虫日志")
    print(f"  2. {matches_file} - 比赛数据")
    print(f"  3. {odds_file} - 赔率数据")
    print(f"  4. {teams_file} - 球队数据")
    print(f"  5. {features_file} - AI特征数据")
    print(f"  6. {summary_file} - 数据摘要")
    
    # 导出雷速体育专项数据
    print("\n⚡ 导出雷速体育数据...")
    leisu_query = """
    SELECT 
        task_id, target_url, status, response_code,
        response_time, items_scraped, created_at
    FROM crawler_logs 
    WHERE site_name = 'leisu'
    ORDER BY created_at DESC
    """
    leisu_df = pd.read_sql(leisu_query, engine)
    if len(leisu_df) > 0:
        leisu_file = f"leisu_data_{timestamp}.csv"
        leisu_df.to_csv(leisu_file, index=False, encoding='utf-8')
        print(f"✅ 雷速体育数据已导出到: {leisu_file} ({len(leisu_df)} 条记录)")
    else:
        print("⚠️ 暂无雷速体育的爬取数据")

if __name__ == "__main__":
    try:
        export_all_data()
    except Exception as e:
        print(f"❌ 导出失败: {str(e)}")
        import traceback
        traceback.print_exc() 