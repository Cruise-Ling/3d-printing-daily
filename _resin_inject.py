# -*- coding: utf-8 -*-
"""光固化口碑 · 注入器（标注 -> _resin_items.json + CSV）

用法：python _resin_inject.py

纪律：
  1. uid 按发布日连续分配并持久化 _resin_uid_map.json，重跑不换号
  2. 合并全部候选池（回填 + 每日增量），按 candKey upsert，绝不重复写入
  3. 问题点按条去重，保证「面板数字 = 点开后明细条数」（H3C 遗留 P0 的教训）
  4. 中文译文 / 摘要从 _resin_tr.json 读取，证据存档从 _resin_evidence/index.json 读取；
     缺一则如实标「译文待补」，绝不编造
  5. meta 补 updatedDate / deltaToday / fetchedAt，供 _col_freshness.js 的 checkResin() 判定
"""
import csv
import datetime as dt
import glob
import json
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(BASE, "resin_config.json"), encoding="utf-8"))
ITEMS = os.path.join(BASE, "_resin_items.json")
UIDMAP = os.path.join(BASE, "_resin_uid_map.json")
CSVOUT = os.path.join(BASE, "_resin_items.csv")
LABELS = os.path.join(BASE, "_resin_labels.json")
RELBL = os.path.join(BASE, "_resin_relabel_weak.json")
# 2026-12-09 全量复核：90 天回填的 1109 条此前只有规则预标、无译文，被审核引擎判 held
# 挂「待确认」。逐条 AI 语义复核后，结论与译文分别落在下面两个叠加文件里。
# 独立成文件而不写回 _resin_labels.json / _resin_tr.json，是为了可回滚：
# 删掉这两个文件即回到「规则预标 + 译文待补」的原始状态。
REVBF = os.path.join(BASE, "_resin_review_backfill.json")
TRBF = os.path.join(BASE, "_resin_tr_backfill.json")
DROPBF = os.path.join(BASE, "_resin_drop_backfill.json")
TR = os.path.join(BASE, "_resin_tr.json")
EVIDENCE = os.path.join(BASE, "_resin_evidence", "index.json")
LIFECYCLE_HISTORY = os.path.join(BASE, "_resin_lifecycle_history.json")

# 机型/品牌归属统一走 _resin_models。**每次注入都按当前别名表重算**，
# 所以改别名表或扩机型谱系后，历史条目的归属会自动纠正，不需要清空 seen 重采。
import _resin_models as RM
import _resin_segment as SEG
import _resin_form as FORM


def brief(text, n=90):
    t = re.sub(r"\s+", " ", text or "").strip()
    return t[:n] + ("…" if len(t) > n else "")


def load_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        return json.load(open(path, encoding="utf-8"))
    except (ValueError, OSError):
        return default


def all_candidates():
    """合并回填批 + 每日增量批，按 candKey 去重；同时返回最新 fetchedAt 与当日日更条数。"""
    by_key, fetched = {}, None
    daily_today = 0
    tag = dt.date.today().strftime("%Y%m%d")
    for fn in sorted(glob.glob(os.path.join(BASE, "_resin_candidates_*.json"))):
        try:
            d = json.load(open(fn, encoding="utf-8"))
        except (ValueError, OSError):
            continue
        if os.path.basename(fn) == "_resin_candidates_daily_%s.json" % tag:
            daily_today += len(d.get("items", []))
        g = (d.get("meta") or {}).get("generatedAt")
        if g and (fetched is None or g > fetched):
            fetched = g
        for it in d.get("items", []):
            k = it.get("candKey")
            if not k:
                continue
            if k in by_key:
                by_key[k].update({kk: vv for kk, vv in it.items() if vv is not None})
            else:
                by_key[k] = dict(it)
    return list(by_key.values()), fetched, daily_today


# ============================================================================
# 入库构成（intake）—— 回答「这批新增为什么不计声量」
# ----------------------------------------------------------------------------
# 背景：2026-12-02 告警卡报「连续 7 个工作日 0 条有效新增」，读者第一反应是
# 采集坏了。实际是采集合规运转、产出 27 条，但全部是官方教程 / 竞品评测 /
# 导购 / 配件 / 展会综合 / 泛评论，被判「不计声量」是正确的。
# 页面上必须能把这件事说清楚，否则「有效样本不涨」会被误读成「数据不动」。
#
# 归类依据：标注层的 reviewNote（AI 逐条语义复核写的人话说明）优先，
# 注记缺失时才退回 title。这只是**展示用归类**，不进 KPI 口径，
# 因此允许近似；页面必须注明可下钻核对。
INTAKE_RULES = [
    # 「官方教程」不能用裸「官方」二字：复核注记里「官方店链接」「官方预告」很常见，
    # 会把评测视频误判成教程（2026-12-03 实测 2 条 HALOT X1 评测被误归）。
    ("官方教程", ("教程", "使用手册", "user manual", "manual", "官方使用指南", "官方教学")),
    ("竞品内容", ("竞品", "非创想", "elegoo", "anycubic", "phrozen", "友商")),
    ("导购带货", ("导购", "带货", "affiliate", "联盟", "折扣", "促销", "deal", "off)")),
    ("配件耗材", ("配件", "耗材", "膜", "film", "tank", "fep", "acf", "树脂槽", "离型")),
    ("展会综合", ("展会", "formnext", "综合视频", "同场", "综合报道")),
    ("泛评论", ("泛品牌", "无具体", "表态", "期待", "无关", "泛泛", "闲聊",
                "非产品", "不构成", "一句", "情绪", "调侃")),
]
INTAKE_FALLBACK = "无观点动态"


def intake_reason(x):
    """判定一条「未计入声量」的条目属于哪一类剔除原因。

    优先用结构化字段（sourceType / subjectKind / isPromo / contentKind），
    只用 reviewNote 与 title 兜底。原因是复核注记是整句人话，常同时出现
    「展会」「官方链接」「联盟」等词——纯关键词匹配会把展会视频下的闲聊
    评论判成「展会综合」（2026-12-03 首版实测）。
    """
    note = (x.get("reviewNote") or "").lower()
    title = (x.get("title") or "").lower()
    kind = x.get("contentKind") or ""

    if x.get("sourceType") == "官方":
        return "官方教程"
    # 评论必须先判：YouTube 评论沿用父视频标题，标题里的 Formnext / 竞品机型
    # 描述的是视频、不是这条评论本身（2026-12-03 首版把 11 条闲聊评论判成展会综合）
    if kind == "评论":
        if x.get("isPromo") and any(k in note for k in ("推广", "联盟", "自置")):
            return "导购带货"
        return "泛评论"
    if any(k in title for k in ("user manual", "how to use", "教程", "使用手册")):
        return "官方教程"
    # 展会综合视频常挂联盟链接（isPromo=True），若先判导购会把整场展会报道降级成带货
    if "formnext" in title or "综合展会视频" in note:
        return "展会综合"
    # 导购先于竞品：99% OFF / deal 类标题即使挂着竞品机型，本质是带货
    if x.get("isPromo") or any(k in title for k in ("% off", "deal", "discount", "折扣")):
        return "导购带货"
    if x.get("subjectKind") == "competitor":
        return "竞品内容"
    if any(k in title for k in ("fep", "acf", "release film", "resin tank")):
        return "配件耗材"
    if any(k in note for k in ("泛品牌", "泛泛", "表态")):
        return "泛评论"
    return INTAKE_FALLBACK


def build_intake(items):
    """最近一次入库批次的构成 + 近 6 个批次的「入库 / 有效」对照。

    只统计最近 6 个批次：批次再多，读者也不会看完，反而把面板撑长。
    """
    dates = sorted({x.get("crawlDate") for x in items if x.get("crawlDate")})
    if not dates:
        return None
    hist = []
    for d in dates[-6:]:
        rows = [x for x in items if x.get("crawlDate") == d]
        v = sum(1 for x in rows if x["countInVolume"] and not x["isPromo"]
                and x.get("sourceType") not in ("官方", "媒体"))
        hist.append({"date": d, "add": len(rows), "valid": v})
    last = dates[-1]
    batch = [x for x in items if x.get("crawlDate") == last]
    by = {}
    for x in batch:
        r = intake_reason(x)
        cell = by.setdefault(r, {"reason": r, "n": 0, "valid": 0})
        cell["n"] += 1
        # 同一归类下可能有部分条目计入声量（如竞品评测里既有有效观点也有纯导购），
        # 只给总数会让「竞品 11 / 计入声量 3」在页面上自相矛盾，必须逐类拆开。
        if x["countInVolume"] and not x["isPromo"] and x.get("sourceType") not in ("官方", "媒体"):
            cell["valid"] += 1
    return {
        "batchDate": last,
        "total": len(batch),
        "valid": hist[-1]["valid"],
        "byReason": sorted(by.values(), key=lambda t: (-t["n"], t["reason"])),
        "recent": [{"id": x["id"], "title": x.get("title") or "",
                    "reason": intake_reason(x), "channel": x.get("channel"),
                    "note": (x.get("reviewNote") or "")[:140]} for x in batch][:24],
        "history": hist,
    }


def lifecycle_states(items, today, th):
    """按入库批次统计问题点频次，判定 新出现 / 持续存在 / 已改善。

    首版按 crawlDate 批次（不是发布时间）记账，需 >=2 个日更批次才会出现后两态；
    同一天重跑幂等。人工在标注表里显式写「已闭环」的条目不被覆盖。
    """
    hist = load_json(LIFECYCLE_HISTORY, {})
    cur = {}
    for x in items:
        if not x.get("countInVolume"):
            continue
        for p in x.get("problemPoints") or []:
            cur[p] = cur.get(p, 0) + 1
    hist[today] = cur
    hist = dict(sorted(hist.items())[-30:])
    with open(LIFECYCLE_HISTORY, "w", encoding="utf-8") as f:
        json.dump(hist, f, ensure_ascii=False, indent=2)
    ratio = float((th or {}).get("lifecycleImproveRatio", 0.5))
    prev = [v for k, v in sorted(hist.items()) if k != today]
    out = {}
    for p, n in cur.items():
        earlier = [d.get(p, 0) for d in prev if d.get(p, 0) > 0]
        if not earlier:
            out[p] = "新出现"
        else:
            avg = sum(earlier) / len(earlier)
            out[p] = "持续存在" if n >= avg * ratio else "已改善"
    return out


def main():
    cand_items, fetched, daily_today = all_candidates()
    labels = load_json(LABELS, {})
    # 2026-12-09：英文词典扩容后的定向重标，独立文件叠加。
    # 脚本侧只覆盖「未计入声量」的条目，所以 AI 已确认的有效判断不受影响；
    # 想回滚只需删除 _resin_relabel_weak.json。
    relbl = load_json(RELBL, {})
    for _k, _v in relbl.items():
        if _k in labels:
            _m = dict(labels[_k]); _m.update(_v); labels[_k] = _m
        else:
            labels[_k] = _v
    # 全量复核结论叠加（AI 语义复核，覆盖规则预标的 sentiment / 问题点 / 置信度）
    revbf = load_json(REVBF, {})
    for _k, _v in revbf.items():
        if _k in labels:
            _m = dict(labels[_k]); _m.update(_v); labels[_k] = _m
        else:
            labels[_k] = _v
    # 复核判定为「非光固化内容」的条目（如误召的 FDM 机型帖）直接撤下标注表，
    # inject 里 lab 为空即跳过，条目不会进 items，也不会占 uid。
    for _k in load_json(DROPBF, []):
        labels.pop(_k, None)
    if not cand_items or not labels:
        raise SystemExit("缺少候选池或标注表，请先跑 _resin_collect.py 与 _resin_prelabel.py")
    tr = load_json(TR, {})
    for _k, _v in load_json(TRBF, {}).items():
        if _k in tr:
            _m = dict(tr[_k]); _m.update(_v); tr[_k] = _m
        else:
            tr[_k] = _v
    ev = load_json(EVIDENCE, {})
    uidmap = load_json(UIDMAP, {})
    existing = load_json(ITEMS, {"meta": {}, "items": []})
    by_key = {x["candKey"]: x for x in existing["items"]}
    # 复核撤下的条目：候选池跳过还不够，历史 items 里也要摘掉，
    # 否则 by_key 带着旧 row 一路进页面（1388 变不成 1387）。
    for _k in load_json(DROPBF, []):
        by_key.pop(_k, None)

    seq = {}
    for k, uid in uidmap.items():
        m = re.match(r"RSN-(\d{8})-(\d+)", uid)
        if m:
            seq[m.group(1)] = max(seq.get(m.group(1), 0), int(m.group(2)))

    added = 0
    for c in cand_items:
        k = c["candKey"]
        lab = labels.get(k)
        if not lab:
            continue
        if k in uidmap:
            uid = uidmap[k]
        else:
            d = c["pubDate"].replace("-", "")
            seq[d] = seq.get(d, 0) + 1
            uid = "RSN-%s-%03d" % (d, seq[d])
            uidmap[k] = uid
            added += 1

        is_zh = c.get("language") == "zh"
        t = tr.get(k) or {}
        has_tr = bool(t.get("t") or t.get("b"))
        src = lab.get("labelSource", "rule-prelabel")
        # AI 语义复核是「是否真的表达了观点」的唯一权威。规则预标只要命中任一关键词
        # 就给 countInVolume，官方简介里的 support / plate / 支撑 会把大量无观点条目
        # 算成有效样本（实测 970 条「中性 + 关键词命中」），分母被稀释后负面率从 28%
        # 掉到 10%，属于假低值。凡复核过的条目，一律按复核结果重算是否计入声量。
        if src.startswith("ai-"):
            _has_op = bool(lab.get("problemPoints")) or (lab.get("sentiment") or "中性") != "中性"
            lab["countInVolume"] = _has_op
            lab["entryKind"] = "有效" if _has_op else "动态"
        if lab["needsReview"]:
            grade = "待复核"
        elif src.startswith("ai-"):
            grade = "AI语义复核"
        else:
            grade = "人工已确认"

        # 机型/品牌按当前别名表重算（不看候选池里可能过期的 model 字段）
        fulltext = (c.get("title") or "") + " " + (c.get("originalText") or "")
        mcode, mname, mbrand = RM.model_of(fulltext)
        if not mbrand:
            mbrand = RM.best_brand(fulltext)
        own_brand = RM.is_own_brand(mbrand)
        # 文本级双向点名（与条目归属无关）：对比语境必须按文本判定，
        # 否则 "我方 vs 竞品" 的标题会因单赢家归属落进竞品桶，导致对比语境恒为 0
        own_side, cmp_side = RM.hits_by_side(fulltext)
        # 竞品点名取文本里出现的全部竞品机型，不按本条归属排除：
        # "Elegoo Mars 5 Ultra vs Creality Halot-Mage S" 若归给 Elegoo，
        # 排除自身品牌会把这条真正的对比语境清零，正好丢掉要统计的东西
        comp_other = [n for n, _, _ in cmp_side]
        own_named = [n for n, _, _ in own_side]

        # 业务线两维：productLine（口腔 vs 通用）由机型判，customerType（消费 vs 行业）由语境判。
        # 两者正交——消费与行业共用同一批设备，压成一个字段必然误判。
        seg_r = SEG.classify(fulltext, mcode, mbrand)
        _form = FORM.classify_form(c)

        row = {
            "id": uid,
            "candKey": k,
            "productLine": seg_r["productLine"],
            "customerType": seg_r["customerType"],
            "segment": seg_r["segment"],
            "segmentConf": seg_r["segmentConf"],
            "segmentEvidence": seg_r["evidence"],
            # 2026-12-09 90 天回填：历史批次必须与当日新增可区分，
            # 否则一次回填会让趋势被读成「口碑暴涨」。
            "backfill": bool(c.get("backfill")) or bool(c.get("batchKind") == "backfill"),
            "backfillLine": c.get("backfillLine") or "",
            "backfillDays": c.get("backfillDays") or None,
            "model": mcode,
            "modelName": mname,
            "brand": mbrand,
            "brandCode": mbrand,
            "isCompetitor": bool(mbrand) and not own_brand,
            "subjectKind": "own" if own_brand else ("competitor" if mbrand else "none"),
            "platform": c.get("platform"),
            "channel": c.get("channel"),
            "channelGroup": c.get("channelGroup"),
            "region": c.get("region"),
            "language": c.get("language"),
            "sourceLink": c.get("sourceLink"),
            "pubDate": c.get("pubDate"),
            "crawlDate": c.get("crawlDate"),
            "title": c.get("title"),
            "originalText": c.get("originalText"),
            "titleCn": t.get("t") or (brief(c.get("title")) if is_zh else None),
            "textCn": t.get("b") or (brief(c.get("originalText")) if is_zh else None),
            "summaryCn": t.get("s") or (brief(c.get("originalText")) if is_zh else None),
            "translationStatus": "无需机翻" if is_zh else ("已补译" if has_tr else "译文待补"),
            "author": c.get("author"),
            "sentiment": lab["sentiment"],
            "confidence": lab["confidence"],
            "problemPoints": list(dict.fromkeys(lab["problemPoints"])),
            "isP0": lab["isP0"],
            "p0Reason": lab["p0Reason"],
            "sourceType": lab.get("sourceTypeOverride") or c.get("sourceType"),
            "heat": c.get("heat", 0),
            "replyCount": c.get("replyCount", 0),
            "collectMethod": c.get("collectMethod"),
            "batchKind": c.get("batchKind"),
            "contentKind": c.get("contentKind"),
            "entryKind": lab["entryKind"],
            "countInVolume": lab["countInVolume"],
            "reviewGrade": grade,
            "needsReview": lab["needsReview"],
            "forceReview": lab.get("forceReview", False),
            "labelSource": src,
            "reviewNote": lab.get("reviewNote"),
            "lifecycle": lab.get("lifecycle", "新出现"),
            "isPromo": c.get("isPromo", False),
            # 内容形态（2026-12-10）：带货/官方教程不再一票扣下，改为打标签可见可筛，
            # 但恒不计声量（isValidItem 仍看 isPromo / sourceType）。
            "contentForm": _form[0],
            "contentFormName": _form[1],
            "noiseFlags": c.get("noiseFlags", []),
            "competitorMentioned": comp_other,
            "ownMentioned": own_named,
            "comparisonContext": bool(own_side) and bool(cmp_side),
            "screenshot": ev.get(k),
            "closedState": "待处理",
        }
        by_key[k] = row

    items = sorted(by_key.values(), key=lambda x: (x.get("pubDate") or "", x["id"]))
    # inject 每次按候选池重建 row，历史 row 上的审核状态会被清空。而审核引擎是
    # inject 之后才跑的，不在这里恢复的话，meta 的「有效样本 / 待复核」会把已经
    # 扣下的条目重新算进来（实测 390 被算成 405、0 条待复核被算成 20）。
    _prev = load_json(ITEMS, {"meta": {}, "items": []})
    _prev_state = {x["candKey"]: x for x in _prev["items"] if x.get("reviewState")}
    for x in items:
        _o = _prev_state.get(x.get("candKey"))
        if _o:
            x["reviewState"] = _o["reviewState"]
            x["reviewReason"] = _o.get("reviewReason") or ""
        else:
            x.setdefault("reviewState", "released")
    today = dt.date.today().isoformat()
    states = lifecycle_states(items, today, CFG.get("thresholds", {}))
    for x in items:
        if x.get("lifecycle") == "已闭环":
            continue
        probs = x.get("problemPoints") or []
        x["lifecycle"] = states.get(probs[0], "新出现") if probs else "新出现"
    models = [{"code": m["code"], "name": m["name"], "brand": m.get("brand"), "tier": m["tier"],
               "onSale": m["onSale"], "confirmed": m["confirmed"]} for m in CFG["models"]]
    gaps = [{"key": c["key"], "name": c["name"], "state": c["state"], "tier": c["tier"], "note": c["note"]}
            for c in CFG["channels"] if c["state"] != "auto"]
    # 口径：页面披露的「有效样本」「待复核」都只针对实际展示的条目（扣下的不进分母，
    # 也不该出现在「本页 N 条待复核」里，否则读者会去找根本看不到的条目）。
    shown = [x for x in items if x.get("reviewState", "released") != "rejected"]
    valid = [x for x in shown if x["countInVolume"] and not x["isPromo"]
             and x["sourceType"] not in ("官方", "媒体") and x.get("contentForm") != "promo"]
    review = [x for x in shown if x["needsReview"]]

    meta = {
        "column": CFG["columnKey"],
        "line": CFG["line"],
        "version": CFG["version"],
        "generatedAt": dt.datetime.now().isoformat(timespec="seconds"),
        "fetchedAt": fetched,
        "updatedDate": today,
        # 今日新增按「入库日 = 今天」的条目数统计：回填批与日更批都能算，
        # 幂等重跑（uidmap 已存在、added=0）也不会把当天新增抹成 0
        "deltaToday": daily_today if daily_today else sum(1 for x in items if x.get("crawlDate") == today),
        "refDate": today,
        "dataThrough": max((x["pubDate"] for x in items), default=None),
        "totalItems": len(items),
        "validItems": len(valid),
        # 入库构成：把「采到多少 / 其中多少计入声量 / 其余按什么原因剔除」写到页面上。
        # 只影响展示，不参与任何 KPI 分母计算。
        "intake": build_intake(items),
        "needsReviewItems": len(review),
        "brands": CFG.get("brands") or [],
        "models": models,
        "channels": [{"key": c["key"], "name": c["name"], "state": c["state"],
                      "tier": c["tier"], "note": c.get("note", "")}
                     for c in CFG["channels"]],
        "channelGaps": gaps,
        "subjectStats": {
            "own": sum(1 for x in items if x.get("subjectKind") == "own"),
            "competitor": sum(1 for x in items if x.get("subjectKind") == "competitor"),
            "none": sum(1 for x in items if x.get("subjectKind") == "none"),
            "brandsWithData": sorted(set(x.get("brand") for x in items if x.get("brand"))),
            "modelsWithData": sorted(set(x.get("model") for x in items if x.get("model"))),
        },
        "thresholds": CFG.get("thresholds", {}),
        "comparisonStats": {
            "contextSamples": sum(1 for x in items if x.get("comparisonContext")),
            "ownMentioned": sum(1 for x in items if x.get("ownMentioned")),
            "competitorMentioned": sum(1 for x in items if x.get("competitorMentioned")),
        },
        "paidAdapters": CFG.get("paidAdapters", []),
        # 内容形态声明：页面 chip 与卡片角标都由这里驱动，加形态只改配置
        "contentForms": FORM.all_forms(),
        "modelListUnconfirmed": any(not m["confirmed"] for m in CFG["models"]),
        "disclaimer": "情感与问题点为逐条语义复核结果（AI 辅助，非需求方签字），保留改判通道；入库样本 ≠ 全量口碑，禁止外推。",
        "translationNotice": "海外原文保留原文与直链，中文译文与摘要由 _resin_tr.json 提供；缺失条目标「译文待补」，不编造译文。",
        "sampleDisclosure": ("主源为 Creality 官方论坛 Discourse 公开帖、YouTube 公开视频/评论、Bilibili 公开搜索结果与什么值得买公开文章，"
                             "Reddit 官方匿名入口已于 2026-12 关闭，现走 Arctic Shift 公开归档镜像（官方 RSS/PullPush 为兜底，仅强语境命中）；"
                             "属问题导向 + 评测导向混合样本，稀疏渠道样本不能代表全渠道口碑水位，禁止外推。"),
    }
    with open(ITEMS, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "items": items}, f, ensure_ascii=False, indent=2)
    with open(UIDMAP, "w", encoding="utf-8") as f:
        json.dump(uidmap, f, ensure_ascii=False, indent=2)

    cols = ["id", "brand", "model", "modelName", "platform", "channel", "region", "language", "pubDate",
            "sourceLink", "title", "originalText", "titleCn", "textCn", "summaryCn",
            "translationStatus", "sentiment", "confidence", "problemPoints", "isP0", "sourceType",
            "heat", "replyCount", "collectMethod", "batchKind", "entryKind", "countInVolume",
            "reviewGrade", "needsReview", "labelSource", "lifecycle", "isPromo", "noiseFlags",
            "contentForm", "contentFormName",
            "competitorMentioned", "ownMentioned", "comparisonContext", "screenshot"]
    with open(CSVOUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for x in items:
            r = dict(x)
            for k in ("problemPoints", "noiseFlags", "competitorMentioned", "ownMentioned", "p0Reason"):
                r[k] = "、".join(r.get(k) or [])
            w.writerow(r)

    print("[INJECT] items=%d new_uid=%d valid=%d pending_review=%d | updatedDate=%s deltaToday=%d" %
          (len(items), added, len(valid), len(review), today, meta["deltaToday"]))
    print("[INJECT] %s | %s" % (os.path.basename(ITEMS), os.path.basename(CSVOUT)))


if __name__ == "__main__":
    main()
