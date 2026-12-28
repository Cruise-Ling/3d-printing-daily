# -*- coding: utf-8 -*-
"""_sparkx_collect.py — SPARKX 系列专栏渠道采集器（回填与日更共用一套）

定位
--------------------------------------------------------------------------
与 `_k3_collect_channels.py` 同构：**只做抓取 / 归一 / 去重**，不写语义字段
（sentiment / topics / dimensions / problemPoints / summaryCn 一律交标注层）。
产出候选池 `_sparkx_candidates_YYYYMMDD.json`，标注后由 `_sparkx_items_build.py`
并进 `_sparkx_items.json`（单一数据源），再由 `_build_sparkx.py` 整页重建。

通道（每通道在 sources[] 里如实记 code / accepted；失败不静默）
--------------------------------------------------------------------------
  youtube  YouTube Data API v3（复用 _k3_creds.json 的 apiKey）  自动
  bili     B站搜索（_bili_search 公共模块）                       自动
  forum    Creality 官方论坛 Discourse 标签页 + 正文              自动
  news     Google News RSS（媒体层，sourceType=媒体 恒不计声量）   自动
  reddit   Arctic Shift 镜像（通道当前不稳，如实记错误，不伪造 0）   自动

相关性闸门（为什么必须严）
--------------------------------------------------------------------------
SPARKX 是通用词（搜索会召回一堆无关内容）；判据统一为
`sq(s).find('sparkx') >= 0`（sq = 小写 + 去空白，兼容 "Spark X" / "SPARKX"）。
所有通道共用这一条，不在各通道各写一份。

用法
--------------------------------------------------------------------------
  python _sparkx_collect.py --days 365                 # 首版回填（全通道）
  python _sparkx_collect.py --days 14                  # 日更窗口
  python _sparkx_collect.py --days 365 --only youtube,bili
  python _sparkx_collect.py --days 14 --out _x.json
"""
import argparse
import datetime
import email.utils
import html as _html
import json
import os
import re
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import _k3_collect_channels as K   # 复用 http_get / strip_tags / in_window / ENG(uid_of) 等

TODAY = datetime.date.today()
D8 = TODAY.strftime("%Y%m%d")
ENG = K.ENG

# ============================================================================
# 闸门（全通道共用一条）
# ============================================================================
SPARKX_RE = re.compile(r"sparkx", re.I)


def sq(s):
    """小写 + 去掉全部空白：'Spark X i7' / 'SPARKX i7' 统一成 'sparkxi7'。"""
    return re.sub(r"\s+", "", (s or "").lower())


def is_sparkx(*parts):
    return bool(SPARKX_RE.search(sq(" ".join([p or "" for p in parts]))))


# ============================================================================
# YouTube
# ============================================================================
YT_ENDPOINT = "https://www.googleapis.com/youtube/v3"
YT_QUERIES = [
    "SPARKX i7",
    "SPARKX i8",
    "Creality SPARKX",
    "SPARKX i7 review",
    "SPARKX i8 review",
    "SPARKX i7 Nano",
]
_OFFICIAL_RE_YT = re.compile(r"^creality", re.I)


def yt_relevant(title, desc):
    return is_sparkx(title, desc)


def collect_youtube(days, sources, errors):
    key = (K.CREDS.get("youtube") or {}).get("apiKey", "").strip()
    if not key:
        sources.append({"channel": "YouTube", "step": "skip", "code": "NO_KEY",
                        "note": "缺 apiKey，跳过（见 _k3_creds.json）"})
        return []
    out, seen = [], set()
    pages = 2 if days > 60 else 1
    after = ""
    if days > 0:
        after = (TODAY - datetime.timedelta(days=days)).strftime("%Y-%m-%dT00:00:00Z")
    for q in YT_QUERIES:
        token = ""
        for pi in range(pages):
            params = {"part": "snippet", "type": "video", "maxResults": 50,
                      "order": "relevance", "q": q, "key": key}
            if after:
                params["publishedAfter"] = after
            if token:
                params["pageToken"] = token
            url = "%s/search?%s" % (YT_ENDPOINT, urllib.parse.urlencode(params))
            code, txt = K.http_get(url, {"Accept": "application/json"}, timeout=25, retries=2, backoff=6.0)
            if code != 200:
                errors.append({"site": "YouTube", "query": q, "page": pi + 1,
                               "err": "HTTP %s %s" % (code, str(txt)[:120])})
                sources.append({"channel": "YouTube", "query": q, "page": pi + 1,
                                "code": code, "accepted": 0})
                break
            try:
                j = json.loads(txt)
            except Exception as e:
                errors.append({"site": "YouTube", "query": q, "err": "JSON %s" % str(e)[:80]})
                break
            hits = []
            for it in (j.get("items") or []):
                v0 = (it.get("id") or {}).get("videoId") or ""
                sn = it.get("snippet") or {}
                title = _html.unescape((sn.get("title") or "")).strip()
                desc = _html.unescape((sn.get("description") or "")).strip()
                if not v0 or not title or not yt_relevant(title, desc):
                    continue
                pub = K.iso_to_date(sn.get("publishedAt") or "")
                if not K.in_window(pub, days):
                    continue
                if v0 in seen:
                    continue
                seen.add(v0)
                hits.append({"v": v0, "title": title, "desc": desc, "pub": pub,
                             "ch": sn.get("channelTitle") or ""})
            if not hits:
                sources.append({"channel": "YouTube", "query": q, "page": pi + 1,
                                "code": code, "accepted": 0})
            else:
                # 批量补 statistics（一次调用拿整批，省配额）
                stats = {}
                sp = urllib.parse.urlencode({"part": "statistics",
                                             "id": ",".join(h["v"] for h in hits), "key": key})
                code2, txt2 = K.http_get("%s/videos?%s" % (YT_ENDPOINT, sp), {"Accept": "application/json"},
                                         timeout=25, retries=2, backoff=6.0)
                if code2 == 200:
                    try:
                        for it in (json.loads(txt2).get("items") or []):
                            stats[it.get("id") or ""] = it.get("statistics") or {}
                    except Exception:
                        pass
                for h in hits:
                    st = stats.get(h["v"]) or {}
                    out.append({
                        "platform": "YouTube", "site": "YouTube",
                        "channel": "海外", "country": "US", "language": "EN",
                        "contentKind": "视频",
                        "sourceType": "官方" if _OFFICIAL_RE_YT.match(h["ch"]) else "",
                        "suspect": K.suspect_tags("YouTube", h["ch"]),
                        "signal": K.signal_youtube(st.get("viewCount") or "0"),
                        "sourceLink": "https://www.youtube.com/watch?v=%s" % h["v"],
                        "publishedAt": h["pub"],
                        "titleCn": h["title"],
                        "originalText": K.strip_tags(h["title"] + ". " + h["desc"])[:600],
                        "heat": "播放 %s / 点赞 %s / 评论 %s / 频道：%s" % (
                            K.fmt_num(st.get("viewCount")), K.fmt_num(st.get("likeCount")),
                            K.fmt_num(st.get("commentCount")), h["ch"]),
                        "collectMethod": "auto",
                        "foundBy": "youtube search: %s (p%d)" % (q, pi + 1),
                        "_author": h["ch"],
                    })
                sources.append({"channel": "YouTube", "query": q, "page": pi + 1,
                                "code": code, "accepted": len(hits)})
            token = j.get("nextPageToken") or ""
            if not token:
                break
            time.sleep(1.2)
        time.sleep(1.2)
    return out


# ============================================================================
# B 站（复用 _bili_search 公共模块）
# ============================================================================
BILI_KEYWORDS = [
    "SPARKX i7",
    "SPARKX i8",
    "创想三维 SPARKX",
    "Creality SparkX",
    "SPARKX i7 评测",
]
_BILI_KEYS = ("platform", "site", "channel", "country", "language", "sourceType",
              "suspect", "signal", "sourceLink", "publishedAt", "titleCn",
              "originalText", "heat", "collectMethod", "foundBy", "_author", "_duration")


def bili_relevant(title, desc):
    return is_sparkx(title, desc)


def collect_bili(days, sources, errors):
    try:
        import _bili_search as B
    except Exception as e:
        errors.append({"site": "B站", "err": "模块不可用: %s" % type(e).__name__})
        sources.append({"channel": "B站", "step": "skip", "code": "NO_MODULE", "accepted": 0})
        return []
    raw, src, err = B.search(BILI_KEYWORDS, gate=bili_relevant, days=days, label="B站")
    sources.extend(src)
    errors.extend(err)
    out = []
    for it in raw:
        r = {k: it[k] for k in _BILI_KEYS if k in it}
        r["contentKind"] = "视频"
        out.append(r)
    return out


# ============================================================================
# Creality 官方论坛（Discourse 标签页；标题 + 正文首帖）
# ============================================================================
FORUM_HOST = "https://forum.creality.com"
FORUM_TAGS = ["sparkx", "sparkxi7", "i7"]
FORUM_RATE_SEC = 1.0
FORUM_OFFICIAL_RE = re.compile(
    r"official|release notes|user guide|firmware|maintenance|share your work|pioneer program|"
    r"guide\b|showcase|launch|survey|how to connect|first print guide|calibration guide", re.I)


def forum_topic_link(t):
    return "%s/t/%s/%s" % (FORUM_HOST, t.get("slug") or "topic", t.get("id"))


def _forum_body(tid):
    """取首帖正文（cooked HTML → 纯文本）。失败返回空串，不阻塞。"""
    code, txt = K.http_get("%s/t/%s.json" % (FORUM_HOST, tid), {"Accept": "application/json"},
                           timeout=20, retries=1, backoff=3.0)
    if code != 200:
        return ""
    try:
        j = json.loads(txt)
        posts = ((j.get("post_stream") or {}).get("posts") or [])
        if not posts:
            return ""
        return K.strip_tags(posts[0].get("cooked") or "")[:800]
    except Exception:
        return ""


def forum_relevant(title, tags):
    if is_sparkx(title):
        return True
    tags = [str(x).lower() for x in (tags or [])]
    if "sparkx" in tags or "sparkxi7" in tags:
        return True
    if "i7" in tags and re.search(r"\bi7\b", (title or ""), re.I):
        return True
    return False


def collect_forum(days, sources, errors):
    out, seen = [], set()
    pages = 2 if days > 60 else 1
    for tg in FORUM_TAGS:
        for pg in range(pages):
            url = "%s/tag/%s.json%s" % (FORUM_HOST, tg, ("?page=%d" % pg) if pg else "")
            code, txt = K.http_get(url, {"Accept": "application/json"}, timeout=25, retries=2, backoff=6.0)
            if code != 200:
                errors.append({"site": "Creality 官方论坛", "query": "tag/" + tg,
                               "err": "HTTP %s %s" % (code, str(txt)[:120])})
                sources.append({"channel": "Creality 官方论坛", "query": "tag/" + tg,
                                "code": code, "accepted": 0})
                break
            try:
                j = json.loads(txt)
            except Exception as e:
                errors.append({"site": "Creality 官方论坛", "query": "tag/" + tg,
                               "err": "JSON %s" % str(e)[:80]})
                break
            tl = j.get("topic_list") or {}
            topics = tl.get("topics") or []
            if not topics:
                sources.append({"channel": "Creality 官方论坛", "query": "tag/" + tg,
                                "code": code, "accepted": 0})
                break
            got = 0
            for t in topics:
                tid = t.get("id")
                title = _html.unescape((t.get("title") or "")).strip()
                if not tid or not title or tid in seen:
                    continue
                tags = t.get("tags") or []
                if not forum_relevant(title, tags + [tg]):
                    continue
                pub = (t.get("created_at") or "")[:10]
                if not K.in_window(pub, days):
                    continue
                seen.add(tid)
                body = _forum_body(tid)
                time.sleep(FORUM_RATE_SEC)
                got += 1
                official = bool(FORUM_OFFICIAL_RE.search(title))
                out.append({
                    "platform": "Creality 官方论坛", "site": "Creality 官方论坛",
                    "channel": "海外", "country": "US", "language": "EN", "contentKind": "图文",
                    "sourceType": "官方" if official else "用户",
                    "suspect": [],
                    "signal": "high" if (t.get("posts_count") or 0) >= 5 else
                              ("mid" if (t.get("posts_count") or 0) >= 2 else "low"),
                    "sourceLink": forum_topic_link(t),
                    "publishedAt": pub,
                    "titleCn": title,
                    "originalText": ((title + ". " + body) if body else title)[:800],
                    "heat": "浏览 %s / 回复 %s" % (K.fmt_num(t.get("views")), K.fmt_num(t.get("posts_count"))),
                    "collectMethod": "auto",
                    "foundBy": "forum tag: %s" % tg,
                    "forumTags": tags,
                    "_author": "",
                })
            sources.append({"channel": "Creality 官方论坛", "query": "tag/%s%s" % (tg, " p%d" % (pg + 1) if pg else ""),
                            "code": code, "accepted": got, "total": len(topics)})
            more = bool(tl.get("more_topics_url"))
            time.sleep(FORUM_RATE_SEC)
            if not more:
                break
    return out


# ============================================================================
# Google News RSS（媒体层：sourceType=媒体 恒不计声量）
# ============================================================================
NEWS_QUERIES_EN = ['"SPARKX i7"', '"SPARKX i8"', "Creality SparkX", '"SPARKX i7" Nano']
NEWS_QUERIES_CN = ["创想三维 SPARKX"]
NEWS_MAX_PER_Q = 40


def _news_clean(s):
    s = _html.unescape(s or "")
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _news_iso(pub):
    try:
        return email.utils.parsedate_to_datetime(pub).date().isoformat()
    except Exception:
        return ""


def collect_news(days, sources, errors):
    out, seen = [], set()
    own_start = (TODAY - datetime.timedelta(days=days)).isoformat() if days > 0 else ""
    combos = [("en-US", "US", "US:en", q) for q in NEWS_QUERIES_EN] + \
             [("zh-CN", "CN", "CN:zh-Hans", q) for q in NEWS_QUERIES_CN]
    for hl, gl, ceid, q in combos:
        query = "%s when:%dd" % (q, max(days, 1))
        url = ("https://news.google.com/rss/search?q=%s&hl=%s&gl=%s&ceid=%s"
               % (urllib.parse.quote(query), hl, gl, ceid))
        code, txt = 0, ""
        for i in range(2):
            try:
                req = urllib.request.Request(url, headers={
                    "User-Agent": K.UA,
                    "Accept": "application/rss+xml, application/xml, text/xml"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    txt = r.read().decode("utf-8", "replace")
                code = 200
                break
            except Exception as e:
                code = "ERR"
                txt = "%s: %s" % (type(e).__name__, str(e)[:100])
                time.sleep(2.5)
        if code != 200:
            errors.append({"site": "Google News", "query": q, "err": str(txt)[:140]})
            sources.append({"channel": "Google News", "query": q, "code": code, "accepted": 0})
            continue
        try:
            root = ET.fromstring(txt.encode("utf-8"))
        except Exception as e:
            errors.append({"site": "Google News", "query": q, "err": "XML %s" % str(e)[:80]})
            sources.append({"channel": "Google News", "query": q, "code": code, "accepted": 0})
            continue
        items = root.findall(".//item")[:NEWS_MAX_PER_Q]
        got = 0
        for it in items:
            title = _news_clean(it.findtext("title") or "")
            link = (it.findtext("link") or "").strip()
            desc = _news_clean(it.findtext("description") or "")
            pub = _news_iso(it.findtext("pubDate") or "")
            src = _news_clean(it.findtext("source") or "")
            if not title or not link:
                continue
            if own_start and pub and pub < own_start:
                continue
            # 主体词逐字校验：只认标题里真的写着 sparkx 的报道
            if not is_sparkx(title):
                continue
            if link in seen:
                continue
            seen.add(link)
            got += 1
            cn = (hl == "zh-CN")
            out.append({
                "platform": src or ("Google News" if not cn else "Google News"),
                "site": src or "Google News",
                "channel": "国内" if cn else "海外",
                "country": "CN" if cn else "US",
                "language": "ZH" if cn else "EN",
                "contentKind": "图文",
                "sourceType": "媒体",
                "suspect": [],
                "signal": "mid",
                "sourceLink": link,
                "publishedAt": pub,
                "titleCn": title,
                "originalText": ((title + ". " + desc) if desc else title)[:600],
                "heat": "",
                "collectMethod": "auto",
                "foundBy": "google news: %s" % q,
                "_author": src,
            })
        sources.append({"channel": "Google News", "query": q, "code": code, "accepted": got,
                        "total": len(items)})
        time.sleep(1.4)
    return out


# ============================================================================
# Reddit（Arctic Shift 镜像；通道 2026-12-28 实测 301/500，不稳定，如实记录）
# ============================================================================
REDDIT_SUBS = ["Creality", "3Dprinting", "3dprinter"]


def collect_reddit(days, sources, errors):
    out, seen = [], set()
    after_ts = int((datetime.datetime.now() - datetime.timedelta(days=max(days, 1))).timestamp()) if days > 0 else 0
    for sub in REDDIT_SUBS:
        qs = "subreddit=%s&limit=100&sort=desc" % urllib.parse.quote(sub)
        if after_ts:
            qs += "&after=%d" % after_ts
        url = "https://arctic-shift.photon-reddit.com/api/posts/search?" + qs
        code, txt = 0, ""
        for i in range(2):
            try:
                req = urllib.request.Request(url, headers={
                    "User-Agent": "windows:creality-sparkx-research:v1.0 (by /u/creality_data)"})
                with urllib.request.urlopen(req, timeout=25) as r:
                    txt = r.read().decode("utf-8", "replace")
                code = 200
                break
            except Exception as e:
                code = "ERR"
                txt = "%s: %s" % (type(e).__name__, str(e)[:100])
                time.sleep(3.0 * (i + 1))
        if code != 200:
            errors.append({"site": "Reddit", "query": "r/" + sub, "err": str(txt)[:140]})
            sources.append({"channel": "Reddit", "query": "r/" + sub, "code": code, "accepted": 0})
            continue
        try:
            data = json.loads(txt).get("data") or []
        except Exception as e:
            errors.append({"site": "Reddit", "query": "r/" + sub, "err": "JSON %s" % str(e)[:80]})
            continue
        got = 0
        for p in data:
            title = _html.unescape(p.get("title") or "").strip()
            body = (p.get("selftext") or "").strip()
            if not title or not is_sparkx(title, body):
                continue
            pid = p.get("id") or ""
            if pid in seen:
                continue
            seen.add(pid)
            perma = p.get("permalink") or ""
            link = ("https://www.reddit.com" + perma) if perma.startswith("/") else (p.get("url") or "")
            pub = K.ts_to_date(p.get("created_utc"))
            if not link or not K.in_window(pub, days):
                continue
            got += 1
            author = p.get("author") or ""
            out.append({
                "platform": "Reddit", "site": "Reddit",
                "channel": "海外", "country": "US", "language": "EN", "contentKind": "图文",
                "sourceType": "官方" if re.match(r"^/?u/creality", author, re.I) else "用户",
                "suspect": [],
                "signal": "high" if (p.get("score") or 0) >= 50 else ("mid" if (p.get("score") or 0) >= 5 else "low"),
                "sourceLink": link,
                "publishedAt": pub,
                "titleCn": title,
                "originalText": ((title + ". " + K.strip_tags(body)) if body else title)[:800],
                "heat": "score %s / 评论 %s / u/%s" % (p.get("score"), p.get("num_comments"), author),
                "collectMethod": "auto",
                "foundBy": "arctic-shift r/%s" % sub,
                "_author": author,
            })
        sources.append({"channel": "Reddit", "query": "r/" + sub, "code": code, "accepted": got,
                        "total": len(data)})
        time.sleep(1.5)
    return out


# ============================================================================
# 主流程
# ============================================================================
def main():
    ap = argparse.ArgumentParser(description="SPARKX 系列专栏渠道采集器")
    ap.add_argument("--days", type=int, default=14, help="发布日窗口天数，0 = 不限（首版回填用 365）")
    ap.add_argument("--only", default="all",
                    help="逗号分隔：youtube,bili,forum,news,reddit 或 all")
    ap.add_argument("--out", default="_sparkx_candidates_%s.json" % D8)
    args = ap.parse_args()

    only = [x.strip() for x in args.only.split(",") if x.strip()]
    if "all" in only or not only:
        only = ["youtube", "bili", "forum", "news", "reddit"]

    sources, errors, cands = [], [], []
    if "youtube" in only:
        cands += collect_youtube(args.days, sources, errors)
    if "bili" in only:
        cands += collect_bili(args.days, sources, errors)
    if "forum" in only:
        cands += collect_forum(args.days, sources, errors)
    if "news" in only:
        cands += collect_news(args.days, sources, errors)
    if "reddit" in only:
        cands += collect_reddit(args.days, sources, errors)

    raw_n = len(cands)

    # 去重 + uid/dedupKey（与页面 same uid 口径：sha1(norm_url|text[:200])[:16]）
    rows, seen_uid, seen_url = [], set(), set()
    have_uid, have_url = set(), set()
    try:
        if os.path.exists(os.path.join(HERE, "_sparkx_items.json")):
            seed = json.load(open(os.path.join(HERE, "_sparkx_items.json"), encoding="utf-8"))
            for it in seed.get("items") or []:
                have_uid.add(it.get("uid") or ENG.uid_of(it))
                k = ENG.norm_url(it.get("sourceLink") or "")
                if k:
                    have_url.add(k)
    except Exception:
        pass

    for c in cands:
        u = ENG.uid_of(c)
        k = ENG.norm_url(c.get("sourceLink") or "")
        if u in seen_uid:
            continue
        if k and k in seen_url:
            continue
        seen_uid.add(u)
        if k:
            seen_url.add(k)
        rec = dict(c)
        rec["uid"] = u
        rec["dedupKey"] = k
        if u in have_uid:
            rec["dupWithPage"] = "uid"
        elif k and k in have_url:
            rec["dupWithPage"] = "url"
        rows.append(rec)

    rows.sort(key=lambda r: (r.get("publishedAt") or "", r.get("platform") or ""), reverse=True)
    fresh = [r for r in rows if not r.get("dupWithPage")]

    payload = {
        "generatedAt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "windowDays": args.days,
        "windowFrom": (TODAY - datetime.timedelta(days=args.days)).isoformat() if args.days > 0 else "",
        "note": "候选池：仅完成抓取/归一化/去重。sentiment/topics/dimensions/problemPoints/summaryCn/model 待标注。",
        "counts": {
            "rawFetched": raw_n,
            "deduped": len(rows),
            "freshVsPage": len(fresh),
            "dupWithPage": len(rows) - len(fresh),
        },
        "sources": sources,
        "errors": errors,
        "items": rows,
    }
    out_path = os.path.join(HERE, args.out)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)

    by_plat = {}
    for r in rows:
        by_plat[r["platform"]] = by_plat.get(r["platform"], 0) + 1
    print("=" * 78)
    print("SPARKX 渠道采集 · %s  窗口=%s（近 %d 天）" % (payload["generatedAt"], payload["windowFrom"] or "不限", args.days))
    print("抓取 %d → 去重后 %d → 相对页面新增 %d" % (raw_n, len(rows), len(fresh)))
    print("分渠道：%s" % (by_plat or "无"))
    print("分信号：%s" % {k: sum(1 for r in rows if r.get("signal") == k) for k in ("high", "mid", "low")})
    print("来源：")
    for s in sources:
        print("  - %s" % s)
    if errors:
        print("错误 %d 条：" % len(errors))
        for e in errors[:15]:
            print("  ! %s" % e)
    print("输出：%s" % out_path)
    print("=" * 78)
    return 0


if __name__ == "__main__":
    sys.exit(main())
