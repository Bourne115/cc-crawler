"""
William Hill 竞彩数据爬虫
实现William Hill网站的具体数据采集逻辑
"""

import re
import json
import pandas as pd
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

from core.crawlers.base_crawler import BaseCrawler, RetryMixin
from core.monitoring.logger import log_performance
from core.utils.retry_handler import CrawlerRetryHandler
from core.utils.data_processor import data_pipeline


class WilliamHillCrawler(BaseCrawler, RetryMixin):
    """William Hill爬虫实现"""
    
    def __init__(self, site_config: Dict[str, Any]):
        super().__init__("williamhill", site_config)
        
        # William Hill特定配置
        self.football_url = urljoin(self.base_url, self.site_config["endpoints"]["football"])
        self.odds_api_url = urljoin(self.base_url, self.site_config["endpoints"]["odds_api"])
        
        # 重试处理器
        self.retry_handler = CrawlerRetryHandler("williamhill")
        
        # William Hill特定的选择器
        self.selectors = {
            "match_container": ".sp-o-market__table-row, .event-table__row",
            "match_teams": ".sp-o-market__title, .event-table__event-name",
            "match_time": ".sp-o-market__start-time, .event-table__start-time",
            "odds_buttons": ".sp-o-market__btn, .event-table__btn",
            "live_indicator": ".sp-o-market__live-indicator",
            "market_groups": ".sp-o-market__container"
        }
    
    def get_matches(self, league_id: str) -> List[Dict[str, Any]]:
        """获取指定联赛的比赛列表"""
        matches = []
        
        try:
            with log_performance("williamhill_get_matches", league=league_id):
                # 构建联赛页面URL
                league_url = self._build_league_url(league_id)
                
                def fetch_page():
                    """内部函数用于重试"""
                    return self.selenium_get(
                        league_url,
                        wait_element=self.selectors["match_container"],
                        timeout=20
                    )
                
                # 使用重试机制获取页面
                html_content = self.retry_handler.execute_with_retry(
                    fetch_page,
                    task_name=f"williamhill_fetch_{league_id}",
                    on_retry=self.retry_handler.create_crawler_retry_callback(
                        f"williamhill_{league_id}", league_url
                    )
                )
                
                if not html_content:
                    self.logger.error(f"无法获取William Hill联赛页面: {league_url}")
                    return matches
                
                # 解析比赛数据
                soup = self.parse_html(html_content)
                matches = self._parse_matches_from_page(soup, league_id)
                
                # 数据质量检查和标准化
                processed_matches = []
                for match in matches:
                    standardized_match, quality_report = data_pipeline.process_single_match(match)
                    if standardized_match:
                        processed_matches.append(standardized_match)
                
                self.logger.info(f"William Hill {league_id}: 原始 {len(matches)} -> 处理后 {len(processed_matches)} 场比赛")
                
        except Exception as e:
            self.logger.error(f"William Hill获取比赛列表失败 - 联赛: {league_id}, 错误: {str(e)}")
        
        return processed_matches
    
    def _build_league_url(self, league_id: str) -> str:
        """构建联赛页面URL"""
        # William Hill的联赛URL映射
        league_url_mapping = {
            "EPL": "/betting/en-gb/football/england/premier-league",
            "LA_LIGA": "/betting/en-gb/football/spain/primera-division",
            "BUNDESLIGA": "/betting/en-gb/football/germany/bundesliga",
            "SERIE_A": "/betting/en-gb/football/italy/serie-a",
            "LIGUE_1": "/betting/en-gb/football/france/ligue-1",
            "UCL": "/betting/en-gb/football/champions-league"
        }
        
        league_path = league_url_mapping.get(league_id, f"/betting/en-gb/football/{league_id.lower()}")
        return urljoin(self.base_url, league_path)
    
    def _parse_matches_from_page(self, soup, league_id: str) -> List[Dict[str, Any]]:
        """从页面解析比赛数据"""
        matches = []
        
        # 查找比赛容器
        match_containers = soup.select(self.selectors["match_container"])
        
        for container in match_containers:
            try:
                match_data = self._extract_match_info(container, league_id)
                if match_data:
                    matches.append(match_data)
            except Exception as e:
                self.logger.warning(f"William Hill解析单场比赛失败: {str(e)}")
        
        return matches
    
    def _extract_match_info(self, match_container, league_id: str) -> Optional[Dict[str, Any]]:
        """从比赛容器提取比赛信息"""
        try:
            # 提取球队信息
            teams_info = self._extract_teams_info(match_container)
            if not teams_info:
                return None
            
            home_team, away_team = teams_info
            
            # 提取比赛时间
            match_time = self._extract_match_time(match_container)
            
            # 提取赔率数据
            odds_data = self._extract_odds_data(match_container)
            
            # 检查是否为实时比赛
            is_live = self._is_live_match(match_container)
            
            # 构建比赛数据
            match_info = {
                "league_id": league_id,
                "home_team": home_team,
                "away_team": away_team,
                "match_date": match_time.isoformat() if match_time else None,
                "odds": odds_data,
                "is_live": is_live,
                "source": self.site_name,
                "extracted_at": datetime.now(timezone.utc).isoformat()
            }
            
            return match_info
            
        except Exception as e:
            self.logger.error(f"William Hill提取比赛信息失败: {str(e)}")
            return None
    
    def _extract_teams_info(self, container) -> Optional[Tuple[str, str]]:
        """提取球队信息"""
        # William Hill的球队信息通常在标题中，格式如 "Team A v Team B"
        title_element = container.select_one(self.selectors["match_teams"])
        if not title_element:
            return None
        
        title_text = self.clean_text(title_element.get_text())
        
        # 尝试多种分隔符
        separators = [' v ', ' vs ', ' - ', ' : ']
        
        for sep in separators:
            if sep in title_text:
                teams = title_text.split(sep)
                if len(teams) == 2:
                    home_team = self.clean_text(teams[0])
                    away_team = self.clean_text(teams[1])
                    return home_team, away_team
        
        return None
    
    def _extract_match_time(self, container) -> Optional[datetime]:
        """提取比赛时间"""
        time_element = container.select_one(self.selectors["match_time"])
        if not time_element:
            return None
        
        time_text = self.clean_text(time_element.get_text())
        
        # William Hill时间格式处理
        return self._parse_williamhill_time(time_text)
    
    def _parse_williamhill_time(self, time_text: str) -> Optional[datetime]:
        """解析William Hill的时间格式"""
        try:
            # 处理相对时间格式
            now = datetime.now(timezone.utc)
            
            if "today" in time_text.lower():
                # 今天的比赛，提取时间
                time_match = re.search(r'(\d{1,2}):(\d{2})', time_text)
                if time_match:
                    hour, minute = int(time_match.group(1)), int(time_match.group(2))
                    return now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            
            elif "tomorrow" in time_text.lower():
                # 明天的比赛
                time_match = re.search(r'(\d{1,2}):(\d{2})', time_text)
                if time_match:
                    hour, minute = int(time_match.group(1)), int(time_match.group(2))
                    tomorrow = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                    return tomorrow + pd.Timedelta(days=1)
            
            elif re.match(r'\d{1,2}/\d{1,2}', time_text):
                # 日期格式 DD/MM 或 MM/DD
                date_time_match = re.search(r'(\d{1,2})/(\d{1,2}).*?(\d{1,2}):(\d{2})', time_text)
                if date_time_match:
                    day, month, hour, minute = map(int, date_time_match.groups())
                    year = now.year
                    
                    # 假设是DD/MM格式
                    try:
                        return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)
                    except ValueError:
                        # 如果失败，尝试MM/DD格式
                        try:
                            return datetime(year, day, month, hour, minute, tzinfo=timezone.utc)
                        except ValueError:
                            pass
            
            return None
            
        except Exception as e:
            self.logger.debug(f"解析William Hill时间失败: {time_text}, 错误: {str(e)}")
            return None
    
    def _extract_odds_data(self, container) -> Dict[str, Any]:
        """提取赔率数据"""
        odds_data = {}
        
        try:
            # 查找赔率按钮
            odds_buttons = container.select(self.selectors["odds_buttons"])
            
            if len(odds_buttons) >= 3:
                # 假设前三个是胜平负赔率
                home_odds = self.extract_odds_value(odds_buttons[0].get_text())
                draw_odds = self.extract_odds_value(odds_buttons[1].get_text())
                away_odds = self.extract_odds_value(odds_buttons[2].get_text())
                
                if all([home_odds, draw_odds, away_odds]):
                    odds_data["match_winner"] = {
                        "home": home_odds,
                        "draw": draw_odds,
                        "away": away_odds
                    }
            
            # 查找其他市场（大小球、双方进球等）
            self._extract_additional_markets(container, odds_data)
            
        except Exception as e:
            self.logger.warning(f"William Hill提取赔率失败: {str(e)}")
        
        return odds_data
    
    def _extract_additional_markets(self, container, odds_data: Dict[str, Any]):
        """提取其他赔率市场"""
        try:
            # 查找市场组
            market_groups = container.select(self.selectors["market_groups"])
            
            for group in market_groups:
                market_title = group.select_one(".market-title, .sp-o-market__header")
                if not market_title:
                    continue
                
                title_text = self.clean_text(market_title.get_text()).lower()
                
                # 识别大小球市场
                if "total goals" in title_text or "over/under" in title_text:
                    over_under_odds = self._parse_over_under_market(group)
                    if over_under_odds:
                        odds_data["total_goals"] = over_under_odds
                
                # 识别双方进球市场
                elif "both teams to score" in title_text or "btts" in title_text:
                    btts_odds = self._parse_btts_market(group)
                    if btts_odds:
                        odds_data["both_teams_score"] = btts_odds
        
        except Exception as e:
            self.logger.debug(f"提取额外市场失败: {str(e)}")
    
    def _parse_over_under_market(self, market_group) -> Optional[Dict[str, float]]:
        """解析大小球市场"""
        try:
            buttons = market_group.select(".sp-o-market__btn, .market-btn")
            
            over_odds = None
            under_odds = None
            
            for button in buttons:
                text = self.clean_text(button.get_text()).lower()
                odds_value = self.extract_odds_value(button.get_text())
                
                if odds_value:
                    if "over" in text and "2.5" in text:
                        over_odds = odds_value
                    elif "under" in text and "2.5" in text:
                        under_odds = odds_value
            
            if over_odds and under_odds:
                return {
                    "over_2_5": over_odds,
                    "under_2_5": under_odds
                }
            
            return None
            
        except Exception:
            return None
    
    def _parse_btts_market(self, market_group) -> Optional[Dict[str, float]]:
        """解析双方进球市场"""
        try:
            buttons = market_group.select(".sp-o-market__btn, .market-btn")
            
            yes_odds = None
            no_odds = None
            
            for button in buttons:
                text = self.clean_text(button.get_text()).lower()
                odds_value = self.extract_odds_value(button.get_text())
                
                if odds_value:
                    if "yes" in text:
                        yes_odds = odds_value
                    elif "no" in text:
                        no_odds = odds_value
            
            if yes_odds and no_odds:
                return {
                    "yes": yes_odds,
                    "no": no_odds
                }
            
            return None
            
        except Exception:
            return None
    
    def _is_live_match(self, container) -> bool:
        """检查是否为实时比赛"""
        live_indicator = container.select_one(self.selectors["live_indicator"])
        return live_indicator is not None
    
    def get_odds(self, match_id: str) -> Dict[str, Any]:
        """获取指定比赛的详细赔率"""
        odds_data = {}
        
        try:
            with log_performance("williamhill_get_detailed_odds", match_id=match_id):
                # William Hill的详细赔率页面URL构建逻辑
                match_url = self._build_match_url(match_id)
                
                html_content = self.selenium_get(
                    match_url,
                    wait_element=".sp-o-market, .market-group",
                    timeout=15
                )
                
                if html_content:
                    soup = self.parse_html(html_content)
                    odds_data = self._parse_detailed_odds(soup)
                    odds_data["extracted_at"] = datetime.now(timezone.utc).isoformat()
                    odds_data["source"] = self.site_name
                
        except Exception as e:
            self.logger.error(f"William Hill获取详细赔率失败 - 比赛ID: {match_id}, 错误: {str(e)}")
        
        return odds_data
    
    def _build_match_url(self, match_id: str) -> str:
        """构建比赛详情页URL"""
        # 这里需要根据William Hill的URL结构实现
        # 通常包含比赛ID或球队名称
        return f"{self.base_url}/betting/event/{match_id}"
    
    def _parse_detailed_odds(self, soup) -> Dict[str, Any]:
        """解析详细赔率数据"""
        detailed_odds = {}
        
        try:
            # 查找所有市场组
            market_sections = soup.select(".sp-o-market, .market-group")
            
            for section in market_sections:
                market_title = section.select_one(".market-title, .sp-o-market__header")
                if not market_title:
                    continue
                
                title_text = self.clean_text(market_title.get_text()).lower()
                
                # 根据市场标题解析不同类型的赔率
                if "match result" in title_text or "1x2" in title_text:
                    match_odds = self._parse_match_result_section(section)
                    if match_odds:
                        detailed_odds["match_winner"] = match_odds
                
                elif "total goals" in title_text:
                    goals_odds = self._parse_total_goals_section(section)
                    if goals_odds:
                        detailed_odds["total_goals"] = goals_odds
                
                elif "both teams to score" in title_text:
                    btts_odds = self._parse_btts_section(section)
                    if btts_odds:
                        detailed_odds["both_teams_score"] = btts_odds
        
        except Exception as e:
            self.logger.error(f"解析William Hill详细赔率失败: {str(e)}")
        
        return detailed_odds
    
    def _parse_match_result_section(self, section) -> Optional[Dict[str, float]]:
        """解析胜平负市场"""
        try:
            buttons = section.select(".sp-o-market__btn")
            if len(buttons) >= 3:
                home_odds = self.extract_odds_value(buttons[0].get_text())
                draw_odds = self.extract_odds_value(buttons[1].get_text())
                away_odds = self.extract_odds_value(buttons[2].get_text())
                
                if all([home_odds, draw_odds, away_odds]):
                    return {
                        "home": home_odds,
                        "draw": draw_odds,
                        "away": away_odds
                    }
            
            return None
            
        except Exception:
            return None
    
    def _parse_total_goals_section(self, section) -> Dict[str, float]:
        """解析总进球市场"""
        goals_odds = {}
        
        try:
            buttons = section.select(".sp-o-market__btn")
            
            for button in buttons:
                button_text = self.clean_text(button.get_text())
                odds_value = self.extract_odds_value(button_text)
                
                if odds_value:
                    if "over 2.5" in button_text.lower():
                        goals_odds["over_2_5"] = odds_value
                    elif "under 2.5" in button_text.lower():
                        goals_odds["under_2_5"] = odds_value
                    elif "over 1.5" in button_text.lower():
                        goals_odds["over_1_5"] = odds_value
                    elif "under 1.5" in button_text.lower():
                        goals_odds["under_1_5"] = odds_value
        
        except Exception:
            pass
        
        return goals_odds
    
    def _parse_btts_section(self, section) -> Optional[Dict[str, float]]:
        """解析双方进球市场"""
        try:
            buttons = section.select(".sp-o-market__btn")
            
            yes_odds = None
            no_odds = None
            
            for button in buttons:
                button_text = self.clean_text(button.get_text()).lower()
                odds_value = self.extract_odds_value(button.get_text())
                
                if odds_value:
                    if "yes" in button_text:
                        yes_odds = odds_value
                    elif "no" in button_text:
                        no_odds = odds_value
            
            if yes_odds and no_odds:
                return {
                    "yes": yes_odds,
                    "no": no_odds
                }
            
            return None
            
        except Exception:
            return None
    
    def get_live_scores(self) -> List[Dict[str, Any]]:
        """获取实时比分"""
        live_scores = []
        
        try:
            with log_performance("williamhill_get_live_scores"):
                live_url = urljoin(self.base_url, "/betting/en-gb/football/live")
                
                html_content = self.selenium_get(
                    live_url,
                    wait_element=".live-event, .in-play-event",
                    timeout=10
                )
                
                if html_content:
                    soup = self.parse_html(html_content)
                    live_scores = self._parse_live_scores(soup)
                
        except Exception as e:
            self.logger.error(f"William Hill获取实时比分失败: {str(e)}")
        
        return live_scores
    
    def _parse_live_scores(self, soup) -> List[Dict[str, Any]]:
        """解析实时比分数据"""
        scores = []
        
        try:
            live_matches = soup.select(".live-event, .in-play-event")
            
            for match in live_matches:
                score_data = {
                    "match_id": "",
                    "home_team": "",
                    "away_team": "",
                    "home_score": 0,
                    "away_score": 0,
                    "match_time": "",
                    "status": "live",
                    "source": self.site_name,
                    "extracted_at": datetime.now(timezone.utc).isoformat()
                }
                
                # 提取球队名称和比分
                teams_element = match.select_one(".event-name, .match-teams")
                if teams_element:
                    teams_text = self.clean_text(teams_element.get_text())
                    # 解析球队名称和比分...
                
                scores.append(score_data)
        
        except Exception as e:
            self.logger.warning(f"解析William Hill实时比分失败: {str(e)}")
        
        return scores 