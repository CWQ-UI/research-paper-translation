# 校验清单（references/verification-checklist.md）

逐段对照、逐项核验是硬约束。分三层：**脚本审计（自动）**、**人工对照（必做）**、**人工确认清单（输出）**。

## 脚本审计（scripts/solve.py 的 --finalize）

```bash
python run.py --input /input --output /app/output --work /app/work
# 回填 /app/work/fill.json 后：
python run.py --input /input --output /app/output --work /app/work --finalize
```

`--finalize` 合并回填并重跑五类机械审计，写进 `result.translation_audit` 与 `self_check`。机械审计是辅助，**不验证语义，也不代表翻译准确率**。

| type | 检查 | 硬/告警 |
|-|-|-|
| `empty_translation` | 每段 target 非空 | 硬（存在即 status=partial） |
| `token_loss` | 每段的 ⟦Tnnn⟧ 掩码在译文中原样保留 | 硬 |
| `number_not_in_source` | 译文未出现源文没有的数字 | 告警 |
| `glossary_unlocked` | 术语表 rendering 已定稿 | 告警 |
| `segment_id_gap` | 段号 S001 起连续 | 硬 |

## 人工对照（脚本覆盖不了，必须做）

- **覆盖完整**：分段总数 = 原文自然段 + 图注 + 表头 + 公式块 + 参考文献条目数；无漏段/重复/错位。
- **公式与编号**：公式原文保留、`(N)` 编号保留；图片公式标 `[公式图片，第 n 页]`。
- **逻辑关系**：逐段核对「不能漂移的信息」——
  - 否定/限定：`not all`/`none`、`may`/`must`、`only if`/`unless`、`at least`/`up to`；
  - 情态/证据强度：`suggest`/`demonstrate`/`may indicate`；
  - 因果 vs 相关：`caused by`/`associated with`；
  - 让步/对比：`whereas`/`although`/`despite`；
  - 未发现证据 vs 已证明不存在；
  - 指代对象与比较对象、分母、实验条件。
- **翻译腔**（次要，不损忠实度）：被字句泛滥、连接词堆砌、定语过长、`之一`滥用、`的`密度过高、名词化过度。

## 人工确认清单（/app/work/human_review.md → 并入 uncertainty）

| locator | text | issue | suggestion |
|-|-|-|-|
| page 2, formula (3) | 公式为图片 | 内容未转写 | 对照原 PDF 补 LaTeX |
| S003 | `which` 指代 | 上下文无法确定 | 保留「其」并标注待确认 |

汇集所有 `uncertain` 项、审计告警、OCR 可疑字符、无法判断的指代。**不确定项不写成事实。**

## 失败处置

- `empty_translation`/`token_loss`/`segment_id_gap` → 回修后重跑 `--finalize`。
- `number_not_in_source` → 核对该段：译文把掩码改成了数字，或引入了源文没有的数值。
- `glossary_unlocked` → 补 `rendering` 并确认全篇一致。
- 仍无法确认 → 标 `partial` + `uncertainty`，如实交付。

## 正确性边界（如实声明）

本机没有评分方标准答案，`self_check.axes.correctness.measured` 必须为 `false` 并说明原因；只报告可核对项（锚点、数字、引文、掩码守恒），**不以猜测填充**。不要为消除告警而破坏正确译文，也不把零发现写成「准确率 100%」。