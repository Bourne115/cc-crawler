# 竞彩数据爬虫系统

基于 Python 的海外竞彩网站数据采集系统，专为AI预测模型提供高质量训练数据。

## 📋 项目概述

本系统按照PRD（Product Requirements Document）设计，实现自动化采集海外竞彩网站的赔率数据，包括：

- **数据采集**: 支持多个主要竞彩网站并发采集
- **数据处理**: 标准化处理和特征工程
- **数据存储**: PostgreSQL + Redis 高性能存储
- **监控系统**: 完整的日志和性能监控
- **API接口**: RESTful API 提供数据访问

## 🏗 系统架构

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│  数据源监控  │    │   任务调度   │    │   API网关   │
├─────────────┤    ├─────────────┤    ├─────────────┤
│  爬虫引擎   │    │  数据处理   │    │  数据服务   │
├─────────────┤    ├─────────────┤    ├─────────────┤
│  代理管理   │    │  特征工程   │    │  监控告警   │
├─────────────┤    ├─────────────┤    ├─────────────┤
│    数据存储  │ ← │    消息队列  │ → │   日志系统   │
└─────────────┘    └─────────────┘    └─────────────┘
```

## 🎯 目标网站

- **Bet365** (英国) - 全球主要联赛覆盖
- **William Hill** (英国) - 欧洲主要联赛
- **Pinnacle** (库拉索) - 专业体育博彩

## 🏆 目标联赛

- 英超 (Premier League)
- 西甲 (La Liga)  
- 德甲 (Bundesliga)
- 意甲 (Serie A)
- 法甲 (Ligue 1)

## 🛠 技术栈

- **语言**: Python 3.11+
- **爬虫框架**: Scrapy + Selenium + Requests
- **数据库**: PostgreSQL 13+ (主库) + Redis (缓存)
- **API框架**: FastAPI + Uvicorn
- **监控**: Loguru + Prometheus
- **配置管理**: Pydantic Settings
- **依赖管理**: Poetry

## 📦 快速开始

### 1. 环境准备

```bash
# 使用 pyenv 设置 Python 版本
pyenv local 3.11.7

# 安装依赖
poetry install

# 激活虚拟环境  
poetry shell
```

### 2. 配置环境变量

```bash
# 复制配置模板
cp core/config/env_template.txt .env

# 编辑配置文件
vim .env
```

主要配置项：
```bash
# 数据库配置
DB_HOST=localhost
DB_PORT=5432
DB_NAME=cc_crawler
DB_USER=postgres
DB_PASSWORD=your_password

# Redis配置
REDIS_HOST=localhost
REDIS_PORT=6379

# 爬虫配置
CRAWLER_CONCURRENT_REQUESTS=16
CRAWLER_DOWNLOAD_DELAY=2.0
```

### 3. 初始化数据库

```bash
# 确保 PostgreSQL 和 Redis 服务运行中
brew services start postgresql
brew services start redis

# 创建数据库
createdb cc_crawler

# 运行程序自动创建表结构
python main.py test
```

### 4. 运行系统

```bash
# 测试模式 - 运行单个爬虫测试
python main.py test

# 正常模式 - 开始数据采集
python main.py
```

## 📁 项目结构

```
cc-crawler/
├── core/                       # 核心模块
│   ├── config/                 # 配置管理
│   │   ├── settings.py         # 主配置文件
│   │   ├── targets.json        # 目标网站配置
│   │   └── env_template.txt    # 环境变量模板
│   ├── crawlers/               # 爬虫模块
│   │   ├── base_crawler.py     # 基础爬虫类
│   │   └── bet365_crawler.py   # Bet365爬虫实现
│   ├── database/               # 数据库模块
│   │   ├── models.py           # 数据模型
│   │   └── connection.py       # 连接管理
│   ├── monitoring/             # 监控模块
│   │   └── logger.py           # 日志系统
│   ├── utils/                  # 工具模块
│   └── api/                    # API模块
├── data/                       # 数据文件
│   ├── raw/                    # 原始数据
│   └── processed/              # 处理后数据
├── logs/                       # 日志文件
├── tests/                      # 测试代码
├── docs/                       # 文档
├── scripts/                    # 脚本工具
├── main.py                     # 主入口
├── pyproject.toml              # Poetry配置
├── PRD.md                      # 产品需求文档
└── README.md                   # 项目说明
```

## 🔧 配置说明

### 目标网站配置 (targets.json)

```json
{
  "betting_sites": {
    "bet365": {
      "name": "Bet365",
      "base_url": "https://www.bet365.com",
      "enabled": true,
      "rate_limit": {
        "requests_per_minute": 30,
        "delay_range": [2, 5]
      },
      "anti_bot": {
        "use_selenium": true,
        "headless": true,
        "proxy_required": true
      }
    }
  }
}
```

### 系统配置 (settings.py)

基于 Pydantic Settings 的类型安全配置管理：

- `DatabaseConfig`: 数据库连接配置
- `RedisConfig`: Redis缓存配置  
- `CrawlerConfig`: 爬虫行为配置
- `APIConfig`: API服务配置
- `MonitoringConfig`: 监控日志配置

## 📊 数据模型

### 核心数据表

- `matches`: 比赛基础信息
- `odds_data`: 赔率数据（支持时序存储）
- `match_features`: AI特征数据（JSON格式）
- `match_results`: 比赛结果
- `team_stats`: 球队统计
- `crawler_logs`: 爬虫日志

### 数据格式示例

```json
{
  "match_id": "EPL_2024_MC_ARS_001",
  "league_id": "EPL",
  "home_team": "Manchester City",
  "away_team": "Arsenal",
  "match_date": "2024-01-15T15:00:00Z",
  "odds": {
    "match_winner": {
      "home": 1.85,
      "draw": 3.20,
      "away": 4.50
    },
    "implied_probabilities": {
      "home": 0.52,
      "draw": 0.32,
      "away": 0.24
    }
  },
  "source": "bet365",
  "extracted_at": "2024-01-15T10:00:00Z"
}
```

## 🚀 性能特性

- **并发采集**: 支持多网站同时采集
- **智能频控**: 自适应访问频率控制
- **反爬机制**: User-Agent轮换、代理支持、行为模拟
- **容错恢复**: 自动重试、失败恢复、异常处理
- **实时监控**: 性能指标、采集状态、错误报警

## 📈 监控指标

### 系统指标
- CPU/内存使用率
- 网络IO状态
- 数据库连接池

### 业务指标  
- 采集成功率
- 数据完整性
- 赔率变化频率
- API调用量

### 日志分类
- `app_*.log`: 主应用日志
- `crawler_*.log`: 爬虫专用日志
- `error_*.log`: 错误日志
- `performance_*.log`: 性能日志

## 🔐 安全与合规

- **访问控制**: 遵循robots.txt规则
- **频率限制**: 避免对目标网站造成压力
- **数据用途**: 仅用于研究和分析目的
- **隐私保护**: 不收集个人身份信息

## 📋 开发计划

按照PRD规划的4个阶段：

### ✅ Phase 1: 基础框架 (已完成)
- [x] 项目环境搭建
- [x] 数据库设计和创建
- [x] 基础爬虫框架
- [x] 配置管理系统
- [x] 基础监控日志

### ✅ Phase 2: 核心功能 (已完成)
- [x] 多网站采集引擎
- [x] 反爬虫策略实现
- [x] 数据清洗和标准化
- [x] 代理池管理系统
- [x] 错误处理和重试机制

### ✅ Phase 3: 特征工程 (已完成)
- [x] ELO评分系统
- [x] 球队状态分析
- [x] 历史对战分析
- [x] 特征提取模块
- [x] 特征数据API
- [x] 数据导出功能

### ✅ Phase 4: 系统优化 (已完成)
- [x] 性能监控系统
- [x] 智能缓存管理
- [x] 查询性能优化
- [x] 系统压力测试
- [x] 健康状态检查
- [x] 基准测试工具
- [x] 系统集成测试
- [x] 生产环境优化

## 🤝 贡献指南

1. Fork 项目
2. 创建功能分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 打开 Pull Request

## 📄 许可证

本项目仅用于学习和研究目的。请遵守目标网站的使用条款和当地法律法规。

## 📞 支持

如有问题，请提交 Issue 或联系项目维护者。

---

**⚠️ 免责声明**: 本项目仅供学习和研究使用，请确保遵守相关法律法规和网站使用条款。

