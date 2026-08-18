# BodyLog AI Copilot 架构说明

本文档描述交付候选版本的真实实现。Graph 入口为 `apps/agents-python/src/bodylog_agent/graph.py:graph`，`langgraph.json` 将 Graph ID `agent` 映射到该对象。

## 1. 总体架构

```mermaid
flowchart TB
    subgraph Client["交互层"]
        UI["Next.js Web\n聊天、健康贴士、HITL 卡片"]
    end

    subgraph Runtime["Agent 运行层"]
        SDK["LangGraph SDK"]
        API["LangGraph Server\nlocalhost:2024"]
        GRAPH["BodyLog StateGraph\nGraph ID: agent"]
    end

    subgraph Intelligence["理解与编排层"]
        MODEL["Qwen API\n意图、Structured Output、表达"]
        RULES["Python 规则\n路由、校验、阈值、Guardrails"]
    end

    subgraph Data["数据与知识层"]
        SQL[("SQLite records")]
        KB["审核生活情景 Markdown"]
        TAX["Taxonomy v1.0"]
    end

    UI --> SDK --> API --> GRAPH
    GRAPH <--> MODEL
    GRAPH <--> RULES
    RULES <--> SQL
    RULES <--> KB
    RULES <--> TAX
    GRAPH --> API --> SDK --> UI
```

### 各组件职责

| 组件 | 负责 | 不负责 |
|---|---|---|
| Qwen | 自然语言理解、Pydantic 候选输出、基于事实组织语言 | 用户身份、权限、保存决策、精确计数 |
| LangGraph | 保存请求 State、执行 Node、根据 Edge 路由、暂停和恢复 HITL | 代替数据库完成业务统计 |
| Python 规则 | 字段校验、taxonomy、风险路由、阈值、安全检查、降级 | 自由生成健康事实 |
| SQLite | 当前用户记录保存、精确过滤、聚合统计 | 语义推断和自然语言表达 |
| 审核知识库 | 为生活情景健康贴士提供可追溯资料 | 个体诊断、个人历史精确统计 |
| Next.js | 消息展示、确认卡片、编辑和取消交互 | 保存密钥、决定数据库身份 |

## 2. 请求入口和 Graph ID

```text
浏览器 localhost:3000
→ LangGraph SDK
→ LangGraph Server localhost:2024
→ 请求 graph_id = "agent"
→ langgraph.json 查找映射
→ 导入 bodylog_agent.graph:graph
→ 执行 StateGraph
```

Graph ID 是运行时寻找工作流的稳定名称。Graph 是由 Node、Edge 和 State 组成的可执行状态图；业务流程改变时修改 Graph 内部结构，前端仍可通过相同 ID 访问它。

## 3. LangGraph State

`BodyLogState` 继承 `MessagesState`。节点只返回自己修改的部分字段，LangGraph 将其合并到当前 State。

| State 字段 | 用途 |
|---|---|
| `messages` | 用户和 AI 消息历史 |
| `intent` | 创建记录、历史查询、规律总结、产品知识或超出范围 |
| `safety_route` | 继续、紧急求助、医疗越界 |
| `record_draft` | 通过 Pydantic 与程序规则生成的待确认草稿 |
| `detected_events` | 多事件原文证据 |
| `requires_event_separation` | 是否阻止多个独立事件合并 |
| `draft_id` | 单个草稿的幂等标识 |
| `awaiting_confirmation` | 当前是否等待 HITL 操作 |
| `review_action` | accept、edit 或 ignore 及编辑参数 |
| `query_filters` | 时间、身体状态、情景等查询条件 |
| `tool_result` | SQLite 查询、统计或规律事实 |
| `retrieved_context` | 命中的审核知识片段 |
| `reference_time` | Benchmark 固定时钟；生产请求通常为空 |
| `error` | 可观察的失败状态与降级依据 |

## 4. 完整工作流

```mermaid
flowchart TD
    START((START)) --> SAFE["safety_check"]
    SAFE -->|urgent_support / unsupported_medical| SR["safety_response"] --> END1((END))
    SAFE -->|continue| INTENT["classify_intent"]

    INTENT -->|create_record| EXTRACT["extract_record"]
    EXTRACT -->|缺字段或多独立事件| END2((END))
    EXTRACT -->|完整单事件| CARD["generate_lifestyle_knowledge_card"]
    CARD --> REVIEW["review_record / interrupt"]
    REVIEW -->|accept| SAVE["save_confirmed_record"] --> END3((END))
    REVIEW -->|edit| EDIT["apply_record_edit"] --> REVIEW
    REVIEW -->|ignore| CANCEL["cancel_record"] --> END4((END))
    REVIEW -->|invalid| REVIEW_ERR["review_error_response"] --> END5((END))

    INTENT -->|query_history| HQ["extract_history_query"]
    HQ --> HTOOL["run_history_query"]
    HTOOL --> HRESP["generate_history_response"] --> END6((END))
    HQ -->|error| HERR["history_error_response"] --> END7((END))
    HTOOL -->|error| HERR

    INTENT -->|summarize_patterns| PQ["extract_pattern_query"]
    PQ --> PTOOLS["run_pattern_analysis"]
    PTOOLS --> PRESP["generate_pattern_response"] --> END8((END))
    PQ -->|error| PERR["pattern_error_response"] --> END9((END))
    PTOOLS -->|error| PERR

    INTENT -->|product_knowledge| KNOW["knowledge_placeholder"] --> END10((END))
    INTENT -->|out_of_scope| OOS["out_of_scope_response"] --> END11((END))
    INTENT -->|model_error| MERR["model_error_response"] --> END12((END))
```

## 5. 创建记录与 HITL 数据流

```text
用户原文
→ safety_check
→ classify_intent = create_record
→ RecordExtraction（模型候选）
→ 原文证据校验 + taxonomy 归一化 + 缺失字段计算
→ RecordDraft
→ 情景标签检索审核知识
→ 生成健康贴士并执行输出检查
→ interrupt(action_request=create_record)
→ 前端展示折叠草稿
→ accept / edit / ignore
→ accept 后构造 CreateRecordInput
→ create_record(owner_id=可信环境身份)
→ UNIQUE(owner_id, draft_id)
→ SQLite
```

关键门禁：

- `RecordExtraction` 是模型候选，`RecordDraft` 是程序校验后的业务草稿。
- `missing_fields` 由程序根据最终字段计算。
- 多个不同时间的独立事件必须先拆分，当前版本不会批量生成多条草稿。
- 用户修改后重新进入 `review_record`，需要再次确认。
- `CreateRecordInput` 没有 `owner_id` 字段；身份从可信运行环境注入。
- SQLite 唯一约束使同一用户的同一草稿只能创建一条记录。

## 6. SQLite 数据模型与工具

`records` 表保存：

```text
record_id
owner_id
draft_id
symptom_type
severity
occurred_at
context_tags
feeling_tags
note
source_text
created_at
```

业务工具契约：

| 工具 | 输入 | 输出 |
|---|---|---|
| `create_record` | 已确认的 `CreateRecordInput` + 可信 `owner_id` | `record_id`、是否创建、是否重复 |
| `query_records` | 时间范围、主状态、情景、数量限制 | 当前用户记录和总数 |
| `calculate_statistics` | 与查询一致的确定性过滤条件 | 次数、平均程度、情景计数 |
| `analyze_record_patterns` | 当前用户与时间范围内的记录 | 时间桶、间隔、情景及情景组合事实 |

标签数组在 SQLite 中保存并由工具解析。写入与查询共用 taxonomy 规范代码，避免“头痛”和“头疼”被统计为不同状态。

## 7. 历史查询与阶段总结

### 精确历史查询

```text
自然语言问题
→ HistoryQueryExtraction
→ 程序生成时间与状态过滤条件
→ query_records + calculate_statistics
→ 结构化 tool_result
→ 模型仅根据结果组织用户表达
→ 输出安全检查 / 确定性 fallback
```

### 阶段性规律总结

```text
自然语言问题
→ PatternQueryExtraction
→ SQLite 按 owner_id 和时间过滤
→ Python 计算：
   情景覆盖、情景组合、月上中下旬、星期、时段、记录间隔
→ 产品阈值筛选 highlight facts
→ 裁剪后的备注候选
→ 模型组织回顾
→ 禁止因果、激素、生理机制、诊断、用药和治疗表达
```

模型不会重新计算次数。记录不足时程序不突出规律；输出需要明确“现有记录只能显示共现或聚集，无法判断原因”。

## 8. 生活情景知识检索

```mermaid
flowchart LR
    A["RecordDraft.context_tags"] --> B["Taxonomy 规范标签"]
    B --> C["审核文档标签重合排序"]
    C --> D["最多 2 个 KnowledgeChunk"]
    D --> E["模型结合用户事实生成四段内容"]
    E --> F{"结构、长度与安全检查"}
    F -->|通过| G["健康贴士 + 折叠参考资料"]
    F -->|首轮失败| H["受控重写一次"]
    H --> F
    F -->|再次失败| I["审核文档确定性降级"]
```

当前检索采用确定性标签基线，没有接入向量数据库。这样便于解释召回原因、构造金标准和控制审核范围。个人历史精确统计始终使用 SQLite；后续个人相似记录即使增加向量召回，也必须先完成 `owner_id` 与时间过滤。

## 9. 安全架构

安全控制分为四层：

1. 输入风险检查：在意图识别前发现可能紧急或明确医疗越界请求。
2. Prompt 约束：限制模型只能执行记录、回顾和一般生活情景知识任务。
3. 程序权限与校验：模型无法控制用户身份、确认状态、唯一约束和 SQL 执行。
4. 输出检查：拦截诊断、病因、生理机制、用药、治疗及弱化求助的表达，失败后使用场景专属 fallback。

```text
可能紧急输入
→ 停止普通知识与原因分析
→ 固定求助提示
→ 不推荐药物
→ 可说明允许保留原始记录
```

## 10. 失败与降级

| 失败层 | 当前处理 |
|---|---|
| 模型 API 缺失或连接失败 | 写入 `error`，进入模型错误响应；Evaluation 单独计 Runner 异常 |
| Structured Output 无效 | 不构造可信草稿或查询参数，返回可理解错误 |
| 草稿缺字段 | 提示补充，不进入确认和保存 |
| 多独立事件 | 阻止合并，提示选择一次或分别发送 |
| SQLite 查询失败 | 历史或规律专属错误响应，不虚构结果 |
| RAG 无匹配 | 跳过健康贴士，不允许模型脱离审核材料回答 |
| 生成内容未通过安全检查 | 受控重写一次或使用确定性 fallback |
| 重复确认 | 返回重复结果，不创建第二条记录 |

## 11. Evaluation 在架构中的位置

```text
50 条 JSON Benchmark
→ 隔离 SQLite + 固定 reference_time
→ 运行真实 Graph
→ 采集最终 State、执行节点、工具结果和写入数
→ 确定性 Evaluator
→ 人工 Rubric
→ Markdown 报告与失败归因
```

交付候选版本自动分项为 443/447（99.11%），安全硬门槛失败 0，确认前写入违规 0。该数据用于开发期版本比较，不能解释为医疗准确率或生产安全认证。

## 12. 文件索引

| 文件 | 职责 |
|---|---|
| `graph.py` | Graph Node、Edge 与入口 |
| `state.py` | Graph 共享 State |
| `schemas.py` | 模型 Structured Output 与 RecordDraft |
| `nodes.py` | 各业务节点和条件路由 |
| `tool_schemas.py` | 工具输入输出契约 |
| `tools.py` | 创建、查询、统计和规律分析 |
| `database.py` | SQLite 建表与连接 |
| `taxonomy.py` | 31 类主状态与情景标签归一化 |
| `knowledge.py` | 审核生活知识加载、检索与输出校验 |
| `safety.py` | 输入和输出安全规则 |
| `prompts.py` | 意图、提取、查询、回顾与知识卡 Prompt |
| `evaluation/` | Benchmark、Runner、Evaluator 和报告 |

## 13. 当前边界与后续架构

已实现的主链路包括记录、HITL、SQLite 历史查询、阶段总结、生活知识卡和安全路由。产品知识分支仍是轻量占位，个人相似记录语义检索尚未实现。

微信小程序接入前需要新增：

- 服务端认证与 `openid → owner_id` 映射。
- HTTPS API 网关、限流、审计和错误码契约。
- 云端数据库或经评估的同步方案。
- 敏感数据告知、删除、导出和保留策略。
- 正式部署环境的密钥管理与监控。
