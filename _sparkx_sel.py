# -*- coding: utf-8 -*-
"""_sparkx_sel.py — 从候选池按人工挑选的索引生成首版选样 `_sparkx_sel.json` 与标注用摘要。"""
import io
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CANDS = os.path.join(HERE, "_sparkx_candidates_20261228.json")
d = json.load(io.open(CANDS, encoding="utf-8"))
its = d["items"]

yt_user = [x for x in its if x["platform"] == "YouTube" and x.get("sourceType") != "官方"]
yt_high = [x for x in yt_user if x.get("signal") == "high"]
YT_IDX = [14, 18, 22, 24, 25, 26, 31, 40, 43, 45, 51, 69, 74, 77, 83, 84, 87, 100,
          12, 46, 49, 56, 75, 76, 81, 107, 116, 120, 121, 124, 129, 133, 144, 147, 151, 152,
          155, 157, 161, 166, 170,
          21, 54, 78, 86, 93, 101, 106, 108, 109, 113]
bili = [x for x in its if x["platform"] == "B站"]
BILI_IDX = [15, 16, 17, 20, 21, 23, 24]
news = [x for x in its if x.get("sourceType") == "媒体"]
NEWS_IDX = [0, 1, 3, 4, 6, 8, 14, 17, 20, 22, 26, 30, 33, 34]
forum = [x for x in its if x["platform"] == "Creality 官方论坛"]
FORUM_IDX = [0, 1, 2, 3, 4, 6, 7, 8, 9, 11, 12, 13, 36, 37, 40, 49, 50, 62, 72, 81,
             31, 57, 59, 61, 63, 65, 68, 75]

sel = []
for tag, arr, idxs in (("YT", yt_high, YT_IDX), ("BILI", bili, BILI_IDX),
                       ("NEWS", news, NEWS_IDX), ("FORUM", forum, FORUM_IDX)):
    for i in idxs:
        x = dict(arr[i])
        x["_tag"] = tag
        sel.append(x)

# uid 唯一性
uids = [x["uid"] for x in sel]
assert len(set(uids)) == len(uids), (len(uids), len(set(uids)))

with io.open(os.path.join(HERE, "_sparkx_sel.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(sel, f, ensure_ascii=False, indent=1)

lines = []
for k, x in enumerate(sel):
    lines.append("#%d [%s] %s | %s | %s | %s" % (
        k, x["_tag"], x["platform"], x["publishedAt"], x.get("sourceType") or "-",
        x.get("signal") or "-"))
    lines.append("   T: %s" % (x.get("titleCn") or "")[:130])
    if x.get("heat"):
        lines.append("   H: %s" % x["heat"][:90])
    body = (x.get("originalText") or "")
    if body:
        lines.append("   B: %s" % body[:300].replace("\n", " "))
    lines.append("")
with io.open(os.path.join(HERE, "_sparkx_digest.txt"), "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(lines))

print("selected", len(sel), "by tag", {t: sum(1 for x in sel if x["_tag"] == t) for t in ("YT", "BILI", "NEWS", "FORUM")})
