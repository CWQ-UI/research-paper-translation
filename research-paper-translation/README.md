# research-paper-translation 使用与方法说明

科研论文**双语对照翻译** Skill。思路：**确定性脚本先做结构化提取（切段/掩码/术语/审计），LLM 只回填译文与译名**，再机械审计，保证术语稳、段落全、关系准、可核验，并产出符合平台契约的 `result.json`。

## 目录与资源

| 路径 | 用途 |
|-|-|
| `SKILL.md` | 技能本体：入口、预算分档、翻译规则、核对清单、失败处理 |
| `run.py` | 入口脚本（`python run.py --input /input --output /app/output`） |
| `scripts/solve.py` | 确定性引擎：切段、掩码、术语抽取、审计、自检（零模型请求） |
| `references/output-contract.md` | `result.json` 八键 + 契约四字段 + 掩码 + 审计类型 |
| `references/terminology-policy.md` | 术语表硬约束、缩写、专名、数字日期、多义 |
| `references/verification-checklist.md` | 五类审计、人工对照、正确性边界声明 |
| `assets/term_table_template.yaml` | 术语表字段说明 |
| `examples/` | 示意输入/输出（标注为示例） |

## 依赖与版本

Python 3.8+（仅标准库），无第三方依赖，无网络。PDF 文本提取优先系统 `pdftotext`；扫描页用运行时 `pdf-render-tool` + `ocr-tool` 抽成文本后重跑。

## 完整调用步骤

1. **盘点**：读 `/input/case.json` 与 `/input/task.md`，确认语种、范围、`output_contract`。
2. **提取**：`python run.py --input /input --output /app/output --work /app/work` 生成 `result.json` 骨架 + `/app/work/fill.json` 模板。
3. **回填**：编辑 `/app/work/fill.json`——每段 `target` 译文、未定稿术语的 `rendering`。
4. **定稿**：`python run.py --input /input --output /app/output --work /app/work --finalize` 合并回填、重跑审计、写出最终 `result.json` 与 `translation.md`。
5. **复核**：读 `result.translation_audit.issues`，回修后再次 `--finalize`。

## 关键方法

- **掩码保护**：数字/单位/百分比/引用/行内公式 → `⟦Tnnn⟧` + `token_map`；译文原样保留，审计查 `token_loss` / `number_not_in_source`。
- **术语锁定**：内置高置信度术语自动定稿，其余 `locked=false` 交调用方；`glossary[].rendering` 全篇唯一，改译名回改全文。
- **确定性分离**：结构化提取零模型请求，LLM 预算只花在语义翻译上。
- **题面覆盖**：`request_coverage` 逐条登记 `output_contract` 字段的回答状态。
- **诚实自检**：`self_check.axes.correctness.measured=false`（无标准答案），只报告可核对项。

## 适用场景与限制

- 适用：英→中科研论文/综述/章节的逐段双语对照与译文核验（`case.json` 指定方向时按指定）。
- 限制：图片内文字需 OCR 并标不确定；术语一义性依赖语境；机械审计是辅助，不验证语义，可能因数字本地化/译文改述/一词多义误报，须人工复核。

## 失败处理

无文字层→`refuse`/`partial` + 渲染 OCR 后重跑；公式/表格图片→占位 + `literal_gaps`；术语冲突→列出不自行选；原文空/不可读→`partial` 并说明；仅 PDF 且 `pdftotext` 不可用→先抽文本再重跑。

## 自查方法

1. `result.json` 顶层八键 + 契约四字段齐全。
2. 段号 S001 连续、`source`↔`target` 一一对应、掩码守恒。
3. `status` 与 `self_check.case_status` 一致；有 `empty_translation` 不标 `success`。
4. `request_coverage` 每条 `answered` 或 `partial`（写明原因）。