# FinResearch Agent

> 面向 A 股的基本面研究与智能检索系统 · AI Agent 求职演示项目

> 👉 **想快速跑起来？先看 [START_HERE.md](START_HERE.md)（快速开始：环境 → 启动 → 验证 → 测试）**

用户用自然语言描述选股/研究需求，系统通过 **LangGraph 有状态工作流** 完成：意图解析 → 研究计划 → 股票搜索 → 财务数据获取 → **确定性筛选计算** → 数据校验 → 研究报告生成。大模型只负责理解意图与撰写报告，**所有财务计算由 Python/Pandas 完成**。

- ⚠️ 不进行股价预测、不提供买卖建议、不执行自动交易
- 🔑 无任何 API Key 也能以 **Mock 演示数据模式** 完整运行
- 🧮 筛选/对比/趋势全部为确定性计算，可被单元测试验证

---

## 一、功能总览

| 功能 | 说明 |
| --- | --- |
| 自然语言智能选股 | 自然语言 → 结构化条件 JSON（Pydantic 严格校验），如「近三年营收持续增长、ROE>15%、负债率<50%」 |
| 股票搜索 | 名称/代码模糊搜索、行业过滤、沪/深/北交所过滤，代码统一为 `600519.SH` 格式 |
| 基本面筛选 | PE / PB / 市值 / 营收(增速) / 净利润(增速) / ROE / 毛利率 / 净利率 / 资产负债率 / 经营现金流 / 自由现金流，含空值与除零处理 |
| 个股研究 | 近 3-5 年营收/净利/ROE/毛利率/净利率/负债率/现金流趋势、最新估值、近期公告、AI 研究摘要 |
| 多股对比 | 2-5 只股票，统一财务周期与口径，五维对比（估值/成长/盈利/偿债/现金流）+ 雷达图 |
| 公告与新闻检索 | 按股票/关键词/事件类型检索，明确提示「事件不等于股价变化」 |
| Agent 执行轨迹 | LangGraph 10 节点逐步可视化（含工具路由/function-calling）：节点名/工具/输入输出摘要/耗时/重试/错误（不展示思维链） |
| 评测中心 | 26 条示例任务 × 9 类场景，自动评测意图/条件解析/工具/计算/完整任务成功率与失败分布 |

## 二、技术栈

- **前端**：Vue 3 · TypeScript · Vite · Pinia · Vue Router · Axios · ECharts · Element Plus
- **后端**：Python 3.11+ · FastAPI · Pydantic v2 · SQLAlchemy 2 · Pandas · LangGraph · SQLite · Pytest
- **数据源**：Tushare（股票/行情/财务，需 Token）· AKShare（公告/新闻，需网络）· MockProvider（无 Token 兜底，确定性生成，前端明确标注「演示数据」）
- **大模型**：OpenAI 兼容 API（DeepSeek / Qwen / 其他），环境变量配置，无 Key 时自动降级为规则解析 + 模板报告

## 三、目录结构

```
finresearch-agent/
├── frontend/                     # Vue 3 前端
│   └── src/
│       ├── api/                  # Axios 客户端与接口封装
│       ├── components/           # 表格/图表/轨迹/数据源标签等公共组件
│       ├── stores/               # Pinia（应用信息、筛选状态）
│       ├── views/                # 6 个页面：智能检索/筛选结果/个股研究/多股对比/Agent轨迹/评测中心
│       ├── router/  types/  styles/  main.ts  App.vue
│       ├── vite.config.ts        # dev 代理 /api -> 127.0.0.1:8000
│       └── Dockerfile / nginx.conf
├── backend/                      # FastAPI 后端
│   ├── app/
│   │   ├── api/                  # 路由：stocks / agent / evaluations
│   │   ├── agents/               # LangGraph 工作流：nodes / graph / trace / report / state
│   │   ├── tools/                # Agent 工具层（含失败回退 Mock 与重试标记）
│   │   ├── providers/            # 数据源适配层：base / tushare / akshare / mock
│   │   ├── services/             # 数据服务(缓存+主备切换) / 筛选计算 / 财务计算 / LLM / 意图解析 / 评测
│   │   ├── models/               # SQLAlchemy 模型（8 张表）
│   │   ├── schemas/              # Pydantic Schema（含模型输出校验）
│   │   ├── core/                 # 配置(环境变量) / 数据库引擎
│   │   └── main.py               # 应用入口（/docs 自动生成 Swagger）
│   ├── tests/                    # 59 个 Pytest 用例
│   ├── scripts/sync_data.py      # 数据同步脚本（Mock / Tushare）
│   └── Dockerfile
├── data/                         # SQLite 数据库与演示数据
├── docs/architecture.md          # 架构说明
│   └── docs/项目设计思路与开发复盘.md  # 求职材料：设计思路与开发复盘
├── .env.example                  # 环境变量示例
└── docker-compose.yml
```

## 四、本地启动（Windows）

### 0. 前置要求
- Python 3.11+（3.12 验证通过）
- Node.js 18+（22 验证通过）

### 1. 后端

```powershell
cd backend
python -m venv .venv                       # 创建虚拟环境
.\.venv\Scripts\Activate.ps1               # 激活（如被 PowerShell 策略拦截：Set-ExecutionPolicy -Scope Process Bypass）
pip install -r requirements.txt            # 核心依赖（无需 Token 即可 Mock 运行）
pip install -r requirements-data.txt       # 可选：真实数据源 tushare / akshare
uvicorn app.main:app --reload              # 启动，文档 http://127.0.0.1:8000/docs
```

> 如 `python -m venv` 在你的机器上报错（个别 Windows 环境 ensurepip 受限），可直接使用当前 Python：
> `pip install -r requirements.txt` 后 `python -m uvicorn app.main:app --reload`

首次启动会自动初始化 SQLite 并预置 Mock 演示数据（50 只股票 × 5 年财务 × 行情 × 公告），无需任何 Token。

### 2. 前端

```powershell
cd frontend
npm install
npm run dev            # http://127.0.0.1:5173 （已配置代理到 8000）
```

生产构建与预览：

```powershell
npm run build          # vue-tsc 类型检查 + vite 构建（输出 dist/）
npm run preview        # 预览构建产物 http://127.0.0.1:4173
```

### 3. 验证

```powershell
# 后端健康检查
curl http://127.0.0.1:8000/health
# 运行后端测试（59 个用例）
cd backend; python -m pytest tests -q
```

## 五、环境变量配置

复制 `.env.example` 为 `.env`（放在项目根目录）后填写：

| 变量 | 说明 | 示例 |
| --- | --- | --- |
| `TUSHARE_TOKEN` | Tushare Token（股票/行情/财务主数据源） | `TUSHARE_TOKEN=你的token` |
| `DATA_MODE` | `auto`=按可用性自动选择；`mock`=强制演示；`real`=强制真实源 | `DATA_MODE=auto` |
| `OPENAI_API_KEY` | 大模型 Key（DeepSeek/Qwen/OpenAI 兼容） | `OPENAI_API_KEY=sk-xxx` |
| `OPENAI_BASE_URL` | 兼容端点 | `OPENAI_BASE_URL=https://api.deepseek.com/v1` |
| `OPENAI_MODEL` | 模型名 | `OPENAI_MODEL=deepseek-chat` |
| `DATABASE_URL` | 数据库连接（默认 SQLite `data/finresearch.db`） | 可选 |

**真实数据源组合建议**：
- 仅配置 `TUSHARE_TOKEN` → 股票/行情/财务为真实数据，公告自动回退 Mock（Tushare 无免费公告接口）
- 配置 `TUSHARE_TOKEN` + 安装 `requirements-data.txt` → AKShare 承担公告/新闻与行情备用
- 什么都不配 → 全 Mock 演示模式

## 六、测试与构建结果（本机验证）

```
后端：59 passed（pytest，含筛选计算/解析/Provider/缓存/API/Agent/function-calling/评测）
前端：vue-tsc 类型检查通过；vite build 生产构建成功（输出 dist/）
评测：26 条用例全量自动执行，五项指标均为 100%
      （意图识别 / 条件解析 / 工具调用 / 财务计算 / 完整任务成功率，平均单任务约 250ms，规则通道可复现）
```

## 七、API 一览（Swagger：http://127.0.0.1:8000/docs）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health` | 健康检查（数据模式/LLM 可用性） |
| GET | `/api/v1/stocks/search` | 股票搜索（keyword/industry/market/分页） |
| POST | `/api/v1/stocks/screen` | 确定性基本面筛选 |
| GET | `/api/v1/stocks/{code}` | 个股档案+最新价格 |
| GET | `/api/v1/stocks/{code}/financials` | 财务摘要（趋势+估值） |
| GET | `/api/v1/stocks/{code}/announcements` | 公告/新闻 |
| POST | `/api/v1/stocks/compare` | 多股对比（2-5 只） |
| POST | `/api/v1/agent/tasks` | 创建 Agent 任务（后台执行） |
| GET | `/api/v1/agent/tasks/{task_id}` | 任务状态与结果 |
| GET | `/api/v1/agent/tasks/{task_id}/trace` | 执行轨迹 |
| GET | `/api/v1/evaluations/summary` | 评测汇总指标 |
| POST | `/api/v1/evaluations/run` | 运行全部评测 |

## 八、安全与约束

- API Key 仅从环境变量读取，`.env` 不入库，`.env.example` 提供模板
- 模型输出必须通过 `ParsedQuery` / `ScreenRequest` Pydantic 校验；股票代码/日期/数值范围全部校验
- 数据源全部失败时返回明确错误，**绝不编造数据**（Mock 数据前端强制标注「演示数据」）
- 模型不执行 SQL、不参与指标计算；筛选/排序/评分全部为确定性程序
- 不实现自动交易；对预测/买卖类请求显式拒绝（`intent=unsupported`）
- 筛选/对比数量、请求范围均有上限；每次搜索只读 SQLite 缓存，不批量请求全市场

## 九、已知限制与后续计划（详见 docs/architecture.md）

1. **需要 Token/网络验证**：Tushare 财务字段映射、AKShare 公告接口列名（代码已按官方接口实现并加 TODO，未实测）
2. **Mock 数据口径**：演示数据为确定性生成的示例，不反映真实市场；接真实源后财报发布日/复权口径需按官方数据校准
3. **LLM 能力**：未配置 Key 时报告为模板生成；配置 Key 后模型只做意图解析与基于给定数据的报告撰写，不计算
4. **后续建议**：数据同步定时任务、真实财报发布日对齐、更多评测用例、部署 CI、单元覆盖提升
