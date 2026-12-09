# -*- coding: utf-8 -*-
"""光固化专栏 · 90 天定向回填（2026-12-09 建立）

为什么需要它
------------
日更只取各板块的 new 流（最近 ~50 帖），口腔线与行业线因此长期接近 0 条：
这两条线的用户在 Reddit 上发帖频率低，日更窗口根本覆盖不到。不回填，
GTM 看到的口腔/行业永远是「1 条」，会被读成「没人讨论」。

设计取舍
--------
1. **定向而非全量**：只回填口腔（r/dentallab 及牙科板块）与行业（r/resinprinting、
   r/3Dprinting 的行业语境帖），不做全站 90 天——Arctic Shift 单次上限 100 条，
   全量翻页请求数太多且噪声大。
2. **闸门比日更宽**：日更要求「同时命中我方品牌 + 树脂词」，回填放宽为「树脂词」
   或「牙科词 + 打印上下文」。理由：回填目的是补覆盖（含竞品口碑），不是捞我方提名；
   且所选题材板块本身就构成强语境。放宽的部分用 gate.subject=False 显式留痕。
3. **历史标记**：每条写 `backfill=True` 与 `backfillDays`，页面据此区分「本批新增」
   与「历史回填」，避免历史帖把趋势读成口碑暴涨。
4. 节流参照 `_resin_reddit`：请求间隔 6 秒，422/429/5xx 退避重试，总时长硬顶。

用法：
  python _resin_backfill.py --days 90                  # 全量定向回填
  python _resin_backfill.py --days 90 --max-pages 2    # 小样试跑
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

import _resin_collect as C
import _resin_models as RM
import _resin_reddit as R

BASE = os.path.dirname(os.path.abspath(__file__))
API = "https://arctic-shift.photon-reddit.com/api/posts/search"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36"}
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

# 分线板块：口腔板块内「牙科词 + 打印」即收；行业板块内要求树脂词 + 行业语境
DENTAL_SUBS = ("dentallab", "Dentistry", "askdentists", "orthodontics")
GENERAL_SUBS = ("resinprinting", "3Dprinting", "3dprinter")

# 每板块翻页上限（每页 100 条）：按实际帖量分配，避免把请求浪费在冷板块。
# resinprinting 要覆盖 90 天需要 ~40 页；牙科临床板块命中率低，5 页足够。
PAGE_PLAN = {"resinprinting": 40, "dentallab": 15, "Dentistry": 5,
             "askdentists": 5, "orthodontics": 4, "3Dprinting": 5, "3dprinter": 5}

PACE = 6.0
RETRY_CODES = (422, 429, 500, 502, 503, 504)
BACKOFF = (5.0, 12.0, 20.0)

_cfg0 = RM.load_cfg()
_dues = [c for c in (_cfg0.get("dentalCues") or []) if c]
DENTAL_RX = re.compile("|".join(re.escape(c.lower()) for c in _dues), re.I) if _dues else None
# 打印上下文：牙科板块里大量是临床讨论（种植体 / 正畸 / X 光），必须同时出现打印词才收
PRINT_RX = re.compile(r"\bprint(?:er|ing|ed|s)?\b|\bresin\b|\bsla\b|\bmsla\b|\b3d\b|\blcd\b|"
                      r"打印|树脂|光固化", re.I)
MIN_CHARS = int((_cfg0.get("noiseRules") or {}).get("minContentChars", 40))


def _http(url):
    with OPENER.open(urllib.request.Request(url, headers=UA), timeout=45) as r:
        return json.loads(r.read())


def fetch_page(sub, after, before=None, limit=100):
    qs = "subreddit=%s&limit=%d&after=%d" % (sub, limit, after)
    if before:
        qs += "&before=%d" % before
    url = API + "?" + qs
    last = None
    for i, wait in enumerate(BACKOFF):
        try:
            return _http(url)
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in RETRY_CODES or i == len(BACKOFF) - 1:
                raise
            time.sleep(wait)
        except Exception as e:
            last = e
            if i == len(BACKOFF) - 1:
                raise
            time.sleep(wait)
    raise last


def fetch_all(sub, after, max_pages, stats):
    """游标翻页：按 created_utc 递减，直到越过 after 或达到页数上限。"""
    rows, before, pages = [], None, 0
    while pages < max_pages:
        try:
            d = fetch_page(sub, after, before)
        except Exception as e:
            stats["errors"].append({"channel": "reddit-backfill", "sub": sub,
                                    "error": "%s: %s" % (type(e).__name__, str(e)[:80])})
            break
        data = d.get("data") or []
        if not data:
            break
        rows.extend(data)
        pages += 1
        oldest = min(int(p.get("created_utc") or 0) for p in data)
        if oldest <= after:
            break
        before = oldest - 1
        time.sleep(PACE)
    stats["pages"] += pages
    return rows


def gate(post, sub, stats):
    """返回 (keep, gate_dict, reason)。"""
    title = (post.get("title") or "").strip()
    body = (post.get("selftext") or "").strip()
    if body in ("[removed]", "[deleted]"):
        body = ""
    head = (title + " " + body[:500])
    if len(head.strip()) < MIN_CHARS:
        stats["too_short"] += 1
        return False, {}, "too_short"

    has_resin = bool(R.RESIN_RE.search(head))        # 含口腔语境词
    has_dental = bool(DENTAL_RX and DENTAL_RX.search(head))
    has_print = bool(PRINT_RX.search(head))
    in_dental_sub = sub in DENTAL_SUBS

    if in_dental_sub:
        # 牙科板块：牙科词 + 打印上下文，二者缺一不可（纯临床帖一律不进）
        if not has_dental:
            stats["no_context"] += 1
            return False, {}, "no_dental"
        if not has_print:
            stats["no_context"] += 1
            return False, {}, "no_print_ctx"
    else:
        if not has_resin:
            stats["no_context"] += 1
            return False, {}, "no_resin"

    if R.FDM_RE.search(head) and not R.RESIN_STRONG.search(head):
        stats["no_context"] += 1
        return False, {}, "fdm_only"

    c, n = C.model_of(head)
    comps = C.competitor_hits(head)
    g = {"context": True, "subject": bool(has_resin or has_dental),
         "offtopic": False, "own": bool(R.OWN_RE.search(head)),
         "competitors": comps, "dentalCompetitor": bool(R.DENTAL_CMP_RE and R.DENTAL_CMP_RE.search(head)),
         "model": n}
    return True, g, "ok"


def to_item(post, sub, cfg):
    pid = post.get("id") or ""
    created = int(post.get("created_utc") or 0)
    pub = time.strftime("%Y-%m-%d", time.gmtime(created)) if created else ""
    permalink = post.get("permalink") or ""
    link = ("https://www.reddit.com" + permalink) if permalink.startswith("/") else \
           (permalink or "https://www.reddit.com/comments/%s/" % pid)
    title = (post.get("title") or "").strip()
    body = (post.get("selftext") or "").strip()
    if body in ("[removed]", "[deleted]"):
        body = ""
    return {
        "candKey": "reddit:%s" % pid,
        "queryLayer": "reddit/arctic-shift-backfill",
        "queryTerm": "r/" + sub,
        "topicId": pid,
        "postId": pid,
        "title": title,
        "blurb": body[:300],
        "originalText": (title + " " + body).strip()[:4000],
        "pubDate": pub,
        "author": "u/" + (post.get("author") or "unknown"),
        "sourceLink": link,
        "platform": "Reddit",
        "channel": "reddit",
        "channelGroup": "海外社区",
        "region": "海外",
        "sourceType": "用户",
        "contentKind": "图文",
        "replyCount": post.get("num_comments") or 0,
        "heat": post.get("score") or 0,
        "crawlDate": dt.date.today().isoformat(),
        "backfill": True,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--max-pages", type=int, default=0,
                    help="统一翻页上限；0 = 用 PAGE_PLAN 的分板块上限")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    now = dt.datetime(2026, 12, 9)
    after = int((now - dt.timedelta(days=args.days)).timestamp())
    stats = {"pages": 0, "errors": [], "no_context": 0, "no_subject": 0,
             "too_short": 0, "duplicate": 0, "raw": 0}
    reason_c = {}

    cfg = RM.load_cfg()
    seen = set()
    out = []
    plan = [(s, "dental") for s in DENTAL_SUBS] + [(s, "general") for s in GENERAL_SUBS]

    for sub, line in plan:
        cap = args.max_pages or PAGE_PLAN.get(sub, 5)
        rows = fetch_all(sub, after, cap, stats)
        stats["raw"] += len(rows)
        kept = 0
        for p in rows:
            if p.get("stickied") or p.get("over_18"):
                continue
            ok, g, why = gate(p, sub, stats)
            reason_c[(line, why)] = reason_c.get((line, why), 0) + 1
            if not ok:
                continue
            it = to_item(p, sub, cfg)
            if it["candKey"] in seen:
                stats["duplicate"] += 1
                continue
            seen.add(it["candKey"])
            it["gate"] = g
            it["backfillLine"] = line
            it["backfillDays"] = args.days
            out.append(it)
            kept += 1
        print("  r/%-14s 拉取 %4d · 入库 %3d" % (sub, len(rows), kept))
        time.sleep(PACE)

    outpath = args.out or os.path.join(BASE, "_resin_candidates_backfill_%s.json" % now.strftime("%Y%m%d"))
    payload = {
        "meta": {
            "column": "resin",
            "mode": "backfill",
            "windowStart": (now - dt.timedelta(days=args.days)).strftime("%Y-%m-%d"),
            "windowEnd": now.strftime("%Y-%m-%d"),
            "windowDays": args.days,
            "generatedAt": dt.datetime.now().isoformat(timespec="seconds"),
            "gateStats": {k: v for k, v in stats.items() if k != "errors"},
            "gateReason": {"%s/%s" % k: v for k, v in sorted(reason_c.items())},
            "errors": stats["errors"],
            "disclaimer": ("历史回填批次：仅用于补口腔/行业线覆盖，不代表当日新增；"
                           "页面必须区分「本批新增」与「历史回填」，禁止据此判断口碑变化趋势。"),
        },
        "items": out,
    }
    with open(outpath, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    by_line = {}
    for x in out:
        by_line[x["backfillLine"]] = by_line.get(x["backfillLine"], 0) + 1
    print("\n[BACKFILL] 原始 %d 帖 → 入库 %d 条（口腔 %d / 行业 %d）· 翻页 %d · 错误 %d"
          % (stats["raw"], len(out), by_line.get("dental", 0), by_line.get("general", 0),
             stats["pages"], len(stats["errors"])))
    print("闸门：", payload["meta"]["gateReason"])
    print("输出：", os.path.basename(outpath))


if __name__ == "__main__":
    main()
