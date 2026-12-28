# -*- coding: utf-8 -*-
"""_build_sparkx.py — 生成 creality-sparkx.html（SPARKX 系列专栏）

架构：与 K3 / H3C 同构的「单机型引擎」第三实例，引擎体逐字继承 creality-k3.html，
所有差异集中在本文件 CONFIG + BLOCKS/PATCHES 补丁表。

与 K3 引擎的差异（全部显式列出）：
  1. 数据对象 K3_FEEDBACK_DATA → SPARKX_FEEDBACK_DATA；id 前缀 SPX-
  2. TOPIC_META / PROBLEM_MERGE / CHANNEL_MATRIX 换 SPARKX 口径
  3. 新增「子机型」维度：activeFilters.model（i7 / i8 / 未标注）——SparkX 是系列
     不是单机型，i7（CFS 扩展）与 i8（QuarTeks 一体四通道）是两条技术路线，
     所有 KPI 与面板跟随该筛选。这是 K3/H3C 没有的（它们都是单机型）。
  4. groupOf()：官方论坛归 overseaDirect（与 H3C 一致，论坛帖是用户不是厂商口径）；
     媒体名补 SparkX 回填批次里出现的 13 家；cnMedia 补 中国日报网/中华网/美通社/雷峰网
  5. 口径：用户声量 = 全部 − 官方 − 媒体（Google News RSS 媒体条 sourceType=媒体）。
     与 H3C 同：媒体稿不计入用户声量与情感分母。
  6. 负面占比分母为 0 显示「—」；首版无评价类，评价类两个分项自动隐藏
  7. 近 7 日基准日由 REF_DATE（SPARKX_REF_DATE 环境变量可覆盖）注入
  8. 问题点/站点门槛自适应（样本量 100+ 时回退 K3 口径）

用法：
  python _build_sparkx.py            # 生成 creality-sparkx.html（并刷新侧栏）
  python _build_sparkx.py --check    # 只校验，不写文件
"""
import argparse
import datetime
import hashlib
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
SRC = os.path.join(ROOT, "creality-k3.html")
OUT = os.path.join(ROOT, "creality-sparkx.html")
ITEMS = os.path.join(ROOT, "_sparkx_items.json")

import _col_channels  # noqa: E402  信源口径单一来源

CHANNEL_PAYLOAD = _col_channels.payload("sparkx")

# ============================================================================
# CONFIG
# ============================================================================
REF_DATE = os.environ.get("SPARKX_REF_DATE") or datetime.date.today().isoformat()
PAGE_TITLE = "Creality SPARKX 系列用户反馈专栏 · 用户口碑"
H1 = "Creality SPARKX 系列用户反馈专栏"
AUTHOR_LINE = ("入门多色双路线 · i7（CFS Lite / Nano 扩展）· i8（QuarTeks 四通道一体）· "
               "视频 / 图文 合并统计 · 国内 + 海外全渠道 · 每日增量")
ICON = "✨"
CSV_SLUG = "creality-sparkx-feedback-"

TOPICS_ORDER = ["multicolor", "quarteks", "cfs", "ai", "beginner", "quality", "speed",
                "noise", "material", "price", "software", "ecosystem", "compare", "support"]

TOPIC_META = """const TOPIC_META = {
  multicolor: { name:"多色与换色",     desc:"换色耗时 / 擦料塔 / 废料量 / 混色叠色" },
  quarteks:   { name:"QuarTeks 四通道", desc:"i8 一体四通道工具头 / 1 秒换色 / 无擦料塔" },
  cfs:        { name:"CFS 供料系统",    desc:"CFS Lite / Nano / Mini · 自动续料 / 断料 / 退料" },
  ai:         { name:"AI 建模与摄像头",  desc:"MakeNow 拍照转 3D / 720p AI 监测" },
  beginner:   { name:"新手开箱与调平",   desc:"免组装 / 自动调平 / 校准 / 开箱首打" },
  quality:    { name:"打印质量与精度",   desc:"表面 / 首层 / 尺寸 / 拉丝" },
  speed:      { name:"速度与性能",      desc:"500 mm/s / 10000 mm/s² / 打印耗时" },
  noise:      { name:"静音与桌面",      desc:"45 dB 夜静模式 / RGB 状态灯 / 占地" },
  material:   { name:"耗材兼容",        desc:"PLA / PETG / TPU / PLA-CF · 300℃ 热端" },
  price:      { name:"价格与套装",      desc:"$269–$449 / Combo 差价 / 促销" },
  software:   { name:"软件与切片",      desc:"Creality Print / 创想云 App / 固件" },
  ecosystem:  { name:"生态与配件",      desc:"快换热端 / 喷嘴口径 / 打印板 / 官方文档" },
  compare:    { name:"竞品对比",        desc:"Bambu A1 系列 / Kobra X / Snapmaker U1 / K3" },
  support:    { name:"品控与售后",      desc:"出厂组装 / 报错码 / 售后响应 / 交付" }
};"""

# 16 个受控问题桶。顺序即首命中优先级：写作时保证「类目名在前 + 细节不出现更靠前桶的关键词」，
# 入库前用 head.split('（')[0] == norm(p) 自检（_sparkx_items_build.py）。大小写敏感（页面 indexOf）。
PROBLEM_MERGE = """const PROBLEM_MERGE = [
  ["多色换色与废料", ["多色","换色","擦料","废料","purge","冲刷","叠色","混色"]],
  ["CFS 供料与断料", ["CFS","供料","断料","续料","出料","料盘","送料","缠绕"]],
  ["首层与调平校准", ["首层","调平","校准","z 轴","z轴","偏移","网格"]],
  ["打印质量与精度", ["打印质量","精度","层纹","翘边","尺寸","表面","错层","鬼影","瑕疵"]],
  ["噪音与震动",     ["噪音","震动","分贝","异响","共振","安静"]],
  ["软件切片与固件", ["切片","固件","软件","App","创想云","Creality Print","升级"]],
  ["AI 建模与摄像头", ["AI","摄像头","MakeNow","建模","照片","检测","炒面"]],
  ["耗材兼容与温度", ["耗材","TPU","PETG","PLA","温度","硬度","受潮","干燥"]],
  ["打印板与附着",   ["打印板","PEI","附着","磁吸","底板"]],
  ["速度与打印时长", ["速度","耗时","打印时间","效率"]],
  ["价格与套装价值", ["价格","套装","Combo","性价比","贵","便宜","涨价","众筹","折扣","售价"]],
  ["物流交付与履约", ["发货","交付","物流","到货","预售"]],
  ["品控与售后",     ["品控","售后","保修","客服","做工","损坏","退货","退款","维修"]],
  ["竞品对比与定位", ["竞品","拓竹","Kobra","Snapmaker","H3C","K3","克隆"]],
  ["配件与热端快换", ["配件","快换","拆管","工装","工具箱","备件"]],
  ["热端与堵头",     ["热端","堵头","堵料","挤出机","挤出不足","不出料","拉丝","喷头","喷嘴"]],
  ["宣传与实测落差", ["宣传","落差","名不符实","夸大","翻车"]]
];"""

CHANNEL_MATRIX = """const CHANNEL_MATRIX = [
  { site:"YouTube",            group:"overseaVideo",  method:"auto",   state:"ok",      re:/YouTube/i,                    note:"主声量源：i7 自 2026-01 起持续、i8/i7 Nano 自 2026-08 起；Data API v3 按 6 组词回填 365 天" },
  { site:"B 站",               group:"cnCommunity",   method:"auto",   state:"ok",      re:/B\\s?站|bilibili/i,            note:"国内视频：搜索接口可用但 412 波动；i7 横评（20.4 万播放）与 i8 长测为主" },
  { site:"Creality 官方论坛",   group:"overseaDirect", method:"auto",   state:"ok",      re:/Creality 官方论坛|forum\\.creality/i, note:"Discourse 公开 API：tag sparkx / sparkxi7 / i7；官方文档帖单列 sourceType=官方，不计用户声量" },
  { site:"Reddit",             group:"overseaDirect", method:"auto",   state:"partial", re:/Reddit|r\\//i,                 note:"Arctic Shift 镜像：2026-12-28 实测 r/Creality 301、r/3Dprinting 500，本轮未取到数据（不伪造 0 条）" },
  { site:"小红书",              group:"cnCommunity",   method:"manual", state:"blocked", re:/小红书/i,                      note:"SPA 空壳 + 签名 + 登录墙，不可自动；待豆包代采投递" },
  { site:"抖音",               group:"cnCommunity",   method:"manual", state:"blocked", re:/抖音/i,                        note:"搜索接口需签名，不可自动；待豆包代采投递" },
  { site:"知乎 / 贴吧 / 微博",   group:"cnCommunity",   method:"manual", state:"blocked", re:/知乎|贴吧|微博/i,               note:"登录墙，不可自动" },
  { site:"什么值得买",          group:"cnCommunity",   method:"manual", state:"unknown", re:/什么值得买|smzdm/i,            note:"本轮未接入（K3 通道同类源可自动，后续评估）" },
  { site:"京东 / 天猫",         group:"cnEcom",        method:"manual", state:"blocked", re:/京东|淘宝|天猫|拼多多/,          note:"评价页反爬，需商家资质" },
  { site:"国内媒体（腾讯 / 凤凰 / 中国日报等）", group:"cnMedia", method:"auto", state:"ok", re:/腾讯新闻|凤凰|中国日报|中华网|美通社|雷峰网|biggo/i, note:"Google News RSS 中文词；sourceType=媒体，恒不计声量" },
  { site:"海外媒体（All3DP / Tom's / PCMag 等）", group:"overseaMedia", method:"auto", state:"ok", re:/All3DP|Notebookcheck|3D Printing Industry|3DPrint\\.com|3Druck|Tom's|PCMag|CGMagazine|Gadgeteer|How-To Geek|Source Magazine/i, note:"Google News RSS 英文词；发布/评测稿，sourceType=媒体，恒不计声量" },
  { site:"Creality 官方渠道",   group:"official",     method:"auto",   state:"ok",      re:/Creality|创想/i,                note:"官方视频/公告/文档，单列不计用户声量" },
  { site:"X (Twitter)",        group:"overseaDirect", method:"manual", state:"blocked", re:/Twitter|\\bX\\b|推特/i,         note:"需付费 Bearer" },
  { site:"Amazon / 海外电商",   group:"overseaEcom",   method:"manual", state:"blocked", re:/Amazon|eBay/i,                note:"评价页需登录，本轮未接" }
];"""

BATCH_NOTE = ('const SPARKX_BATCH_NOTE = {"2026-12-28": "首版上线 · 365 天回填（YouTube 51 / B站 7 / 媒体 14 / 官方论坛 28）"};')


def read(p):
    return io.open(p, encoding="utf-8").read()


def write_lf(p, s):
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)


# ---------------------------------------------------------------- uid
TRACK = re.compile(r"[?&](utm_[a-z]+|ref|fbclid|gclid|si|spm|share_[a-z]+|from|src|xsec_token)=[^&#]*", re.I)


def norm_url(u):
    u = (u or "").strip()
    u = re.sub(r"#.*$", "", u)
    u = TRACK.sub("", u)
    u = u.replace("http://", "https://")
    u = re.sub(r"/+$", "", u)
    return u


def norm_text(t):
    return re.sub(r"\s+", " ", (t or "")).strip()[:200]


def uid_of(it):
    raw = norm_url(it.get("sourceLink")) + "|" + norm_text(it.get("originalText"))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- 数据块
def build_data(seed):
    items = seed["items"]
    for it in items:
        it["uid"] = uid_of(it)
    uids = [it["uid"] for it in items]
    if len(set(uids)) != len(uids):
        raise SystemExit("！uid 碰撞：%d 条 / %d 个唯一 uid" % (len(uids), len(set(uids))))

    head = (
        'const SPARKX_FEEDBACK_DATA = {\n'
        '  model: "Creality SPARKX Series (i7 / i8)",\n'
        '  updated: "%s",\n'
        '  updatedAt: "%s",\n'
        '  fetchedAt: "%s",\n'
        '  note: %s,\n'
        '  audit: %s,\n'
        '  channels: %s,\n'
        '  items: [\n'
        % (REF_DATE, REF_DATE + " 10:00", REF_DATE + " 10:00",
           json.dumps(seed.get("note", ""), ensure_ascii=False),
           json.dumps(seed.get("audit", {}), ensure_ascii=False),
           json.dumps(CHANNEL_PAYLOAD, ensure_ascii=False, separators=(",", ":")))
    )
    rows = []
    for it in items:
        rows.append("    " + json.dumps(it, ensure_ascii=False, separators=(",", ":")) + ",")
    tail = "  ]\n};\n\nconst SENT_ORDER = [\"非常负面\",\"负面\",\"中性\",\"正面\",\"非常正面\"];\nwindow.DATA = SPARKX_FEEDBACK_DATA;\n"
    return head + "\n".join(rows) + "\n" + tail, items


def replace_block(src, start_marker, end_line_marker, new_text, label):
    i = src.find(start_marker)
    if i < 0:
        raise SystemExit("！未找到块起点：%s（%s）" % (start_marker, label))
    j = src.find(end_line_marker, i)
    if j < 0:
        raise SystemExit("！未找到块终点：%s（%s）" % (end_line_marker, label))
    return src[:i] + new_text + src[j + len(end_line_marker):]


# 逐条精确替换（old 必须命中一次，否则报错）
PATCHES = [
    ("<title>Creality K3 用户反馈专栏 · 用户口碑</title>", "<title>%s</title>" % PAGE_TITLE, "页面标题"),
    ("<text y='.9em' font-size='90'>🖨️</text>", "<text y='.9em' font-size='90'>%s</text>" % ICON, "favicon"),
    ('<span class="brand-icon">🖨️</span>', '<span class="brand-icon">%s</span>' % ICON, "标题栏图标"),
    ("<h1>Creality K3 用户反馈专栏</h1>", "<h1>%s</h1>" % H1, "H1"),
    ('<div class="author-line">首款 KliTek 四喷嘴换嘴机型 · 视频 / 图文 / 评价 三类载体合并统计 · 国内 + 海外全渠道 · 每日增量</div>',
     '<div class="author-line">%s</div>' % AUTHOR_LINE, "副标题"),
    ('<h2 class="sec-title">K3 专项分析（按机型特性）', '<h2 class="sec-title">SPARKX 专项分析（按多色路线）', "专项区标题"),

    # 渠道组识别：官方论坛归 overseaDirect（论坛帖是用户不是厂商口径，必须在 official 之前命中）
    ('  if (/Reddit|r\\/|Prusa|3DPrintBoard|Facebook|Instagram|Twitter|\\bX\\b|推特/i.test(p)) return "overseaDirect";',
     '  if (/Reddit|r\\/|Prusa|3DPrintBoard|Facebook|Instagram|Twitter|\\bX\\b|推特|Creality 官方论坛|forum\\.creality/i.test(p)) return "overseaDirect";',
     "groupOf.forum"),
    ('  if (/网易|3D打印资源库|腾讯新闻|新浪|搜狐|凤凰|百家号|东方财富|caifuhao|36氪|钛媒体/.test(p)) return "cnMedia";',
     '  if (/网易|3D打印资源库|腾讯新闻|新浪|搜狐|凤凰|百家号|东方财富|caifuhao|36氪|钛媒体|中国日报|中华网|美通社|雷峰网|biggo/.test(p)) return "cnMedia";',
     "groupOf.cnMedia"),
    ('  if (/Notebookcheck|Fast3DPrinters|Slice Lab|Tech Dads|Stuff|3DPrint|Tom\'s|PCMag|AppMaxx|All3DP|3Druck|Hackaday/i.test(p)) return "overseaMedia";',
     '  if (/Notebookcheck|Fast3DPrinters|Slice Lab|Tech Dads|Stuff|3DPrint|Tom\'s|PCMag|AppMaxx|All3DP|3Druck|Hackaday|How-To Geek|Source Magazine|VoxelMatters|CGMagazine|Engineering\\.com|Basic Tutorials|Plataforma|Gadgeteer|Manufactur3D|Printing Industry|Yahoo|PR Newswire/i.test(p)) return "overseaMedia";',
     "groupOf.overseaMedia"),

    # 口径：用户声量 = 全部 − 官方 − 媒体（与 H3C 同）
    # 2026-12-28：SparkX 的官方条目落在「Creality 官方论坛」平台（groupOf → overseaDirect），
    # 平台分组判不出官方身份，必须并上 sourceType==="官方"（12 条官方 wiki/FAQ 帖），
    # 否则这 12 条会被算进用户声量（74 → 86）、把「厂商官方 0 条」写错。
    ('  const userAllRaw = all.filter(function(x){ return groupOf(x.platform) !== "official"; });',
     '  const isOff = function(x){ return groupOf(x.platform) === "official" || x.sourceType === "官方"; };\n'
     '  const userAllRaw = all.filter(function(x){ return !isOff(x); });',
     "KPI.官方判定"),
    ('  const userAll = userAllRaw.filter(function(x){ return !isPromoScope(x); });',
     '  // SPARKX 口径：厂商官方与媒体稿均单列，不计入用户声量与情感分母。\n'
     '  const isMedia = function(x){ return !isOff(x) && (x.sourceType === "媒体" || x.sourceType === "社区综述"); };\n'
     '  const mediaN = all.filter(isMedia).length;\n'
     '  const userAll = userAllRaw.filter(function(x){ return !isPromoScope(x) && !isMedia(x); });',
     "KPI.用户声量口径"),
    ('  const officialN = all.length - userAllRaw.length;',
     '  const officialN = all.filter(isOff).length;', "KPI.官方数"),
    ('  const isUserValid = function(x){ return x.reviewGrade === "有效" && groupOf(x.platform) !== "official" && !isPromoScope(x); };',
     '  const isUserValid = function(x){ return x.reviewGrade === "有效" && groupOf(x.platform) !== "official"'
     ' && !isPromoScope(x) && x.sourceType !== "媒体" && x.sourceType !== "社区综述" && x.sourceType !== "官方"; };',
     "isUserValid"),
    ('  const cutoff = new Date("2026-10-13"); cutoff.setDate(cutoff.getDate() - 7);',
     '  const cutoff = new Date("%s"); cutoff.setDate(cutoff.getDate() - 7);' % REF_DATE, "近7日基准"),
    ('    { l:"总声量", v:userAll.length, s:kindSub + (promoN ? " · 已剔非有效口径 " + promoN + " 条（零互动投放 + 动态条目；全量 " + userAllRaw.length + " 条）" : "") + (genN ? " · 含泛讨论 " + genN + " 条" : "") + (officialN ? " · 另有厂商官方 " + officialN + " 条单列" : ""), c:"#e6edf3" },',
     '    { l:"总声量", v:userAll.length, s:kindSub'
     ' + (genN ? " · 含泛讨论 " + genN + " 条" : "")'
     ' + " · 另有媒体 " + mediaN + " 条 / 厂商官方 " + officialN + " 条单列", c:"#e6edf3" },',
     "KPI.总声量"),

    # 首版无评价类：纯视频/图文与评价类两个分项会得到「评价类 0%（0/0）」的空分母，按 evalN 关闭
    ('        " · 纯视频/图文 " + rate(mainNegN, mainNeg.length) + "%（" + mainNegN + "/" + mainNeg.length + "）" +\n',
     '        (evalN ? " · 纯视频/图文 " + rate(mainNegN, mainNeg.length) + "%（" + mainNegN + "/" + mainNeg.length + "）" : "") +\n',
     "KPI.分载体v"),
    ('        " · 评价类 " + rate(evalNeg, evalN) + "%（" + evalNeg + "/" + evalN + "）",',
     '        (evalN ? " · 评价类 " + rate(evalNeg, evalN) + "%（" + evalNeg + "/" + evalN + "）" : ""),',
     "KPI.评价类"),
    # 负面占比：分母为 0 时显示「—」
    ('    { l:"负面占比", v:rate(neg, analytic.length) + "%",',
     '    { l:"负面占比", v:(analytic.length ? rate(neg, analytic.length) + "%" : "—"),', "KPI.负面v"),
    ('      s:"分析口径 · 有效 " + analytic.length + " / " + userAll.length + " 条" +',
     '      s:(analytic.length ? "分析口径 · 有效 " + analytic.length + " / " + userAll.length + " 条"'
     ' : "分析口径 · 有效用户样本 0 条，不计算（空白 ≠ 无负面）")'
     ' + " · 媒体/官方不计入" +', "KPI.负面s"),
    ('    { l:"P0 风险", v:p0, s:"售后信任 / 体验落差 / 生态滞后"',
     '    { l:"P0 风险", v:p0, s:"组装品控 / 中途停机 / 固件检测失效"', "KPI.P0s"),

    # 专项八宫格取数顺序
    ('  const order = ["kliTek","multicolor","nozzle","tpu","ai","sensor","wifi","noise","slicer","material","build","price","ecosystem","support"];',
     '  const order = %s;' % json.dumps(TOPICS_ORDER), "renderTopics.order"),
    # 竞品卡图例
    ('<div class="legend"><span>被 K3 反馈主动点名的对标机型与竞品；Snapmaker U1 是最常被引用的价格与体验标尺</span></div>',
     '<div class="legend"><span>被 SPARKX 反馈主动点名的对标机型；Bambu Lab A1 是最常被引用的标尺，Kobra X / Snapmaker U1 / K3 为路线参照</span></div>',
     "竞品图例"),

    # 按条去重
    ('  base.forEach(function(it){ (it.problemPoints || []).forEach(function(p){ const k = normProblem(p); cnt[k] = (cnt[k] || 0) + 1; }); });',
     '  base.forEach(function(it){ const seen = {}; (it.problemPoints || []).forEach(function(p){'
     ' const k = normProblem(p); if (!k || seen[k]) return; seen[k] = 1; cnt[k] = (cnt[k] || 0) + 1; }); });',
     "问题点按条去重"),
    ('  return (it.dimensions || []).map(function(d){ return d.split(" - ")[0]; });',
     '  const seen = {}; const out = [];\n'
     '  (it.dimensions || []).forEach(function(d){ const k = d.split(" - ")[0]; if (!seen[k]) { seen[k] = 1; out.push(k); } });\n'
     '  return out;',
     "维度按条去重"),
    # 长尾折叠门槛自适应
    ('  const main = allArr.filter(function(r){ return r.n >= 4; });\n'
     '  const tail = allArr.filter(function(r){ return r.n < 4; });',
     '  // SPARKX 首版 100 条：门槛随样本量自适应，样本长起来后自动回到 K3 口径（4）\n'
     '  const PROBLEM_MAIN_MIN = total >= 200 ? 4 : (total >= 50 ? 2 : 1);\n'
     '  const main = allArr.filter(function(r){ return r.n >= PROBLEM_MAIN_MIN; });\n'
     '  const tail = allArr.filter(function(r){ return r.n < PROBLEM_MAIN_MIN; });',
     "问题点门槛"),
    ('  const top = plats.filter(function(r){ return r.n >= 2; });\n'
     '  const tail = plats.filter(function(r){ return r.n < 2; });',
     '  const PLAT_MAIN_MIN = total >= 200 ? 2 : 1;\n'
     '  const top = plats.filter(function(r){ return r.n >= PLAT_MAIN_MIN; });\n'
     '  const tail = plats.filter(function(r){ return r.n < PLAT_MAIN_MIN; });',
     "站点行门槛"),

    # CSV 文件名 / console 标识
    ('a.download = "creality-k3-feedback-" + K3_FEEDBACK_DATA.updated + ".csv";',
     'a.download = "%s" + SPARKX_FEEDBACK_DATA.updated + ".csv";' % CSV_SLUG, "CSV 名"),
    ('console.log("boot start: K3 专栏 records =",', 'console.log("boot start: SPARKX 专栏 records =",', "console.log"),

    # ---------------------------------------------------------------- 子机型维度（SparkX 新增）
    ('let activeFilters = { sentiment:"all", channel:"all", sourceType:"all", topic:"all", q:"",\n'
     '                      group:"all", platform:"all", problem:"all", dim:"all", kind:"all",\n'
     '                      review:"all",\n'
     '                      dateKey:"all", dateMode:"published", dateFrom:"", dateTo:"" };',
     'let activeFilters = { sentiment:"all", channel:"all", sourceType:"all", topic:"all", q:"",\n'
     '                      group:"all", platform:"all", problem:"all", dim:"all", kind:"all",\n'
     '                      review:"all", model:"all",\n'
     '                      dateKey:"all", dateMode:"published", dateFrom:"", dateTo:"" };\n'
     'const MODEL_ORDER = ["i8", "i7", "未标注"];\n'
     'const MODEL_NAME = { "i8": "i8", "i7": "i7 系列", "未标注": "未标注" };',
     "model.activeFilters"),
    ('    if (skip !== "channel" && activeFilters.channel !== "all" && it.channel !== activeFilters.channel) return false;\n',
     '    if (skip !== "channel" && activeFilters.channel !== "all" && it.channel !== activeFilters.channel) return false;\n'
     '    if (skip !== "model" && activeFilters.model !== "all" && (it.model || "未标注") !== activeFilters.model) return false;\n',
     "model.applyFilters"),
    ("  html += '<span class=\"filter-sep\"></span><span class=\"filter-label\">信源</span>';",
     "  // 子机型（SparkX 新增）：i7 / i8 是两条多色技术路线，所有 KPI 与面板跟随该筛选\n"
     "  html += '<span class=\"filter-sep\"></span><span class=\"filter-label\">机型</span>';\n"
     "  (function(){\n"
     "    const base = applyFilters(\"model\");\n"
     "    const mc = {};\n"
     "    base.forEach(function(x){ const m = x.model || \"未标注\"; mc[m] = (mc[m] || 0) + 1; });\n"
     "    html += '<button class=\"filter-btn ' + (activeFilters.model === \"all\" ? \"active\" : \"\") +\n"
     "      '\" onclick=\"setF(\\'model\\',\\'all\\')\">全部 ' + base.length + '</button>';\n"
     "    MODEL_ORDER.forEach(function(m){\n"
     "      if (!mc[m]) return;\n"
     "      html += '<button class=\"filter-btn ' + (activeFilters.model === m ? \"active\" : \"\") +\n"
     "        '\" onclick=\"setF(\\'model\\',\\'' + m + '\\')\">' + (MODEL_NAME[m] || m) + ' ' + mc[m] + '</button>';\n"
     "    });\n"
     "  })();\n"
     "  html += '<span class=\"filter-sep\"></span><span class=\"filter-label\">信源</span>';",
     "model.renderFilters"),
    ('  if (activeFilters.problem !== "all") parts.push(fsumChip("问题点：" + activeFilters.problem, "problem"));',
     '  if (activeFilters.model !== "all") parts.push(fsumChip("机型：" + (MODEL_NAME[activeFilters.model] || activeFilters.model), "model"));\n'
     '  if (activeFilters.problem !== "all") parts.push(fsumChip("问题点：" + activeFilters.problem, "problem"));',
     "model.renderSummary"),
    ('  const key = JSON.stringify([activeFilters.sentiment, activeFilters.channel, activeFilters.sourceType, activeFilters.topic,\n'
     '    activeFilters.q, activeFilters.group, activeFilters.platform, activeFilters.problem, activeFilters.dim, activeFilters.kind,\n'
     '    activeFilters.review,\n'
     '    activeFilters.dateKey, activeFilters.dateMode, activeFilters.dateFrom, activeFilters.dateTo]);',
     '  const key = JSON.stringify([activeFilters.sentiment, activeFilters.channel, activeFilters.sourceType, activeFilters.topic,\n'
     '    activeFilters.q, activeFilters.group, activeFilters.platform, activeFilters.problem, activeFilters.dim, activeFilters.kind,\n'
     '    activeFilters.review, activeFilters.model,\n'
     '    activeFilters.dateKey, activeFilters.dateMode, activeFilters.dateFrom, activeFilters.dateTo]);',
     "model.renderCardsKey"),
    ('  activeFilters.dateFrom = ""; activeFilters.dateTo = "";\n  renderAll();',
     '  activeFilters.dateFrom = ""; activeFilters.dateTo = ""; activeFilters.model = "all";\n  renderAll();',
     "model.clearAllFilters"),
    # 明细卡片加「子机型」徽标：筛选能按 i7/i8 切，但卡片上不显示机型的话，
    # 筛完也看不出这条到底是哪台机器（SparkX 是双路线系列，机型是主维度）。
    ("        '<span class=\"chip stype\">' + it.sourceType + '</span>' +",
     "        '<span class=\"chip stype\">' + it.sourceType + '</span>' +\n"
     "        (it.model && it.model !== \"未标注\" ? '<span class=\"chip mdl\">' + (MODEL_NAME[it.model] || it.model) + '</span>' : '') +",
     "card.modelChip"),
    ('.chip.stype { background:#1c2128; color:#8b949e; border:1px solid #21262d; }',
     '.chip.stype { background:#1c2128; color:#8b949e; border:1px solid #21262d; }\n'
     '.chip.mdl { background:rgba(163,113,247,.14); color:#bc8cff; border:1px solid rgba(163,113,247,.32); }',
     "css.chip.mdl"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只校验不写文件")
    a = ap.parse_args()

    src = read(SRC)
    seed = json.load(io.open(ITEMS, encoding="utf-8"))
    data_block, items = build_data(seed)

    i = src.find("const K3_FEEDBACK_DATA = {")
    j = src.find("window.DATA = K3_FEEDBACK_DATA;")
    if i < 0 or j < 0:
        raise SystemExit("！数据块定位失败")
    page = src[:i] + data_block + src[j + len("window.DATA = K3_FEEDBACK_DATA;"):]

    page = replace_block(page, "const TOPIC_META = {", "\n};", TOPIC_META, "TOPIC_META")
    page = replace_block(page, "const PROBLEM_MERGE = [", "\n];", PROBLEM_MERGE, "PROBLEM_MERGE")
    page = replace_block(page, "const CHANNEL_MATRIX = [", "\n];", CHANNEL_MATRIX, "CHANNEL_MATRIX")

    page = re.sub(r"const K3_BATCH_NOTE = \{[^\n]*\};", BATCH_NOTE, page, count=1)

    miss = []
    for old, new, label in PATCHES:
        n = page.count(old)
        if n != 1:
            miss.append("%s（命中 %d 次）" % (label, n))
            continue
        page = page.replace(old, new)

    page = page.replace("K3_UPDATE_LOG", "SPARKX_UPDATE_LOG")
    page = page.replace("K3_BATCH_NOTE", "SPARKX_BATCH_NOTE")
    page = page.replace("K3_FEEDBACK_DATA", "SPARKX_FEEDBACK_DATA")

    if miss:
        print("！补丁未命中：")
        for m in miss:
            print("   -", m)
        raise SystemExit(1)

    left = re.findall(r"__[A-Z_]+__", page)
    if left:
        print("！残留占位符：", set(left))
        raise SystemExit(1)

    if a.check:
        print("校验通过：items=%d · 补丁 %d 条 · 字节 %d" % (len(items), len(PATCHES), len(page.encode("utf-8"))))
        return
    write_lf(OUT, page)
    print("生成 %s  %d 字节  %d 条  (补丁 %d 条全部命中)"
          % (os.path.basename(OUT), len(page.encode("utf-8")), len(items), len(PATCHES)))

    # 侧栏最后注入：从 K3 源码 fork 的页面内联的是「K3 高亮」侧栏
    import subprocess
    subprocess.call([sys.executable, os.path.join(ROOT, "_build_column.py"), "--nav-only"])


if __name__ == "__main__":
    main()
