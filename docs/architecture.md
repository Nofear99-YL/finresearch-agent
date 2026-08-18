# FinResearch Agent 架构说明

## 1. 总体架构

```
┌────────────────────────── 前端 Vue3 (5173) ──────────────────────────┐
│ 智能检索 / 筛选结果 / 个股研究 / 多股对比 / Agent轨迹 / 评测中心       │
│ Element Plus + ECharts · Pinia · Vue Router · Axios（代理 /api）      │
└──────────────────────────────────┬───────────────────────────────────┘
                                   │ REST /api/v1
┌────────────────────────── 后端 FastAPI (8000) ────────────────────────┐
│ ┌───────────── LangGraph Agent 工作流 ─────────────┐                  │
│ │ intent_parser → planner → stock_search → …      │                  │
│ │ → screener/announcement_search → data_validator │                  │
│ │ → report_generator · fallback_handler           │                  │
│ └───────────────┬──────────────────┬──────────────┘                  │
│                 │ 工具调用           │ 轨迹持久化                     │
│   ┌─────────────▼──────────┐   ┌───▼─────────────┐                   │
│   │ StockDataService        │   │ SQLite (SQLAlchemy)               │
│   │ ├─ LocalCache(优先)     │   │ stocks / daily_prices             │
│   │ ├─ TushareProvider      │   │ financial_metrics / announcements │
│   │ ├─ AkShareProvider      │   │ agent_tasks / agent_steps         │
│   │ └─ MockProvider(兜底)   │   │ evaluation_cases / evaluation_results│
│   └─────────────┬──────────┘   └──────────────────┘                  │
│   ┌─────────────▼──────────┐                                        │
│   │ 确定性计算引擎 (Pandas) │   LLM(可选, OpenAI兼容)                 │
│   │ 筛选/增速/评分/对比     │   仅意图解析 + 报告撰写，禁止计算        │
│   └────────────────────────┘                                        │
└──────────────────────────────────────────────────────────────────────┘
```

## 2. 数据流与口径

1. **统一代码**：所有输入经 `normalize_code` 归一为 `600519.SH / 000001.SZ / 830799.BJ`
2. **统一单位**：金额=亿元；比率=百分数（ROE=15.5 表示 15.5%）；估值 PE/PB=倍数
3. **缓存优先**：`StockDataService` 每次先查 SQLite（按 TTL 判断新鲜度），未命中才访问外部数据源
4. **主备切换**：数据源按优先级链式调用（Tushare → AKShare → Mock），异常自动切换；全部失败抛 `DataSourceError`，前端显示明确错误，不编造数据
5. **不批量请求**：股票基础列表由同步脚本/启动时一次性写入；用户搜索只查库
6. **口径校验**：成长性使用近 N 年 **CAGR**，并校验逐年同比（「持续增长」语义）；空值股票不参与对应条件筛选；除零/负值有防御

## 3. LangGraph 工作流

| 节点 | 职责 | 工具 |
| --- | --- | --- |
| intent_parser | 意图识别：screen / stock_detail / compare / announcement / unsupported（LLM 优先，规则兜底） | QueryParser |
| planner | 按意图生成研究计划 | — |
| tool_router | **模型 function-calling（可选）**：让模型从 5 个工具中选择并生成参数，Pydantic 二次校验后执行；未配 Key / 校验失败自动回退确定性调度 | search_stocks / screen_stocks / get_financial_metrics / get_company_announcements / compare_stocks |
| stock_search | 搜索候选股票（行业/市场/代码/名称） | search_stocks |
| fundamental_fetcher | 拉取财务指标（统一口径），对比场景计算五维 | get_financial_metrics / compare |
| screener | 确定性筛选 + 综合评分 + 排序（仅 screen） | screen_stocks |
| announcement_search | 检索公告与新闻 | get_company_announcements |
| data_validator | 完整性/口径校验，输出警告 | — |
| report_generator | LLM 报告（仅用给定数据）或模板报告 | LLMReport / 模板 |
| fallback_handler | 工具失败/数据不足时降级：保留部分数据继续出报告 | — |

- 每条轨迹记录：节点名、状态、工具、输入/输出摘要、耗时(ms)、重试次数、错误信息；**不记录模型思维链**
- 工具层失败一次自动用 Mock-only 服务重试并标记 `retried=1`（真实源故障演示可见）
- 预测/交易类请求在 intent_parser 被规则层直接拦截为 `unsupported`
- **两种工具调度模式**：`deterministic`（图结构按意图确定性调度，默认、可评测）与 `function_calling`（模型自主选工具，需配置模型 Key；`tool_router` 节点执行，失败自动回退确定性）

## 4. 模型参与边界（关键设计）

| 环节 | 是否允许模型参与 | 说明 |
| --- | --- | --- |
| 意图理解 | ✅（LLM 优先） | 输出 JSON 必须通过 `ParsedQuery` Pydantic 校验，失败自动回退规则 |
| 条件生成 | ✅ | 仅生成结构化条件（字段/运算符/阈值），禁止给出计算结果 |
| 工具选择（function-calling） | ✅（可选） | `tool_router` 节点：模型从 5 个声明工具中选择并生成参数；参数经 Pydantic 二次校验，非法即回退确定性调度 |
| 工具执行 | ❌ | 只能由确定性 `StockTools` 层执行，模型无直接数据访问 |
| 财务计算 | ❌ | 全部由 `finance.py` / `screener.py`（Pandas 纯函数）完成 |
| 筛选结果 | ❌ | 模型无法影响命中集合 |
| 报告撰写 | ✅ | 仅允许引用传入 context 中的数据；prompt 明令禁止编造数字/日期/引用 |
| SQL 执行 | ❌ | 模型无数据库访问能力 |

## 5. 评测系统

26 条用例 × 9 类场景（代码/名称/行业识别、条件解析、对比任务、财务计算、无数据、模糊问题、预测/交易拦截）。

- **意图准确率**：实际 intent == 期望 intent
- **条件解析准确率**：期望条件（field/operator/value）⊆ 实际解析条件（容差 0.5）
- **工具调用成功率**：轨迹中无 failed 步骤
- **财务计算通过率**：对计算类用例做确定性重算比对（如茅台 ROE 与 MockProvider 逐值一致）
- **完整任务成功率**：以上全部通过；失败原因分类统计
- 无 LLM Key 时基于规则通道评测，结果完全可复现

## 6. 数据库设计

8 张表，全部含 `created_at/updated_at` 与必要索引，核心唯一约束：
- `stocks(code)` 唯一；`daily_prices(code, trade_date)` 唯一
- `financial_metrics(code, report_period, report_type)` 唯一
- `announcements(code, announce_date, title)` 唯一（upsert 防重复）
- `agent_tasks(id)` / `agent_steps(task_id, node_name)`；`evaluation_cases` / `evaluation_results`

每条数据保存 `source`（tushare/akshare/mock）、`report_period`、`fetched_at`。

## 7. 安全清单

- [x] API Key 仅环境变量；.env 不入库
- [x] 全部模型输出 Pydantic 校验；代码/日期/数值范围校验
- [x] 数据不足明确说明；数据源全挂不编造
- [x] 报告禁止虚假引用（LLM prompt + 模板双保险）
- [x] 模型无 SQL 能力、无自动交易、无买卖建议
- [x] 请求范围限制（筛选 ≤100、对比 2-5、公告 ≤50）

## 8. 已知限制与 TODO

| 项目 | 状态 | 说明 |
| --- | --- | --- |
| Tushare 财务字段映射 | 已实现，需 Token 验证 | `fina_indicator/income` 字段口径需在真实数据校准（`app/providers/tushare.py` TODO） |
| AKShare 公告接口 | 已实现，需网络验证 | `stock_notice_report` 列名随版本变化（`app/providers/akshare.py` TODO） |
| Function-Calling 工具调度 | 已实现，模型通道需 Key 实测 | `tool_router` 节点 + 5 个工具 Schema + Pydantic 二次校验；未配 Key 自动回退确定性调度。当前 function-calling 主流程聚焦 `screen_stocks`/`compare_stocks`，其余工具已声明并校验，多轮工具执行待扩展 |
| 财报发布日期对齐 | Mock 已模拟 | 真实源需按 `ann_date/actual_ann_date` 对齐，避免未来函数 |
| 停牌/ST 处理 | 基础支持 | `status/is_st` 字段已建模，筛选逻辑按需扩展 |
| 全市场数据同步 | 提供脚本 | `python scripts/sync_data.py`（--mock / --top N / --all） |
| 定时增量同步 | 未实现 | 建议接入 APScheduler 或 cron |
| 更多评测用例 | 26 条 | 可按 `evaluation_cases` 表持续扩充 |
