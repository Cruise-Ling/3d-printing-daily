# -*- coding: utf-8 -*-
"""光固化专栏 · Google News RSS 行业媒体通道（2026-12-10 G 批接入）

为什么是这个通道
----------------
口腔线 7 家竞品（先临/铼赛/迅实/瑞通/联泰/铖联/清锋）在通用 3D 打印渠道里几乎
没有声量，但它们在**行业媒体**上并不安静。2026-12-10 实测覆盖：

    SprintRay 22 · Formlabs 17 · SHINING 3D 48 · HeyGears 11
    UnionTech 11 · Chamlion 37（含噪声，见下）· LuxCreo 2 · Riton 1 · RAYSHAPE 0
    先临三维 11 · 迅实 2 · 瑞通 8 · 联泰 1 · 铖联 6

同时排除了两个看似可行、实际抓不到的方案（都是 2026-12-10 实测）：
- 3DPrint.com / 3Dnatives 的 `?s=` 搜索页返回的是**最新文章列表**，不是搜索结果；
  tag 归档页无 `<article>` 容器（JS 渲染）；`/wp-json/` REST API 直接 401。
- All3DP、Dental Products Report 搜索页同为 JS 渲染，纯 HTTP 拿不到结果。

纪律
----
1. **只采公开 RSS，不登录、不绕付费墙**；
2. `sourceType = 媒体` —— 媒体内容只能提供「竞品动态 / 问题线索」，
   **永远不进声量分母**（页面 isValidItem 已排除 官方/媒体）；
3. 不判情感、不写问题点，那是标注层的职责；
4. **主体词必须逐字校验**：Google News 的 `q` 是模糊匹配，实测
   `Chamlion dental` 会召回 "Oral Health Champion"、`铖联` 会召回 "铖昌科技"。
   不校验标题品牌词，媒体层会变成噪声池。
"""
import datetime as dt
import email.utils
import html as H
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

CH_WINDOW_DAILY = 120       # 竞品在媒体上属低频，30 天窗日更会长期 0 命中
CH_WINDOW_BACKFILL = 365

PACE = 1.6                  # Google News 对匿名请求友好，但别打太密
MAX_ITEMS_PER_Q = 40

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
UA = {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                     "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
      "Accept": "application/rss+xml, application/xml, text/xml"}

# 关键词表缺省值：配置里 newsQueries 缺失时兜底，保证通道不会静默空转
KW_EN = [
    "SprintRay dental 3D printer", "Formlabs dental", "Shining 3D dental",
    "HeyGears dental", "UnionTech 3D printing", "Chamlion dental",
    "LuxCreo dental", "Riton dental 3D", "RAYSHAPE dental",
]
KW_CN = ["先临三维 齿科", "铼赛 RAYSHAPE", "迅实 SprintRay", "瑞通 增材",
         "联泰 齿科", "铖联", "清锋 LuxCreo"]

# 主体词校验表：标题必须**逐字**命中其中之一，才算这篇真的在讲这家公司。
# 键是规范名（仅用于留痕），值是可接受的写法。
BRAND_WORDS = {
    "SprintRay": ["sprintray"],
    "Formlabs": ["formlabs"],
    "Shining3D": ["shining 3d", "shining3d", "shining3d", "先临三维", "先临"],
    "HeyGears": ["heygears", "黑格"],
    "UnionTech": ["uniontech", "联泰"],
    "Chamlion": ["chamlion", "铖联"],
    "LuxCreo": ["luxcreo", "清锋"],
    "Riton": ["riton", "瑞通"],
    "RAYSHAPE": ["rayshape", "铼赛"],
}

# 规范名 → 品牌 code（2026-12-10 修）：原来适配器只写 `newsBrand`（规范名），
# `brand` 留给 _resin_collect 的「按正文猜品牌」兜底，而 Google News 的 description
# 是**相关报道聚合**，常提到邻居家 —— 实测 5 篇 SprintRay 报道被归给黑格、
# 2 篇 SHINING 3D 报道被归给黑格，竞品分母直接失真。媒体条目的主体由标题逐字校验
# 得到，比正文猜可靠得多，所以在这里就把 brand code 写死。
BRAND_CODE = {
    "SprintRay": "xunshi", "Formlabs": "fromlab", "Shining3D": "shining3d",
    "HeyGears": "heygears", "UnionTech": "uniontech", "Chamlion": "chamlion",
    "LuxCreo": "luxcreo", "Riton": "ruitong", "RAYSHAPE": "laisai",
}

# 齿科 / 打印语境：媒体新闻里品牌可能出现在财报、诉讼、融资等商业语境，
# 这类同样有价值（竞品动态），所以语境门槛只要求「齿科或打印」二者其一。
DENTAL_RX = re.compile(r"dental|dentist|orthodon|aligner|crown|denture|implant|"
                       r"齿科|口腔|牙科|牙冠|义齿|正畸|种植|假牙", re.I)
PRINT_RX = re.compile(r"3d print|additive|printer|printing|resin|sla\b|dlp\b|"
                      r"3d打印|增材|光固化|树脂|打印机", re.I)
# 纯 FDM / 无关技术路线：媒体层不做技术路线过滤（竞品动态要看全），
# 但明显跑题的时政/娱乐新闻一律不进。
NOISE_RX = re.compile(r"obituar|horoscope|lottery|celebrity|football|match report", re.I)
# 明确非光固化的技术路线（SLS 粉末烧结 / SLM 金属 / 激光雕刻 / 扫描仪）。
# 注意不要写裸 "metal"：口腔里 "metal framework / metal-free" 是正常讨论词。
TECH_OFF_RX = re.compile(
    r"\bsls\b|\bslm\b|selective laser|powder bed|metal 3d print|metal additive|"
    r"metal-?based 3d|激光雕刻|激光切割|laser engrav|laser cutt|"
    r"3d scanner|scanner\b|扫描仪|ein ?scan", re.I)


def _clean(s):
    """RSS 的 description 是 HTML 片段，去掉标签与实体，压成单行。"""
    s = H.unescape(s or "")
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _iso(pub):
    """RFC822（Mon, 04 May 2026 10:00:00 GMT）→ YYYY-MM-DD。失败返回空串。"""
    try:
        return email.utils.parsedate_to_datetime(pub).date().isoformat()
    except Exception:
        return ""


def _subject_of(title):
    """返回 (规范品牌名, 命中的写法)；未命中返回 (None, None)。

    只校验**标题**，不校验描述：Google News 的描述常是「相关报道」聚合，
    拿描述校验会把「提到邻居家」也算成主体，反而放宽噪声。
    """
    low = (title or "").lower()
    for name, words in BRAND_WORDS.items():
        for w in words:
            if w in low:
                return name, w
    return None, None


def news_queries(cfg, daily, today):
    """日更轮转：9 条英文 + 7 条中文里，英文取 3、中文取 2（3 天轮一遍）。

    全量 16 条每轮都打会让日更链多 16 次请求（≈26 秒 + 重试），且竞品新闻本就低频，
    每天重复查同一批词没有增量。回填走全量。
    """
    conf = (cfg or {}).get("newsQueries") or {}
    en = [k for k in (conf.get("en") or []) if k] or list(KW_EN)
    cn = [k for k in (conf.get("cn") or []) if k] or list(KW_CN)
    if not daily:
        return [("en-US", "US", "US:en", k) for k in en] + \
               [("zh-CN", "CN", "CN:zh-Hans", k) for k in cn]
    pick = []
    ie, ic = today.toordinal() % len(en), today.toordinal() % len(cn)
    for i in range(min(3, len(en))):
        pick.append(("en-US", "US", "US:en", en[(ie + i) % len(en)]))
    for i in range(min(2, len(cn))):
        pick.append(("zh-CN", "CN", "CN:zh-Hans", cn[(ic + i) % len(cn)]))
    return pick


def _fetch(q, hl, gl, ceid, window_days):
    """拉一条 Google News RSS。window_days 用 Google 自带的 when: 语法收紧时间。"""
    query = "%s when:%dd" % (q, window_days)
    url = ("https://news.google.com/rss/search?q=%s&hl=%s&gl=%s&ceid=%s"
           % (urllib.parse.quote(query), hl, gl, ceid))
    with OPENER.open(urllib.request.Request(url, headers=UA), timeout=30) as r:
        raw = r.read()
    if not raw or b"<rss" not in raw.lower():
        raise ValueError("非 RSS 响应（%d 字节）" % len(raw))
    return ET.fromstring(raw).findall(".//item")


def collect(cfg, ctx):
    """返回 (recall, errors)；条目写进 ctx['topics']，schema 与主采集器一致。"""
    daily = ctx["daily"]
    today = ctx["today"]
    stats = ctx["stats"]
    seen = ctx["seen"]
    topics = ctx["topics"]
    model_of = ctx["model_of"]
    competitor_hits = ctx["competitor_hits"]

    window = CH_WINDOW_DAILY if daily else CH_WINDOW_BACKFILL
    own_start = today - dt.timedelta(days=window)
    min_chars = int((cfg.get("noiseRules") or {}).get("minContentChars", 40))

    recall, errors = [], []
    for hl, gl, ceid, q in news_queries(cfg, daily, today):
        try:
            items = _fetch(q, hl, gl, ceid, window)
        except Exception as e:
            errors.append({"channel": "google-news", "term": q,
                           "error": "%s: %s" % (type(e).__name__, str(e)[:100])})
            recall.append({"layer": "news/blocked", "term": q, "posts": 0, "topics": type(e).__name__})
            time.sleep(PACE)
            continue
        kept = 0
        for it in items[:MAX_ITEMS_PER_Q]:
            title = _clean(it.findtext("title") or "")
            desc = _clean(it.findtext("description") or "")
            link = (it.findtext("link") or "").strip()
            pub = _iso(it.findtext("pubDate") or "")
            if not title or not link:
                continue
            if pub and pub < own_start.isoformat():
                stats["out_of_window"] += 1
                continue
            # 闸门 1：标题必须真含品牌词（防 Chamlion→Oral Health Champion / 铖联→铖昌科技）
            brand, word = _subject_of(title)
            if not brand:
                stats["no_subject"] += 1
                continue
            # 闸门 2：留下痕迹确认是「这条查询词本身错」，不是主体提取错
            blob = (title + " " + desc).strip()
            if not DENTAL_RX.search(blob) and not PRINT_RX.search(blob):
                stats["no_context"] += 1
                continue
            if NOISE_RX.search(blob):
                stats["offtopic"] += 1
                continue
            # 闸门 3（2026-12-10 加）：技术路线。媒体层要「竞品动态」但不要「别家技术路线」——
            # 实测 UnionTech 的金属 SLM、Formlabs 的 Fuse（SLS）、SHINING 3D 的 EinScan 扫描仪
            # 都会被品牌词带进来，混进光固化专栏会让口腔线 Tab 出现一堆非树脂设备。
            # 只剔「明确不是光固化」的技术路线；融资/上市/财报属竞品动态，保留。
            if TECH_OFF_RX.search(blob):
                stats["tech_off"] += 1
                continue
            if len(blob) < min_chars:
                stats["too_short"] += 1
                continue
            src_el = it.find("{*}source")
            outlet = _clean(src_el.text if src_el is not None else "")
            cand = "news:%s" % link
            if cand in seen or cand in topics:
                stats["duplicate"] += 1
                continue
            mcode, mname = model_of(blob)
            comps = competitor_hits(blob)
            topics[cand] = {
                "candKey": cand,
                "queryLayer": "news/" + ("zh" if hl.startswith("zh") else "en"),
                "queryTerm": q[:40],
                "topicId": link, "postId": link,
                "title": title[:200],
                "blurb": desc[:200],
                "originalText": blob[:1200],
                "sourceLink": link,
                "pubDate": pub or today.isoformat(),
                "crawlDate": today.isoformat(),
                "author": outlet or "行业媒体",
                "platform": "Google News",
                "channel": "google-news",
                "channelGroup": "行业媒体",
                "region": "国内" if hl.startswith("zh") else "海外",
                "language": "zh" if hl.startswith("zh") else "en",
                "model": mcode, "modelName": mname,
                "competitorMentioned": comps,
                "newsBrand": brand,
                "brand": BRAND_CODE.get(brand),
                # 媒体层：可看、可作为竞品动态线索，但恒不计入声量分母
                "sourceType": "媒体",
                "heat": 0, "replyCount": 0,
                "collectMethod": "auto",
                "batchKind": "daily" if daily else "backfill",
                "contentKind": "图文",
                "needsReview": True,
                "gate": {"context": True, "subject": True, "offtopic": [],
                         "newsBrand": brand, "matchedWord": word},
            }
            kept += 1
        recall.append({"layer": "news/" + ("zh" if hl.startswith("zh") else "en"),
                       "term": q, "posts": kept, "topics": len(items)})
        time.sleep(PACE)

    return recall, errors
