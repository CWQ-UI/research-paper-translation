---
name: research-paper-translation
description: Use when 需要翻译科研论文、论文中译/英译中、产出双语对照或做译文核验时。术语表驱动的段落级文献翻译：确定性脚本先做切段、数字/单位/引用掩码、术语抽取与题面覆盖登记，调用方按预算回填译文，逐段核验并输出符合平台契约的 result.json。
---

# 科研论文翻译（术语锁定 + 双语对照 + 可核验）

把科研论文（PDF/Markdown/TeX/纯文本）翻译成逐段双语对照结果，重点保障：**术语稳、段落全、关系准、可核验**。本技能是工作流，不是预设答案；必须读 `/input` 实际材料，不从标题或领域标签补造内容。

## 入口与自动产出（先跑脚本，不手工拼 JSON）

```bash
python run.py --input /input --output /app/output --work /app/work
```

`run.py` 与本 SKILL.md 同目录（评测环境为 `/skills/weekly-skill/run.py`）。若 `python run.py` 找不到，先定位：`ls /skills/*/run.py /app/submission/run.py 2>/dev/null` 或 `find / -name run.py 2>/dev/null | head`，再用完整路径执行。其余脚本与 `references/` 相对本目录解析。

`run.py` 调用 `scripts/solve.py` 做一次**确定性运行（零模型请求）**，产出 `/app/output/result.json` 骨架与 `/app/work/fill.json` 回填模板：

- **段落切分** `segments`：每段 `id`（S001 起连续）、`section`、`anchor`（段落序号 + 章节）、`source`；
- **掩码锚点** `source_masked` / `token_map`：数字、百分比、带单位数量、引用编号、行内公式替换为 `⟦T001⟧`…，译文侧原样保留；
- **术语表** `glossary`：`term` / `rendering`（译名）/ `count` / `locked` / `locator`，内置高置信度词自动定稿，其余待调用方回填；
- **数字索引** `numbers_index`、**引用表** `citation_map`；
- **题面覆盖** `request_coverage` / `request_coverage_summary`：从 `output_contract` 每个字段推出一条要求并登记回答状态；
- **自检** `self_check`：`parse_status` / `case_status` / `verification` / 六轴度量。

调用方的职责是**核对与补正**（回填译文与未定稿译名），不是重做结构化提取。

## 工作流

1. **盘点**：读 `/input/case.json`（`case_id`、`output_contract`）与 `/input/task.md`；确定语种、范围、要交付的字段。材料缺段/不可读就标缺口，不代填。
2. **提取**：跑 `run.py` 生成骨架。核对段号连续、掩码是否把数字/单位/引用正确隔离、`result.json` 顶层八键与契约字段齐全。
3. **回填**：编辑 `/app/work/fill.json`——为每段写 `target` 译文，为 `glossary` 中 `locked=false` 的术语写 `rendering`。按预算分档（见下）。
4. **定稿**：跑 `python run.py ... --finalize`，合并回填、重跑审计、更新 `self_check`/`status` 并写出最终 `result.json` 与 `translation.md`。
5. **复核**：读审计报告，回修 `empty_translation` / `token_loss` / `number_not_in_source` / `glossary_unlocked` / `segment_id_gap`，再 `--finalize` 一次。

## 预算分档（重要）

评测环境请求数上限 64、墙钟 900 秒；逐段精译整篇会耗尽预算被中止。优先级：

1. **必须**：跑一次 `run.py`；核对掩码守恒与顶层八键/契约字段齐全；`status` 与 `self_check.case_status` 语义一致（有未译段不得标 `success`/`complete`）。
2. **优先**：补齐 `Abstract`、`Introduction`、`Results` 关键段 `target`；为未定稿术语补 `rendering`。
3. **可延后**：其余段精修、风格统一、逐段译法依据。

预算不足时：**宁可交付「关键段已译 + 其余段 `status:pending` + 待办清单」，也不因逐段翻译而中断**。交付物必须完整可读。

## 翻译规则（回填 target 时逐条遵守）

1. 逐段翻译，不合并、不拆分、不省略；维持原段落边界与 `id`。
2. 术语按 `glossary[].rendering` 固定；全篇不得同词异译，改译名必须回改全文并记 `changes`。
3. 数字、单位、百分比、模型名、数据集名原样保留，不改写不换单位。
4. 引用标记 `[n]`、`(Author, Year)` 原样保留在对应位置。
5. 公式符号、变量名、代码标识符不翻译；图片公式标 `[公式图片，第 n 页]`。
6. 所有 `⟦Tnnn⟧` 掩码**原样保留**，不得改写为数字本身。
7. 译文句序可调整以符合中文，但否定、限定、情态、因果/相关、让步/对比、指代对象不得改变：区分 `not all/none`、`may/must`、`caused by/associated with`、`whereas/although`、未发现证据/已证明不存在。
8. 原文没有的内容不增补；原文含糊处保留含糊并列入 `uncertainty`。
9. 无法翻译的段保留 `id` 与 `status:pending`，在 `notes` 写明原因，不删除条目。

## 核对清单

- `result.json` 顶层八键：`case_id` / `status` / `result` / `evidence` / `sources` / `uncertainty` / `changes` / `notes`。
- 契约四字段在 `result` 内：`glossary` / `segments` / `translated_segments` / `source_text`。
- 每段 `source`↔`target` 一一对应，`id` 顺序一致，掩码守恒（无 `token_loss`）。
- 术语表 `term/rendering/count/locked` 齐全，同概念全篇一致。
- 数字/单位/公式/引文/否定/限定已对照；`request_coverage` 每条 `answered` 或 `partial`（`partial` 写原因）。
- `status` 与 `self_check.case_status` 一致：存在 `empty_translation` 时不得标 `success`。

## 失败处理

| 情况 | 处置 |
|-|-|
| 无文字层（扫描件） | 标 `refuse`/`partial`，渲染+OCR 后重跑；OCR 可疑字符进 `uncertainty`，不用 OCR 猜测冒充原文 |
| 公式/表格为图片 | 保留占位标记并列入 `literal_gaps` |
| 术语表内部冲突 | 列出冲突条目，不自行选一个 |
| 原文为空/不可读 | `status:partial` 并说明原因，不产出空壳 `success` |
| 材料只有 PDF 且 `pdftotext` 不可用 | 先用 `pdf-text-tool`/`pdf-render-tool`+`ocr-tool` 抽成文本再重跑 |

## 触发边界

触发：`/input` 存在真实科研材料（论文文本/PDF/稿件/文献库/LaTeX 工程），且任务要求产出逐段译文或双语对照并回到原文定位。
不触发：只问文献内容、不要求译文或双语对照；不按题目标签臆造原文。

## 硬性规则

1. 术语表必须来自真实原文抽取，译名必须定稿，不能只写在提示里。
2. 数字、单位、引用编号、公式与原文逐一对齐；掩码标记原样保留。
3. 不凭印象补译原文没有的句子；读不出的段保留 `id` 并写明原因。
4. `status` 必须与 `self_check.case_status` 语义一致（有未译段/审计问题不得标 `success`/`complete`）。
5. 只输出契约要求的文件与字段，不添加无关产物。

## 最小调用示例（示意，非正式案例）

```text
输入：/input/case.json（case_id + output_contract 四字段）+ /input/paper.md
调用：python run.py --input /input --output /app/output --work /app/work
示意：S001 | source: "We measured temperature at 4 °C." | source_masked: "… at ⟦T001⟧." | target: "我们在 ⟦T001⟧ 下测量了温度。"
```

示例只说明双语对齐与掩码机制，不是任何固定案例的答案。
