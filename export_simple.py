#!/usr/bin/env python3
"""
简化版数据导出脚本 - 导出爬虫日志数据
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

def export_crawler_data():
    """导出爬虫日志数据"""
    settings = get_settings()
    engine = create_engine(settings.database.url)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    print("🚀 开始导出爬取数据到项目根目录...")
    
    # 1. 导出爬虫日志
    print("\n📋 导出爬虫日志...")
    crawler_logs_query = """
    SELECT 
        id, 
        task_id, 
        site_name, 
        target_url, 
        status,
        response_code, 
        response_time, 
        items_scraped,
        error_message, 
        user_agent, 
        proxy_used, 
        created_at
    FROM crawler_logs 
    ORDER BY created_at DESC
    """
    
    crawler_logs_df = pd.read_sql(crawler_logs_query, engine)
    
    # 保存CSV文件
    csv_file = f"crawler_logs_{timestamp}.csv"
    crawler_logs_df.to_csv(csv_file, index=False, encoding='utf-8')
    print(f"✅ CSV已导出: {csv_file} ({len(crawler_logs_df)} 条记录)")
    
    # 保存JSON文件
    json_file = f"crawler_logs_{timestamp}.json"
    crawler_logs_df['created_at'] = crawler_logs_df['created_at'].astype(str)
    crawler_logs_df.to_json(json_file, orient='records', force_ascii=False, indent=2)
    print(f"✅ JSON已导出: {json_file}")
    
    # 2. 按网站分组统计
    print("\n📊 按网站分组统计...")
    site_stats = crawler_logs_df.groupby('site_name').agg({
        'id': 'count',
        'items_scraped': ['sum', 'mean'],
        'response_time': 'mean',
        'created_at': ['min', 'max']
    }).round(2)
    
    # 重命名列
    site_stats.columns = ['总次数', '总数据量', '平均数据量', '平均响应时间', '首次爬取', '最后爬取']
    
    # 保存统计结果
    stats_file = f"crawler_stats_{timestamp}.csv"
    site_stats.to_csv(stats_file, encoding='utf-8')
    print(f"✅ 统计结果已导出: {stats_file}")
    
    # 3. 检查雷速体育数据
    print("\n⚡ 雷速体育数据...")
    leisu_data = crawler_logs_df[crawler_logs_df['site_name'] == 'leisu']
    
    if len(leisu_data) > 0:
        leisu_file = f"leisu_logs_{timestamp}.csv"
        leisu_data.to_csv(leisu_file, index=False, encoding='utf-8')
        print(f"✅ 雷速体育日志: {leisu_file} ({len(leisu_data)} 条记录)")
        
        # 雷速体育统计
        print("\n雷速体育爬取统计:")
        print(f"  - 总爬取次数: {len(leisu_data)}")
        print(f"  - 成功次数: {len(leisu_data[leisu_data['status'] == 'success'])}")
        print(f"  - 失败次数: {len(leisu_data[leisu_data['status'] == 'failed'])}")
        print(f"  - 总数据量: {leisu_data['items_scraped'].sum()}")
        print(f"  - 平均响应时间: {leisu_data['response_time'].mean():.2f}秒")
    else:
        print("⚠️ 暂无雷速体育的爬取数据")
    
    # 4. 创建数据摘要
    print("\n📄 创建数据摘要...")
    summary = {
        "导出时间": datetime.now().isoformat(),
        "数据文件": {
            "爬虫日志CSV": csv_file,
            "爬虫日志JSON": json_file,
            "统计结果": stats_file
        },
        "数据概览": {
            "总记录数": len(crawler_logs_df),
            "网站数量": crawler_logs_df['site_name'].nunique(),
            "时间范围": {
                "开始": str(crawler_logs_df['created_at'].min()),
                "结束": str(crawler_logs_df['created_at'].max())
            }
        },
        "网站统计": site_stats.to_dict()
    }
    
    if len(leisu_data) > 0:
        summary["雷速体育"] = {
            "文件": leisu_file,
            "记录数": len(leisu_data)
        }
    
    summary_file = f"data_summary_{timestamp}.json"
    with open(summary_file, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, default=str)
    print(f"✅ 数据摘要: {summary_file}")
    
    # 5. 显示文件列表
    print("\n🎉 数据导出完成！所有文件已保存在项目根目录：")
    print(f"\n📁 文件列表：")
    print(f"  - {csv_file} (爬虫日志CSV)")
    print(f"  - {json_file} (爬虫日志JSON)")
    print(f"  - {stats_file} (统计结果)")
    print(f"  - {summary_file} (数据摘要)")
    if len(leisu_data) > 0:
        print(f"  - {leisu_file} (雷速体育日志)")
    
    # 6. 检查文件大小
    print("\n📏 文件大小：")
    for file in [csv_file, json_file, stats_file, summary_file]:
        if os.path.exists(file):
            size = os.path.getsize(file)
            if size < 1024:
                print(f"  - {file}: {size} 字节")
            elif size < 1024*1024:
                print(f"  - {file}: {size/1024:.1f} KB")
            else:
                print(f"  - {file}: {size/1024/1024:.1f} MB")

if __name__ == "__main__":
    try:
        export_crawler_data()
    except Exception as e:
        print(f"❌ 导出失败: {str(e)}")
        import traceback
        traceback.print_exc() 