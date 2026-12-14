# 输出契约与结果结构（references/output-contract.md）

本文件定义 `result.json` 的**权威结构**，与平台 `case.json` 的 `output_contract` 对齐。`output_contract` 中出现的每个键必须逐字回显并填写；本文件是默认骨架与内部字段说明。

## 顶层固定八键

| 字段 | 类型 | 说明 |
|-|-|-|
| `case_id` | string | 取自 `case.json` |
| `status` | string | `success` / `partial` / `refuse`，与 `result.self_check.case_status` 语义一致（`success`↔`complete`，`partial`↔`partial`） |
| `result` | dict | 业务内容，见下 |
| `evidence` | list | 每条契约字段的锚点与来源 |
| `sources` | list | 输入材料清单（name/kind/backend/bytes/sha256） |
| `uncertainty` | list | 不确定项 |
| `changes` | list | 变更记录（kind/before/after/where/reason） |
| `notes` | list | 交付说明 |

## result 内字段

| 字段 | 说明 |
|-|-|
| `glossary` | **契约字段**。`term` / `rendering`（定稿译名）/ `count` / `locked` / `locator` |
| `segments` | **契约字段**。`id`（S001 起连续）/ `section` / `source` / `source_masked` / `token_map` / `target` / `anchor` / `status` |
| `translated_segments` | **契约字段**。与 `segments` 同构，作双语对照视图 |
| `source_text` | **契约字段**。本次运行的完整源文 |
| `segment_count` | 段落总数 |
| `translation_units` | 精简逐段对照（id/section/target） |
| `glossary_size` | 术语条数 |
| `numbers_index` | 逐段数字索引（id/section/values） |
| `citation_map` | 源文引用标记 |
| `untranslated_regions` | 未译区域统计 |
| `requested_scope` | 请求范围（章节/段号清单/段数） |
| `request_summary` | 题面要求与语向 |
| `request_coverage` | 逐条要求回答登记（request/state/field/fields/match） |
| `request_coverage_summary` | 覆盖统计（asks/answered/ratio） |
| `literal_gaps` | 无法直译的字面片段登记（id/page/kind/span/why） |
| `translation_brief` | 翻译规则与语向 |
| `baseline` | 翻译任务书文本（规则 + 术语表 + 待回填段号） |
| `audit_template` | 回填模板（required_fields/optional_fields） |
| `translation_audit` | 机械审计（passed/issues/counts） |
| `markdown` | 逐段对照的可读 Markdown |
| `summary` | 一句话摘要 |
| `self_check` | 自检（parse_status/case_status/verification/axes） |
| `run` | 本次运行状态与产物清单 |

## 掩码标记约定

数字、百分比、带单位数量、引用编号、行内公式在 `source_masked` 中以 `⟦T001⟧`… 隔离，`token_map` 记录 `⟦Tnnn⟧ → 字面值`；译文**原样保留掩码**，不得改写为数字。掩码编号全局唯一，与段号 `S001+` 不同命名空间。

```
原文：report a 12.5% nDCG gain
掩码：report a ⟦T001⟧ nDCG gain
映射：{"⟦T001⟧": "12.5%"}
```

## 审计问题类型

| type | 含义 | 处置 |
|-|-|-|
| `empty_translation` | 该段译文为空 | 补齐才能标 success |
| `token_loss` | 译文丢失掩码标记 | 补回原标记 |
| `number_not_in_source` | 译文出现源文没有的数字 | 核对来源或删除 |
| `glossary_unlocked` | 术语未定稿译名 | 填 `glossary[].rendering` |
| `segment_id_gap` | 段号不连续 | 按顺序重排 |

## output_contract 回显规则

1. 从 `case.json` 取 `output_contract` 的键名清单（本题固定为 `glossary`/`segments`/`translated_segments`/`source_text`）。
2. 每个键原样放进 `result`（脚本已自动完成），不得漏写、改名。
3. 值类型按 `output_contract` 说明填写；无说明时用本文件对应字段。
4. 未知键无法判断含义时，填最佳努力结构化值并在 `notes` 说明「按默认结构理解」，不臆造。