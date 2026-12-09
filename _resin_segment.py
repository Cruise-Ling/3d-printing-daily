# -*- coding: utf-8 -*-
"""光固化专栏 · 业务线两维切分（2026-12-09 建立）

GTM 的诉求与它的陷阱
--------------------
GTM 要把反馈切成三条线：口腔 / 消费 / 行业，并各自推群。但**这三条线不在同一个维度上**：

  · 口腔 vs 通用  —— 是**产品线**（设备完全不同：PioNext Mini/Ultra vs X1 系）
                    靠机型词表判，机器可判，高置信；
  · 消费 vs 行业  —— 是**客户身份**（设备完全相同：GTM 明确「消费、行业主打 X1 Max/X1/NEO」，
                    竞品也一样），只能靠语境判，中等置信。

如果把两者压成一个单选字段，必然错。所以本模块产出两个正交字段：

    productLine  : dental | general
    customerType : consumer | industrial | dental | unknown

再由两者推导 `segment`（页面与卡片的一级视图）：

    productLine=dental                              → segment=dental（口腔）
    productLine=general + customerType=consumer     → segment=consumer（消费）
    productLine=general + customerType=industrial   → segment=industrial（行业）
    productLine=general + customerType=unknown      → segment=unknown（未归属）

**unknown 必须真实存在**：把无语境的通用帖硬塞进消费或行业，会给 GTM 30%+ 的
误判数字——这比不切分更危险。未归属单列展示，是诚实而不是缺点。

口径纪律
--------
1. 本模块只做归类，不判情感、不改问题点；
2. 机型优先于语境：命中 PioNext/A2D/A3D 即为口腔，不看帖子正文情绪；
3. 黑格横跨两线（A2D/A3D 口腔、Reflex2 消费），所以竞品归属**按机型不按品牌**；
4. 证据留痕：每条给出命中的词，供抽检核对，不允许「黑箱打标」。
"""
import json
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = os.path.join(BASE, "resin_config.json")

_cache = {}


def load_cfg():
    try:
        mt = os.path.getmtime(CFG_PATH)
    except OSError:
        mt = 0
    if _cache.get("mtime") != mt:
        with open(CFG_PATH, encoding="utf-8") as f:
            cfg = json.load(f)
        seg = cfg.get("segments") or {}
        own = set(b["code"] for b in (cfg.get("brands") or []) if b.get("isOwn"))
        _cache["cfg"] = cfg
        _cache["mtime"] = mt
        _cache["own"] = own
        _cache["dentalModels"] = set(seg.get("dentalModels") or [])
        _cache["dentalBrands"] = set(seg.get("dentalBrands") or [])
        _cache["industry"] = _rx(seg.get("industryCues") or [])
        _cache["consumer"] = _rx(seg.get("consumerCues") or [])
        _cache["dentalCue"] = _rx(cfg.get("dentalCues") or [])
        _cache["labels"] = seg.get("lineLabels") or {}
    return _cache["cfg"]


def _rx(words):
    """语境词正则：英文走词边界，中文走子串（中文无空格分词）。"""
    parts = []
    for w in words:
        w = (w or "").strip().lower()
        if not w:
            continue
        if re.search(r"[\u4e00-\u9fff]", w):
            parts.append(re.escape(w))
        else:
            # 允许英文复数：crown→crowns、aligner→aligners、denture→dentures
            parts.append(r"(?<![a-z0-9])" + re.escape(w) + r"s?(?![a-z0-9])")
    if not parts:
        return None
    return re.compile("|".join(parts), re.I)


def hits(rx, text):
    if not rx:
        return []
    t = (text or "").lower()
    return [m.group(0) for m in rx.finditer(t)]


def classify(text, model_code=None, brand=None):
    """返回 dict：productLine / customerType / segment / segmentConf / evidence。

    参数 model_code 与 brand 来自 `_resin_models.model_of()` / `best_brand()`，
    调用方要先算好再传进来，避免重复匹配。
    """
    load_cfg()
    seg = _cache
    blob = text or ""

    ev = {}
    is_dental = False
    conf = "low"

    # 1) 产品线：机型最硬
    if model_code and model_code in seg["dentalModels"]:
        is_dental = True
        conf = "high"
        ev["dentalModel"] = model_code
    elif brand and brand in seg["dentalBrands"]:
        is_dental = True
        conf = "medium"
        ev["dentalBrand"] = brand

    d_cues = hits(seg["dentalCue"], blob)
    i_cues = hits(seg["industry"], blob)
    c_cues = hits(seg["consumer"], blob)
    if d_cues:
        ev["dentalCue"] = d_cues[:3]
    if i_cues:
        ev["industryCue"] = i_cues[:3]
    if c_cues:
        ev["consumerCue"] = c_cues[:3]

    # 2) 口腔语境：通用机型但正文明确讲牙科应用 —— 归口腔（置信中），
    #    但纯家用场景（「给孩子的科学展做牙模」）优先算消费，避免把玩家算成诊所。
    if not is_dental and d_cues and not c_cues:
        is_dental = True
        conf = "medium"

    if is_dental:
        return {
            "productLine": "dental",
            "customerType": "dental",     # 诊所/技工所本身就是行业客户
            "segment": "dental",
            "segmentConf": conf,
            "evidence": ev,
        }

    # 3) 客户身份：通用线靠语境
    if i_cues and not c_cues:
        ct, conf = "industrial", "medium"
    elif c_cues and not i_cues:
        ct, conf = "consumer", "medium"
    elif i_cues and c_cues:
        # 两边都命中：商业语境更硬（"my business ... for my kids" 仍是商家）
        ct, conf = "industrial", "low"
    else:
        ct, conf = "unknown", "low"

    return {
        "productLine": "general",
        "customerType": ct,
        "segment": ct if ct != "dental" else "unknown",
        "segmentConf": conf,
        "evidence": ev,
    }


def label_of(segment):
    load_cfg()
    return (_cache["labels"] or {}).get(segment) or segment


def main():
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    cases = [
        ("PioNext Mini 牙冠打印 义齿 交付", "pionext-mini", "pionext", "dental"),
        ("HeyGears A2D vs 先临 AccuFab 精度", "heygears-a2d", "heygears", "dental"),
        ("徕赛 齿科 打印机 应用案例", None, "laisai", "dental"),
        ("HALOT-X1 MAX 大尺寸开箱，给客户打样用，接单量产", "halot-x1-max", "creality", "industrial"),
        ("HALOT-X1 Neo 入门首选，在家陪孩子打印玩具", "halot-x1-neo", "creality", "consumer"),
        ("HALOT-MAGE 打印手办，效果不错", "halot-mage", "creality", "consumer"),
        ("HALOT-R6 机器到手，还没想好打什么", "halot-r6", "creality", "unknown"),
        ("Creality resin printer 学校教学采购 20 台", None, "creality", "industrial"),
    ]
    bad = 0
    for text, mc, br, want in cases:
        r = classify(text, mc, br)
        got = r["segment"]
        if got != want:
            bad += 1
        print("%s %-46s -> %-10s conf=%-6s ev=%s"
              % ("OK " if got == want else "FAIL", text[:46], got, r["segmentConf"],
                 json.dumps(r["evidence"], ensure_ascii=False)))
    print("\n判定错误 %d / %d" % (bad, len(cases)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
