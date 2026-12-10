/* 光固化专栏 · 运行时校验（假 DOM 真执行）：node _resin_runtime.js */
const fs = require('fs');
const vm = require('vm');
const path = require('path');
const html = fs.readFileSync(path.join(__dirname, 'resin-line.html'), 'utf8');
const code = html.match(/<script>([\s\S]*?)<\/script>/)[1];
let pass = 0, fail = 0;
function ok(c, n, x) { if (c) { pass++; console.log('  PASS  ' + n); } else { fail++; console.log('  FAIL  ' + n + (x ? ' :: ' + x : '')); } }

const els = {};
/* 记录事件监听器：J9 需要真实走一遍「点 chip → 回第 1 页」的委托路径，
   否则分页复位只能靠读源码断言，测不出回归 */
const listeners = {};
function mk() { return { innerHTML: '', textContent: '', oninput: null, style: {}, setAttribute() {}, getAttribute() {} }; }
const document = {
  getElementById(id) { if (!els[id]) els[id] = mk(); return els[id]; },
  addEventListener(ev, fn) { (listeners[ev] = listeners[ev] || []).push(fn); },
  createElement() { return mk(); },
  /* 自绘下拉（2026-12-10）用 querySelectorAll 做「点外部关闭」，
     假 DOM 必须实现它，否则会抛 not a function 把后面所有断言带崩 */
  querySelectorAll() { return []; },
  querySelector() { return null; },
  body: { appendChild() {}, removeChild() {} },
  activeElement: null
};
const sandbox = {
  document, console, Date, Math, JSON, String, Number, Array, Object, Boolean, RegExp,
  parseInt, parseFloat, isNaN,
  Blob: function () {}, URL: { createObjectURL() { return ''; } },
  window: {}
};
sandbox.TextEncoder = TextEncoder;
sandbox.setTimeout = setTimeout;
sandbox.clearTimeout = clearTimeout;
sandbox.setInterval = setInterval;
sandbox.clearInterval = clearInterval;
let runErr = '';
try { vm.runInNewContext(code, sandbox, { timeout: 5000 }); } catch (e) { runErr = e.message; }
ok(!runErr, '脚本完整执行无异常', runErr);

/* 导出抽屉是独立脚本段：单独执行后才能验证取数钩子与 xlsx 生成器 */
const scriptsAll = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
const drawerSrc = scriptsAll.find(s => s.indexOf('function buildXlsx') > -1) || '';
let drawerErr = drawerSrc ? '' : '未找到含 xlsx 生成器的脚本段';
if (drawerSrc) {
  try { vm.runInNewContext(drawerSrc, sandbox, { timeout: 5000 }); } catch (e) { drawerErr = e.message; }
}
ok(!drawerErr, '导出抽屉脚本可执行', drawerErr);

const CONTAINERS = ['updateBar', 'filters', 'kpis', 'sent', 'prob', 'src', 'matrix',
  'chanShare', 'chanMatrix', 'quality', 'compete', 'channels', 'trend', 'trendCtl', 'dChips', 'exportFields', 'cards', 'foot', 'segTabs'];
CONTAINERS.forEach(function (id) { ok(!!(els[id] && els[id].innerHTML.length > 0), '容器非空 ' + id); });

ok(/总声量/.test(els.kpis.innerHTML), 'KPI 五卡渲染');
ok(/口径说明/.test(els.foot.innerHTML), '口径脚注常驻');
ok(/光固化专栏/.test(els.filters.innerHTML) || /全部机型/.test(els.filters.innerHTML), '机型 chip 平铺筛选');
ok(!/<select/.test(els.filters.innerHTML), '筛选器无下拉折叠');
ok(/渠道覆盖|自动可达/.test(els.channels.innerHTML), '渠道缺口清单渲染');
ok(/Reddit/.test(els.channels.innerHTML) && /部分可达/.test(els.channels.innerHTML), 'H5 渠道表 Reddit 显示部分可达');

/* 2026-11-12 版式对齐 K3（Q1–Q5）：顶部无标注、四分区、200px 侧栏、V1.1 文案 */
ok(!/class="notice"/.test(html), 'Q1 顶部无橙黄警示横幅');
ok(!/规则预标 · 待人工确认|需 T\+1 触达|· 规则预标结果/.test(html), 'Q5 V1.0 过时文案已清除');
ok(/AI 逐条语义复核/.test(els.foot.innerHTML), 'V1.1 AI 逐条语义复核口径披露');
ok(/class="ub-dot"/.test(els.updateBar.innerHTML), 'K3 灰底 update-bar 绿点结构');
ok(!/口径版本|口径说明|本批 \+/.test(els.updateBar.innerHTML), 'update-bar 已移除口径说明与当日拉取条数');
ok(/class="top-bar"/.test(html) && /class="brand-icon"/.test(html), 'Q2 K3 top-bar 品牌区');
ok((html.match(/class="sec-title"/g) || []).length === 5, 'Q2 五个 K3 风格分区（新增渠道结构）');
ok(/class="panel"/.test(html) && /class="kpi-row"/.test(html), 'Q2 K3 panel / kpi-row 结构');
ok(/\.sidebar\{[^}]*width:200px/.test(html), 'Q4 侧栏 200px 与其余六页同源');
ok(/全局筛选 · 联动所有面板/.test(els.filters.innerHTML), 'Q3 顶部全局筛选标注保留');
ok(/class="k-value"/.test(els.kpis.innerHTML), 'KPI 取数结构为 k-value');

/* 2026-11-12 D 批：主容器不得限宽（否则宽屏右侧大片留白）· 明细改 K3 card-grid 小卡 */
ok(!/\.main\{[^}]*max-width/.test(html), 'D1 主容器无限宽（宽屏撑满、右侧不留白）');
ok(/class="card-grid"/.test(html), 'D2 明细区为 K3 card-grid 网格容器');
ok(!/class="item"/.test(html), 'D3 明细已无全宽大框 .item');
ok(/\.card-grid\{[^}]*grid-template-columns:repeat\(auto-fill,minmax\(340px,1fr\)\)/.test(html), 'D4 小卡多列 auto-fill(340px)');
ok(/class="c-head"/.test(els.cards.innerHTML) && /class="c-src"/.test(els.cards.innerHTML) && /class="c-foot"/.test(els.cards.innerHTML), 'D5 卡片内部 K3 c-head / c-src / c-foot 分层');

/* 2026-11-13 E 批：四品牌多机型 + 竞品水位 + K3 堆叠趋势 + K3 卡片标签 */
ok(/全部主体/.test(els.filters.innerHTML) && /全部品牌/.test(els.filters.innerHTML), 'E1 主体 / 品牌筛选平铺');
const chipN = (els.filters.innerHTML.match(/class="chip[ "]|class="chip on"/g) || []).length;
ok(chipN >= 30, 'E2 机型 chip 平铺（含四品牌机型）', 'chips=' + chipN);
ok(!/<select/.test(els.filters.innerHTML), 'E3 筛选器仍无下拉折叠');
ok(/mchip/.test(els.cards.innerHTML), 'E4 明细卡展示品牌·机型合并 chip');
ok(/class="chip kind"/.test(els.cards.innerHTML), 'E5 明细卡展示内容形态 chip');
ok(/class="tcol/.test(els.trend.innerHTML) && /class="tbar"/.test(els.trend.innerHTML) && /class="tseg"/.test(els.trend.innerHTML), 'E6 趋势图为 K3 堆叠三段柱');
ok(/trend-foot/.test(els.trend.innerHTML), 'E7 趋势图三档图例');
ok(/竞品口碑水位|对比语境样本里被点名的竞品/.test(html), 'E8 竞品口碑水位面板存在');
ok(/样本量警告/.test(els.compete.innerHTML), 'E9 竞品面板样本量警告常显');
ok(/对比语境样本/.test(els.compete.innerHTML), 'E11 竞品上段分母为对比语境样本（非条目归属）');
ok(/class="brow"/.test(els.compete.innerHTML) && /被点名机型 Top/.test(els.compete.innerHTML), 'E12 对比语境竞品被点名条形图已渲染');
ok(/<table>/.test(els.compete.innerHTML) && /竞品机型/.test(els.compete.innerHTML), 'E13 竞品自有水位表已渲染');
ok(/全部品牌/.test(els.filters.innerHTML) && /未标注品牌/.test(els.filters.innerHTML), 'E10 未标注品牌可选');
/* 2026-11-13 F 批：明细反馈流补筛选框 */
ok(/明细定位/.test(els.dChips.innerHTML), 'F1 明细定位条标题已渲染');
ok(['情感','问题点','生命周期','对比语境','P0','声量口径'].every(function(k){ return els.dChips.innerHTML.indexOf(k)>=0; }), 'F2 六个补充维度齐全');
ok(/data-act="ddpick"/.test(els.dChips.innerHTML) && /class="dd-panel"/.test(els.dChips.innerHTML), 'F3 问题点下拉已渲染（自绘面板）');
ok((els.dChips.innerHTML.match(/class="chip[^"]*" data-act="dset"/g) || []).length >= 12, 'F4 维度 chip 平铺且带计数');
ok(/class="n"/.test(els.dChips.innerHTML), 'F5 每个 chip 带「选它之后还剩几条」');

if (!runErr) {
  const f = sandbox.filtered();
  const cards = (els.cards.innerHTML.match(/class="card(?:"| p0")/g) || []).length;
  ok(cards === Math.min(f.length, sandbox.PAGE_SIZE),
     '所见即所得：第 1 页卡片数 = min(筛选命中数, 每页 50)', cards + ' / total ' + f.length);
  const kpiVol = (els.kpis.innerHTML.match(/<div class="k-value"[^>]*>(\d+|—)<\/div>/) || [])[1];
  ok(kpiVol === String(f.length), 'KPI 总声量与筛选结果一致', kpiVol + ' vs ' + f.length);

  /* 2026-12-09 二次修订：默认口径改为全量样本，主口径基准随之为全量 */
  const baseN = f.length;
  const validN = sandbox.ITEMS.filter(function (x) { return sandbox.isValidItem(x); }).length;
  sandbox.S.sentiment = '负面'; sandbox.renderAll();
  const negN = sandbox.filtered().length;
  ok(negN > 0 && negN < baseN, 'F6 情感维度联动生效', baseN + ' -> ' + negN);
  const cardN2 = (els.cards.innerHTML.match(/class="card(?:"| p0")/g) || []).length;
  ok(cardN2 === Math.min(negN, sandbox.PAGE_SIZE), 'F7 明细卡数随情感筛选同步（含分页上限）', cardN2 + ' vs ' + negN);

  sandbox.S.sentiment = 'all'; sandbox.S.ctx = 'yes'; sandbox.renderAll();
  const ctxN = sandbox.filtered().length;
  const ctxAll = sandbox.ITEMS.filter(function (x) { return x.comparisonContext; }).length;
  ok(ctxN === ctxAll, 'F8 对比语境维度命中数与全量口径一致', ctxN + ' vs ' + ctxAll);

  sandbox.S.ctx = 'all'; sandbox.S.vol = 'no'; sandbox.S.scope = 'all'; sandbox.renderAll();
  const volN = sandbox.filtered().length;
  ok(volN > 0 && volN + validN === sandbox.ITEMS.length, 'F9 未计入声量 = 全量 − 有效样本', volN + '+' + validN + ' vs ' + sandbox.ITEMS.length);

  sandbox.S.vol = 'all'; sandbox.S.scope = 'all'; sandbox.renderAll();
  ok(sandbox.filtered().length === baseN, 'F10 复位后回到全量口径条数', sandbox.filtered().length + ' vs ' + baseN);

  const before = f.length;
  sandbox.S.model = 'halot-mage';
  sandbox.renderAll();
  const after = sandbox.filtered().length;
  ok(after <= before && after >= 0, '机型筛选联动生效', before + ' -> ' + after);
  ok(/halot-mage/.test(JSON.stringify(sandbox.S)), '机型状态已写入');

  sandbox.S.model = '__no_such_model__';
  sandbox.renderAll();
  ok(/—/.test(els.sent.innerHTML), '空分母显示「—」而非 0.0%');
  ok(/当前筛选无明细/.test(els.cards.innerHTML), '空态有明确文案');

  sandbox.S.model = 'all';
  sandbox.S.scope = 'all';
  sandbox.renderAll();
  ok(sandbox.filtered().length >= before, '全量口径可切换');

  const cols = Object.keys(sandbox.S.fields).filter(k => sandbox.S.fields[k]);
  ok(cols.length >= 10, 'CSV 自定义字段可选', 'fields=' + cols.length);

  /* 2026-11-17 G 批：更新历史 / 渠道结构 / 明细时间筛选 */
  // 上一段"全量口径可切换"把 scope 留在 all，先复位主口径再取基准，否则基准不可比
  sandbox.S.scope = 'all'; sandbox.S.model = 'all'; sandbox.renderAll();
  const gBase = sandbox.filtered().length;
  ok(/工作日 10:00 自动更新/.test(els.updateBar.innerHTML) && /已入库 <b>/.test(els.updateBar.innerHTML), 'G1 更新条双段时间与批次数已渲染');
  ok(/更新历史 ▾/.test(els.updateBar.innerHTML), 'G2 更新历史按钮存在');
  sandbox.toggleUpd();
  ok(/upd-hist open/.test(els.updHist.className) && /采集入库日/.test(els.updHist.innerHTML), 'G3 更新历史可展开且按入库日聚合');
  ok(/当日拉取/.test(els.updHist.innerHTML) && /\+\d/.test(els.updHist.innerHTML), 'G3b 更新历史逐日列出拉取条数');
  sandbox.toggleUpd();
  ok(/upd-hist/.test(els.updHist.className) && !/open/.test(els.updHist.className), 'G4 更新历史可收起');

  ok(/stack-legend/.test(els.chanShare.innerHTML) && /legend-clk/.test(els.chanShare.innerHTML), 'G5 渠道来源占比图例可点');
  ok(/渠道组/.test(els.chanMatrix.innerHTML) && /五档/.test(els.chanMatrix.innerHTML), 'G6 渠道×情感矩阵已渲染');
  sandbox.S.channelGroup = '海外视频'; sandbox.renderAll();
  const cgN = sandbox.filtered().length;
  ok(cgN > 0 && cgN < gBase, 'G7 渠道组筛选联动生效', gBase + ' -> ' + cgN);
  sandbox.S.channelGroup = 'all'; sandbox.renderAll();

  ok(/按发布日/.test(els.dChips.innerHTML) && /按采集日/.test(els.dChips.innerHTML), 'G8 明细时间双口径 chip 已渲染');
  ok(/type="date"/.test(els.dChips.innerHTML), 'G9 自定义起止日期输入已渲染');
  sandbox.S.dateMode = 'collection'; sandbox.S.dateFrom = '2020-01-01'; sandbox.S.dateTo = '2099-12-31'; sandbox.renderAll();
  ok(sandbox.filtered().length === gBase, 'G10 采集日自定义区间（全区间）不改变有效样本全集', sandbox.filtered().length + ' vs ' + gBase);
  sandbox.S.dateFrom = '2099-01-01'; sandbox.renderAll();
  ok(sandbox.filtered().length === 0, 'G11 自定义区间取交集生效（未来区间 0 条）');
  sandbox.S.dateMode = 'published'; sandbox.S.dateFrom = ''; sandbox.S.dateTo = ''; sandbox.renderAll();
  ok(sandbox.filtered().length === gBase, 'G12 时间筛选复位回到主口径', sandbox.filtered().length + ' vs ' + gBase);
}
ok(html.indexOf('id="expOpen"') > -1, 'X1 批量导出入口存在');
ok(html.split('id="expDrawer"').length === 2, 'X2 导出抽屉唯一');
ok(html.indexOf('127.0.0.1:8765') > -1, 'X3 本地服务地址已内联');
ok(html.indexOf('EXP_VER = "2026-11-23a"') > -1, 'X4 导出组件版本 2026-11-23a');
ok(html.indexOf('id="expChips"') > -1, 'X5 平台范围 chip 存在');
ok(html.indexOf('id="expDeep"') > -1, 'X6 补全评论开关存在');
ok(html.indexOf('id="expGo2"') > -1, 'X7 外部链接导出入口存在');
ok(html.indexOf('id="expMax"') === -1, 'X8 旧版评论上限控件已移除');
ok(html.indexOf('id="expTr"') === -1, 'X9 旧版选项控件已移除');
const exApi = sandbox.window && sandbox.window.expApi;
ok(!!exApi, 'X10 expApi 可访问');
let exRows = 0, exCols = 0, exXlsx = false;
if (exApi) {
  try { exRows = exApi.rows().length; } catch (e) {}
  try { exCols = exApi.fields().length; } catch (e) {}
  try { exXlsx = (exApi.xlsx([{ name: 't', header: ['标题'], rows: [['中文测试']] }]) || []).length > 300; } catch (e) {}
}
ok(exRows > 0, 'X11 能取到当前列表行数', 'rows=' + exRows);
ok(exCols >= 15, 'X12 字段表已定义', 'cols=' + exCols);
ok(exXlsx, 'X13 xlsx 生成器可产出字节');
// 渠道四态（2026-11-23）：光固化有 2 条 Reddit 历史存量但通道已断，
// 页面必须显示「Reddit 断流」，不能像以前那样因为 n<2 被折进长尾里看不见。
ok(html.indexOf('"channels":') > -1, 'X14 信源声明已注入（channels）');
ok(html.indexOf('.hbar.off') > -1, 'X15 断流样式存在');
ok(html.indexOf('通道不可用') > -1, 'X16 断流原因文案存在');
let rdCh = false;
try { rdCh = !!(sandbox.DATA && sandbox.DATA.channels && sandbox.DATA.channels.reddit); } catch (e) {}
ok(rdCh, 'X17 channels.reddit 可在运行时读到');
/* 2026-12-09 业务线一级视图（口腔/消费/行业/未归属） */
let segC = null;
try { segC = sandbox.segCounts(); } catch (e) {}
ok(!!segC, 'W1 segCounts 可在运行时调用');
if (segC) {
  ok(segC.dental + segC.consumer + segC.industrial === segC.all,
     'W2 三条线合计等于全量（穷尽且互斥、无条目落空）', JSON.stringify(segC));
  let cnt = 0, prevScope = 'all';
  try {
    prevScope = sandbox.S.scope;
    sandbox.S.scope = 'all';          // 放开有效样本口径，否则比对的是「valid 子集」而非全量
    sandbox.S.seg = 'consumer';
    cnt = sandbox.filtered().length;
    sandbox.S.seg = 'all';
    sandbox.S.scope = prevScope;
  } catch (e) {}
  ok(cnt === segC.consumer, 'W3 切到消费线后明细条数跟随（非仅换标签）', 'got=' + cnt + ' want=' + segC.consumer);
  // 2026-12-09 二次修订：未归属不再单列，身份未判的通用帖并入消费线；
  // 数据层仍保留 customerType=unknown，只是展示层合并。
  let unk = 0;
  try {
    unk = sandbox.ITEMS.filter(function (x) { return (x.segment || 'unknown') === 'unknown'; }).length;
  } catch (e) {}
  ok(unk > 0 && segC.consumer >= unk, 'W4 身份未判条目已并入消费线展示', 'unknown=' + unk + ' consumer=' + segC.consumer);
}
ok(/seg-tab/.test(els.segTabs.innerHTML), 'W5 客户线 Tab 已渲染');
ok(/口腔/.test(els.segTabs.innerHTML) && !/未归属/.test(els.segTabs.innerHTML), 'W6 口腔入口可见且未归属已移除');
ok(/当前视图/.test(els.segTabs.innerHTML), 'W7 披露当前视图分母');

/* 2026-12-09 渠道筛选可撤回：单选进去后必须有路回来 */
let chMid = '', chBack = false;
try {
  const saveG = sandbox.S.channelGroup, saveP = sandbox.S.platform;
  sandbox.S.channelGroup = '海外社区'; sandbox.S.platform = 'all'; sandbox.renderAll();
  chMid = els.chanShare.innerHTML;
  sandbox.S.channelGroup = 'all'; sandbox.renderAll();
  chBack = !/已按渠道筛选/.test(els.chanShare.innerHTML);
  sandbox.S.channelGroup = saveG; sandbox.S.platform = saveP; sandbox.renderAll();
} catch (e) {}
ok(/已按渠道筛选/.test(chMid) && /清除渠道筛选/.test(chMid), 'C4 选中渠道后出现当前条件与清除入口');
ok(chBack, 'C5 回到全部渠道后提示消失（筛选可撤回）');

/* 2026-12-09 信号维度三档必须穷尽且互斥 */
try {
  const sv = sandbox.ITEMS.filter(function (x) { return (x.entryKind || '动态') === '有效'; }).length;
  const sd = sandbox.ITEMS.filter(function (x) { return x.entryKind === '需求'; }).length;
  const sk = sandbox.ITEMS.length - sv - sd;
  sandbox.S.signal = 'valid'; sandbox.renderAll();
  const fv = sandbox.filtered().length;
  sandbox.S.signal = 'demand'; sandbox.renderAll();
  const fd = sandbox.filtered().length;
  sandbox.S.signal = 'all'; sandbox.renderAll();
  ok(fv === sv && fd === sd, 'G5 信号筛选命中数与数据一致', 'valid ' + fv + '/' + sv + ' demand ' + fd + '/' + sd);
  ok(sv + sd + sk === sandbox.ITEMS.length && sk >= 0, 'G6 三档穷尽互斥（无条目落空）', sv + '+' + sd + '+' + sk);
  ok(/信号构成/.test(els.updateBar.innerHTML), 'G7 更新条渲染信号构成');
} catch (e) { ok(false, 'G5-G7 信号维度断言异常', String(e).slice(0, 80)); }

/* 2026-12-09 入库类型：回填与本批新增必须可切分 */
try {
  const bf = sandbox.ITEMS.filter(function (x) { return !!x.backfill; }).length;
  sandbox.S.intake = 'backfill'; sandbox.renderAll();
  const fb = sandbox.filtered().length;
  sandbox.S.intake = 'now'; sandbox.renderAll();
  const fn = sandbox.filtered().length;
  sandbox.S.intake = 'all'; sandbox.renderAll();
  ok(fb === bf, 'H5 回填筛选命中数与数据一致', fb + '/' + bf);
  ok(bf === 0 || fn + bf === sandbox.ITEMS.length, 'H6 本批新增 + 历史回填 = 全量',
     fn + '+' + bf + ' vs ' + sandbox.ITEMS.length);
} catch (e) { ok(false, 'H5-H6 入库类型断言异常', String(e).slice(0, 80)); }

/* 2026-12-10 内容形态：带货 / 官方教程 从「扣下」改为「标注」，可见可筛但恒不计声量 */
try {
  sandbox.S.form = 'all'; sandbox.S.page = 1; sandbox.renderAll();
  const formCodes = (sandbox.META.contentForms || []).map(f => f.code);
  ok(/内容形态/.test(els.dChips.innerHTML), 'I1 明细定位条含「内容形态」维度');
  ok(formCodes.length >= 6 && formCodes.every(c => els.dChips.innerHTML.indexOf('data-v="' + c + '"') >= 0),
     'I2 内容形态 chip 与配置同源', formCodes.join(','));
  ok(/ftag/.test(els.cards.innerHTML), 'I3 明细卡渲染内容形态角标');
  const promoAll = sandbox.ITEMS.filter(x => x.contentForm === 'promo').length;
  sandbox.S.form = 'promo'; sandbox.S.page = 1; sandbox.renderAll();
  const promoN = sandbox.filtered().length;
  ok(promoN === promoAll && promoN > 0, 'I4 带货条目已放行且可筛选（不再扣下）', promoN + '/' + promoAll);
  ok(sandbox.ITEMS.filter(x => x.isPromo && sandbox.isValidItem(x)).length === 0,
     'I5 带货条目恒不计入声量');
  ok(sandbox.ITEMS.every(x => x.contentForm), 'I6 每条都有内容形态标签（含兜底桶）');
  sandbox.S.form = 'all'; sandbox.S.page = 1; sandbox.renderAll();
} catch (e) { ok(false, 'I1-I6 内容形态断言异常', String(e).slice(0, 80)); }

/* 2026-12-10 明细分页：每页 50，筛选回第 1 页，分母不随页码变 */
try {
  sandbox.S.page = 1; sandbox.renderAll();
  const total = sandbox.filtered().length;
  const pc = Math.ceil(total / sandbox.PAGE_SIZE);
  ok(sandbox.PAGE_SIZE === 50, 'J1 每页条数常量为 50', sandbox.PAGE_SIZE);
  ok(/pg-btn/.test(els.pagerTop.innerHTML) && /pg-btn/.test(els.pagerBottom.innerHTML),
     'J2 上下两组分页条都已渲染');
  ok(els.pagerTop.innerHTML.indexOf('/' + pc + ' 页') >= 0, 'J3 总页数与命中数一致', pc + ' 页');
  const cardN = (els.cards.innerHTML.match(/class="card(?:"| p0")/g) || []).length;
  ok(cardN === Math.min(total, 50), 'J4 第 1 页条数 = min(命中数, 50)', cardN + '/' + total);
  const page1 = els.cards.innerHTML;
  sandbox.S.page = 2; sandbox.renderCards();
  ok(els.cards.innerHTML !== page1, 'J5 翻到第 2 页内容不同');
  const c2 = (els.cards.innerHTML.match(/class="card(?:"| p0")/g) || []).length;
  ok(c2 <= 50 && c2 > 0, 'J6 第 2 页不超过 50 条', c2);
  sandbox.S.page = 999; sandbox.renderCards();
  ok(sandbox.S.page === pc, 'J7 页码越界自动夹回末页', sandbox.S.page + '/' + pc);
  sandbox.S.page = 1; sandbox.renderAll();
  const kpiN = (els.kpis.innerHTML.match(/<div class="k-value"[^>]*>(\d+|—)<\/div>/) || [])[1];
  ok(kpiN === String(sandbox.filtered().length), 'J8 分页不改变 KPI 分母（分母仍是全量筛选结果）', kpiN);
  // 筛选变化必须回第 1 页：真实走一遍事件委托（点「带货」chip）
  sandbox.S.form = 'all'; sandbox.S.page = 3;
  const attrs = { 'data-act': 'dset', 'data-k': 'form', 'data-v': 'promo' };
  const fakeT = { getAttribute: function (k) { return attrs[k]; } };
  (listeners.click || []).forEach(function (fn) { fn({ target: { closest: function () { return fakeT; } } }); });
  ok(sandbox.S.form === 'promo' && sandbox.S.page === 1,
     'J9 点内容形态 chip 后筛选生效并回第 1 页', 'form=' + sandbox.S.form + ' page=' + sandbox.S.page);
  sandbox.S.form = 'all'; sandbox.S.page = 1; sandbox.renderAll();
} catch (e) { ok(false, 'J1-J9 分页断言异常', String(e).slice(0, 80)); }

console.log('\nRUNTIME: ' + pass + ' PASS / ' + fail + ' FAIL');
process.exit(fail ? 1 : 0);
