# -*- coding: utf-8 -*-
"""光固化专栏 · 豆包代采 Inbox 契约与校验器（2026-12-09 建立）

分工
----
小红书 / 抖音 / 知乎 / 贴吧 / 专业测评站全要登录态与 JS 渲染，我方采集链路没有
浏览器能力，因此由**豆包**代采，写入 GitHub 的 `inbox/doubao/`，我方定时拉取校验后
归一入库。本模块只负责「收货验货」，不负责采集。

三个契约（缺一个就会出乱子）
--------------------------
1. **格式**：固定 schema，`uid = sha1(url|title[:200])[:16]` 必须用**我方同一算法**，
   否则去重失效 → 同一条重复入库 → 声量虚高；
2. **路径**：豆包只写 `inbox/doubao/*.json`，我方只写构建产物，互不覆盖；
3. **状态**：每个渠道必须报 `ok / blocked / zero` 三态，不报即拒收 ——
   否则「豆包没采到」会被读成「没人讨论」，这是本专栏最忌讳的口径错误。

2026-12-10 补第 4 条：**官方号要收，不能剔**。原先规范写「官方号一律不要」，口腔线公开
渠道几乎全是品牌/经销商官方号，照此执行口腔必然 0 条。现在改为每条可选 `isOfficial`
（bool，只标账号属性，不做内容判断），入库后按 `sourceType=官方` 恒不计声量。

铁律：豆包**只交付原文**，不得带情感、问题点、行业判断。这些必须由我方标注层产出，
否则与「采集器绝不判情感」的纪律冲突，六页口径一致性全毁。

用法
----
    python _doubao_inbox.py --verify inbox/doubao/resin_20261209.json
    python _doubao_inbox.py --convert inbox/doubao/resin_20261209.json
    python _doubao_inbox.py --self-test
"""
import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
INBOX_DIR = os.path.join(BASE, "inbox", "doubao")

# 渠道白名单（与页面渠道四态对齐；不在表内的一律拒收）
CHANNELS = {
    "xiaohongshu": ("小红书", "国内社区"),
    "douyin": ("抖音", "国内视频"),
    "zhihu": ("知乎", "国内社区"),
    "tieba": ("贴吧", "国内社区"),
    "review_site": ("专业评测站", "国内媒体"),
}

# 渠道 → sourceType 默认值（2026-12-10 修）：
#   · 专业评测站是**垂媒**（齿科邦 / KQ88 / 3druck / trigiene），不是用户口碑，
#     原先 to_candidates 一律写「用户」，会让编辑稿混进情感分母；
#   · 抖音 7 条里实测含英文垂媒稿，说明渠道 key 不足以判断，故 official 标记优先。
DEFAULT_SOURCE_TYPE = {
    "xiaohongshu": "用户",
    "douyin": "用户",
    "zhihu": "用户",
    "tieba": "用户",
    "review_site": "媒体",
}

# 渠道 → 内容形态（douyin 是视频，不能一律标图文）
CHANNEL_KIND = {
    "xiaohongshu": "图文",
    "douyin": "视频",
    "zhihu": "图文",
    "tieba": "图文",
    "review_site": "图文",
}

# 豆包**不得**出现在交付物里的字段：出现即视为越权判定
FORBIDDEN_FIELDS = ("sentiment", "problemPoints", "isP0", "segment", "industry")

REQUIRED_ITEM = ("uid", "channel", "url", "title", "text", "pubDate", "collectedAt")
REQUIRED_CHANNEL = ("key", "status", "count")
VALID_STATUS = ("ok", "blocked", "zero")

# 口腔线识别词（仅用于**披露**覆盖度，不参与入库判定）
# 2026-12-10：口腔是 PioNext 主战场，也是公开渠道最难采的一条线。批次里口腔为 0 时
# 必须让它在日志里可见，否则「0 条」会被读成「没人讨论」。
DENTAL_RX = re.compile(
    r"齿科|口腔|牙科|牙模|义齿|牙冠|种植|正畸|导板|假牙|隐形矫正|"
    r"dental|dentist|orthodon|aligner|crown|denture|implant|"
    r"pionext|accufab|rayshape|sprintray|midas|evodent|chamlion|luxcreo|rxdent|heygears|"
    r"先临|铼赛|迅实|瑞通|联泰|铖联|清锋|黑格|formlabs",
    re.I)


def uid_of(url, title):
    """与我方归一链路完全一致的 uid 算法。改这里必须同步改 _resin_inject 的 uid 逻辑。"""
    raw = "%s|%s" % ((url or "").strip(), (title or "").strip()[:200])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def verify(path, strict=True):
    """三检：schema / uid / status。返回报告 dict，problems 非空即拒收。"""
    problems, warns = [], []
    try:
        d = _load(path)
    except Exception as e:
        return {"ok": False, "problems": ["JSON 无法解析：%s" % e], "warns": [],
                "stats": {}, "path": path}

    if not isinstance(d, dict):
        return {"ok": False, "problems": ["顶层必须是对象"], "warns": [], "stats": {}, "path": path}

    # ---- 检查 1：批次头 ----
    for k in ("source", "batchDate", "channels", "items"):
        if k not in d:
            problems.append("缺少批次字段：%s" % k)
    if d.get("source") != "doubao":
        problems.append("source 必须为 doubao，实际 %r" % d.get("source"))
    if problems:
        return {"ok": False, "problems": problems, "warns": [], "stats": {}, "path": path}

    # ---- 检查 3：渠道三态（顺序在前，因为它决定「有没有数据」的解读方式）----
    chs = d.get("channels") or []
    if not chs:
        problems.append("channels 为空：必须逐渠道报 ok/blocked/zero")
    seen_ch = set()
    for c in chs:
        key = c.get("key")
        if key not in CHANNELS:
            problems.append("未知渠道 key=%r（白名单：%s）" % (key, "/".join(CHANNELS)))
            continue
        if key in seen_ch:
            problems.append("渠道 key 重复：%s" % key)
        seen_ch.add(key)
        for k in REQUIRED_CHANNEL:
            if k not in c:
                problems.append("渠道 %s 缺少字段 %s" % (key, k))
        st = c.get("status")
        if st not in VALID_STATUS:
            problems.append("渠道 %s 的 status=%r 不合法（只允许 ok/blocked/zero）" % (key, st))
        if st == "blocked" and not (c.get("note") or "").strip():
            problems.append("渠道 %s 标 blocked 但没写 note（原因必须留痕）" % key)

    # ---- 检查 2：条目 schema 与 uid 复算 ----
    items = d.get("items") or []
    by_ch = {}
    for i, x in enumerate(items):
        tag = "items[%d]" % i
        if not isinstance(x, dict):
            problems.append("%s 不是对象" % tag)
            continue
        for k in REQUIRED_ITEM:
            if not (x.get(k) or "").strip() if isinstance(x.get(k), str) else k not in x:
                problems.append("%s 缺少字段 %s" % (tag, k))
        ch = x.get("channel")
        if ch not in CHANNELS:
            problems.append("%s 的 channel=%r 不在白名单" % (tag, ch))
        else:
            by_ch[ch] = by_ch.get(ch, 0) + 1
        bad = [f for f in FORBIDDEN_FIELDS if f in x]
        if bad:
            problems.append("%s 含越权判定字段 %s（情感/问题点/业务线必须由我方标注）"
                            % (tag, "/".join(bad)))
        # isOfficial 是**账号属性**不是内容判断：官方号内容要收（口腔线公开渠道几乎全是官方号），
        # 但入库后 sourceType=官方，恒不计声量。必须是 bool，字符串会让口径判断悄悄失效。
        if "isOfficial" in x and not isinstance(x.get("isOfficial"), bool):
            problems.append("%s 的 isOfficial 必须是 true/false，实际 %r"
                            % (tag, x.get("isOfficial")))
        want = uid_of(x.get("url"), x.get("title"))
        got = (x.get("uid") or "").strip()
        if got != want:
            problems.append("%s uid 复算不一致：交付 %r ≠ 我方 %r（去重会失效）" % (tag, got, want))
        pd = (x.get("pubDate") or "").strip()
        if pd and not _is_date(pd):
            problems.append("%s pubDate 格式须为 YYYY-MM-DD，实际 %r" % (tag, pd))

    # ---- 一致性：渠道报的 count 要等于实际条目数 ----
    for c in chs:
        key = c.get("key")
        n = by_ch.get(key, 0)
        if c.get("status") == "ok" and int(c.get("count") or 0) != n:
            problems.append("渠道 %s 报 ok/count=%s，但实际条目 %d 条（不一致）"
                            % (key, c.get("count"), n))
        if c.get("status") == "zero" and n:
            problems.append("渠道 %s 报 zero 却有 %d 条（状态与数据矛盾）" % (key, n))
        if c.get("status") == "blocked" and n:
            problems.append("渠道 %s 报 blocked 却有 %d 条" % (key, n))

    # ---- 重复 uid ----
    uids = [x.get("uid") for x in items if isinstance(x, dict)]
    dup = len(uids) - len(set(uids))
    if dup:
        problems.append("批次内 uid 重复 %d 个" % dup)

    # ---- 软提示：不阻断，但要在日志里看得见 ----
    if items and len(items) > 200:
        warns.append("单批 %d 条偏多，建议按日分批以免 pull 体积过大" % len(items))
    old = [x for x in items if (x.get("pubDate") or "") < "2026-01-01"]
    if old:
        warns.append("%d 条 pubDate 早于 2026-01-01，确认不是抓错历史页" % len(old))
    # 口腔线覆盖披露（2026-12-10）：口腔是 PioNext 的主战场，也是公开渠道最难采的一条线。
    # **不设硬门槛**——口腔线真的 0 条时拒收整批反而会连累消费线数据；但必须让它可见，
    # 否则「0 条」会被读成「没人讨论」（本专栏最忌讳的口径事故）。
    dental_n = sum(1 for x in items
                   if DENTAL_RX.search(((x.get("title") or "") + " " + (x.get("text") or ""))[:600]))
    if items and not dental_n:
        warns.append("本批口腔线 0 条（齿科/口腔/牙模/义齿/正畸/竞品机型均未命中）")
    elif items:
        warns.append("本批口腔线 %d/%d 条" % (dental_n, len(items)))

    return {
        "ok": not problems,
        "problems": problems,
        "warns": warns,
        "path": path,
        "stats": {"items": len(items), "channels": len(chs),
                  "byChannel": by_ch, "dental": dental_n,
                  "batchDate": d.get("batchDate")},
    }


def _is_date(s):
    try:
        dt.datetime.strptime(s, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def to_candidates(path, out_dir=None):
    """把通过校验的 Inbox 转成我方候选池，供 _resin_prelabel.py / _resin_inject.py 消费。

    关键：**业务线、情感、问题点一律由我方重算**，这里只做字段搬运。
    """
    rep = verify(path)
    if not rep["ok"]:
        raise SystemExit("校验未通过，拒绝转换：\n  - " + "\n  - ".join(rep["problems"]))
    d = _load(path)
    batch = d.get("batchDate") or dt.date.today().isoformat()
    today = dt.date.today().isoformat()
    out = []
    for x in d.get("items") or []:
        ch = x["channel"]
        name, group = CHANNELS[ch]
        # 官方号内容照收，但标 sourceType=官方：页面 isValidItem / 注入层 / 审核引擎三处
        # 都会把它排除出声量分母，所以既拿得到「这机器真在卖」的投放信号，又不污染口碑。
        st = "官方" if x.get("isOfficial") is True else DEFAULT_SOURCE_TYPE.get(ch, "用户")
        out.append({
            "candKey": "db:" + x["uid"],
            "queryLayer": "doubao/browser",
            "queryTerm": name,
            "topicId": x["uid"],
            "postId": x["uid"],
            "title": (x.get("title") or "")[:200],
            "blurb": (x.get("text") or "")[:200],
            "originalText": (x.get("text") or "")[:1200],
            "pubDate": x.get("pubDate") or "",
            "crawlDate": today,
            "sourceLink": x["url"],
            "author": x.get("author") or "",
            "platform": name,
            "channel": ch,
            "channelGroup": group,
            "region": "国内",
            "language": x.get("lang") or "zh",
            "sourceType": st,
            "heat": 0,
            "replyCount": 0,
            "collectMethod": "doubao-browser",
            "batchKind": "daily",
            "contentKind": CHANNEL_KIND.get(ch, "图文"),
            "needsReview": True,
            # 采集侧不做归属判定，留空由注入层按当前谱系重算
            "gate": {"context": True, "subject": True, "offtopic": False,
                     "own": False, "competitors": [], "model": None},
        })
    meta = {
        "column": "resin",
        "mode": "doubao",
        "batchDate": batch,
        "generatedAt": dt.datetime.now().isoformat(timespec="seconds"),
        "source": "doubao-inbox",
        "channels": d.get("channels") or [],
        "disclaimer": ("豆包代采批次，仅原文；情感/问题点/业务线由我方标注层产出。"
                       "渠道三态来自豆包上报，未采到的渠道不得当作「无人讨论」。"),
    }
    out_dir = out_dir or BASE
    fn = os.path.join(out_dir, "_resin_candidates_doubao_%s.json" % batch.replace("-", ""))
    with open(fn, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "items": out}, f, ensure_ascii=False, indent=2)
    return fn, len(out)


def self_test():
    """离线自检：合法批次通过、uid 错、缺 status、越权字段四类必须被拒。"""
    ok_batch = {
        "source": "doubao", "batchDate": "2026-12-09",
        "channels": [{"key": "xiaohongshu", "status": "ok", "count": 1},
                     {"key": "douyin", "status": "blocked", "count": 0, "note": "登录失效"}],
        "items": [{"uid": uid_of("https://x.com/a", "PioNext 牙模实测"),
                   "channel": "xiaohongshu", "url": "https://x.com/a",
                   "title": "PioNext 牙模实测", "text": "正文", "pubDate": "2026-12-08",
                   "collectedAt": "2026-12-09T10:00:00", "author": "u1"}],
    }
    cases = []
    cases.append(("合法批次", ok_batch, True))
    bad_uid = json.loads(json.dumps(ok_batch))
    bad_uid["items"][0]["uid"] = "deadbeefdeadbeef"
    cases.append(("uid 复算不一致", bad_uid, False))
    bad_st = json.loads(json.dumps(ok_batch))
    bad_st["channels"][0].pop("status")
    cases.append(("渠道缺 status", bad_st, False))
    bad_f = json.loads(json.dumps(ok_batch))
    bad_f["items"][0]["sentiment"] = "负面"
    cases.append(("越权判定字段", bad_f, False))
    bad_cnt = json.loads(json.dumps(ok_batch))
    bad_cnt["channels"][0]["count"] = 9
    cases.append(("count 与条目数不一致", bad_cnt, False))
    bad_off = json.loads(json.dumps(ok_batch))
    bad_off["items"][0]["isOfficial"] = "yes"
    cases.append(("isOfficial 非布尔", bad_off, False))
    ok_off = json.loads(json.dumps(ok_batch))
    ok_off["items"][0]["isOfficial"] = True
    cases.append(("官方号条目合法", ok_off, True))

    tmp = os.path.join(BASE, "_tmp_doubao_selftest.json")
    bad = 0
    for name, data, want_ok in cases:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        r = verify(tmp)
        got = r["ok"]
        if got != want_ok:
            bad += 1
        print("%s %-24s ok=%-5s %s" % ("OK " if got == want_ok else "FAIL", name, got,
                                       ("；".join(r["problems"])[:70])))
    os.remove(tmp)
    print("\n自检失败 %d / %d" % (bad, len(cases)))
    return 0 if bad == 0 else 1


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", metavar="FILE")
    ap.add_argument("--convert", metavar="FILE")
    ap.add_argument("--all", action="store_true", help="校验 inbox/doubao 下全部批次")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        return self_test()

    if args.all:
        files = sorted(glob.glob(os.path.join(INBOX_DIR, "*.json")))
        if not files:
            print("inbox/doubao 下没有待校验批次")
            return 0
        bad = 0
        for f in files:
            r = verify(f)
            print("%s %s | %s" % ("OK " if r["ok"] else "BAD", os.path.basename(f),
                                  json.dumps(r["stats"], ensure_ascii=False)))
            for p in r["problems"]:
                print("    - " + p)
            for w in r["warns"]:
                print("    ! " + w)
            bad += 0 if r["ok"] else 1
        print("\n不合格批次 %d / %d" % (bad, len(files)))
        return 0 if bad == 0 else 1

    if args.verify:
        r = verify(args.verify)
        print(json.dumps({k: r[k] for k in ("ok", "stats", "problems", "warns")},
                         ensure_ascii=False, indent=2))
        return 0 if r["ok"] else 1

    if args.convert:
        fn, n = to_candidates(args.convert)
        print("[DOUBAO] 已转换 %d 条 → %s" % (n, os.path.basename(fn)))
        print("[DOUBAO] 下一步：_resin_prelabel.py → AI 语义复核 → _resin_inject.py")
        return 0

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
