# 快速开始（Getting Started）

FinResearch Agent —— 面向 A 股的基本面研究与智能检索系统。自然语言输入研究需求，由 LangGraph 工作流完成意图解析、数据检索、**确定性财务计算**与研究报告生成；无任何 Token 也能以 Mock 演示模式完整运行。

## 环境要求

| 软件 | 版本 |
| --- | --- |
| Python | 3.11+ |
| Node.js | 18+ |
| npm | 随 Node 安装 |

## 快速启动

### 1. 启动后端（终端 1）

```bash
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # Windows；macOS/Linux 用 source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload       # 接口文档 http://127.0.0.1:8000/docs
```

首次启动自动初始化 SQLite 并预置演示数据，无需额外操作。

### 2. 启动前端（终端 2）

```bash
cd frontend
npm install
npm run dev                         # http://127.0.0.1:5173
```

> 前端开发服务器已配置代理（`/api` → `127.0.0.1:8000`），**需先启动后端**。

### 3. 验证

- 打开 http://127.0.0.1:5173，首页输入「筛选近三年营收持续增长、ROE 高于 15%、资产负债率低于 50% 的公司」，查看 Agent 执行轨迹与报告
- 后端健康检查：http://127.0.0.1:8000/health
- 功能路径：智能检索 → 筛选结果 → 个股研究 → 多股对比 → 评测中心

## 可选配置

复制根目录 `.env.example` 为 `.env` 后填写：

| 变量 | 说明 |
| --- | --- |
| `TUSHARE_TOKEN` | Tushare Token，接入真实行情与财务数据 |
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `OPENAI_MODEL` | 接入 DeepSeek / Qwen 等大模型，用于意图解析与报告撰写 |

不配置任何 Key 时，系统自动以 Mock 演示模式运行（页面标注「演示数据」）。

## 测试与构建

```bash
# 后端测试
cd backend && python -m pytest tests -q        # 52 passed

# 前端类型检查与生产构建
cd frontend && npm run build
```

## Docker 启动（可选）

```bash
docker compose up --build
# 前端 http://localhost:5173 · 后端 http://localhost:8000
```

## 常见问题

| 问题 | 解决 |
| --- | --- |
| 8000/5173 端口被占用 | 换端口启动，并同步修改 `frontend/vite.config.ts` 代理 |
| PowerShell 禁止激活脚本 | `Set-ExecutionPolicy -Scope Process Bypass` |
| 依赖安装慢 | pip 用 `-i https://pypi.tuna.tsinghua.edu.cn/simple`；npm 用 `--registry=https://registry.npmmirror.com` |

更多架构细节见 [docs/architecture.md](docs/architecture.md)，完整功能列表见 [README.md](README.md)；项目设计思路与开发复盘（求职材料）见 [docs/项目设计思路与开发复盘.md](docs/项目设计思路与开发复盘.md)。
