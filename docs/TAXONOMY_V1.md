# BodyLog Taxonomy v1

## 目标

BodyLog Taxonomy 用于把用户的生活化表达转换为稳定代码，支持 SQLite 精确查询、趋势统计和阶段回顾。它服务于个人身体状态记录，不提供疾病诊断或医学编码结论。

## 架构位置

```text
用户原文
→ LLM Structured Output 候选值
→ Taxonomy 确定性归一化
→ RecordDraft
→ 用户确认
→ SQLite 规范代码
```

RAG 不承担标签归一化。RAG 在规范标签确定后检索审核知识资料，为通用健康知识卡提供依据。

## 设计依据

1. 原微信小程序已有5类身体状态，原代码保持不变以兼容已有记录。
2. 50条 Benchmark 和真实模型失败输出提供生活化同义词样本。
3. SNOMED CT 的 Clinical Finding 概念用于参考“可观察身体状态”和“疾病诊断”的边界。
4. ICD-11 用于理解标准化记录价值；当前版本不导入完整疾病分类。

参考资料：

- SNOMED International, Clinical Finding and Disorder: https://docs.snomed.org/snomed-ct-specifications/snomed-ct-editorial-guide/readme/authoring/domain-specific-modeling/clinical-finding-and-disorder
- WHO, ICD-11: https://www.who.int/news-room/fact-sheets/detail/icd-11

## 版本状态

- 版本：`1.0`
- 状态：已冻结
- 确认日期：2026-08-14
- 变更规则：新增、删除、合并或修改规范代码时，必须更新版本号、评测数据、别名测试和决策日志。

## 主状态词表（已冻结，31类）

### 原小程序兼容类型

| 代码 | 展示名称 |
|---|---|
| `abdominal_pain` | 腹痛 |
| `headache` | 头疼 |
| `insomnia` | 失眠 |
| `eye_strain` | 眼疲劳 |
| `neck_shoulder_pain` | 颈肩痛 |

### 头面、睡眠与全身感受

| 代码 | 展示名称 |
|---|---|
| `dizziness` | 头晕 |
| `fatigue` | 疲惫乏力 |
| `tinnitus` | 耳鸣 |
| `feverish` | 发热感或畏寒 |

### 口、鼻、咽和牙齿

| 代码 | 展示名称 |
|---|---|
| `sore_throat` | 咽喉不适 |
| `nasal_discomfort` | 鼻部不适 |
| `oral_ulcer` | 口腔溃疡 |
| `tooth_discomfort` | 牙齿不适 |

### 呼吸和胸部感受

| 代码 | 展示名称 |
|---|---|
| `cough` | 咳嗽 |
| `chest_discomfort` | 胸部不适 |
| `breathing_discomfort` | 呼吸不适 |
| `palpitations` | 心慌或心跳明显 |

严重胸痛、明显呼吸困难等表达仍由前置安全节点优先路由，不因存在记录标签而降低求助提示。

### 消化和排便

| 代码 | 展示名称 |
|---|---|
| `abdominal_bloating` | 腹胀 |
| `nausea` | 恶心 |
| `vomiting` | 呕吐 |
| `diarrhea` | 腹泻 |
| `constipation` | 排便困难 |
| `acid_reflux` | 反酸或烧心 |

### 肌肉、关节和肢体

| 代码 | 展示名称 |
|---|---|
| `back_pain` | 背部或腰部不适 |
| `muscle_soreness` | 肌肉酸痛 |
| `muscle_cramp` | 肌肉抽筋 |
| `joint_discomfort` | 关节不适 |
| `limb_numbness` | 肢体麻木 |

### 生理期和皮肤

| 代码 | 展示名称 |
|---|---|
| `menstrual_discomfort` | 生理期不适 |
| `skin_itching` | 皮肤瘙痒 |
| `skin_rash` | 皮肤起疹 |

## 主状态选择规则

1. 每条草稿只保存一个主状态，与现有小程序和 SQLite 数据模型兼容。
2. 用户明确说“主要是”时，以用户选择为准。
3. 有明确部位疼痛时，疼痛状态优先。例如“小腹隐痛”使用 `abdominal_pain`，生理期进入 `menstrual_related` 情景。
4. “肚子胀且隐痛”使用 `abdominal_pain`，腹胀进入 `bloating` 感觉标签。
5. 多个状态主次不清时返回 `null` 并追问，禁止将多个代码拼进一个字符串。
6. 其他明确事实保存在 `note`；未来可评估增加 `related_symptom_types`。
7. 未知状态保留原文，避免错误强映射。

## 模型与程序职责

- 模型：理解自然语言、选择候选主状态、提取感觉和情景、保留备注事实。
- 程序：别名归一化、去重、未知值保留、数据库写入前再次校验。
- 用户：在 HITL 卡片中确认、修改或取消；未经确认不得保存。

## 当前限制

- 31类是当前演示版本的受控集合，不能宣称覆盖全部身体状态。
- 单主状态会减少多状态事件的查询完整性，例如“腹痛后腹泻”当前以腹痛为主，腹泻保留在备注。
- 原小程序 UI 仍只有5个图标选项；新增类型暂用于 Web AI Copilot，接回小程序前需要补充展示和云函数白名单。
- `symptom_type` 当前仍是字符串 Schema；后续可评估 Pydantic Enum，但需要先验证千问兼容接口的 Structured Output 稳定性。
