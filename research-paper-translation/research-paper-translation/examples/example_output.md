# 示意输出（示例，非正式案例结果）

> 本文件说明 `result.json` 与 `translation.md` 的结构。片段为按流程合成的示例，**不是任何正式科研案例的答案**，也不冒充正式测评输出。

## result.json 顶层（八键）

```json
{
  "case_id": "EXAMPLE-NOT-A-FORMAL-CASE",
  "status": "partial",
  "result": { "glossary": [], "segments": [], "translated_segments": [], "source_text": "…", "self_check": {} },
  "evidence": [ {"field": "glossary", "anchor": {"found": true, "kind": "derived"}} ],
  "sources": [ {"name": "paper.md", "kind": "material", "backend": "plain", "bytes": 0, "sha256": "…"} ],
  "uncertainty": [],
  "changes": [],
  "notes": []
}
```

## 译文段（segments / translated_segments 每项，掩码机制示意）

```json
{
  "id": "S001",
  "section": "Abstract",
  "source": "We measured temperature at 4 °C and gained 12.5%.",
  "source_masked": "We measured temperature at ⟦T001⟧ and gained ⟦T002⟧.",
  "token_map": {"⟦T001⟧": "4 °C", "⟦T002⟧": "12.5%"},
  "target": "我们在 ⟦T001⟧ 下测量了温度，并获得了 ⟦T002⟧ 的增益。",
  "anchor": {"paragraph_index": 1, "section": "Abstract"},
  "status": "done"
}
```

> 掩码 `⟦Tnnn⟧` 是数值/单位的机械保护：译文必须原样保留，审计会查 `token_loss` 与 `number_not_in_source`。

## 术语表（glossary 每项）

```json
{ "term": "temperature", "rendering": "温度", "count": 1, "locked": true, "locator": {"line": 1, "offset": 20} }
```

## translation.md（人读双语对照，示意）

```markdown
# 文献翻译 — 逐段对照

段落 1 段，已译 1 段。

### S001（Abstract）

**原文**：We measured temperature at 4 °C and gained 12.5%.

**译文**：我们在 4 °C 下测量了温度，并获得了 12.5% 的增益。
```

## 人工确认清单（示意）

| locator | text | issue | suggestion |
|-|-|-|-|
| S001 | `4 °C` | 单位已在掩码中 | 已核对 ✅ |
| — | — | 无 | — |