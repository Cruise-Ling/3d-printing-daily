# -*- coding: utf-8 -*-
"""_sparkx_items_build.py — 把 `_sparkx_sel.json`（选样候选） + `_sparkx_labels.py`（标注）
合并成单一数据源 `_sparkx_items.json`（_build_sparkx.py 只读它）。

闸门（不过就退出，不写文件）：
  1. 条数一致：labels 覆盖 0..N-1 全部序号
  2. 问题点首命中桶 = 类目名（与页面 normProblem 逐字同算法：顺序遍历、大小写敏感子串）
  3. topics 必须在 TOPIC_META 键集合内；dimensions 必须是「大类 - 子项」形态
  4. uid 无碰撞

用法：python _sparkx_items_build.py
"""
import datetime
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import _build_sparkx as B          # TOPIC_META / PROBLEM_MERGE 文本（单一来源）
import _sparkx_labels as L

TODAY = datetime.date.today().isoformat()
D8 = TODAY.replace("-", "")


def _parse_merge(txt):
    """从 _build_sparkx.PROBLEM_MERGE（JS 字面量）解析出 [(label, keys)]。"""
    out = []
    for m in re.finditer(r'^\s{2}\["([^"]+)",\s*\[(.*?)\]\],?$', txt, re.M):
        label, keys_src = m.group(1), m.group(2)
        keys = [x.strip().strip('"') for x in keys_src.split(",") if x.strip()]
        out.append((label, keys))
    return out


def _parse_topics(txt):
    return set(re.findall(r"^\s{2}([a-zA-Z0-9_]+):\s*\{", txt, re.M))


MERGE = _parse_merge(B.PROBLEM_MERGE)
TOPICS = _parse_topics(B.TOPIC_META)
print("PROBLEM_MERGE 桶 %d 个 / TOPIC_META 键 %d 个" % (len(MERGE), len(TOPICS)))
assert len(MERGE) == 17, len(MERGE)
assert len(TOPICS) == 14, sorted(TOPICS)


def norm_problem(p):
    for label, keys in MERGE:
        for k in keys:
            if k in p:
                return label
    return ""


def main():
    sel = json.load(io.open(os.path.join(HERE, "_sparkx_sel.json"), encoding="utf-8"))
    labels = L.LABELS
    assert len(sel) == len(labels), (len(sel), len(labels))

    items, bad = [], []
    for i, c in enumerate(sel):
        lab = labels[i]
        problems = lab.get("p") or []
        for p in problems:
            head = p.split("（")[0]
            got = norm_problem(p)
            if got != head:
                bad.append((i, head, got, p))
        topics = lab.get("t") or []
        for t in topics:
            if t not in TOPICS:
                bad.append((i, "TOPIC", t, ""))
        for d in (lab.get("d") or []):
            if " - " not in d:
                bad.append((i, "DIM", d, ""))
        if bad:
            continue
        st = lab.get("src") or c.get("sourceType") or "用户"
        it = {
            "id": "SPX-%s-%03d" % (D8, i + 1),
            "date": TODAY,
            "publishedAt": c.get("publishedAt") or TODAY,
            "channel": c.get("channel") or "海外",
            "sourceType": st,
            "contentKind": c.get("contentKind") or "视频",
            "platform": c.get("platform") or "",
            "site": c.get("site") or c.get("platform") or "",
            "collectMethod": "auto",
            "sourceLink": c.get("sourceLink") or "",
            "country": c.get("country") or "",
            "language": c.get("language") or "",
            "sentiment": lab["s"],
            "topics": topics,
            "dimensions": lab.get("d") or [],
            "problemPoints": problems,
            "originalText": c.get("originalText") or "",
            "translation": lab.get("tr") or "",
            "summaryCn": lab.get("sum") or "",
            "competitorMentioned": lab.get("c") or "",
            "heat": c.get("heat") or "",
            "isP0": bool(lab.get("p0")),
            "model": lab.get("m") or "未标注",
            "uid": c.get("uid") or "",
            "reviewGrade": "有效",
        }
        items.append(it)

    if bad:
        print("！闸门未通过 %d 处：" % len(bad))
        for b in bad[:30]:
            print("   #%s expect=%s got=%s | %s" % b)
        raise SystemExit(1)

    uids = [x["uid"] for x in items]
    assert len(set(uids)) == len(uids), "uid 碰撞"

    payload = {
        "note": ("SPARKX 系列（i7 / i8）用户反馈专栏数据源。首版 365 天回填：YouTube / B站 / Creality 官方论坛 / "
                 "Google News 媒体（sourceType=媒体 恒不计声量）/ 官方文档帖（sourceType=官方 单列）。"
                 "语义字段（sentiment / topics / dimensions / problemPoints / summaryCn）为首版人工逐条标注，"
                 "结论以标题与简介表述为准。model 字段区分 i7 系列与 i8 两条多色路线。"),
        "audit": {
            "at": TODAY,
            "batch": "首版上线 · 365 天回填",
            "sources": "YouTube 51 / B站 7 / 媒体 14 / Creality 官方论坛 28 = 100 条",
            "rules": "问题点 17 桶受控词表首命中校验通过；媒体与官方不计入用户声量",
        },
        "items": items,
    }
    out = os.path.join(HERE, "_sparkx_items.json")
    with io.open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)

    from collections import Counter
    print("写出 %s  共 %d 条" % (os.path.basename(out), len(items)))
    print("sentiment:", dict(Counter(x["sentiment"] for x in items)))
    print("model    :", dict(Counter(x["model"] for x in items)))
    print("source   :", dict(Counter(x["sourceType"] for x in items)))
    print("platform :", dict(Counter(x["platform"] for x in items)))
    print("problems :", dict(Counter(x["problemPoints"][0].split("（")[0] for x in items if x["problemPoints"])))


if __name__ == "__main__":
    main()
