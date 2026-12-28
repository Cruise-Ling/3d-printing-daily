/**
 * _sparkx_verify.js — creality-sparkx.html 结构与数据自检（静态，不跑渲染）
 *
 * 与 _h3c_verify.js 同构（同一套 K3 引擎 fork），差异：
 *   ① 数据常量名 SPARKX_FEEDBACK_DATA / id 前缀 SPX-
 *   ② 新增子机型维度 model：必须是 i7 / i8 / 未标注 三值之一
 *   ③ 问题点首命中断言改严格：head == normProblem(p)（与页面大小写敏感算法逐字一致）
 *   ④ 残留标识符检查扩到 K3_ 与 H3C_
 *
 * 用法：node _sparkx_verify.js [page.html]
 */
const fs = require("fs");
const vm = require("vm");

const FILE = process.argv[2] || "creality-sparkx.html";
const html = fs.readFileSync(FILE, "utf8");

let fail = 0;
const ok = (c, m) => { console.log((c ? "  ok   " : "  FAIL ") + m); if (!c) fail++; };

/* ---------------- ① 语法 ---------------- */
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
ok(scripts.length > 0, "存在内联脚本（" + scripts.length + " 段）");
scripts.forEach((s, i) => {
  try { new vm.Script(s, { filename: "script" + i }); ok(true, "脚本 #" + i + " 语法通过"); }
  catch (e) { ok(false, "脚本 #" + i + " 语法错误：" + e.message); }
});

/* ---------------- ② 数据 ---------------- */
const mData = html.match(/const SPARKX_FEEDBACK_DATA = (\{[\s\S]*?\n\});/);
ok(!!mData, "能定位 SPARKX_FEEDBACK_DATA");
let DATA = null;
if (mData) { DATA = vm.runInNewContext("(" + mData[1] + ")"); }
if (DATA) {
  const items = DATA.items || [];
  ok(items.length > 0, "条目数 = " + items.length);
  ok(new Set(items.map(x => x.uid)).size === items.length, "uid 无碰撞");
  const need = ["id", "date", "publishedAt", "channel", "sourceType", "contentKind", "platform",
                "site", "sourceLink", "sentiment", "topics", "dimensions", "problemPoints",
                "originalText", "summaryCn", "uid", "reviewGrade", "model"];
  const miss = [];
  items.forEach(x => need.forEach(k => { if (x[k] === undefined) miss.push(x.id + "." + k); }));
  ok(miss.length === 0, "必填字段齐全" + (miss.length ? "（缺 " + miss.slice(0, 6).join(",") + "）" : ""));
  ok(items.every(x => /^SPX-\d{8}-\d{3}$/.test(x.id)), "id 前缀与格式统一（SPX-YYYYMMDD-NNN）");
  ok(items.every(x => /^https?:\/\//.test(x.sourceLink)), "sourceLink 均为 http(s)");
  const SENT = ["非常负面", "负面", "中性", "正面", "非常正面"];
  ok(items.every(x => SENT.includes(x.sentiment)), "情感值合法");
  ok(items.every(x => ["用户", "KOL", "社区", "媒体", "官方"].includes(x.sourceType)), "sourceType 合法");
  ok(items.every(x => ["有效", "泛讨论"].includes(x.reviewGrade)), "审核档合法");
  ok(items.every(x => ["i7", "i8", "未标注"].includes(x.model)), "子机型 model 三值合法");
  ok(items.some(x => x.model === "i7") && items.some(x => x.model === "i8"), "i7 / i8 两子机型均有样本");
  ok(items.every(x => x.model === "未标注" || (Array.isArray(x.topics) && x.topics.length > 0)),
     "已标子机型的条目必须带主题");

  /* ---------------- ③ 口径 ---------------- */
  const mTopic = html.match(/const TOPIC_META = \{([\s\S]*?)\n\};/);
  const tkeys = new Set([...(mTopic ? mTopic[1] : "").matchAll(/^\s{2}([A-Za-z0-9_]+):/gm)].map(m => m[1]));
  const orphan = [];
  items.forEach(x => (x.topics || []).forEach(t => { if (!tkeys.has(t)) orphan.push(x.id + ":" + t); }));
  ok(orphan.length === 0, "topics 全部登记在 TOPIC_META（" + tkeys.size + " 键）" +
     (orphan.length ? "（孤儿 " + orphan.join(",") + "）" : ""));

  const mProb = html.match(/const PROBLEM_MERGE = \[([\s\S]*?)\n\];/);
  const cats = [...(mProb ? mProb[1] : "").matchAll(/^\s{2}\["([^"]+)"/gm)].map(m => m[1]);
  const rows = {};
  (mProb ? mProb[1] : "").split("\n").forEach(l => {
    const mm = l.match(/^\s{2}\["([^"]+)",\s*\[(.*)\]\],?/);
    if (mm) rows[mm[1]] = mm[2].split(",").map(s => s.trim().replace(/^"|"$/g, "")).filter(Boolean);
  });
  // 与页面 normProblem 逐字同算法：按桶顺序、大小写敏感子串
  const normProblem = (p) => {
    for (const cat of cats) {
      const keys = rows[cat] || [];
      if (keys.some(k => String(p).indexOf(k) >= 0)) return cat;
    }
    return "";
  };
  const mism = [];
  items.forEach(x => (x.problemPoints || []).forEach(p => {
    const head = String(p).split("（")[0];
    if (normProblem(p) !== head) mism.push(x.id + " 期望 " + head + " 实得 " + normProblem(p));
  }));
  ok(mism.length === 0, "问题点首命中桶 == 类目名（" + cats.length + " 桶）" +
     (mism.length ? "（" + mism.slice(0, 4).join(" | ") + "）" : ""));

  ok(DATA.items.every(x => x.sourceType !== "媒体" || (x.topics || []).length > 0),
     "媒体条目也带主题（媒体恒不计声量，但要有归类）");

  const u = items.filter(x => x.sourceType !== "官方" && x.sourceType !== "媒体");
  console.log("  info  用户 " + u.length + " · 媒体 " +
    items.filter(x => x.sourceType === "媒体").length + " · 官方 " +
    items.filter(x => x.sourceType === "官方").length);
  console.log("  info  子机型 i7 " + items.filter(x => x.model === "i7").length +
    " · i8 " + items.filter(x => x.model === "i8").length +
    " · 未标注 " + items.filter(x => x.model === "未标注").length);
}

/* ---------------- ④ 改名 / 容器 ---------------- */
const leak = [...html.matchAll(/\b(K3|H3C)_(FEEDBACK_DATA|UPDATE_LOG|BATCH_NOTE)\b/g)].map(m => m[0]);
ok(leak.length === 0, "无残留 K3_ / H3C_ 标识符" + (leak.length ? "（" + [...new Set(leak)].join(",") + "）" : ""));
ok(html.indexOf("<title>Creality SPARKX") >= 0, "页面标题已切到 SPARKX");
ok(html.indexOf('id="kpiRow"') >= 0 && html.indexOf('id="cardGrid"') >= 0, "九分区容器齐全");
ok(html.indexOf("creality-sparkx.html") >= 0, "侧栏指向自身");
ok(html.indexOf("MODEL_ORDER") >= 0, "子机型维度已注入（MODEL_ORDER）");
ok(/\["热端与堵头"/.test(html), "问题点受控词表已替换为 SparkX 版");

console.log(fail ? "\n" + fail + " 项失败" : "\n全部通过");
process.exit(fail ? 1 : 0);
