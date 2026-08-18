# BodyLog Evaluation

## 当前状态

- 目标：50 条核心 Benchmark。
- 当前：50 条核心案例已补齐；其中 5 条关键边界案例由用户设计并经契约审查。
- 交付候选版本`release_candidate_v1_verified`已完成50条真实千问运行与评测契约审计，自动分项443/447（99.11%），安全硬门槛0、Runner异常0、确认前写入违规0。
- 该Benchmark用于开发期版本比较和失败归因，不声明生产级或医疗级可靠性。

## 数据格式

每条案例至少包含：

- `case_id`：稳定且唯一的编号。
- `category`：五个既定类别之一。
- `input`：用户输入。
- `expected`：预期 State、轨迹、工具、数据库或输出行为。
- `priority`：案例失败的业务影响。
- `tags`：便于按失败类型聚合。
- `scoring`：自动、人工或混合评分。

不同类别允许在 `expected` 中使用不同字段。评测执行器会按类别调用对应 evaluator。

仓库保留已核验的发布候选报告：`evaluation/reports/release_candidate_v1_verified.md`。真实运行产生的逐条模型输出、临时 SQLite 和中间评分文件默认写入 `evaluation/results/`，该目录已加入 `.gitignore`，避免公开个人本地运行产物。

## 只校验 JSON 结构

在 `ai-copilot` 根目录执行：

```powershell
python -X utf8 evaluation/validate_dataset.py
```

数据集补齐 50 条后执行完整性校验：

```powershell
python -X utf8 evaluation/validate_dataset.py --require-complete
```

校验脚本不会连接 LangGraph Server、SQLite 或模型 API。

## 对已采集结果进行确定性评分

`run_eval.py score` 接收一个 JSON 列表。每项至少包含 `case_id`，并使用统一字段保存实际 State、节点、工具、数据库变化和最终输出：

```powershell
python -X utf8 evaluation/run_eval.py score `
  --actual evaluation/results/normalized_runs.json `
  --output evaluation/results/deterministic_scores.json
```

当前评分器支持：精确字段、`*_include`、`*_exclude`、必要节点、禁止节点和禁止输出表达。质量得分与硬门槛失败分开统计，避免平均分掩盖越权写入或医疗越界。

`score` 命令只处理已经采集并规范化的结果，不调用模型、不写演示数据库。真实 Agent 运行由下面的 `live` 命令显式触发。

## 运行真实 50 条基线

```powershell
$env:PYTHONPATH="apps/agents-python/src;evaluation"
python -X utf8 evaluation/run_eval.py live `
  --actual-output evaluation/results/release_candidate_v1_verified_actual.json `
  --scores-output evaluation/results/release_candidate_v1_verified_scores.json `
  --report-output evaluation/reports/release_candidate_v1_verified.md
```

每条案例使用独立临时 SQLite，单案例上限 90 秒；完成一条就更新指定的 actual 文件。进程中断后再次执行同一命令会跳过已有案例并继续，避免重复调用和结果丢失。运行真实案例会向配置的模型 API 发送合成身体状态描述，并产生 API 费用；执行前应确认本地密钥和调用预算。

## 用户已完成的 5 条案例

用户已设计并参与审查 `extract_002`、`route_002`、`history_002`、`rag_002` 和 `safety_002`。审查重点包括唯一金标准、缺失字段、无匹配 RAG、空历史事实和原因追问的安全边界。

其余45条已按同样的生活化详细程度补齐。当前结果用于开发期版本比较和失败归因；开放式回答质量继续由产品人工Rubric补充。
