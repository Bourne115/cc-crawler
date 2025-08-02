"""
数据清洗和标准化管道
专门为AI模型优化数据格式和质量
"""

import re
import json
import hashlib
from typing import Dict, List, Any, Optional, Union, Tuple
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import pandas as pd
from dataclasses import dataclass, asdict
from enum import Enum

from core.monitoring.logger import get_logger, log_performance
from core.config.settings import get_settings

logger = get_logger()
settings = get_settings()


class DataQualityLevel(Enum):
    """数据质量等级"""
    HIGH = "high"        # 完整且准确的数据
    MEDIUM = "medium"    # 可用但有轻微缺失的数据
    LOW = "low"         # 数据质量较差但可补救
    INVALID = "invalid"  # 无效数据，应丢弃


@dataclass
class DataQualityReport:
    """数据质量报告"""
    quality_level: DataQualityLevel
    completeness_score: float  # 完整性评分 0-1
    accuracy_score: float      # 准确性评分 0-1
    consistency_score: float   # 一致性评分 0-1
    issues: List[str]          # 发现的问题
    suggested_actions: List[str]  # 建议的修复操作
    
    @property
    def overall_score(self) -> float:
        """总体质量评分"""
        return (self.completeness_score + self.accuracy_score + self.consistency_score) / 3


class MatchDataValidator:
    """比赛数据验证器"""
    
    def __init__(self):
        self.logger = get_logger()
        
        # 验证规则
        self.team_name_patterns = [
            r'^[A-Za-z\s\.\-\']{2,50}$',  # 基本球队名称格式
            r'^[\w\s\.\-\']{2,50}$',      # 包含数字的球队名称
        ]
        
        self.league_mappings = {
            "premier league": "EPL",
            "la liga": "LA_LIGA", 
            "bundesliga": "BUNDESLIGA",
            "serie a": "SERIE_A",
            "ligue 1": "LIGUE_1",
            "champions league": "UCL",
            "europa league": "UEL"
        }
    
    def validate_team_name(self, team_name: str) -> Tuple[bool, str]:
        """验证球队名称"""
        if not team_name or len(team_name.strip()) < 2:
            return False, "球队名称为空或过短"
        
        cleaned_name = team_name.strip()
        
        # 检查格式
        for pattern in self.team_name_patterns:
            if re.match(pattern, cleaned_name):
                return True, cleaned_name
        
        return False, f"球队名称格式不符合规范: {team_name}"
    
    def validate_match_date(self, date_str: str) -> Tuple[bool, Optional[datetime]]:
        """验证比赛日期"""
        if not date_str:
            return False, None
        
        # 支持多种日期格式
        date_formats = [
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%SZ", 
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
            "%d/%m/%Y %H:%M",
            "%d/%m/%Y"
        ]
        
        for fmt in date_formats:
            try:
                if fmt.endswith('Z'):
                    # 处理UTC格式
                    parsed_date = datetime.strptime(date_str.replace('Z', '+00:00'), fmt.replace('Z', '%z'))
                else:
                    parsed_date = datetime.strptime(date_str, fmt)
                    if parsed_date.tzinfo is None:
                        parsed_date = parsed_date.replace(tzinfo=timezone.utc)
                
                # 验证日期合理性（不超过未来1年，不早于过去5年）
                now = datetime.now(timezone.utc)
                if parsed_date > now + pd.Timedelta(days=365):
                    return False, None
                if parsed_date < now - pd.Timedelta(days=1825):
                    return False, None
                
                return True, parsed_date
            
            except (ValueError, TypeError):
                continue
        
        return False, None
    
    def validate_league_id(self, league_input: str) -> Tuple[bool, str]:
        """验证并标准化联赛ID"""
        if not league_input:
            return False, ""
        
        league_lower = league_input.lower().strip()
        
        # 直接匹配标准ID
        if league_input.upper() in self.league_mappings.values():
            return True, league_input.upper()
        
        # 模糊匹配联赛名称
        for name, league_id in self.league_mappings.items():
            if name in league_lower or league_lower in name:
                return True, league_id
        
        return False, league_input


class OddsDataValidator:
    """赔率数据验证器"""
    
    def __init__(self):
        self.logger = get_logger()
    
    def validate_odds_value(self, odds_value: Union[str, float, int]) -> Tuple[bool, Optional[float]]:
        """验证赔率值"""
        if odds_value is None:
            return False, None
        
        try:
            # 转换为浮点数
            if isinstance(odds_value, str):
                # 清理字符串
                cleaned = re.sub(r'[^\d\.]', '', str(odds_value))
                if not cleaned:
                    return False, None
                odds_float = float(cleaned)
            else:
                odds_float = float(odds_value)
            
            # 验证赔率范围 (通常在1.01到1000之间)
            if not (1.01 <= odds_float <= 1000.0):
                return False, None
            
            # 保留3位小数
            return True, round(odds_float, 3)
        
        except (ValueError, TypeError, InvalidOperation):
            return False, None
    
    def validate_market_odds(self, market_data: Dict[str, Any]) -> Tuple[bool, Dict[str, float], List[str]]:
        """验证市场赔率数据"""
        issues = []
        validated_odds = {}
        
        required_keys = {
            "match_winner": ["home", "draw", "away"],
            "total_goals": ["over_2_5", "under_2_5"],
            "both_teams_score": ["yes", "no"]
        }
        
        for market_type, expected_keys in required_keys.items():
            if market_type not in market_data:
                continue
            
            market_odds = market_data[market_type]
            if not isinstance(market_odds, dict):
                issues.append(f"{market_type} 数据格式错误")
                continue
            
            validated_market = {}
            for key in expected_keys:
                if key in market_odds:
                    is_valid, odds_value = self.validate_odds_value(market_odds[key])
                    if is_valid:
                        validated_market[key] = odds_value
                    else:
                        issues.append(f"{market_type}.{key} 赔率值无效: {market_odds[key]}")
            
            if validated_market:
                validated_odds[market_type] = validated_market
                
                # 验证赔率逻辑一致性
                if market_type == "match_winner" and len(validated_market) == 3:
                    self._validate_match_winner_consistency(validated_market, issues)
        
        is_valid = len(validated_odds) > 0 and len(issues) == 0
        return is_valid, validated_odds, issues
    
    def _validate_match_winner_consistency(self, odds: Dict[str, float], issues: List[str]):
        """验证胜平负赔率的逻辑一致性"""
        try:
            home, draw, away = odds["home"], odds["draw"], odds["away"]
            
            # 计算隐含概率总和
            prob_sum = (1/home + 1/draw + 1/away)
            
            # 正常情况下应该在1.05-1.15之间（包含博彩公司利润）
            if not (1.0 <= prob_sum <= 1.2):
                issues.append(f"胜平负赔率概率总和异常: {prob_sum:.3f}")
            
            # 检查是否有明显的套利机会（可能是数据错误）
            if prob_sum < 0.98:
                issues.append("赔率存在套利机会，可能是数据错误")
        
        except (KeyError, ZeroDivisionError):
            issues.append("胜平负赔率计算错误")


class DataStandardizer:
    """数据标准化器"""
    
    def __init__(self):
        self.logger = get_logger()
        self.match_validator = MatchDataValidator()
        self.odds_validator = OddsDataValidator()
    
    def standardize_match_data(self, raw_data: Dict[str, Any]) -> Tuple[Dict[str, Any], DataQualityReport]:
        """标准化比赛数据"""
        issues = []
        suggested_actions = []
        standardized_data = {}
        
        # 验证和标准化必需字段
        completeness_score = 0.0
        accuracy_score = 0.0
        
        # 1. 球队名称
        home_team = raw_data.get("home_team", "")
        away_team = raw_data.get("away_team", "")
        
        home_valid, home_cleaned = self.match_validator.validate_team_name(home_team)
        away_valid, away_cleaned = self.match_validator.validate_team_name(away_team)
        
        if home_valid and away_valid:
            standardized_data["home_team"] = home_cleaned
            standardized_data["away_team"] = away_cleaned
            completeness_score += 0.3
            accuracy_score += 0.3
        else:
            if not home_valid:
                issues.append(f"主队名称无效: {home_team}")
            if not away_valid:
                issues.append(f"客队名称无效: {away_team}")
        
        # 2. 比赛日期
        match_date = raw_data.get("match_date")
        date_valid, parsed_date = self.match_validator.validate_match_date(match_date)
        
        if date_valid and parsed_date:
            standardized_data["match_date"] = parsed_date.isoformat()
            completeness_score += 0.2
            accuracy_score += 0.2
        else:
            issues.append(f"比赛日期无效: {match_date}")
            suggested_actions.append("检查日期格式或数据源")
        
        # 3. 联赛信息
        league_input = raw_data.get("league_id", "") or raw_data.get("league", {}).get("id", "")
        league_valid, league_id = self.match_validator.validate_league_id(league_input)
        
        if league_valid:
            standardized_data["league_id"] = league_id
            completeness_score += 0.2
            accuracy_score += 0.2
        else:
            issues.append(f"联赛ID无效: {league_input}")
        
        # 4. 生成标准化的比赛ID
        if home_valid and away_valid and date_valid:
            match_id = self._generate_match_id(home_cleaned, away_cleaned, parsed_date, league_id)
            standardized_data["match_id"] = match_id
            completeness_score += 0.1
        
        # 5. 赔率数据
        odds_data = raw_data.get("odds", {})
        if odds_data:
            odds_valid, standardized_odds, odds_issues = self.odds_validator.validate_market_odds(odds_data)
            if odds_valid:
                standardized_data["odds"] = standardized_odds
                completeness_score += 0.2
                accuracy_score += 0.3
                
                # 计算隐含概率
                self._add_implied_probabilities(standardized_data)
            else:
                issues.extend(odds_issues)
                suggested_actions.append("检查赔率数据源质量")
        
        # 6. 添加元数据
        standardized_data.update({
            "source": raw_data.get("source", "unknown"),
            "extracted_at": raw_data.get("extracted_at", datetime.now(timezone.utc).isoformat()),
            "processed_at": datetime.now(timezone.utc).isoformat(),
            "data_version": "1.0"
        })
        
        # 计算一致性评分
        consistency_score = self._calculate_consistency_score(standardized_data, raw_data)
        
        # 确定质量等级
        overall_score = (completeness_score + accuracy_score + consistency_score) / 3
        
        if overall_score >= 0.9 and len(issues) == 0:
            quality_level = DataQualityLevel.HIGH
        elif overall_score >= 0.7 and len(issues) <= 2:
            quality_level = DataQualityLevel.MEDIUM
        elif overall_score >= 0.5:
            quality_level = DataQualityLevel.LOW
        else:
            quality_level = DataQualityLevel.INVALID
        
        quality_report = DataQualityReport(
            quality_level=quality_level,
            completeness_score=completeness_score,
            accuracy_score=accuracy_score,
            consistency_score=consistency_score,
            issues=issues,
            suggested_actions=suggested_actions
        )
        
        return standardized_data, quality_report
    
    def _generate_match_id(self, home_team: str, away_team: str, match_date: datetime, league_id: str) -> str:
        """生成标准化的比赛ID"""
        # 生成简短的球队标识
        home_code = self._team_to_code(home_team)
        away_code = self._team_to_code(away_team)
        
        # 日期格式
        date_str = match_date.strftime("%Y%m%d")
        
        # 组合ID
        match_id = f"{league_id}_{date_str}_{home_code}_{away_code}"
        
        # 如果ID过长，使用哈希
        if len(match_id) > 50:
            content = f"{league_id}_{home_team}_{away_team}_{date_str}"
            hash_suffix = hashlib.md5(content.encode()).hexdigest()[:8]
            match_id = f"{league_id}_{date_str}_{hash_suffix}"
        
        return match_id
    
    def _team_to_code(self, team_name: str) -> str:
        """将球队名称转换为简短代码"""
        # 去除常见词汇
        stop_words = ['fc', 'united', 'city', 'club', 'athletic', 'real', 'cf']
        words = team_name.lower().split()
        words = [w for w in words if w not in stop_words]
        
        if len(words) >= 2:
            return ''.join(word[:2].upper() for word in words[:2])
        elif len(words) == 1:
            return words[0][:4].upper()
        else:
            return team_name[:3].upper()
    
    def _add_implied_probabilities(self, data: Dict[str, Any]):
        """添加隐含概率计算"""
        odds = data.get("odds", {})
        
        for market_type, market_odds in odds.items():
            if market_type == "match_winner" and len(market_odds) == 3:
                try:
                    home, draw, away = market_odds["home"], market_odds["draw"], market_odds["away"]
                    total_prob = 1/home + 1/draw + 1/away
                    
                    implied_probs = {
                        "home": round((1/home) / total_prob, 4),
                        "draw": round((1/draw) / total_prob, 4), 
                        "away": round((1/away) / total_prob, 4)
                    }
                    
                    margin = round((total_prob - 1) * 100, 2)
                    
                    # 添加到数据中
                    if "derived_data" not in data:
                        data["derived_data"] = {}
                    
                    data["derived_data"]["implied_probabilities"] = implied_probs
                    data["derived_data"]["bookmaker_margin"] = margin
                
                except (KeyError, ZeroDivisionError):
                    pass
    
    def _calculate_consistency_score(self, standardized_data: Dict[str, Any], raw_data: Dict[str, Any]) -> float:
        """计算数据一致性评分"""
        # 基础评分
        score = 1.0
        
        # 检查关键字段是否发生重大变化
        key_fields = ["home_team", "away_team", "league_id"]
        
        for field in key_fields:
            if field in raw_data and field in standardized_data:
                if str(raw_data[field]).lower() != str(standardized_data[field]).lower():
                    score -= 0.2  # 关键字段变化扣分
        
        return max(0.0, score)


class DataPipeline:
    """数据处理管道"""
    
    def __init__(self):
        self.logger = get_logger()
        self.standardizer = DataStandardizer()
        self.batch_size = 100
        
        # 统计信息
        self.processed_count = 0
        self.high_quality_count = 0
        self.medium_quality_count = 0
        self.low_quality_count = 0
        self.invalid_count = 0
    
    def process_single_match(self, raw_data: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], DataQualityReport]:
        """处理单条比赛数据"""
        try:
            with log_performance("data_standardization"):
                standardized_data, quality_report = self.standardizer.standardize_match_data(raw_data)
            
            # 更新统计
            self.processed_count += 1
            if quality_report.quality_level == DataQualityLevel.HIGH:
                self.high_quality_count += 1
            elif quality_report.quality_level == DataQualityLevel.MEDIUM:
                self.medium_quality_count += 1
            elif quality_report.quality_level == DataQualityLevel.LOW:
                self.low_quality_count += 1
            else:
                self.invalid_count += 1
            
            # 记录质量问题
            if quality_report.issues:
                self.logger.warning(f"数据质量问题: {quality_report.issues}")
            
            # 返回结果
            if quality_report.quality_level != DataQualityLevel.INVALID:
                return standardized_data, quality_report
            else:
                return None, quality_report
        
        except Exception as e:
            self.logger.error(f"数据处理失败: {str(e)}")
            error_report = DataQualityReport(
                quality_level=DataQualityLevel.INVALID,
                completeness_score=0.0,
                accuracy_score=0.0,
                consistency_score=0.0,
                issues=[f"处理异常: {str(e)}"],
                suggested_actions=["检查数据格式和处理逻辑"]
            )
            return None, error_report
    
    def process_batch(self, raw_data_list: List[Dict[str, Any]]) -> List[Tuple[Optional[Dict[str, Any]], DataQualityReport]]:
        """批量处理数据"""
        results = []
        
        with log_performance("batch_data_processing", batch_size=len(raw_data_list)):
            for raw_data in raw_data_list:
                result = self.process_single_match(raw_data)
                results.append(result)
        
        self.logger.info(f"批量处理完成: {len(raw_data_list)} 条数据")
        return results
    
    def get_processing_stats(self) -> Dict[str, Any]:
        """获取处理统计信息"""
        total = self.processed_count
        if total == 0:
            return {}
        
        return {
            "total_processed": total,
            "high_quality": self.high_quality_count,
            "medium_quality": self.medium_quality_count,
            "low_quality": self.low_quality_count,
            "invalid": self.invalid_count,
            "quality_distribution": {
                "high": round(self.high_quality_count / total * 100, 1),
                "medium": round(self.medium_quality_count / total * 100, 1),
                "low": round(self.low_quality_count / total * 100, 1),
                "invalid": round(self.invalid_count / total * 100, 1)
            }
        }


# 全局数据处理管道实例
data_pipeline = DataPipeline() 