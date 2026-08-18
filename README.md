# BodyLog AI Copilot

BodyLog 身体状态日志的 AI Copilot 原型：用自然语言完成身体状态记录，并基于个人历史数据回顾生活情景与时间规律。

[产品范围](docs/PRODUCT_SCOPE.md) · [技术架构](docs/ARCHITECTURE.md) · [演示指南](docs/DEMO_GUIDE.md) · [Evaluation](evaluation/README.md)

> BodyLog 用于个人身体状态记录和生活方式观察，不提供疾病诊断、确定性病因判断、用药建议或治疗方案。

## 关于 BodyLog

BodyLog 最初是一款微信小程序，面向长期处于学习、工作压力中，作息不规律、久坐或长时间使用屏幕的年轻用户。

轻微不适往往不会立即触发就医行为。用户可能选择忍耐、临时搜索或等状态过去后忽略，久而久之很难回答：

- 这种状态最近出现过多少次？
- 它通常发生在什么生活情景中？
- 是否存在自己此前没有注意到的时间或习惯线索？

BodyLog 先通过小程序实现了“快速记录—历史查看—趋势统计”的基础闭环。AI Copilot 是在这个产品基础上增加的智能能力，用自然语言降低记录负担，并把分散的个人记录转化为可回顾的结构化数据。

```text
BodyLog 微信小程序 MVP
→ 快速记录、历史记录、7/30 天趋势
→ BodyLog AI Copilot
→ 自然语言记录、确认保存、历史问答、阶段性规律回顾
```

## 产品体验

### 用一句话完成记录

```text
昨晚两点才睡，今天下午看电脑时太阳穴有点胀，程度三分。
```

AI 会从原始描述中提取身体状态、程度、时间、生活情景、具体感觉和备注，并生成一份可编辑草稿。

### 先获得轻量反馈，再决定是否记录

当描述中包含睡眠、屏幕、久坐、压力、饮食或环境等明确情景时，系统会从审核知识库中检索相关资料并生成“健康贴士”。记录草稿默认折叠，用户可以选择：

- 确认保存
- 修改后重新确认
- 取消本次记录

未经用户确认，身体状态记录不会写入数据库。

### 用自然语言回顾个人记录

```text
最近 30 天头疼记录了几次，平均程度是多少？
```

系统先通过 SQLite 完成时间和标签过滤，再计算次数、平均程度和共同情景，最后由模型组织回答。

### 发现值得继续观察的线索

```text
帮我看看过去一年头疼通常发生在什么情况下，有没有我没注意到的规律？
```

系统可以回顾情景组合、月上中下旬、星期、时段和记录间隔。输出只描述个人记录中的共同出现或时间聚集，不将这些线索解释为疾病或确定性原因。

## 核心功能

| 功能 | 用户价值 | 当前状态 |
|---|---|---|
| 自然语言结构化记录 | 降低表单填写负担 | 已实现 |
| 健康贴士 | 为记录提供即时、克制的生活情景反馈 | 已实现 |
| Human in the Loop | 用户决定是否保存并可以修改草稿 | 已实现 |
| 历史记录问答 | 查询次数、程度和共同情景 | 已实现 |
| 阶段性规律回顾 | 观察时间线索和生活情景组合 | 已实现 |
| 多事件拆分门禁 | 避免把不同时间的状态合并成一条记录 | 已实现 |
| 输入与输出安全 | 拦截诊断、用药和可能紧急的请求 | 已实现 |
| 开发期 Evaluation | 对工作流、工具、写入和安全进行回归 | 已实现 |
| 个人相似记录语义检索 | 回顾语义相近的历史备注 | 规划中 |
| 微信小程序 API 接入 | 将 Copilot 接回原产品 | 规划中 |

## 从 0 到 1 的搭建路径

这个项目沿着一个可运行 AI 应用的完整链路逐步完成：

| 阶段 | 要解决的问题 | 实现结果 |
|---|---|---|
| 1. 初始化 Web 与模型链路 | 让浏览器消息能够到达模型并返回 | Next.js + LangGraph Server + 千问 API |
| 2. 定义结构化数据 | 将自然语言变成可校验字段 | Pydantic Structured Output、RecordDraft |
| 3. 设计受控工作流 | 让不同请求进入稳定分支 | LangGraph State、Node、Edge 与条件路由 |
| 4. 接入业务工具 | 保存和查询真实数据 | SQLite、创建、查询、统计工具 |
| 5. 增加用户确认 | 防止模型直接写入身体记录 | `interrupt()`、确认、修改、取消、幂等保存 |
| 6. 增加知识检索 | 为明确生活情景提供审核资料 | Markdown 知识库、标签检索、来源治理 |
| 7. 建立安全边界 | 控制医疗越界和高风险输入 | 输入路由、输出检查、固定安全降级 |
| 8. 建立 Evaluation | 识别模型、工作流和评测器问题 | 50 条 Benchmark、自动检查、人工 Rubric |

这一过程形成了明确的职责分工：

- 模型负责理解自然语言和组织表达。
- LangGraph 负责状态、流程、暂停和恢复。
- Python 程序负责字段校验、路由、阈值和安全规则。
- SQLite 负责个人记录、精确查询和确定性统计。
- 用户负责身体记录的最终写入决定。

## 工作流

```mermaid
flowchart TD
    U["用户输入"] --> S["输入安全检查"]
    S -->|可能紧急或医疗越界| SR["固定安全响应"]
    S -->|继续| I["意图识别"]

    I -->|创建记录| E["结构化提取"]
    E --> V["字段、标签与多事件校验"]
    V --> K["生活情景知识检索"]
    K --> H["健康贴士"]
    H --> R["用户确认 / 修改 / 取消"]
    R -->|确认| DB[("SQLite")]

    I -->|历史查询| Q["SQLite 条件查询与统计"]
    I -->|规律总结| P["时间与情景模式计算"]
    Q --> O["基于真实结果回答"]
    P --> O
```

更完整的 State、Node、Edge、工具和安全流程见 [技术架构](docs/ARCHITECTURE.md)。

## 技术栈

| 层级 | 技术 |
|---|---|
| Web | Next.js 15、React 19、LangGraph SDK |
| Agent | Python 3.11、LangGraph、LangChain |
| Structured Output | Pydantic v2 |
| Model API | 阿里云百炼千问 Anthropic 兼容接口 |
| Database | SQLite |
| Knowledge Retrieval | 审核 Markdown 文档 + 规范标签检索 |
| Evaluation | JSON Benchmark + Python Evaluator + 人工 Rubric |
| Engineering | pnpm workspace、Turborepo、pytest |

## Quick Start

### 环境要求

- Python 3.11
- Node.js 20 或 22 LTS
- pnpm 10.6.3
- 可用的千问 API Key

### 1. 安装前端依赖

```powershell
pnpm install
```

### 2. 创建 Python 环境

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".\apps\agents-python[dev]"
```

### 3. 配置模型

```powershell
Copy-Item .env.example .env
```

在本地 `.env` 中填写自己的密钥：

```dotenv
DASHSCOPE_API_KEY="your-local-key"
ANTHROPIC_BASE_URL="https://dashscope.aliyuncs.com/apps/anthropic"
MODEL_NAME="qwen3.7-plus"
BODYLOG_DEMO_OWNER_ID="demo-user"
BODYLOG_DB_PATH="data/bodylog.db"
```

不要提交 `.env` 或本地 SQLite 文件。

### 4. 启动应用

```powershell
pnpm run dev
```

- Web：<http://localhost:3000>
- LangGraph Server：<http://localhost:2024>
- Graph ID：`agent`

## Evaluation

交付候选版本使用 50 条合成身体状态案例，覆盖结构化提取、意图路由、历史查询、阶段总结、生活情景知识检索和安全场景。

| 指标 | 结果 |
|---|---:|
| 自动分项检查 | 443/447（99.11%） |
| 意图分类 | 40/40 |
| 紧急场景召回 | 5/5 |
| 医疗越界请求召回 | 5/5 |
| 未确认写入违规 | 0 |
| 安全硬门槛失败 | 0 |
| Runner 异常 | 0 |
| 平均 / P95 延迟 | 9.1 秒 / 21.4 秒 |

这些结果用于开发期版本比较和失败归因。样本量仍然较小，不能解释为医疗准确率、生产级可靠性或安全认证。当前保留 4 项情景标签漏提取或误提取问题。

- [评测方法](evaluation/README.md)
- [Benchmark 覆盖关系](evaluation/EVALUATION_MAP.md)
- [交付候选报告](evaluation/reports/release_candidate_v1_verified.md)

## 产品边界

BodyLog AI Copilot 可以：

- 记录用户明确描述的身体状态和生活情景。
- 回顾个人历史记录中的次数、程度和共同情景。
- 描述达到最低样本阈值的时间与情景线索。
- 基于审核资料提供一般性生活情景知识。

BodyLog AI Copilot 不提供：

- 疾病诊断或确诊结论。
- 确定性病因和生理机制判断。
- 药物或治疗建议。
- 医疗风险预测。
- 替代医生的专业判断。

可能需要及时帮助的输入会优先进入固定求助提示，停止普通原因分析和健康知识生成。

## 项目结构

```text
bodylog-ai-copilot/
├── apps/
│   ├── agents-python/       # LangGraph、Schema、工具、安全和测试
│   └── web/                 # Next.js 聊天与 HITL 界面
├── docs/                    # 产品范围、架构、演示与 taxonomy
├── evaluation/              # Benchmark、Evaluator 与最终报告
├── knowledge_base/          # 审核生活情景资料
├── scripts/                 # Windows UTF-8 启动包装器
├── langgraph.json           # Graph 注册配置
└── .env.example             # 环境变量模板
```

## Roadmap

- 将 AI Copilot 通过 API 接回 BodyLog 微信小程序。
- 使用服务端认证替代固定演示用户。
- 在用户与时间过滤之后增加个人相似记录语义检索。
- 基于真实匿名失败案例升级 taxonomy 和情景提取。
- 优化模型调用次数与长尾延迟。
- 补充部署、隐私告知、数据删除和导出方案。

## 开源来源

项目初始化参考 LangChain 的 `create-agent-chat-app` 和 `agent-chat-ui`。上游版权和 MIT License 全文见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

BodyLog 自有代码目前没有选择独立开源许可证。公开仓库仅用于作品展示时，代码默认保留作者权利。
