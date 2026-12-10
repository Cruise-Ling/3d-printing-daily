# -*- coding: utf-8 -*-
"""内容形态标签（2026-12-10）。

为什么有这一层：原先审核引擎 G1 把「纯促销/带货」一票拒绝，页面看不到这 19 条，
等于把「我方被带了多少货」这个投放信号直接丢掉。改成标签化之后：
  - 条目全部可见、可筛选（明细定位条 + 卡片角标）
  - 带货 / 官方教程 恒不计入声量（isValidItem 仍看 isPromo / sourceType）
  - 标签只影响「怎么读」，不改变任何分母

判定顺序即优先级，首个命中定格，discuss 兜底：
  promo → official → help → review → tutorial → discuss
"""
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(BASE, "resin_config.json")
_cache = {}


def forms():
    if "forms" not in _cache:
        try:
            with open(CFG, encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception:
            cfg = {}
        _cache["forms"] = cfg.get("contentForms") or []
    return _cache["forms"]


def classify_form(x):
    """返回 (code, name)。文案取标题 + 中文标题，正文命中太重（教程正文常出现 review 等词）。"""
    fs = forms()
    if not fs:
        return ("discuss", "动态讨论")
    blob = " ".join([(x.get("title") or ""), (x.get("titleCn") or "")]).lower()
    # 带货优先看结构化标记：采集层已判 isPromo 的（联盟链接 / 官方零互动投放）直接定档
    if x.get("isPromo"):
        for f in fs:
            if f["code"] == "promo":
                return ("promo", f["name"])
    for f in fs:
        if f["code"] == "promo":
            continue
        if f["code"] == "official" and (x.get("sourceType") == "官方"):
            return ("official", f["name"])
        for p in f.get("patterns") or []:
            if p.lower() in blob:
                return (f["code"], f["name"])
    for f in fs:
        if f["code"] == "discuss":
            return ("discuss", f["name"])
    return ("discuss", "动态讨论")


def all_forms():
    """给页面注入的形态清单（含条数由页面自己算，这里只给声明）。"""
    return [{"code": f["code"], "name": f["name"], "note": f.get("note", "")}
            for f in forms()] or [{"code": "discuss", "name": "动态讨论", "note": ""}]


if __name__ == "__main__":
    import collections
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    items = json.load(open(os.path.join(BASE, "_resin_items.json"), encoding="utf-8"))["items"]
    c = collections.Counter(classify_form(x)[1] for x in items if x.get("reviewState") != "rejected")
    for k, v in c.most_common():
        print("%-8s %d" % (k, v))
