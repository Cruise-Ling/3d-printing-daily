# -*- coding: utf-8 -*-
"""光固化专栏 · 弱样本定向重标（2026-12-09 建立）

为什么要这个脚本
----------------
`_resin_labels.json` 的 318 条全部 `confirmed=true`（AI 逐条语义复核的成果），
`_resin_prelabel.py` 的保护逻辑是「已 confirmed 不覆盖」——所以直接扩情感词典再重跑
prelabel，一条都不会生效。要生效只能把 confirmed 改回 false，那等于把 AI 复核结果
整批冲掉，不可接受。

于是改为**独立的定向重标**：

  · 只处理 `countInVolume=false`（未计入声量）的条目——已计入声量的判断不动；
  · 用扩容后的英文词典重判情感；命中则升级为有效样本，并标 `labelSource=rule-relabel-en`、
    `needsReview=true`（规则重判，仍需复核，不冒充 AI 结论）；
  · 未命中情感但属提问/求推荐/购买决策的，标 `entryKind=需求`（不计入情感分母，
    但页面可见，解决「短问句被当噪声丢掉」的问题）；
  · 结果写 `_resin_relabel_weak.json`，由 `_resin_inject.py` 叠加到标注之上。
    **不改 _resin_labels.json**：原 AI 复核结果完整保留，随时可删本文件回滚。

用法：
  python _resin_relabel_weak.py            # 生成 _resin_relabel_weak.json
  python _resin_relabel_weak.py --report   # 只看分布，不写文件
"""
import glob
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(BASE, "resin_config.json"), encoding="utf-8"))
LABELS = os.path.join(BASE, "_resin_labels.json")
OUT = os.path.join(BASE, "_resin_relabel_weak.json")

LEX = CFG["sentimentLexicon"]
DEMAND_CUES = [c.lower() for c in (CFG.get("demandCues") or [])]
DEMAND_PATS = CFG.get("demandPatterns") or []

NEG = ("负面", "非常负面")


def load_cands():
    """合并全部候选池（同 candKey 后者补前者），取标题与正文。"""
    by = {}
    for fn in sorted(glob.glob(os.path.join(BASE, "_resin_candidates_*.json"))):
        try:
            d = json.load(open(fn, encoding="utf-8"))
        except (ValueError, OSError):
            continue
        for it in d.get("items", []):
            k = it.get("candKey")
            if not k:
                continue
            if k in by:
                by[k].update({kk: vv for kk, vv in it.items() if vv is not None})
            else:
                by[k] = dict(it)
    return by


def score(text, key):
    return sum(1 for w in LEX.get(key) or [] if w.lower() in text)


def judge_sentiment(text):
    """与 prelabel 同序：极端优先，正负双命中降中性。"""
    pos = score(text, "positive") + score(text, "veryPositive")
    neg = score(text, "negative") + score(text, "veryNegative")
    if pos and neg:
        return "中性", 0.20, pos, neg
    if score(text, "veryNegative"):
        return "非常负面", 0.80, pos, neg
    if score(text, "negative"):
        return "负面", 0.60, pos, neg
    if score(text, "veryPositive"):
        return "非常正面", 0.80, pos, neg
    if score(text, "positive"):
        return "正面", 0.60, pos, neg
    return "中性", 0.30, pos, neg


def judge_problems(text):
    out = []
    for p in CFG["problemPoints"]:
        n = sum(1 for k in p["keywords"] if k.lower() in text)
        if n:
            out.append({"code": p["code"], "name": p["name"], "hits": n})
    out.sort(key=lambda x: -x["hits"])
    return out[:3]


def is_demand(title, text):
    """提问 / 求推荐 / 购买决策咨询。只在「无观点」时才判，避免把吐槽问句算成需求。"""
    low_t = (title or "").lower()
    blob = low_t + " " + (text or "").lower()
    if any(c in blob for c in DEMAND_CUES):
        return True, "命中需求词表"
    if low_t.rstrip().endswith(("?", "？")):
        for p in DEMAND_PATS:
            if re.match(p, low_t.strip()):
                return True, "疑问句形态：" + p
        return True, "标题为疑问句"
    return False, ""


def main():
    write = "--report" not in sys.argv
    labels = json.load(open(LABELS, encoding="utf-8"))
    cands = load_cands()

    out, up_valid, as_demand, unchanged = {}, 0, 0, 0
    for k, lab in labels.items():
        if lab.get("countInVolume"):
            continue                     # 已计入声量的判断一律不动
        c = cands.get(k)
        if not c:
            continue
        # 官方与媒体稿不是用户口碑：本就排除在声量口径之外（isValidItem 同款规则），
        # 不能让它们的营销话术因扩词被升级成「正面观点」。
        if c.get("sourceType") in ("官方", "媒体"):
            continue
        title = c.get("title") or ""
        body = c.get("originalText") or ""
        # 视频条目的「正文」是官方营销简介（含 great / excellent 等词），
        # 那是厂方话术不是用户观点。视频一律只判标题，评论才算全文——
        # 否则扩词会把营销文案批量误升级成正面评价（2026-12-09 实测 115 条误伤）。
        plat = c.get("platform") or ""
        is_comment = ("评论" in plat) or ("comment" in plat.lower())
        video_like = (not is_comment) and (c.get("contentKind") == "视频" or plat in ("YouTube", "Bilibili"))
        text = title if video_like else (title + " " + body)
        sent, conf, pos, neg = judge_sentiment(text)
        probs = judge_problems(text)

        # 仅评论类可以升级为「有效观点」：视频标题与图文榜单的正文都是厂方/媒体话术，
        # 把它当用户观点是口径污染。非评论条目只走需求识别。
        if is_comment and (sent != "中性" or probs):
            out[k] = {
                "sentiment": sent,
                "confidence": round(conf, 2),
                "problemPoints": [p["name"] for p in probs],
                "problemDetail": probs,
                "countInVolume": True,
                "entryKind": "有效",
                "labelSource": "rule-relabel-en",
                "needsReview": True,
                "confirmed": False,
                "relabelNote": "英文词典扩容后由未计入声量升级（正面词∩%d / 负面词∩%d）" % (pos, neg),
            }
            up_valid += 1
            continue

        dem, why = is_demand(title, text if not video_like else title)
        if dem:
            out[k] = {
                "sentiment": "中性",
                "confidence": 0.30,
                "problemPoints": [],
                "countInVolume": False,
                "entryKind": "需求",
                "labelSource": "rule-relabel-en",
                "needsReview": True,
                "confirmed": False,
                "relabelNote": "识别为需求信号：" + why,
            }
            as_demand += 1
            continue

        unchanged += 1

    print("弱样本 %d 条 → 升级有效 %d · 识别需求 %d · 保持动态 %d"
          % (up_valid + as_demand + unchanged, up_valid, as_demand, unchanged))
    if write:
        with open(OUT, "w", encoding="utf-8", newline="\n") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        print("已写 %s（%d 条）" % (os.path.basename(OUT), len(out)))
    else:
        for k, v in list(out.items())[:12]:
            print("  %-28s %s" % (v["entryKind"], (cands.get(k, {}).get("title") or "")[:56]))


if __name__ == "__main__":
    main()
