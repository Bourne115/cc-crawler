"""
特征数据API接口
为AI模型和外部系统提供特征数据访问
"""

from typing import Dict, List, Any, Optional
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, HTTPException, Query, Path
from pydantic import BaseModel, Field
import json

from core.features.feature_pipeline import feature_pipeline
from core.features.elo_rating_system import elo_system
from core.monitoring.logger import get_logger

logger = get_logger()

# 创建API路由器
features_router = APIRouter(prefix="/api/v1/features", tags=["特征数据"])


# Pydantic模型定义
class MatchFeaturesResponse(BaseModel):
    """比赛特征响应模型"""
    match_id: str
    elo_features: Dict[str, Any]
    form_features: Dict[str, Any]
    head_to_head: Dict[str, Any]
    odds_features: Dict[str, Any]
    contextual_features: Dict[str, Any]
    predictions: Dict[str, Any]
    computed_at: Optional[str]


class ELORatingResponse(BaseModel):
    """ELO评分响应模型"""
    team_id: str
    elo_rating: float
    matches_played: int
    confidence: float
    last_updated: str


class PredictionResponse(BaseModel):
    """比赛预测响应模型"""
    home_team: str
    away_team: str
    home_win_probability: float
    draw_probability: float
    away_win_probability: float
    home_elo_rating: float
    away_elo_rating: float
    confidence: float


class ProcessingRequest(BaseModel):
    """特征处理请求模型"""
    match_ids: List[str] = Field(..., description="比赛ID列表")
    force_refresh: bool = Field(False, description="是否强制刷新")


# API端点实现
@features_router.get("/match/{match_id}", response_model=MatchFeaturesResponse)
async def get_match_features(
    match_id: str = Path(..., description="比赛ID")
) -> MatchFeaturesResponse:
    """获取单场比赛的特征数据"""
    try:
        features = feature_pipeline.get_match_features(match_id)
        
        if not features:
            raise HTTPException(status_code=404, detail=f"未找到比赛 {match_id} 的特征数据")
        
        return MatchFeaturesResponse(**features)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取比赛特征失败 {match_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="内部服务器错误")


@features_router.get("/league/{league_id}/summary")
async def get_league_features_summary(
    league_id: str = Path(..., description="联赛ID"),
    limit: int = Query(100, ge=1, le=1000, description="返回记录数限制")
) -> Dict[str, Any]:
    """获取联赛特征数据摘要"""
    try:
        summary = feature_pipeline.get_league_features_summary(league_id, limit)
        return summary
        
    except Exception as e:
        logger.error(f"获取联赛摘要失败 {league_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="内部服务器错误")


@features_router.get("/elo/team/{team_id}", response_model=ELORatingResponse)
async def get_team_elo_rating(
    team_id: str = Path(..., description="球队ID")
) -> ELORatingResponse:
    """获取球队ELO评分"""
    try:
        rating = elo_system.get_team_rating(team_id)
        
        return ELORatingResponse(
            team_id=team_id,
            elo_rating=round(rating.rating, 1),
            matches_played=rating.matches_played,
            confidence=round(rating.confidence, 3),
            last_updated=rating.last_updated.isoformat()
        )
        
    except Exception as e:
        logger.error(f"获取ELO评分失败 {team_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="内部服务器错误")


@features_router.get("/prediction/{home_team}/{away_team}", response_model=PredictionResponse)
async def predict_match_outcome(
    home_team: str = Path(..., description="主队ID"),
    away_team: str = Path(..., description="客队ID")
) -> PredictionResponse:
    """预测比赛结果"""
    try:
        prediction = elo_system.predict_match_outcome(home_team, away_team)
        
        return PredictionResponse(
            home_team=home_team,
            away_team=away_team,
            home_win_probability=prediction["home_win"],
            draw_probability=prediction["draw"],
            away_win_probability=prediction["away_win"],
            home_elo_rating=prediction["home_rating"],
            away_elo_rating=prediction["away_rating"],
            confidence=prediction["confidence"]
        )
        
    except Exception as e:
        logger.error(f"预测比赛失败 {home_team} vs {away_team}: {str(e)}")
        raise HTTPException(status_code=500, detail="内部服务器错误")


@features_router.post("/process/batch")
async def process_features_batch(request: ProcessingRequest) -> Dict[str, Any]:
    """批量处理比赛特征"""
    try:
        if len(request.match_ids) > 100:
            raise HTTPException(status_code=400, detail="批量处理最多支持100场比赛")
        
        result = feature_pipeline.process_matches_batch(request.match_ids)
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"批量处理特征失败: {str(e)}")
        raise HTTPException(status_code=500, detail="内部服务器错误")


@features_router.post("/process/league/{league_id}")
async def process_league_features(
    league_id: str = Path(..., description="联赛ID"),
    start_date: Optional[str] = Query(None, description="开始日期 (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="结束日期 (YYYY-MM-DD)")
) -> Dict[str, Any]:
    """处理联赛所有比赛的特征"""
    try:
        # 解析日期
        start_dt = None
        end_dt = None
        
        if start_date:
            start_dt = datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
        if end_date:
            end_dt = datetime.fromisoformat(end_date).replace(tzinfo=timezone.utc)
        
        result = feature_pipeline.process_league_matches(league_id, start_dt, end_dt)
        return result
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"日期格式错误: {str(e)}")
    except Exception as e:
        logger.error(f"处理联赛特征失败 {league_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="内部服务器错误")


@features_router.get("/export/training")
async def export_training_data(
    league_id: Optional[str] = Query(None, description="联赛ID"),
    start_date: Optional[str] = Query(None, description="开始日期 (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="结束日期 (YYYY-MM-DD)"),
    format: str = Query("json", regex="^(json|csv)$", description="导出格式")
) -> Dict[str, Any]:
    """导出训练数据"""
    try:
        # 解析日期
        start_dt = None
        end_dt = None
        
        if start_date:
            start_dt = datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
        if end_date:
            end_dt = datetime.fromisoformat(end_date).replace(tzinfo=timezone.utc)
        
        data = feature_pipeline.export_features_for_training(
            league_id=league_id,
            start_date=start_dt,
            end_date=end_dt,
            format=format
        )
        
        if data is None:
            raise HTTPException(status_code=404, detail="没有找到符合条件的数据")
        
        if format == "json":
            return {"data": json.loads(data), "format": "json"}
        else:
            return {"data": data, "format": "csv"}
            
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"参数错误: {str(e)}")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"导出训练数据失败: {str(e)}")
        raise HTTPException(status_code=500, detail="内部服务器错误")


@features_router.get("/stats/pipeline")
async def get_pipeline_stats() -> Dict[str, Any]:
    """获取特征管道统计信息"""
    try:
        stats = feature_pipeline.get_pipeline_stats()
        return stats
        
    except Exception as e:
        logger.error(f"获取管道统计失败: {str(e)}")
        raise HTTPException(status_code=500, detail="内部服务器错误")


@features_router.get("/health")
async def health_check() -> Dict[str, str]:
    """健康检查"""
    return {"status": "healthy", "service": "features_api", "timestamp": datetime.now(timezone.utc).isoformat()} 