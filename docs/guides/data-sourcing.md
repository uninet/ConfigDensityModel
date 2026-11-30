# 中国市场车型参数与报价数据：开源工具 / 聚合 API / MCP Server 备选路线调研

> 调研时间：2026-11-10 ｜ 调研员：证据线C（补参监控） ｜ 结论：3 个最可行候选 + 1 组补充备选

---

## 一句话结论

- 要**开箱即用的 MCP server**：选 `encarapi-mcp`（但付费、偏二手车源）。
- 要**免费开源、覆盖新车参数配置+报价+销量口碑、可被 AI Agent 驱动**：首推 `vehicle-data-hub`（活跃维护中）。
- 要**自建全量车型参数库（入 MySQL 数仓）**：用 `car_crawler`。

---

## 候选 1（首推）：vehicle-data-hub —— 统一车型数据采集工具（开源 CLI，支持 AI Agent 驱动）

| 项目 | 内容 |
|---|---|
| 项目地址 | https://github.com/travisoa/vehicle-data-hub |
| 许可/活跃度 | MIT；2026-11 仍在更新（36 commits，有 1 个 PR、2 forks）；带 CI 离线单测 |
| 定位 | 一条命令完成"汽车之家配置表 Excel + 工信部公告参数 PDF + 懂车帝/汽车之家销量口碑竞品对标 HTML 报告" |

**数据覆盖范围**
1. **汽车之家**：按车系名抓取全部在售配置（200+ 参数），按动力总成（能源×驱动×电池×座位）分组透视导出 Excel；多车合表。
2. **工信部《整车公告》**：按商标/型号/批次查询并下载参数页 PDF；可将 PDF 转《公告参数评审模板》Excel（行=参数项、列=配置）；缺失字段自动从《减免车辆购置税的新能源汽车车型目录》反查补齐（本地 SQLite 入库）。
3. **懂车帝 + 汽车之家**：销量榜（最新月/近半年/近12个月，双源）、口碑分维度评分、亮点/槽点+用户原声，自动生成竞品对标自包含 HTML 报告。

**安装命令**
```bash
git clone https://github.com/travisoa/vehicle-data-hub
cd vehicle-data-hub
./scripts/bootstrap.sh                      # Python 3.11+；Windows: scripts\bootstrap.ps1
# 可选：INSTALL_PLAYWRIGHT=1 ./scripts/bootstrap.sh  # 需要浏览器登录兜底时
# 目录同步另需 LibreOffice（仅 jianmian sync 需要）
```

**调用示例**
```bash
# 1) 汽车之家配置 Excel + 工信部公告 PDF 一次抓齐
.venv/bin/python main.py fetch 问界M7 小米YU7

# 2) 公告 PDF 转参数 Excel（自动补减免税目录参数）
.venv/bin/python main.py review 问界M7

# 3) 销量+口碑竞品对标 HTML 报告
.venv/bin/python main.py report 问界M7 --vs 理想L7 小米YU7

# 4) 仅知市场名反查公告型号并下载
.venv/bin/python main.py gonggao jianmian search 小米YU7 --download
```
项目自带 `AGENTS.md`，官方定位即可被 Claude Code / Codex 等 AI 智能体直接驱动。

**限制**
- 非 MCP server，接入 Agent 需以 CLI 子进程方式调用；
- 数据来自汽车之家/懂车帝/工信部公开页面，命中登录墙/验证码时需 `--browser-login` 扫码或 `--cookie-file`；
- 无官方 SLA，站点改版需跟进维护（反爬是持续变量）。

---

## 候选 2：car_crawler —— 懂车帝全量车型库爬虫（自建参数库，入 MySQL）

| 项目 | 内容 |
|---|---|
| 项目地址 | https://github.com/psychoney/car_crawler |
| 许可/活跃度 | MIT；2025-08 发布（Initial release） |
| 定位 | 基于 Feapder 的分布式汽车数据爬虫系统，目标是把懂车帝"选车库"整库落地为结构化数据库 |

**数据覆盖范围**
- 懂车帝：品牌表、车系表、**车型详细信息与参数配置**（`dongchedi_car_property`）、车型对比数据、全国/地区销量排行、用户评价、360° 全景图片；
- 附加源：汽车之家用户评论、AQSIQ 投诉与召回、CIRI & Euro NCAP 安全评级。
- 支持**全量/增量两种更新**、每 30 天定时任务、哈希去重；仓库自带 `carhouse.sql` 建表脚本。

**安装命令**
```bash
git clone https://github.com/psychoney/car_crawler
cd car_crawler
pip install -r requirements.txt
cp .env.example .env    # 填入 MySQL / Redis 连接信息
```
环境要求：Python 3.7+、MySQL 5.7+、Redis 5.0+、Chrome。

**调用示例**
```bash
python -m spiders.car_spider        # 车型信息+参数配置爬虫（主入口）
python -m spiders.car_rank_spider   # 销量排行
python -m spiders.review_list_spider# 用户评价
python spiders/update_task.py       # 定时增量更新（30天周期）
```

**限制**
- 需自备 MySQL+Redis+Chrome 基础设施，部署较重；
- 无现成数据集发布，需自行爬取积累；懂车帝接口签名/反爬升级后需自行修补；
- README 明示"仅供学习研究"，商用需评估合规风险；
- 报价类数据以厂商指导价与成交参考为主，经销商实时报价覆盖有限。

---

## 候选 3：encarapi-mcp / ChinaCarAPI —— 现成的"中国市场"MCP Server（付费，5 天试用）

| 项目 | 内容 |
|---|---|
| 项目地址 | https://github.com/ThatMojo/chinacarapi-node（npm 包：`encarapi-mcp`、`chinacarapi`） |
| 形态 | 标准 MCP server（stdio 与远程 HTTP 双模式），可直接接入 Claude / Cursor / ChatGPT |
| 活跃度 | npm 每周下载约 478，2026-11 仍在发版（v1.6+） |

**数据覆盖范围**
- 来源：懂车帝（Dongchedi）+ Che168（车 168），40 万+ 实时车源；
- 字段：报价（CNY/USD/EUR 三币种）、里程、首次上牌、价格历史、卖家信息、检测报告（事故/泡水/火烧/EV 电池）、出口状态；
- 另有 `chinese_models`（品牌车型目录与在售数量）、Che168 车型规格参数（Autohome specs）等工具。

**安装命令（二选一）**
```bash
# 方式A：本地 stdio
npx -y encarapi-mcp

# 方式B：远程 HTTP（推荐）
claude mcp add --transport http encarapi https://mcp.encarapi.com/mcp \
  --header "Authorization: Bearer YOUR_ENCARAPI_KEY"
# Key 在 encarapi.com / chinacarapi.com 申请，5 天免费试用；中国数据需 ChinaCarAPI key 或 EnCarAPI 中国扩展
```

**调用示例（Claude Desktop mcpServers 配置）**
```json
{
  "mcpServers": {
    "chinacarapi": {
      "command": "npx",
      "args": ["-y", "encarapi-mcp"],
      "env": { "CHINACARAPI_KEY": "YOUR_KEY" }
    }
  }
}
```
注册后 Agent 可直接调用 `search_chinese_cars`（按品牌/车型/年款/价格/里程/城市检索）、`get_chinese_car`（单条完整记录）、`get_chinese_car_by_url`（贴懂车帝/Che168 链接取全量数据）等只读工具。

**限制**
- **付费服务**（试用 5 天，之后按套餐计费；npm 客户端免费但无 key 不可用）；
- 主打**二手车在售车源**，新车参数配置（290 字段级参配表）覆盖有限；
- 依赖第三方商业 API 的存续与配额。

---

## 补充备选（未入选主推，视需求取用）

| 方案 | 地址 | 说明与局限 |
|---|---|---|
| 车三百开源车型库 | https://github.com/che300/che300_model_lib | 免费 CSV 三表（品牌/车系/车型，含上市指导价），但 **2016 年后停更**，仅适合做静态历史底表 |
| 懂车帝开放平台（官方） | https://op.dongchedi.com | 官方商业 API：车型库、核心参配、图库、销量榜、懂车分；数据最权威但需商务对接付费，无公开报价 |
| Apify 懂车帝/汽车之家 Scraper | https://apify.com/xiaoliang527/dongchedi-car-data | 按量付费（$3/千车型），4700+ 车系、每车型约 290 个参配字段+经销商报价+口碑；支持 OpenAPI/MCP 挂接；缺点是海外平台计费、单价对小批量任务偏贵 |
| MonkeyCrawler（油猴脚本） | https://github.com/rockswang/MonkeyCrawler | 浏览器内一键爬懂车帝车型参数导出 CSV，零部署；缺点是半手动、不适合批量自动化 |

---

## 综合建议

1. **快速验证/报告场景**（如车型对比 PPT、竞品分析）：用 **vehicle-data-hub**，单条命令产出配置 Excel 与对标 HTML，免费且可让 Agent 驱动。
2. **需要与 LLM/Agent 工作流原生集成（MCP）**：用 **encarapi-mcp**，先吃 5 天试用验证数据质量，再决定付费。
3. **长期数据资产建设**（价格监控、残值分析、数仓）：用 **car_crawler** 自建 MySQL 车型参数库 + 配合 vehicle-data-hub 做口径校验。
4. 若仅需要品牌-车系-车型静态映射，可直接下载 che300 车型库 CSV，零成本。

> 合规提示：所有爬虫类方案（候选 1、2）均为非官方接口，请控制频率、遵守 robots 与目标网站条款，商用前评估法律风险；商业 API（候选 3）与官方平台（懂车帝开放平台）是合规性最好的路线。
