# 阅读03｜文献翻译 — 提交说明

## 好任务

科研论文翻译的真实难点不在“通顺”，而在“不失真”。基础 Agent 直译常见三类失败：同一术语在标题、摘要、正文、图注中译名前后不一（术语漂移）；长文跨页跨栏时漏段、错位或重复（完整度损坏）；数字、单位、公式编号、图表与文献引用被增删改号，否定与限定关系被反转（事实失真）。这些错误比“不够地道”危害大得多——读者会基于错误读数或错误引用做判断，且译文无法指回原文复核。因此本题要求把“翻译”升级为“可回指、可机检、术语被强制执行的逐段双语对照交付”，是科研阅读与学术翻译工程的真实刚需。

## 好作品

提交的 Skill 名为 `research-paper-translation`。核心架构是**确定性脚本 + LLM 回填分离**：`scripts/solve.py` 零模型请求完成切段、掩码、术语抽取、审计与自检，调用方（LLM）只回填 `target` 译文与未定稿译名——把「术语稳、段落全、关系准、可核验」交给可重复运行的代码保证，把 64 次请求/900 秒预算全部留给真正的语义翻译。

**怎么用**：读 `case.json`/`task.md` → `python run.py` 生成 `result.json` 骨架与 `fill.json` 模板 → 回填译文/译名 → `--finalize` 合并重审计 → 按审计报告回修。

**关键设计（基础 Agent 通常不具备的能力）**：
- **掩码机械保护**：数字、百分比、带单位数量、引用编号、行内公式在 `source_masked` 中替换为 `⟦Tnnn⟧` 并由 `token_map` 记录字面值；译文必须原样保留掩码，审计查 `token_loss`（丢失掩码）与 `number_not_in_source`（译文出现源文没有的数字），从机制上杜绝数值被改写。
- **术语表强制**：`glossary` 每项 `term/rendering/count/locked/locator`，内置高置信度术语自动定稿，其余交调用方定稿；`rendering` 全篇唯一，审计查 `glossary_unlocked`。
- **段号与锚点**：`S001` 起连续 + `anchor`（段落序号/章节）+ 审计查 `segment_id_gap`；跨页断句按语义合并，不臆造补全。
- **契约对齐**：`result.json` 顶层八键（`case_id/status/result/evidence/sources/uncertainty/changes/notes`）+ 契约四字段（`glossary/segments/translated_segments/source_text`），`request_coverage` 逐条登记题面要求回答状态。
- **诚实自检**：`self_check` 六轴（完成率/可核验/覆盖/正确性/成本/解析），`correctness.measured=false`（无标准答案不猜测），`status` 与 `case_status` 强制一致——有未译段绝不标 `success`。

**资源**：`SKILL.md`（编排）、`run.py` + `scripts/solve.py`（纯标准库、无第三方依赖、无网络）、`references/`（output-contract / terminology-policy / verification-checklist 三份规范）、`assets/term_table_template.yaml`、`examples/`（标注为示例）、`README.md`。

## 好效果

本提交聚焦“让增益可验证”，不虚构分数。正式对照由平台用 3 个固定案例分别跑基础 Agent 与加载本 Skill 的 Agent；质量与效率增益以下列**可复核记录**为证据：

- **术语一致率**：`glossary` 锁定 + 审计 `glossary_unlocked`，同词异译直接暴露，把一致性从“拼运气”变成“可查”。
- **长文完整率**：`S001` 连续段号 + `segment_id_gap` 审计 + `empty_translation` 完成度，跨页按语义合并，杜绝漏段/错位/重复。
- **事实准确率**：掩码保护数字/单位/引用 + `token_loss`/`number_not_in_source` 审计 + 逻辑关系八条显式规则（否定/限定/情态/因果/让步/指代），把失真点集中到人工确认清单。
- **可核验性**：每段带 `anchor` 与掩码 `token_map`，`request_coverage` 逐条回答登记，`evidence` 逐字段锚点——评审可逐条复核。
- **效率增益**：结构化提取零模型请求、一次运行产出全部骨架，LLM 只做语义翻译，显著减少分段整理、查术语、对照排版与逐段校对的重复劳动。

自查口径与复用方法见 `README.md` 与 `references/`（依赖、调用步骤、段号/术语/掩码约定、限制与失败处理）。机械审计定位是“辅助 + 人工复核”，不替代人工把关节；`correctness.measured=false` 是对「无法自测正确性」的如实声明。
