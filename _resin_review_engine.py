# -*- coding: utf-8 -*-
"""光固化专栏 · 三段式内容审核引擎（2026-12-09 建立）

为什么要有这个文件
------------------
此前审核是散的：
  · `_resin_prelabel.py` 做规则预标，输出 needsReview=true；
  · `_resin_ai_review.py` 是**一次性留痕脚本**，日更不调，新条目靠人工手动跑；
  · 结果 `_resin_items.json` 里 318 条全部 needsReview=false / reviewGrade='AI语义复核'，
    但 translationStatus 仍有 157 条「译文待补」——审核状态与内容状态解耦，
    半成品直接上了页面。

本引擎把三件事收敛成**一条状态机**，每个条目只有一个 state，可复算、幂等：

    collected ──G1──> gated_ok ──G2──> labeled ──G3──> released
                  │                    │                 │
                  └─> rejected         └─> held <────────┘

三段闸门
--------
G1 准入（机器，硬规则）：空文本 / 超短 / 纯促销 / **跨帖重复**
G2 质检（机器）：问题点必须在受控词表内；情感与置信度不得互相矛盾
G3 发布（人 + 规则）：计入分母的条目必须有译文；P0 必须人工确认

口径纪律
--------
1. 本引擎**不改情感、不改问题点**，只判定「这条能不能发布」；
2. `held` 不等于删除：条目留在数据里，页面与卡片按 state 过滤，并显式披露被扣下的条数；
3. 跨帖重复只扣重复项，保留最早一条（红迪同一用户跨板块重发是真实噪声）。
"""
import collections
import datetime as dt
import hashlib
import json
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
ITEMS = os.path.join(BASE, "_resin_items.json")
CFG = os.path.join(BASE, "resin_config.json")
STATE = os.path.join(BASE, "_resin_review_state.json")

GATES = ("g1", "g2", "g3")


def _load(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _norm_title(t):
    """标题归一键：去标点、压空白、小写。用于跨帖重复判定。"""
    s = re.sub(r"[^\w\u4e00-\u9fff]+", " ", (t or "").lower())
    return re.sub(r"\s+", " ", s).strip()


def _text_len(x):
    return len(((x.get("title") or "") + " " + (x.get("originalText") or "")).strip())


def load_vocab():
    """受控问题点词表（含合并桶名）。"""
    cfg = _load(CFG, {}) or {}
    names = set()
    for p in cfg.get("problemPoints") or []:
        for k in ("name", "code"):
            if p.get(k):
                names.add(p[k])
    for src, dst in (cfg.get("problemMerge") or {}).items():
        names.add(src)
        names.add(dst)
    return names


# ---------------------------------------------------------------- G1 准入
def gate1(items):
    """返回 {id: (verdict, reason)}。verdict ∈ pass / reject。"""
    out = {}
    # 跨帖重复：同 author + 同归一标题，保留最早一条
    seen = {}
    for x in items:
        author = (x.get("author") or "").strip().lower()
        nt = _norm_title(x.get("title"))
        if not author or not nt:
            continue
        key = author + "|" + nt
        prev = seen.get(key)
        if prev is None:
            seen[key] = x
        else:
            # 早者留下
            if (x.get("pubDate") or "") < (prev.get("pubDate") or ""):
                seen[key] = x
    keep_dupe = {x.get("id") for x in seen.values()}

    dupe_pairs = collections.defaultdict(list)
    for x in items:
        author = (x.get("author") or "").strip().lower()
        nt = _norm_title(x.get("title"))
        if author and nt:
            dupe_pairs[author + "|" + nt].append(x)

    for x in items:
        i = x.get("id")
        n = _text_len(x)
        if n < 40:
            out[i] = ("reject", "空文本或超短（%d 字，低于 40）" % n)
            continue
        if x.get("isPromo"):
            # 2026-12-10 起不再一票拒收：带货/投放内容本身是「我方被带了多少货」的
            # 投放信号，扣下等于把它丢掉。改为内容形态标签（contentForm=promo），
            # 页面可见可筛，但恒不计入声量（isValidItem 仍排除 isPromo）。
            out[i] = ("pass", "")
            continue
        author = (x.get("author") or "").strip().lower()
        nt = _norm_title(x.get("title"))
        key = author + "|" + nt
        grp = dupe_pairs.get(key) or []
        if len(grp) > 1 and i not in keep_dupe:
            keep_id = next((y.get("id") for y in grp if y.get("id") in keep_dupe), "")
            out[i] = ("reject", "跨帖重复（同作者同标题，保留 %s）" % keep_id)
            continue
        out[i] = ("pass", "")
    return out


# ---------------------------------------------------------------- G2 质检
def gate2(x, vocab):
    """问题点受控词表 + 情感/置信度一致性。返回 (verdict, reason)。"""
    # 带货/投放内容（2026-12-10）：恒不计声量，标注精度不影响任何分母，不必因
    # 置信度低或「负面无问题点」扣下——扣下反而让投放信号从页面上消失。
    if x.get("isPromo"):
        return ("pass", "")
    pts = x.get("problemPoints") or []
    if isinstance(pts, str):
        pts = [pts]
    bad = [p for p in pts if p and p not in vocab]
    if bad:
        return ("hold", "问题点不在受控词表：%s（长尾应写 summaryCn）" % "、".join(bad[:3]))

    sent = x.get("sentiment")
    if sent in ("负面", "非常负面") and not pts and not (x.get("summaryCn") or "").strip():
        # 负面却没有任何问题点、也没摘要：多半是漏标，交人工看一眼
        return ("hold", "负面情感但未标问题点，疑似漏标")
    conf = x.get("confidence")
    if isinstance(conf, (int, float)) and conf < 0.35:
        return ("hold", "标注置信度偏低（%.2f）" % conf)
    return ("pass", "")


# ---------------------------------------------------------------- G3 发布
def gate3(x):
    """译文闸门 + P0 人工确认。返回 (verdict, reason)。"""
    # 只有计入情感分母的条目才必须可读；不计入的保留原文即可。
    # 谓词与页面 isValidItem 一致（含 isPromo / 官方媒体），否则带货条目会被
    # 误判成「计入分母却无译文」而扣下（2026-12-10 实测 2 条）。
    _in_vol = (x.get("countInVolume") and not x.get("isPromo")
               and x.get("sourceType") not in ("官方", "媒体")
               and x.get("contentForm") != "promo")
    if _in_vol and x.get("translationStatus") == "译文待补":
        return ("hold", "计入分母但译文待补，读者无法核对原文")
    if x.get("isP0") and (x.get("reviewGrade") or "") == "待复核":
        return ("hold", "P0 条目待人工确认")
    return ("pass", "")


def classify(x, vocab, g1, g2v=None, g3v=None):
    """把三段闸门收敛成一个 state。"""
    v1, r1 = g1
    if v1 == "reject":
        return "rejected", r1, {"g1": "reject", "g2": "-", "g3": "-"}
    if g2v is None:
        g2v = gate2(x, vocab)
    v2, r2 = g2v
    if v2 == "hold":
        return "held", r2, {"g1": "pass", "g2": "hold", "g3": "-"}
    if g3v is None:
        g3v = gate3(x)
    v3, r3 = g3v
    if v3 == "hold":
        return "held", r3, {"g1": "pass", "g2": "pass", "g3": "hold"}
    return "released", "", {"g1": "pass", "g2": "pass", "g3": "pass"}


def run(write=True):
    data = _load(ITEMS, {"meta": {}, "items": []})
    items = data.get("items") or []
    vocab = load_vocab()
    g1map = gate1(items)

    counts = collections.Counter()
    states = {}
    for x in items:
        i = x.get("id") or ""
        st, reason, gates = classify(x, vocab, g1map.get(i, ("pass", "")))
        states[i] = {"state": st, "reason": reason,
                     "gates": gates, "updatedAt": dt.date.today().isoformat()}
        counts[st] += 1
        if write:
            x["reviewState"] = st
            x["reviewReason"] = reason

    # 分母一致性：released 里计入分母的条数（卡片与页面都用这个数）
    # 用内存里的 states 统计，不能读 x["reviewState"]——dry-run 时字段没写回，
    # 会得到 releasedInVolume=0 这种假结果。
    # 谓词必须与页面 isValidItem 完全一致（含 isPromo / 官方媒体），否则披露的
    # 「计入声量 391」会和 KPI「有效样本 390」差一条，读者会当成 bug。
    def _in_vol(x):
        return (x.get("countInVolume") and not x.get("isPromo")
                and x.get("sourceType") not in ("官方", "媒体")
                and x.get("contentForm") != "promo")

    released_in_volume = sum(1 for x in items
                             if states.get(x.get("id"), {}).get("state") == "released"
                             and _in_vol(x))
    held_in_volume = sum(1 for x in items
                         if states.get(x.get("id"), {}).get("state") == "held"
                         and _in_vol(x))

    report = {
        "generatedAt": dt.datetime.now().isoformat(timespec="seconds"),
        "total": len(items),
        "counts": dict(counts),
        "releasedInVolume": released_in_volume,
        "heldInVolume": held_in_volume,
        "vocabularySize": len(vocab),
        "items": states,
        "disclaimer": ("审核引擎只判「能否发布」，不改情感与问题点。"
                       "held 条目保留在数据中，页面按 state 过滤并披露扣下条数。"),
    }
    if write:
        data["meta"]["reviewEngine"] = {
            "generatedAt": report["generatedAt"],
            "counts": report["counts"],
            "releasedInVolume": released_in_volume,
            "heldInVolume": held_in_volume,
        }
        with open(ITEMS, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main():
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    dry = "--dry-run" in sys.argv
    r = run(write=not dry)
    print("[REVIEW] total=%d | %s | releasedInVolume=%d heldInVolume=%d | vocab=%d"
          % (r["total"],
             " ".join("%s=%d" % (k, v) for k, v in sorted(r["counts"].items())),
             r["releasedInVolume"], r["heldInVolume"], r["vocabularySize"]))
    if dry:
        print("[REVIEW] dry-run：未写回 %s" % ITEMS)
        for i, v in list(r["items"].items())[:8]:
            print("   %-18s %-9s %s" % (i, v["state"], v["reason"][:60]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
