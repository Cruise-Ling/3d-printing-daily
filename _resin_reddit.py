# -*- coding: utf-8 -*-
"""光固化专栏 · Reddit 通道适配器（2026-11-17 接入；2026-12-09 换主通道）

通道演进
--------
V1.1 口径把 Reddit 记为 `blocked`。2026-11-17 重测发现官方 `new/.rss` 可取，
但只活了两周。**2026-12-09 实测：**

  · www.reddit.com/r/<板块>/new/.rss  → 404，返回 rss.reddit.com 空壳 feed；
  · old.reddit.com/r/<板块>/new/.rss  → 200 但 339KB HTML 登录页；
  · 官方 OAuth access_token        → 无凭据，且 Reddit 自 2026-10-31 起
    不再受理任何新的公开 API 申请（2027-03 公开访问全关，转 Devvit）；
  · api.pullpush.io                → 读超时；
  · **arctic-shift.photon-reddit.com/api/posts/search → 200 + JSON + 当日帖**。

结论：官方路径对新项目已彻底关闭，主通道换成 Arctic Shift 公开归档镜像，
官方 RSS 与 PullPush 降为兜底，三级降级（见 TIERS）。

纪律
----
1. 采集器绝不判情感、绝不写问题点；本模块只产出候选池条目；
2. 强语境闸门：必须同时命中 Creality 自有品牌/光固化机型与树脂工艺词，
   FDM 专有用语只在「同时出现树脂词」的对比帖里放行；
3. 以 permalink 里的 post id 做 candKey，重跑幂等；
4. Arctic Shift 是第三方公益镜像，限流敏感（422 需退避），可能滞后；
   降级与失败必须写进 recall/errors，页面渠道健康据此区分主通道与兜底。
"""
import datetime as dt
import html as html_lib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

BASE_HOST = "https://www.reddit.com"
# 2026-12-10 扩容：原只有 dentallab 一个口腔子版，通用 5 版与口腔线内容互不相交，
# 导致口腔竞品在 Reddit 侧几乎无法被捞到。拆成「每轮必拉」与「日更轮转」两组。
CORE_SUBS = ("resinprinting", "Creality", "3Dprinting", "FixMyPrint", "3dprinter")
# 口腔线：dentallab 技工所 / exocad 技工所设计软件 / dentalimplants 种植 /
# orthodontics 正畸 / DentalHygiene 洁牙。实测帖量 2.9 / 7.1 / 0.6 / 25 / 16.7 帖每天。
DENTAL_SUBS = ("dentallab", "exocad", "dentalimplants", "orthodontics", "DentalHygiene")
SUBS = CORE_SUBS + DENTAL_SUBS


def daily_subs(today, k=2):
    """日更只轮转 k 个口腔子版。

    5 个板块每轮全打 = 板数 7→10、限流重试概率翻倍，会顶到 MAX_SECONDS 上限；
    而口腔线帖量本来就低，隔天轮一遍不会有损失。回填（daily=False）仍走全量 SUBS。
    """
    n = len(DENTAL_SUBS)
    off = today.toordinal() % n
    return tuple(DENTAL_SUBS[(off + i) % n] for i in range(min(k, n)))


NS = {"a": "http://www.w3.org/2005/Atom"}
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

import _resin_models as RM

# 强语境：自有品牌 / 光固化机型
# 2026-12-09：原正则硬编码 halot|mage|one|sky|ray|lite|max，
# 新增的 PioNext（口腔线）、HALOT-X1、X1 Neo 全部命中不到，导致 Reddit 对
# 口腔线与 X1 系列的召回恒为 0。改为**从配置生成**，机型谱系一变自动生效。
def _ok_hint(w):
    """品牌提示词可用性：英文≥3 字符，中文≥2 字（「徕赛」「瑞通」只有两字，不能被长度门槛挡掉）。"""
    w = (w or "").strip()
    if re.search(r"[\u4e00-\u9fff]", w):
        return len(w) >= 2
    return len(w) >= 3


def _build_own_re():
    cfg = RM.load_cfg()
    own = set(b["code"] for b in (cfg.get("brands") or []) if b.get("isOwn")) or {"creality"}
    block = set((a or "").lower() for a in (cfg.get("modelAliasBlock") or []))
    pats = []
    for m in cfg.get("models") or []:
        if (m.get("brand") or "creality") not in own:
            continue
        for a in [m.get("name")] + list(m.get("aliases") or []):
            a = (a or "").strip().lower()
            if a and a not in block:
                pats.append(a)
    for code, words in (cfg.get("brandHints") or {}).items():
        if code.startswith("_") or code not in own:
            continue
        for w in words or []:
            if _ok_hint(w):
                pats.append(w.strip().lower())
    pats = sorted(set(pats), key=len, reverse=True)
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(p) for p in pats)
                      + r")(?![a-z0-9])", re.I)


def _build_resin_re():
    """树脂工艺词 + 口腔语境词（口腔线帖子常只说 crown/aligner 而不说 resin）。"""
    cues = [c for c in (RM.load_cfg().get("dentalCues") or []) if c]
    base = (r"\bresin\b|\bsla\b|\bmsla\b|\blcd\b|\bdlp\b|\bphotopolymer\b|\bfep\b|\bnfep\b|"
            r"\bvat\b|\bcure[ds]?\b|\bcuring\b|\buv\b|光固化|树脂")
    extra = "|".join(re.escape(c.lower()) for c in cues)
    return re.compile(base + ("|" + extra if extra else ""), re.I)


OWN_RE = _build_own_re()
RESIN_RE = _build_resin_re()
# 强光固化信号：FDM 帖的否决依据。原逻辑拿 OWN_RE 当否决依据，
# 导致「Creality K1 with resin-like finish」这类帖因命中品牌名而被放行。
RESIN_STRONG = re.compile(
    r"\bhalot\b|\bpionext\b|\bsla\b|\bmsla\b|\blcd\b|\bdlp\b|"
    r"光固化|树脂|离型膜|料槽|resin\s+(printer|printing|3d)", re.I)
# 牙科语境 + 打印语境（口腔子版专用闸门）
# 2026-12-10：只把子版加进来是不够的——口腔子版的帖子大多不提 Creality，也不提竞品品牌，
# 而是「这款树脂打牙模效果怎样」「氮气固化对透明保持器有用吗」。用通用闸门
# （必须有自有品牌或口腔竞品）会把它们全判 no_subject。实测 dentallab 拉 21 条、入库 0 条。
# 所以口腔板块改用「牙科词 + 打印词」双命中，与 _resin_backfill.py 的口径保持一致。
def _build_dental_ctx_re():
    cues = [c for c in (RM.load_cfg().get("dentalCues") or []) if c]
    if not cues:
        return None
    return re.compile("|".join(re.escape(c.lower()) for c in cues), re.I)


# 职业咨询 / 盗版软件广告：与 _resin_backfill.py 的 JOB_RX / SPAM_RX 同口径。
# 口腔板块放开闸门后必然带进这类帖（实测 dentallab 5 条里 1 条是「19 岁在技工所怎么升职」），
# 它们命中「dental + print」但对产品口碑零价值。
NOISE_POST_RX = re.compile(
    r"\[for hire\]|\[hiring\]|\bhiring\b|job offer|resume|salary|career advice|"
    r"looking for (?:a )?job|remote cad designer|how to move up|move up in|career path|"
    r"keygen|\bcrack\b|\btelegram\b|"
    r"whatsapp|best price|best offer|@@|dm me|text me|inbox me|for sale|discount code|"
    r"招聘|求职|简历", re.I)

DENTAL_CTX_RE = _build_dental_ctx_re()

# 患者问诊 / 学术问卷 / 诊室招租（2026-12-10 三轮加，全板块生效）。
# 为什么需要单独一条：这类帖天然命中「dental + print」双词闸门，但讲的不是设备。
# 实测口腔子版 360 天回填残留的 39 条里，「我牙疼要不要种牙」「本科论文问卷」
# 「迪拜牙科诊室招租」「Trade」占 10 条，且全部被算进了有效样本分母。
# 口径纪律：入库样本必须是「设备/材料的使用反馈」，患者诊疗咨询与学术问卷不是。
PATIENT_RX = re.compile(
    r"sleep apnea|snoring|qualify for (?:full arch|implants?)|implant process actually|"
    r"my teeth|tooth hurts|dentist said|wisdom teeth|root canal|have cavities|"
    # 问卷只认「学生论文 / 校级调研」：裸 survey 会误杀
    # 「Resin 3D printing survey: safety practices」「如何处置废 IPA（小型调研）」
    # 这类真正有价值的行业安全实践讨论（2026-12-10 回归实测误杀 3 条）。
    r"student survey|college thesis|\[research\]|university survey|academic survey|"
    r"room for rent|space for rent|clinic for sale|"
    r"^\s*trade\s*$", re.I)

# 盗版软件 / 拉客交易帖（2026-12-10 日更实测 21 条进池、8 条被算进有效样本）。
# 为什么 NOISE_POST_RX 拦不住：r/exocad 的广告正文常把「TEL @xxx / Telegram」放在第 500 字之后，
# 而标题只写「I'm interested in this dental software」「Busco ipcase y millbox para intercambiar」。
# 所以这里补一层**标题级显式征集语**，且不限口腔子版（通用板块同样会渗）。
SOLICIT_RX = re.compile(
    r"interested in this .{0,24}software|trading this software|software available for exchange|"
    r"exchange only|para intercambiar|intercambiar|available if any ?one want|"
    r"\bbusco\b.{0,40}\b(software|cam|cad|exocad|millbox|ipcase|shera|titan|exoplan)\b|"
    r"\btel\s*@|@madil|@cadcamsoft|\btrade\b.{0,20}\bdll\b|\bdll\b.{0,20}\btrade\b|"
    r"\bwts\b|\bwtb\b|激活码|破解版|keygen|"
    # 联系方式与电商口吻：与 NOISE_POST_RX 同族，但这里**全板块生效**
    # （回填候选里 23 条「Dental softwares best offer telegram: keinsoft」就是漏在只对口腔子版生效）
    r"\btelegram\b|whatsapp|@@|dm me|text me|inbox me|discount code|"
    r"best offer|bulk sale|🦷|installation services?|"
    r"i offer .{0,30}(?:service|install|software)|"
    r"for exchanging|exchanging (?:dental|software)|\blooking to trade\b", re.I)
# 注 1：不要加裸 cracked —— 实测「Elegoo saturn ultra ... build plate is cracked」这类真实硬件反馈会被误杀。
# 注 2：不要加裸 best price —— 实测 4 条 ELEGOO/ANYCUBIC 评测视频简介里带「best price」促销语，
#       被误判成广告。促销口吻一律要求同时出现联系方式（telegram/@/dm me）。
PRINT_CTX_RE = re.compile(
    r"\bprint(?:er|ing|ed|s)?\b|\bresin\b|\bsla\b|\bmsla\b|\blcd\b|\bdlp\b|"
    r"\bcuring\b|\bslicer?\b|打印|树脂|光固化|离型膜|料槽", re.I)


def _build_dental_cmp_re():
    """口腔线竞品机型/品牌正则（黑格 A2D/A3D + 先临/徕赛/讯实/瑞通）。

    为什么纯竞品帖也要收：GTM 要的是「服务口腔行业的设备用户反馈」，
    只收我方会让口腔线在 Reddit 恒为 0。但**只放开口腔线竞品**，
    消费线竞品（Elegoo/Anycubic/Phrozen）仍按原口径不收，不扩大消费线分母。
    """
    cfg = RM.load_cfg()
    seg = cfg.get("segments") or {}
    own = set(b["code"] for b in (cfg.get("brands") or []) if b.get("isOwn"))
    by_code = {m["code"]: m for m in (cfg.get("models") or [])}
    pats = []
    for code in seg.get("dentalModels") or []:
        m = by_code.get(code)
        if not m or (m.get("brand") in own):
            continue
        for a in [m.get("name")] + list(m.get("aliases") or []):
            a = (a or "").strip().lower()
            if a:
                pats.append(a)
    for code in seg.get("dentalBrands") or []:
        if code in own:
            continue
        for w in (cfg.get("brandHints") or {}).get(code, []) or []:
            if _ok_hint(w):
                pats.append(w.strip().lower())
    pats = sorted(set(pats), key=len, reverse=True)
    if not pats:
        return None
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(p) for p in pats)
                      + r")(?![a-z0-9])", re.I)


DENTAL_CMP_RE = _build_dental_cmp_re()
# 光固化专属品牌：命中即免树脂词佐证
SLA_BRAND_RE = re.compile(r"\bhalot\b|\bpionext\b|\bld[- ]?00[2345]\b|\blsd[- ]?00[2345]\b", re.I)
# 树脂工艺词（含口腔语境）
# FDM 专属：单独出现且无强光固化信号时剔除，对比帖保留
FDM_RE = re.compile(
    r"\bfdm\b|\bfilament\b|\bpla\b|\bpetg\b|\babs\b|\btpu\b|\bk1\b|\bk2\b|"
    r"\bender\b|\bkobra\b|\bbambu\b|\bhotend\b|\bextruder\b|\bnozzle\b", re.I)
PROMO_RE = re.compile(r"affiliate|amzn\.to|discount\s?code|coupon|promo\s?code", re.I)
RD_TAIL = re.compile(r"submitted by\s*/u/\S+.*$", re.I | re.S)
TAG_RE = re.compile(r"<[^>]+>")

CH_WINDOW_DAILY = 7
CH_WINDOW_BACKFILL = 180
# 口腔子版日更窗：dentallab 实测 2.9 帖/天，7 天窗只有 ~20 帖、过闸 2 条，
# 靠这个速度永远补不起来。改为 30 天滚动（seen 去重保证不重复入库）。
CH_WINDOW_DENTAL = 30
PACE_SECONDS = 8.0
MAX_SECONDS = 150


def _clean(v):
    s = html_lib.unescape(v or "")
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    s = TAG_RE.sub(" ", s)
    s = RD_TAIL.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def _http(url, accept="application/json, text/plain, */*", timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    with OPENER.open(req, timeout=timeout) as r:
        return r.read(), r.status


def _get_arctic(sub, limit, after_ts):
    """Arctic Shift 公开归档镜像（主通道）。

    2026-12-09 实测：200 + JSON + 当日帖，含 selftext / score / num_comments。
    限流特征：带 query 参数或并发过高会返回 422「Timeout. Maybe slow down a bit」，
    所以只按 subreddit + after 拉流，不做全文搜索；422 时退避重试一次。
    """
    qs = "subreddit=%s&limit=%d&sort=desc" % (urllib.parse.quote(sub), limit)
    if after_ts:
        qs += "&after=%d" % after_ts
    url = "https://arctic-shift.photon-reddit.com/api/posts/search?" + qs
    # 2026-12-09 实测：冷启动/突发请求会返回 502 或 422（「Timeout. Maybe slow down」），
    # 单次重试不够——同一轮里前 3 个板块 502、后 3 个正常，属于可恢复的临时限流。
    RETRY_CODES = (422, 429, 500, 502, 503, 504)
    backoff = (4.0, 10.0, 18.0)
    last = None
    for attempt, wait in enumerate(backoff):
        try:
            raw, code = _http(url)
            last = None
            break
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in RETRY_CODES or attempt == len(backoff) - 1:
                raise
            time.sleep(wait)
        except Exception as e:
            last = e
            if attempt == len(backoff) - 1:
                raise
            time.sleep(wait)
    if last is not None:
        raise last
    d = json.loads(raw)
    out = []
    for p in d.get("data") or []:
        pid = (p.get("id") or "").strip()
        perma = p.get("permalink") or ""
        link = ("https://www.reddit.com" + perma) if perma.startswith("/") else (p.get("url") or "")
        if not link:
            continue
        ct = p.get("created_utc") or 0
        out.append({
            "title": (p.get("title") or "").strip(),
            "link": link,
            "pub": dt.datetime.utcfromtimestamp(int(ct)).strftime("%Y-%m-%d") if ct else "",
            "author": "u/" + (p.get("author") or "unknown"),
            "content": _clean(p.get("selftext") or ""),
            "_id": pid,
        })
    return out


def _get_rss(sub, limit, after_ts=None):
    """官方公开 new/.rss（第一兜底）。2026-12 起多数板块 404/429，仅在 Arctic 失败时尝试。"""
    url = "%s/r/%s/new/.rss?limit=%d" % (BASE_HOST, sub, limit)
    raw, _ = _http(url, accept="application/atom+xml,application/xml", timeout=15)
    root = ET.fromstring(raw)
    out = []
    for e in root.findall("a:entry", NS):
        link = ""
        for l in e.findall("a:link", NS):
            if l.get("rel") in (None, "alternate") and (l.get("href") or "").startswith("http"):
                link = l.get("href")
                break
        if not link:
            continue
        pub = (e.findtext("a:published", "", NS) or e.findtext("a:updated", "", NS) or "")[:10]
        author = ""
        au = e.find("a:author/a:name", NS)
        if au is not None:
            author = (au.text or "").strip()
        out.append({"title": (e.findtext("a:title", "", NS) or "").strip(),
                    "link": link, "pub": pub, "author": author,
                    "content": _clean(e.findtext("a:content", "", NS))})
    if not out:
        raise ValueError("rss 空 feed")
    return out


def _get_pullpush(sub, limit, after_ts=None):
    """PullPush（第二兜底）。数据可能滞后，仅在前两级都失败时尝试。"""
    qs = "subreddit=%s&size=%d" % (urllib.parse.quote(sub), min(limit, 100))
    if after_ts:
        qs += "&after=%d" % after_ts
    raw, _ = _http("https://api.pullpush.io/reddit/search/submission/?" + qs, timeout=20)
    d = json.loads(raw)
    out = []
    for p in d.get("data") or []:
        perma = p.get("permalink") or ""
        link = ("https://www.reddit.com" + perma) if perma.startswith("/") else ""
        if not link:
            continue
        ct = p.get("created_utc") or 0
        out.append({"title": (p.get("title") or "").strip(), "link": link,
                    "pub": dt.datetime.utcfromtimestamp(int(ct)).strftime("%Y-%m-%d") if ct else "",
                    "author": "u/" + (p.get("author") or "unknown"),
                    "content": _clean(p.get("selftext") or ""),
                    "_id": (p.get("id") or "")})
    if not out:
        # 空数组不等于「本板块无新帖」——PullPush 数据滞后/降级时也返回 200 空壳。
        # 当成失败上抛，避免假成功掩盖通道问题。
        raise ValueError("pullpush 空结果")
    return out


TIERS = (("arctic-shift", _get_arctic), ("reddit-rss", _get_rss), ("pullpush", _get_pullpush))


def _get(sub, limit, after_ts=None):
    """三级降级取帖：Arctic Shift → 官方 RSS → PullPush。

    返回 (rows, meta)。meta 记录**实际生效的那一级**，页面渠道健康据此区分
    「主通道正常」与「已降级兜底」——降级本身不是故障，但必须可见。
    """
    fails = []
    for name, fn in TIERS:
        try:
            rows = fn(sub, limit, after_ts)
            return rows, {"source": name, "http": 200,
                          "fallback": ("; ".join(fails) if fails else "")}
        except urllib.error.HTTPError as e:
            fails.append("%s: HTTP %s" % (name, e.code))
            continue
        except Exception as e:
            fails.append("%s: %s" % (name, type(e).__name__))
            continue
    raise RuntimeError("三级通道全败 → " + "; ".join(fails))


def _post_id(link):
    m = re.search(r"/comments/([a-z0-9]+)/", link, re.I)
    return m.group(1).lower() if m else re.sub(r"[^a-z0-9]", "", link.lower())[-14:]


def collect(cfg, ctx):
    """返回 (items, recall, errors)；条目直接落 _resin_collect 的候选池 schema。"""
    daily = bool(ctx["daily"])
    today = ctx["today"]
    start = today - dt.timedelta(days=CH_WINDOW_DAILY if daily else CH_WINDOW_BACKFILL)
    if ctx.get("win_start") and ctx["win_start"] > start:
        start = ctx["win_start"]
    stats, seen, topics = ctx["stats"], ctx["seen"], ctx["topics"]
    model_of, competitor_hits = ctx["model_of"], ctx["competitor_hits"]
    min_chars = int((cfg.get("noiseRules") or {}).get("minContentChars", 40))

    items, recall, errors = [], [], []
    t0 = time.time()
    subs = (CORE_SUBS + daily_subs(today)) if daily else SUBS
    for i, sub in enumerate(subs):
        if time.time() - t0 > MAX_SECONDS:
            errors.append({"channel": "reddit", "sub": sub, "error": "time budget exceeded"})
            break
        if i:
            time.sleep(PACE_SECONDS)
        # 本板块的入库下限：口腔子版日更放宽到 30 天，其余仍按主窗口。
        # ⚠️ 只放宽 after_ts 而不放宽这条过滤 = 白拉（实测多拉 123 条全被判 out_of_window）。
        win_floor = start
        if daily and sub in DENTAL_SUBS:
            win_floor = today - dt.timedelta(days=CH_WINDOW_DENTAL)
        after_ts = int(dt.datetime.combine(start, dt.time.min).timestamp())
        if daily and sub in DENTAL_SUBS:
            # 口腔板块用 30 天滚动窗，并把单次上限提到 100（7 天窗时 50 够用）
            after_ts = int(dt.datetime.combine(
                today - dt.timedelta(days=CH_WINDOW_DENTAL), dt.time.min).timestamp())
        try:
            rows, meta = _get(sub, 100 if (not daily or sub in DENTAL_SUBS) else 50, after_ts)
            recall.append({"layer": "reddit/" + meta["source"], "term": "r/" + sub,
                           "posts": len(rows), "topics": meta["http"]})
            if meta.get("fallback"):
                # 降级不是故障，但必须可见：主通道挂了才轮到兜底
                errors.append({"channel": "reddit", "sub": sub,
                               "error": "降级至 %s（%s）" % (meta["source"], meta["fallback"])})
        except urllib.error.HTTPError as e:
            errors.append({"channel": "reddit", "sub": sub, "error": "HTTP %s" % e.code})
            recall.append({"layer": "reddit/blocked", "term": "r/" + sub,
                           "posts": 0, "topics": e.code})
            continue
        except Exception as e:
            errors.append({"channel": "reddit", "sub": sub,
                           "error": "%s: %s" % (type(e).__name__, str(e)[:120])})
            recall.append({"layer": "reddit/blocked", "term": "r/" + sub,
                           "posts": 0, "topics": "fail"})
            continue

        for r in rows:
            title, text, pub = r["title"], r["content"], r["pub"]
            blob = (title + " " + text).strip()
            low = blob.lower()
            head = low[:500]   # 只看标题+正文开头：品牌出现在长文末尾多为转述，不是本题主体
            cand = "reddit:" + _post_id(r["link"])
            if not pub or pub < win_floor.isoformat():
                stats["out_of_window"] += 1
                continue
            # 标题级征集语在分支之前判：不管什么子版，这类帖对产品口碑都是零价值，
            # 而且它们会顶掉真实样本的名额（口腔子版 30 天窗一次只拉 100 条）。
            if SOLICIT_RX.search(head):
                stats["spam"] += 1
                continue
            # 患者问诊 / 学术问卷 / 招租：与征集语同理，全板块先判，
            # 它们能过「牙科词+打印词」闸门但内容与设备无关。
            if PATIENT_RX.search(head):
                stats["patient_off"] += 1
                continue
            in_dental_sub = sub in DENTAL_SUBS
            if in_dental_sub:
                # 口腔子版：牙科词 + 打印词双命中即可，不要求自有品牌/竞品品牌
                if not (DENTAL_CTX_RE and DENTAL_CTX_RE.search(head)):
                    stats["no_context"] += 1
                    continue
                if not PRINT_CTX_RE.search(head):
                    stats["no_context"] += 1
                    continue
                if NOISE_POST_RX.search(head):
                    stats["offtopic"] += 1
                    continue
                own_hit = bool(OWN_RE.search(head))
                cmp_dental_hit = bool(DENTAL_CMP_RE and DENTAL_CMP_RE.search(head))
            else:
                if not RESIN_RE.search(head) and not SLA_BRAND_RE.search(head):
                    # HALOT / PioNext / LD 系列是光固化专属品牌，命中机型本身即证明语境，
                    # 不必再要求出现 resin 字样（否则「HALOT-X1 Neo review」会被误杀）。
                    stats["no_context"] += 1
                    continue
                own_hit = bool(OWN_RE.search(head))
                cmp_dental_hit = bool(DENTAL_CMP_RE and DENTAL_CMP_RE.search(head))
                if not own_hit and not cmp_dental_hit:
                    stats["no_subject"] += 1
                    continue
            if FDM_RE.search(head) and not RESIN_STRONG.search(head):
                # 原依据是「未命中我方品牌」——但品牌名太宽（Creality K1 也命中），
                # 改为要求强光固化信号，纯 FDM 帖一律剔除。
                stats["no_context"] += 1
                continue
            if PROMO_RE.search(low) or len(blob) < min_chars:
                stats["too_short"] += 1
                continue
            if cand in seen or cand in topics:
                stats["duplicate"] += 1
                continue

            mcode, mname = model_of(blob)
            comps = competitor_hits(blob)
            zh = bool(re.search(r"[\u4e00-\u9fff]", blob))
            items.append({
                "candKey": cand,
                "queryLayer": "reddit/" + meta["source"],
                "queryTerm": "r/" + sub,
                "topicId": _post_id(r["link"]),
                "postId": _post_id(r["link"]),
                "title": title[:200],
                "blurb": text[:200],
                "originalText": blob[:1200],
                "pubDate": pub,
                "crawlDate": today.isoformat(),
                "sourceLink": r["link"],
                "author": r["author"],
                "platform": "Reddit",
                "channel": "reddit",
                "channelGroup": "海外社区",
                "region": "海外",
                "language": "zh" if zh else "en",
                "sourceType": "用户",
                "heat": 0,
                "replyCount": 0,
                "collectMethod": "auto",
                "batchKind": "daily" if daily else "backfill",
                "contentKind": "图文",
                "needsReview": True,
                "gate": {"context": True, "subject": bool(own_hit or cmp_dental_hit),
                         "offtopic": False, "dentalCtx": in_dental_sub,
                         "own": own_hit, "competitors": comps,
                         "dentalCompetitor": cmp_dental_hit,
                         "model": mcode},
            })
            topics[cand] = items[-1]
    return items, recall, errors
