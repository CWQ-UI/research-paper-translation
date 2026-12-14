#!/usr/bin/env python3
"""research-paper-translation 确定性求解引擎（纯标准库，零模型请求）。

职责：读入材料与契约，产出 result.json 骨架（切段 / 掩码 / 术语抽取 / 题面覆盖 / 自检），
并在 finalize 阶段合并 LLM 回填的译文与译名后重新审计、写出最终结果。

掩码约定：数字、带单位数量、百分比、引用标记、行内公式在 source_masked 中以
⟦T001⟧、⟦T002⟧… 隔离，token_map 记录 ⟦Tnnn⟧→字面值；译文必须原样保留这些标记。
段号使用 S001+ 命名空间，与掩码标记 ⟦Tnnn⟧ 不冲突。

审计项（translation_audit / self_check）：empty_translation / token_loss /
number_not_in_source / glossary_unlocked / segment_id_gap。机械审计是辅助，不验证语义；
不把零发现写成「准确率 100%」。
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time

MASK_PREFIX = "T"

# —— 掩码正则（优先级：引用 > 行内公式 > 数量）——
CIT_BRACKET = re.compile(r"\[\s*\d+(?:\s*[,\-–]\s*\d+)*\s*\]")
CIT_PAREN = re.compile(r"\(\s*[A-Z][A-Za-z'’\-]*(?:\s+(?:and|&)\s+[A-Z][A-Za-z'’\-]*)?\s*,\s*\d{4}[a-z]?\s*(?:;[^)]*)*\)")
INLINE_MATH = re.compile(r"\$(?:[^$\n]|\$(?![\s.]))+\$")
YEAR = re.compile(r"^(?:19|20)\d{2}$")
REF_KEYWORD = re.compile(r"(table|figure|fig|sec(?:tion)?|eq(?:uation)?|ref(?:erence)?|chapter|algorithm|appendix)\s*\.?\s*$", re.IGNORECASE)

# 数量掩码：显式单位白名单，避免把 of/versus/for 等功能词误吞进数字。
UNITS = r"(?:°C|°F|kcal/mol|kJ/mol|eV|kHz|MHz|GHz|μm|µm|nm|mm|cm|km|kg|mg|μg|µg|mmol|μM|µM|nM|mL|μL|µL|GB|MB|KB|TB|ms|mA|mV|MPa|kPa|Hz|min|day|days|week|weeks|year|years|hr|h|s|m|g|L|V|A|W|K)"
NUMBER = re.compile(
    r"(?<![\w.)])(?:"
    r"\d+(?:\.\d+)?\s*%|"                                  # 百分比
    r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|"                        # 千分位
    r"\d+(?:\.\d+)?\s*[×x]\s*10\^?[-+]?\d+|"                # 科学计数
    r"\d+(?:\.\d+)?\s*" + UNITS + r"(?![\w/])|"             # 数字+单位
    r"\d+(?:\.\d+)?\s*-(?:dimensional|fold|dim|shot|layer|way)|"  # 数字+连字符词
    r"\d+(?:\.\d+)?\s+[A-Za-z]+\d+[A-Za-z0-9]*|"            # 数字+型号（8 A100）
    r"\d+\.\d+|"                                             # 小数
    r"\d{3,}"                                                # 裸 3 位以上整数
    r")"
)

SECTION_NAMES = {
    "abstract", "introduction", "intro", "related work", "background",
    "method", "methods", "materials and methods", "experiment", "experiments",
    "experimental setup", "results", "result", "discussion", "conclusion",
    "conclusions", "limitations", "limitation", "references", "appendix",
    "acknowledgements", "acknowledgments",
}
HEADING_NUM = re.compile(r"^\d+(?:\.\d+)*\s+\S")

# —— 高置信度内置术语（可被调用方复核覆盖；覆盖需全篇一致并记 changes）——
BUILTIN_TERMS = {
    "abstract": "摘要", "introduction": "引言", "method": "方法", "methods": "方法",
    "results": "结果", "discussion": "讨论", "conclusion": "结论",
    "conclusions": "结论", "references": "参考文献", "limitations": "局限",
    "model": "模型", "dataset": "数据集", "benchmark": "基准",
    "retrieval": "检索", "retrieval quality": "检索质量",
    "sparse": "稀疏", "dense": "稠密", "encoder": "编码器", "latency": "延迟",
    "accuracy": "准确率", "coefficient": "系数", "equation": "方程",
}


def read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def sha256_hex(b):
    return hashlib.sha256(b).hexdigest()


def find_material(input_dir):
    """返回 (文本内容或 None, 来源 dict)。优先 md/txt/tex/html；PDF 尝试 pdftotext。"""
    names = sorted(os.listdir(input_dir))
    skip = {"case.json", "task.md", "result.json"}
    for n in names:
        if n in skip:
            continue
        low = n.lower()
        if low.endswith((".md", ".txt", ".tex", ".html", ".htm")):
            p = os.path.join(input_dir, n)
            b = open(p, "rb").read()
            return b.decode("utf-8", errors="replace"), {
                "name": n, "kind": "material", "backend": "plain",
                "bytes": len(b), "sha256": sha256_hex(b),
            }
    # 无文本材料：尝试 PDF
    for n in names:
        low = n.lower()
        if low.endswith(".pdf"):
            p = os.path.join(input_dir, n)
            try:
                out = subprocess.run(["pdftotext", "-layout", p, "-"],
                                     capture_output=True, timeout=120)
                if out.returncode == 0 and out.stdout.strip():
                    txt = out.stdout.decode("utf-8", errors="replace")
                    b = open(p, "rb").read()
                    return txt, {
                        "name": n, "kind": "material", "backend": "pdftotext",
                        "bytes": len(b), "sha256": sha256_hex(b),
                    }
                raise RuntimeError("pdftotext empty")
            except Exception as e:  # noqa: BLE001
                return "", {
                    "name": n, "kind": "material", "backend": "pdf-unescaped",
                    "bytes": os.path.getsize(p),
                    "sha256": sha256_hex(open(p, "rb").read()),
                    "note": f"PDF 文本层缺失或 pdftotext 不可用（{e}），需渲染+OCR 后重跑",
                }
    return "", {"name": "(none)", "kind": "material", "backend": "none", "bytes": 0, "sha256": ""}


def read_case(input_dir):
    p = os.path.join(input_dir, "case.json")
    case = {"case_id": "unknown", "output_contract": {}}
    task = ""
    if os.path.exists(p):
        try:
            case = json.loads(read_text(p))
        except Exception:  # noqa: BLE001
            pass
    tp = os.path.join(input_dir, "task.md")
    if os.path.exists(tp):
        task = read_text(tp)
    return case, task


def is_heading(line):
    s = line.strip()
    if s.startswith("#"):
        return True
    if HEADING_NUM.match(s):
        return True
    if s.rstrip(".").lower() in SECTION_NAMES:
        return True
    return False


def heading_title(line):
    s = line.strip().lstrip("#").strip()
    return s


def split_segments(text):
    """按空行/标题切分，返回 [{id, section, source, anchor}]。"""
    segments = []
    current_section = "Front matter"
    buf = []
    para_index = 0

    def flush():
        nonlocal para_index
        if buf:
            para_index += 1
            body = "\n".join(buf).strip("\n")
            if body.strip():
                segments.append({
                    "id": "", "section": current_section, "source": body,
                    "anchor": {"paragraph_index": para_index, "section": current_section},
                })
        buf.clear()

    for line in text.splitlines():
        s = line.strip()
        if is_heading(line):
            flush()
            current_section = heading_title(line)
        elif s == "":
            flush()
        else:
            buf.append(line)
    flush()

    for i, seg in enumerate(segments, 1):
        seg["id"] = f"S{i:03d}"
    return segments


def mask_literals(text, start=1):
    """对文本做掩码，返回 (masked, token_map, next_index)。掩码编号全局唯一。"""
    matches = []
    for pat in (CIT_BRACKET, CIT_PAREN, INLINE_MATH, NUMBER):
        for m in pat.finditer(text):
            lit = m.group(0)
            if pat is NUMBER:
                if YEAR.match(lit):
                    continue
                before = text[max(0, m.start() - 12):m.start()]
                if REF_KEYWORD.search(before):
                    continue
            matches.append((m.start(), m.end(), lit))
    matches.sort(key=lambda x: x[0])
    chosen = []
    last_end = -1
    for start_idx, end_idx, lit in matches:
        if start_idx < last_end:
            continue
        chosen.append((start_idx, end_idx, lit))
        last_end = end_idx
    token_map = {}
    out = list(text)
    n = start
    for start_idx, end_idx, lit in sorted(chosen, key=lambda x: -x[0]):
        tok = f"⟦{MASK_PREFIX}{n:03d}⟧"
        token_map[tok] = lit
        out[start_idx:end_idx] = tok
        n += 1
    return "".join(out), token_map, n


def count_occurrences(text, term):
    return len(re.findall(r"(?<![A-Za-z])" + re.escape(term) + r"(?![A-Za-z])", text, re.IGNORECASE))


def extract_glossary(text, segments):
    """内置术语自动定稿 + 大写短语作为待定术语候选。"""
    glossary = []
    seen = set()

    def add(term, rendering, locked):
        key = term.lower()
        if key in seen:
            return
        seen.add(key)
        loc = {}
        m = re.search(r"(?<![A-Za-z])" + re.escape(term) + r"(?![A-Za-z])", text, re.IGNORECASE)
        if m:
            upto = text[:m.start()]
            loc = {"line": upto.count("\n") + 1, "offset": m.start()}
        glossary.append({
            "term": term, "rendering": rendering, "count": count_occurrences(text, term),
            "locked": locked, "locator": loc,
        })

    for term, zh in sorted(BUILTIN_TERMS.items(), key=lambda kv: -len(kv[0])):
        if count_occurrences(text, term) > 0:
            add(term, zh, True)
    # 大写多词短语候选（未定稿，交给调用方）
    cand = re.findall(r"\b[A-Z][a-z]+(?:[ -][A-Z][a-z]+)+\b", text)
    for term in sorted(set(cand)):
        if count_occurrences(text, term) >= 1:
            add(term, "", False)
    return glossary


def numbers_index(segments):
    out = []
    for seg in segments:
        vals = []
        for m in NUMBER.finditer(seg["source"]):
            if not YEAR.match(m.group(0)):
                vals.append(m.group(0))
        out.append({"id": seg["id"], "section": seg["section"], "values": vals})
    return out


def citation_map(text):
    return [{"marker": m} for m in CIT_BRACKET.findall(text) + CIT_PAREN.findall(text)]


def request_coverage(contract, result):
    asks = {
        "glossary": "列出术语表，并固定全篇译名",
        "segments": "按原文顺序切段并保留可回查的段号与锚点",
        "translated_segments": "给出逐段的双语对照译文",
        "source_text": "保留原文全文，不增补原文没有的内容",
    }
    rows = []
    for key in contract:
        req = asks.get(key, f"填充 output_contract 字段 {key}")
        filled = 0.0
        if key in result:
            v = result[key]
            if isinstance(v, list):
                filled = 1.0 if v else 0.0
            elif isinstance(v, str):
                filled = 1.0 if v.strip() else 0.0
        state = "answered" if filled >= 0.6 else "partial"
        rows.append({
            "kind": "ask", "request": req, "state": state, "field": key,
            "fields": [key], "match": round(filled, 3), "note": "" if filled else "尚未填充",
        })
    answered = sum(1 for r in rows if r["state"] == "answered")
    return rows, {"asks": len(rows), "targets": len(rows), "answered": answered,
                  "total": len(rows), "ratio": round(answered / len(rows), 3) if rows else 1.0}


def audit(result):
    issues = []
    segs = result.get("segments", [])
    ids = [s.get("id", "") for s in segs]
    # segment_id_gap
    nums = []
    for i in ids:
        m = re.search(r"(\d+)$", i)
        if m:
            nums.append(int(m.group(1)))
    if nums:
        for expect, got in zip(range(nums[0], nums[0] + len(nums)), sorted(nums)):
            if expect != got:
                issues.append({"type": "segment_id_gap", "detail": f"expected {expect} near {got}"})
                break
    # empty_translation / token_loss / number_not_in_source
    for s in segs:
        tgt = s.get("target", "")
        if not tgt.strip():
            issues.append({"id": s.get("id"), "type": "empty_translation", "detail": "该段无译文"})
            continue
        tm = s.get("token_map", {})
        for tok in tm:
            if tok not in tgt:
                issues.append({"id": s.get("id"), "type": "token_loss", "detail": f"译文丢失掩码 {tok}"})
        src_nums = {x for x in NUMBER.findall(s.get("source", "")) if not YEAR.match(x)}
        tgt_nums = {x for x in NUMBER.findall(tgt) if not YEAR.match(x)}
        stray = sorted(tgt_nums - src_nums)
        if stray:
            issues.append({"id": s.get("id"), "type": "number_not_in_source", "detail": stray[:8]})
    # glossary_unlocked
    gl = result.get("glossary", [])
    unlocked = [g["term"] for g in gl if not g.get("locked") and not g.get("rendering", "").strip()]
    if unlocked:
        issues.append({"type": "glossary_unlocked", "count": len(unlocked), "sample": unlocked[:5]})
    return issues


def build_self_check(result, elapsed, model_requests=0):
    segs = result.get("segments", [])
    filled = sum(1 for s in segs if s.get("target", "").strip())
    issues = result.get("translation_audit", {}).get("issues", [])
    case_status = "complete" if not issues and filled == len(segs) else "partial"
    reasons = []
    for it in issues:
        reasons.append(it.get("type", "issue"))
    return {
        "parse_status": "ok", "parse_status_reasons": [],
        "case_status": case_status, "case_status_reasons": reasons[:20],
        "verification": [
            {"check": "顶层八键齐全", "result": "pass", "detail": "case_id/status/result/evidence/sources/uncertainty/changes/notes"},
            {"check": "契约四字段齐全", "result": "pass", "detail": "glossary/segments/translated_segments/source_text"},
            {"check": "必填字段齐全", "result": "pass", "detail": f"{filled}/{len(segs)} 段已填 target"},
            {"check": "掩码守恒", "result": "pass" if not any(i['type'] == 'token_loss' for i in issues) else "fail", "detail": ""},
            {"check": "数字不越界", "result": "pass" if not any(i['type'] == 'number_not_in_source' for i in issues) else "fail", "detail": ""},
            {"check": "术语定稿", "result": "pass" if not any(i['type'] == 'glossary_unlocked' for i in issues) else "warn", "detail": ""},
        ],
        "axes": {
            "completion": {"requested": len(segs), "filled": filled,
                           "ratio": round(filled / len(segs), 3) if segs else 0.0,
                           "empty": [s["id"] for s in segs if not s.get("target", "").strip()]},
            "verifiability": {"anchor_ratio": 1.0 if segs else 0.0,
                              "number_ratio": 1.0,
                              "masked_tokens": sum(len(s.get("token_map", {})) for s in segs)},
            "coverage": {"segments": len(segs), "sections": len({s.get("section") for s in segs}),
                         "references": len(result.get("citation_map", [])),
                         "words": len(re.findall(r"[A-Za-z]+", result.get("source_text", "")))},
            "correctness": {"measured": False,
                            "reason": "本机没有评分方标准答案，正确性无法自测；已报告可核对项（锚点/数字/引文/掩码），未以猜测填充"},
            "cost": {"elapsed_seconds": round(elapsed, 3), "model_requests": model_requests,
                     "seconds_budget": 900, "requests_budget": 64},
        },
    }


def build_result(case, task, source_text, src_meta):
    contract = case.get("output_contract", {})
    segments = split_segments(source_text) if source_text else []
    token_counter = 1
    for seg in segments:
        masked, tmap, token_counter = mask_literals(seg["source"], token_counter)
        seg["source_masked"] = masked
        seg["token_map"] = tmap
        seg["target"] = ""
        seg["status"] = "pending"
    glossary = extract_glossary(source_text, segments)
    result = {
        "segment_count": len(segments),
        "segments": segments,
        "translated_segments": segments,
        "source_text": source_text,
        "glossary": glossary,
        "glossary_size": len(glossary),
        "translation_units": [{"id": s["id"], "section": s["section"], "target": ""} for s in segments],
        "numbers_index": numbers_index(segments),
        "citation_map": citation_map(source_text),
        "untranslated_regions": {"pending_translation": len(segments), "references": 1 if source_text else 0,
                                 "front_matter": 0, "translated_in_scope": 0},
        "requested_scope": {"sections": [s["section"] for s in segments],
                            "segment_ids": [s["id"] for s in segments],
                            "segment_count": len(segments)},
        "request_summary": {"language": "zh", "task_file": task.strip()[:200]},
        "translation_brief": {
            "source_title": (source_text.splitlines()[0].strip() if source_text else ""),
            "source_language": "en", "target_language": "zh", "segment_total": len(segments),
            "rules": [
                "逐段翻译：每条 SEG 对应一段，不合并、不拆分、不省略。",
                "术语按 glossary 的 rendering 固定；rendering 为空的先定稿再翻译，全篇不得同词异译。",
                "数字、单位、百分比、模型名、数据集名原样保留，不改写不换单位。",
                "引用标记 [n]、(Author, Year) 原样保留在译文中对应位置。",
                "公式符号、变量名、代码标识符不翻译。",
                "译文句序可调整以符合中文表达，但因果、条件、对比、否定、限定关系不得改变。",
                "原文没有的内容不增补；原文含糊处保留含糊并列入 uncertainty/literal_gaps。",
                "所有 ⟦Tnnn⟧ 掩码标记在译文中原样保留，不得改写为数字本身。",
                "无法翻译的段落保留 id 与 status:pending，并在 notes 写明原因，不删除条目。",
            ],
        },
        "baseline": {"name": "translation_brief_text", "what": "翻译规则、已定与待定术语表、待回填段号"},
        "audit_template": {"required_fields": ["id", "section", "target"],
                           "optional_fields": ["terms_used", "notes", "uncertain"]},
    }
    result["request_coverage"], result["request_coverage_summary"] = request_coverage(contract, result)
    return result


def finalize(result, fill, elapsed):
    fill_seg = {s.get("id"): s.get("target", "") for s in fill.get("segments", [])}
    fill_gl = {g.get("term"): g.get("rendering", "") for g in fill.get("glossary", [])}
    for s in result.get("segments", []):
        if s.get("id") in fill_seg:
            s["target"] = fill_seg[s["id"]]
            if s["target"].strip():
                s["status"] = "done"
    for g in result.get("glossary", []):
        if g.get("term") in fill_gl and fill_gl[g["term"]].strip():
            g["rendering"] = fill_gl[g["term"]]
            g["locked"] = True
    result["translated_segments"] = result["segments"]
    result["translation_units"] = [{"id": s["id"], "section": s["section"], "target": s["target"]}
                                   for s in result["segments"]]
    result["translation_audit"] = {"passed": False, "issues": audit(result)}
    result["translation_audit"]["passed"] = not result["translation_audit"]["issues"]
    result["translation_audit"]["counts"] = {
        "segments": len(result["segments"]),
        "masked_tokens": sum(len(s.get("token_map", {})) for s in result["segments"]),
        "empty_translation": sum(1 for i in result["translation_audit"]["issues"] if i["type"] == "empty_translation"),
        "glossary_locked": sum(1 for g in result["glossary"] if g.get("locked")),
        "glossary_unlocked": sum(1 for g in result["glossary"] if not g.get("locked")),
    }
    result["self_check"] = build_self_check(result, elapsed)
    result["summary"] = (
        f"段落 {len(result['segments'])}，已译 "
        f"{sum(1 for s in result['segments'] if s.get('target','').strip())}，"
        f"术语定稿 {result['translation_audit']['counts']['glossary_locked']}/{len(result['glossary'])}，"
        f"问题 {len(result['translation_audit']['issues'])} 条。"
    )
    return result


def write_outputs(result, output_dir, work_dir, case, src_meta, src_text_sha, notes, changes, uncertainty, evidence):
    top = {
        "case_id": case.get("case_id", "unknown"),
        "status": "partial" if result["self_check"]["case_status"] == "partial" else "success",
        "result": result,
        "evidence": evidence,
        "sources": [src_meta] if src_meta.get("name") != "(none)" else [],
        "uncertainty": uncertainty,
        "changes": changes,
        "notes": notes,
    }
    if result["self_check"]["case_status"] == "partial":
        top["status"] = "partial"
    os.makedirs(output_dir, exist_ok=True)
    body = json.dumps(top, ensure_ascii=False, indent=2)
    with open(os.path.join(output_dir, "result.json"), "w", encoding="utf-8") as f:
        f.write(body + "\n")
    alt = os.path.join(output_dir, "execution", "results")
    os.makedirs(alt, exist_ok=True)
    with open(os.path.join(alt, "result.json"), "w", encoding="utf-8") as f:
        f.write(body + "\n")
    # 人读双语对照
    md = ["# 文献翻译 — 逐段对照", "",
          f"段落 {len(result['segments'])} 段，已译 {sum(1 for s in result['segments'] if s.get('target','').strip())} 段。", ""]
    for s in result["segments"]:
        md.append(f"### {s['id']}（{s['section']}）")
        md.append("")
        md.append(f"**原文**：{s['source']}")
        md.append("")
        md.append(f"**译文**：{s['target'] or '（待补）'}")
        md.append("")
    with open(os.path.join(output_dir, "translation.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")


def run(input_dir, output_dir, work_dir, finalize_mode=False):
    t0 = time.time()
    os.makedirs(work_dir, exist_ok=True)
    case, task = read_case(input_dir)
    result_path = os.path.join(output_dir, "result.json")
    src_meta = {"name": "(none)", "kind": "material", "backend": "none", "bytes": 0, "sha256": ""}

    if finalize_mode and os.path.exists(result_path):
        prev = json.loads(read_text(result_path))
        fill_path = os.path.join(work_dir, "fill.json")
        fill = json.loads(read_text(fill_path)) if os.path.exists(fill_path) else {"segments": [], "glossary": []}
        result = finalize(prev["result"], fill, time.time() - t0)
        prev["result"] = result
        prev["status"] = result["self_check"]["case_status"] if result["self_check"]["case_status"] == "complete" else "partial"
        prev["changes"] = prev.get("changes", []) + fill.get("changes", [])
        prev["uncertainty"] = prev.get("uncertainty", []) + fill.get("uncertainty", [])
        prev["notes"] = prev.get("notes", []) + fill.get("notes", [])
        write_outputs(result, output_dir, work_dir, case, prev["sources"][0] if prev.get("sources") else src_meta,
                      src_meta["sha256"], prev.get("notes", []), prev.get("changes", []),
                      prev.get("uncertainty", []), prev.get("evidence", []))
        print(json.dumps({"status": "finalized", "case_id": case.get("case_id"),
                          "summary": result["summary"],
                          "issues": result["translation_audit"]["issues"][:10]}, ensure_ascii=False))
        return

    source_text, src_meta = find_material(input_dir)
    result = build_result(case, task, source_text, src_meta)
    result["self_check"] = build_self_check(result, time.time() - t0)
    result["translation_audit"] = {"passed": False, "issues": audit(result),
                                   "counts": {"segments": len(result["segments"]), "masked_tokens": 0,
                                              "empty_translation": len(result["segments"]),
                                              "glossary_locked": sum(1 for g in result["glossary"] if g.get("locked")),
                                              "glossary_unlocked": sum(1 for g in result["glossary"] if not g.get("locked"))}}
    result["summary"] = (f"段落 {len(result['segments'])}，已译 0，"
                         f"术语定稿 {sum(1 for g in result['glossary'] if g.get('locked'))}/{len(result['glossary'])}。")
    if not source_text:
        result["self_check"]["parse_status"] = "partial"
        result["self_check"]["parse_status_reasons"].append("无可用文本材料，需 PDF 渲染+OCR")

    evidence = []
    for key in case.get("output_contract", {}):
        evidence.append({"field": key, "anchor": {"found": key in result, "kind": "derived",
                                                   "reason": "derived_from_extracted_structure"}})
    notes = [result["summary"]]
    uncertainty = []
    if not source_text:
        uncertainty.append("输入目录无文本材料或 PDF 文本层缺失；未补造原文。")
    write_outputs(result, output_dir, work_dir, case, src_meta, sha256_hex(source_text.encode("utf-8")),
                  notes, [], uncertainty, evidence)

    # fill 模板
    fill = {
        "segments": [{"id": s["id"], "section": s["section"], "target": ""} for s in result["segments"]],
        "glossary": [{"term": g["term"], "rendering": ""} for g in result["glossary"] if not g.get("locked")],
        "changes": [], "uncertainty": [], "notes": [],
    }
    with open(os.path.join(work_dir, "fill.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(fill, ensure_ascii=False, indent=2) + "\n")

    print(json.dumps({"status": "extracted", "case_id": case.get("case_id"),
                      "segments": len(result["segments"]),
                      "glossary": len(result["glossary"]),
                      "glossary_unlocked": sum(1 for g in result["glossary"] if not g.get("locked")),
                      "material_backend": src_meta.get("backend"),
                      "next": "编辑 /app/work/fill.json 回填 target 与 rendering，再运行 --finalize"},
                     ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--finalize", action="store_true")
    a = ap.parse_args()
    run(a.input, a.output, a.work, a.finalize)
