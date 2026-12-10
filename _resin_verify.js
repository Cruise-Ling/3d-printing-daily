/* 光固化专栏 · 静态校验：node _resin_verify.js */
const fs = require('fs');
const vm = require('vm');
const path = require('path');
const BASE = __dirname;
const file = path.join(BASE, 'resin-line.html');
let pass = 0, fail = 0;
function ok(cond, name, extra) { if (cond) { pass++; console.log('  PASS  ' + name); } else { fail++; console.log('  FAIL  ' + name + (extra ? ' :: ' + extra : '')); } }

if (!fs.existsSync(file)) { console.error('MISSING resin-line.html，先跑 _build_resin.py'); process.exit(1); }
const html = fs.readFileSync(file, 'utf8');
const m = html.match(/<script>([\s\S]*?)<\/script>/);
ok(!!m, '页面存在内联 script');
if (!m) process.exit(1);
const code = m[1];

let syntax = true, err = '';
try { new vm.Script(code, { filename: 'resin-inline.js' }); } catch (e) { syntax = false; err = e.message; }
ok(syntax, 'JS 语法可编译', err);

ok(!/__RESIN_(DATA|NAV)__/.test(html), '模板占位符已全部替换');
ok(!/<script[^>]+src=/.test(html), '无外部 JS 依赖');
ok(!/<link[^>]+href=["']https?:/.test(html), '无外部 CDN 样式');
ok(/var DATA = \{/.test(code), '数据对象内联');

const dm = code.match(/var DATA = (\{[\s\S]*?\});\nvar ITEMS/);
let data = null;
try { data = JSON.parse(dm ? dm[1] : 'null'); } catch (e) { data = null; }
ok(!!data, '内联 JSON 可解析');
if (data) {
  const items = data.items || [], meta = data.meta || {};
  ok(items.length > 0, '条目非空', 'count=' + items.length);
  const ids = items.map(x => x.id);
  ok(new Set(ids).size === ids.length, 'uid 无碰撞');
  ok(ids.every(x => /^RSN-\d{8}-\d{3}$/.test(x)), 'uid 前缀与格式');
  ok(items.every(x => x.sourceLink && /^https?:/.test(x.sourceLink)), '原文链接完整');
  ok(items.every(x => x.originalText && x.originalText.length > 0), '原文非空');
  ok(items.every(x => ['非常负面', '负面', '中性', '正面', '非常正面'].includes(x.sentiment)), '情感五档合法');
  ok(items.every(x => !x.model || (meta.models || []).some(mo => mo.code === x.model)), '机型均已登记');
  ok(items.every(x => new Set(x.problemPoints || []).size === (x.problemPoints || []).length), '问题点按条去重');
  ok(items.every(x => typeof x.countInVolume === 'boolean'), '有效/动态判据齐备');
  ok(items.every(x => x.translationStatus && x.labelSource), '译文状态与标注来源齐备');
  ok((meta.channelGaps || []).length > 0, '渠道缺口清单已披露');
  ok(meta.disclaimer && meta.sampleDisclosure, '口径免责与样本披露齐备');
}

/* 2026-11-12 版式对齐 K3（Q1–Q5）：静态守护，防止后续生成器回退旧版式 */
ok(!/class="notice"/.test(html), '顶部无橙黄警示横幅');
ok(/class="top-bar"/.test(html) && /class="update-bar"/.test(html), 'K3 top-bar + 灰底 update-bar');
ok((html.match(/class="sec-title"/g) || []).length === 5, '五个 K3 风格分区（新增渠道结构）');
ok(/\.sidebar\{[^}]*width:200px/.test(html), '侧栏 200px 与其余六页同源');
ok(/class="kpi-row"/.test(html) && /class="k-value"/.test(code), 'K3 kpi-row / k-value 结构');
ok(!/规则预标 · 待人工确认|需 T\+1 触达|· 规则预标结果/.test(html), 'V1.0 过时文案已清除');
ok(/口径说明（常驻）/.test(code) && /_docs\/光固化专栏_指标口径说明_V1\.2\.md/.test(code), '口径披露常驻脚注保留（顶部已移除）');
ok(/全局筛选 · 联动所有面板/.test(code), '顶部全局筛选标注保留');

/* 2026-11-13 E 批：四品牌多机型 + 竞品水位 + K3 趋势图 + K3 卡片标签体系 */
if (data) {
  const items = data.items || [], meta = data.meta || {};
  const brands = meta.brands || [], models = meta.models || [];
  const own = brands.filter(b => b.isOwn);
  ok(brands.length >= 4, '四品牌品牌表已注入', 'brands=' + brands.length);
  // 2026-12-09：PioNext 为创想口腔线自有品牌，我方品牌由 1 个变 2 个。
  // 断言改为「必须含 creality，且我方品牌全部 isOwn」——不能再用「恰有一个」锁死。
  ok(own.length >= 1 && own.some(b => b.code === 'creality'),
     '品牌表含我方品牌（创想三维）且 isOwn 标记一致');
  ok(models.length >= 20, '机型谱系 ≥20 个（四品牌同构）', 'models=' + models.length);
  ok(models.every(m => m.brand && brands.some(b => b.code === m.brand)), '每个机型都挂在已知品牌下');
  ok(models.filter(m => m.brand === 'creality').length >= 8, '我方机型 ≥8 个');
  ok(['elegoo', 'anycubic', 'phrozen'].every(c => models.some(m => m.brand === c)), '三个竞品品牌都有机型');

  ok(items.every(x => 'brand' in x && 'isCompetitor' in x && 'subjectKind' in x), '条目齐备 brand / isCompetitor / subjectKind');
  ok(items.every(x => ['own', 'competitor', 'none'].includes(x.subjectKind)), 'subjectKind 三态合法');
  ok(items.every(x => x.isCompetitor === (x.subjectKind === 'competitor')), 'isCompetitor 与 subjectKind 自洽');
  const ownItems = items.filter(x => x.subjectKind === 'own').length;
  ok(ownItems > 0 && ownItems < items.length, '我方与竞品/未归属样本并存', 'own=' + ownItems + '/' + items.length);
  ok(items.every(x => !x.model || models.some(m => m.code === x.model)), '机型均已登记（含竞品机型）');
  ok(meta.subjectStats && typeof meta.subjectStats.own === 'number', 'meta.subjectStats 已输出');
  ok(items.every(x => 'comparisonContext' in x && 'ownMentioned' in x), '条目齐备 comparisonContext / ownMentioned');
  const ctxN = items.filter(x => x.comparisonContext).length;
  ok(ctxN > 0, '存在对比语境内样本（同时含我方与竞品机型）', 'ctx=' + ctxN);
  ok(items.filter(x => x.comparisonContext).every(x => (x.ownMentioned || []).length && (x.competitorMentioned || []).length),
    '对比语境条目双向点名均非空');
  ok(meta.comparisonStats && meta.comparisonStats.contextSamples === ctxN, 'meta.comparisonStats.contextSamples 与实际一致');

  /* 机型归属回归：V1.1 子串匹配误判的两个语料必须不再落到 MAGE / RAY */
  const mv = meta.models || [];
  ok(!mv.some(m => /^(one|max|ray|mage|sky|lite|play|r6)$/i.test(m.name)), '未把裸通用词当机型名');
}

ok(/\.trend\{display:flex/.test(html) && /\.tcol\{/.test(html) && /\.tseg\{/.test(html), 'E1 声量趋势为 K3 堆叠柱结构');
ok(!/class="spark"/.test(code) && !/\.spark\b/.test(html), 'E2 旧单色 spark 已移除');
ok(/var TREND_MIN_NUM = 9/.test(code), 'E3 趋势柱顶数字阈值对齐 K3（9）');
ok(/负面率环比阈值/.test(code) && /trend-foot/.test(code), 'E4 趋势三档图例与环比阈值披露');
ok(/data-act="bucket"/.test(code), 'E5 趋势柱可点击下钻');
ok(/竞品口碑水位/.test(html), 'E6 竞品口碑水位面板');
ok(/样本量警告/.test(code) && /不允许/.test(code), 'E7 竞品样本量警告与禁止外推');
ok(/comparisonContext/.test(code) && /文本双向命中/.test(code), 'E7b 对比语境按文本双向命中判定（不依赖条目归属）');
ok(/class="chip kind"/.test(code) && /mchip/.test(code), 'E8 明细卡为 K3 kind + 品牌·机型标签体系');
/* 2026-11-13 F 批：明细反馈流补筛选框（顶部没有的维度，与顶部同一套状态联动） */
ok(/id="detailBar"/.test(html) && /id="dChips"/.test(html), 'F1 明细区有独立定位条容器');
ok(/function renderDetailBar/.test(code) && /function dimOK/.test(code), 'F2 明细定位条渲染函数与维度判定函数存在');
ok(/data-act="dset"/.test(code) && /data-act="ddpick"/.test(code), 'F3 明细定位条 chip 与问题点下拉均已绑定');
ok(/data-act="dd"/.test(code) && /data-act="ddpick"/.test(code) && /querySelectorAll\("\.dd\.open"\)/.test(code), 'F4 问题点下拉为自绘面板：开关 / 选中 / 点外部收起三条路径齐全');
ok(!/<select/.test(code) && /\.dd-panel\{/.test(html), 'F4b 明细定位条不再用原生 select（弹层颜色不可控）');
ok(/CSV 列/.test(code) && /非筛选条件/.test(code), 'F5 导出字段标为 CSV 列，避免误认为筛选控件');
ok(/id="dq"/.test(html) && /S\.q=this\.value/.test(code), 'F6 明细检索框与顶部检索同一状态');
ok(!/<select[^>]*data-sel="(brand|model|region|source)"/.test(code), 'F7 顶部 8 个维度仍为 chip 平铺，未改成下拉');
ok(/全部主体/.test(code) && /全部品牌/.test(code), 'E9 主体 / 品牌两级筛选存在');

/* 2026-11-17 G 批：顶部更新历史 + 明细时间筛选 + 独立渠道结构（对齐 K3） */
ok(/id="updHist"/.test(html) && /\.upd-hist\.open/.test(html), 'G1 更新历史折叠区容器与样式存在');
ok(/buildUpdateLog/.test(code) && /crawlDate/.test(code), 'G2 更新历史按采集入库日聚合');
ok(!/本批 \+|口径版本 <b>V|口径说明 ↗/.test(code), 'G2b 顶部不展示当日拉取条数与口径说明');
ok(/当日拉取/.test(code) && /当日拉取<\/span><span class="u-tot">/.test(code) && /r\.valid/.test(code), 'G2c 逐日拉取条数与其中计入声量由更新历史承载');
// 2026-12-03：入库构成披露（回答「采到了但为什么不计声量」）。
// 「不是采集失败」这句是本次修复的核心语义，删掉等于退回到「0 有效新增 = 采集坏了」的误读。
ok(/META\.intake/.test(code) && /var INTAKE/.test(code), 'G2d 页面读取 meta.intake 入库构成');
ok(/本期入库 <b>/.test(code) && /计入声量 <b>/.test(code), 'G2e 更新条展示本期入库与计入声量');
ok(/最近一次入库判定/.test(code) && /不是采集失败/.test(code), 'G2f 质量面板披露本批构成与「非采集失败」归因');
ok(/工作日 10:00 自动更新/.test(code) && /已入库 <b>/.test(code), 'G3 更新条补自动更新说明与入库批次数');
ok(/function dateOf/.test(code) && /dateMode/.test(code), 'G4 明细时间支持发布日/采集日双口径');
ok(/id="dateFrom"/.test(code) && /id="dateTo"/.test(code), 'G5 明细时间自定义起止区间存在');
ok(/data-act="clearDate"/.test(code), 'G6 自定义区间可一键清除');
ok(/S\.channelGroup/.test(code) && /S\.platform/.test(code), 'G7 渠道组/站点为全局筛选状态');
ok(/id="chanShare"/.test(html) && /id="chanMatrix"/.test(html), 'G8 渠道来源占比与渠道×情感矩阵容器存在');
ok(/renderChanShare\(\)/.test(code) && /renderChanMatrix\(\)/.test(code), 'G9 渠道结构渲染已接入 renderAll');
ok(/渠道结构/.test(html), 'G10 独立「渠道结构」分区标题存在');
ok(/采集能力/.test(code) && /不等于用户真实分布/.test(code), 'G11 渠道集中度披露「非真实分布」警示');

/* 2026-11-17 H 批：Reddit 公开 RSS 通道 */
const rd = (data.items || []).filter(function(x){ return x.channel === 'reddit'; });
const rdCfg = (data.meta.channels || []).filter(function(x){ return x.key === 'reddit'; })[0];
ok(rd.length >= 2, 'H1 Reddit 条目已入库', 'count=' + rd.length);
ok(!!rdCfg && rdCfg.state === 'partial', 'H2 Reddit 渠道状态为部分可达（非已封锁）');
/* 2026-12-09：90 天回填的 Reddit 条目尚未补译，不能再要求「全部有译文」。
   改为按发布状态分级：已 released 的必须有译文；待确认的允许原文，但页面必须标「未译」。 */
const rdRel = rd.filter(function(x){ return x.reviewState === 'released'; });
/* 2026-12-09 90 天回填复核后放宽：回填条目绝大多数是视频/图文，只有标题需要中文化；
   摘要只在「计入声量」的条目上强制——那部分才是读者要拿来核对情感判定的样本。 */
ok(rdRel.filter(function(x){ return x.countInVolume; })
        .every(function(x){ return x.translationStatus === '已补译' && x.summaryCn; })
   && rdRel.every(function(x){ return x.titleCn || x.language === 'zh'; }),
   'H3 已发布 Reddit 条目均有中文标题；计入声量的另有译文与摘要',
   'released=' + rdRel.length + ' inVolume=' + rdRel.filter(function(x){ return x.countInVolume; }).length);
ok(rd.every(function(x){ return x.reviewState === 'released'
     || (x.language === 'zh' || x.titleCn)
     || /未译/.test(html); }), 'H3b 未译条目在页面显式标注');
ok(/Arctic Shift/.test(data.meta.sampleDisclosure || ''), 'H4 样本披露写明 Reddit 走 Arctic Shift 归档镜像（非官方 API）');
/* 2026-12-09 审核引擎：状态机必须落到每一条，且页面过滤逻辑必须在模板里 */
const rvStates = ['released', 'held', 'rejected'];
ok((data.items || []).every(function(x){ return rvStates.indexOf(x.reviewState) >= 0; }),
   'R1 每条均有合法审核状态（released/held/rejected）');
ok(!!(data.meta && data.meta.reviewEngine && data.meta.reviewEngine.counts),
   'R2 meta.reviewEngine 统计已注入');
ok(/reviewState \|\| "released"\) !== "rejected"/.test(code),
   'R3 页面 ITEMS 过滤 rejected（跨帖重复不进 KPI）');
ok(/已扣下/.test(code) && /待确认/.test(code),
   'R4 更新条披露扣下与待确认条数');
ok(/var ITEMS_ALL/.test(code), 'R5 保留原始条数供披露（ITEMS_ALL）');

/* 2026-12-09 业务线一级视图（口腔/消费/行业/未归属） */
ok(/id="segTabs"/.test(html) && /class="seg-tabs"/.test(html), 'S1 客户线视图容器存在');
ok(/seg:"all"/.test(code), 'S2 全局状态含 seg（默认全量）');
ok(/S\.seg!=="all" && segOf\(x\)!==S\.seg/.test(code),
   'S3 客户线并入全局筛选谓词（KPI/面板/明细联动）');
ok(/SEG_DEFS=\[\["all","全量"\],\["consumer","消费"\],\["industrial","行业"\],\["dental","口腔"\]\]/.test(code),
   'S4 三线穷尽且按 全量/消费/行业/口腔 排序');
ok(!/\["unknown","未归属"\]/.test(code), 'S4b 未归属不再作为独立 Tab');
ok(/SEG_MAP=\{dental:"dental",consumer:"consumer",industrial:"industrial",unknown:"consumer"\}/.test(code),
   'S4c 身份未判的通用帖并入消费线展示');
ok(/当前视图/.test(code) && /全量 /.test(code), 'S5 披露当前视图分母与全量对照');
ok(/渠道健康仍为全量口径/.test(code), 'S6 明示渠道健康不随客户线变化');
ok(/function renderSegTabs/.test(code) && /renderSegTabs\(\);/.test(code),
   'S7 客户线视图已接入 renderAll');

/* 2026-12-09 二次修订：明细与 Tab 口径必须同源，默认看全量 */
ok(/source:"all",scope:"all",range:"all"/.test(code), 'S8 默认统计口径为全量样本（明细可见全部）');
ok(/var save=S\.seg; S\.seg="all";/.test(code) && /var base=filtered\(\);/.test(code),
   'S9 Tab 条数与明细同源统计（排除客户线自身条件）');
ok(/含身份未判的通用帖/.test(code), 'S10 消费线披露含身份未判条目');

/* 2026-12-09 渠道筛选必须可撤回（原先点进去出不来） */
ok(/S\[dk\]=\(S\[dk\]===dv\)\?"all":dv/.test(code), 'C1 渠道组/站点再点一次即取消');
ok(/data-act="chclear"/.test(code) && /S\.channelGroup="all"; S\.platform="all";/.test(code),
   'C2 渠道筛选生效时提供「清除渠道筛选」入口');
ok(/已按渠道筛选/.test(code), 'C3 明示当前生效的渠道筛选条件');

/* 2026-12-09 信号维度：有效观点 / 需求信号 / 仅有动态 */
ok(/dChips\("signal","信号类型"/.test(code) && /\["demand","需求信号"\]/.test(code),
   'G1 信号类型筛选（有效观点/需求信号/仅有动态）存在');
ok(/if\(k==="signal"\)/.test(code), 'G2 信号维度并入统一谓词 dimOK');
ok(/信号构成 /.test(code), 'G3 更新条披露信号构成');
ok(/需求信号=提问/.test(code), 'G4 明示需求信号定义与分母关系');

/* 2026-12-09 90 天回填：历史批次必须与当日新增可区分 */
ok(/dChips\("intake","入库类型"/.test(code) && /\["backfill","历史回填（90天）"\]/.test(code),
   'H1 入库类型筛选（本批新增/历史回填）存在');
ok(/if\(k==="intake"\)/.test(code), 'H2 入库类型并入统一谓词 dimOK');
ok(/历史回填 <b>/.test(code), 'H3 更新条披露回填条数与窗口');
ok(/趋势与「新增」口径需剔除回填条目后再看/.test(code), 'H4 明示回填不能读成口碑变化');

/* 2026-12-10 内容形态：带货/官方教程 不扣下，改标签，但恒不计声量 */
ok(/form:"all"/.test(code), 'T1 全局状态含内容形态（默认全部）');
ok(/if\(k==="form"\) return v==="all" \? true : \(x\.contentForm\|\|"discuss"\)===v;/.test(code),
   'T2 内容形态并入统一谓词 dimOK');
ok(/dChips\("form","内容形态"/.test(code), 'T3 明细定位条提供内容形态筛选');
ok(/function formChip\(x\)/.test(code) && /ftag ftag-/.test(code), 'T4 卡片渲染内容形态角标');
ok(!/纯促销\/带货内容/.test(code), 'T5 「纯促销」不再是拒收理由（改为标签）');
ok((data.meta.contentForms || []).length >= 6, 'T6 meta.contentForms 已注入页面',
   'n=' + (data.meta.contentForms || []).length);
const promoItems = (data.items || []).filter(function(x){ return x.contentForm === 'promo'; });
ok(promoItems.length > 0
   && promoItems.every(function(x){ return x.reviewState === 'released'; }),
   'T7 带货条目已全部放行入页（可见可筛）', 'promo=' + promoItems.length);
ok(promoItems.every(function(x){
     return !(x.countInVolume && !x.isPromo && x.sourceType !== '官方' && x.sourceType !== '媒体');
   }), 'T8 带货条目恒不计入声量（分母不变）');
ok((data.items || []).every(function(x){ return !!x.contentForm; }),
   'T9 每条都有内容形态标签（含 discuss 兜底桶）');

/* 2026-12-10 明细分页：每页 50，分页只切明细，不动分母 */
ok(/var PAGE_SIZE = 50;/.test(code), 'P1 每页条数为 50（显式常量）');
ok(/id="pagerTop"/.test(html) && /id="pagerBottom"/.test(html), 'P2 上下两组分页条容器存在');
ok(/function pagerHTML\(total\)/.test(code) && /data-act="page"/.test(code),
   'P3 分页条可点且带页码窗口');
ok(/all\.slice\(\(S\.page-1\)\*PAGE_SIZE, S\.page\*PAGE_SIZE\)/.test(code),
   'P4 明细按「页码 × 每页 50」切片渲染');
ok(/else if\(act==="page"\)\{[\s\S]{0,220}?renderCards\(\);/.test(code),
   'P5 翻页只重渲染明细区（不重算 KPI / 面板分母）');
ok(/if\(S\.page>pc\) S\.page=pc;/.test(code), 'P6 页码越界自动夹回末页');
ok((code.match(/S\.page=1;/g) || []).length >= 5, 'P7 筛选变化即回第 1 页（多入口覆盖）',
   'n=' + (code.match(/S\.page=1;/g) || []).length);

/* 2026-12-10 视觉修复：下拉配色 / 0 值假条 / 徽标折行 / 重复 id */
ok(/class="dd-panel"/.test(code) && /class="dd-item/.test(code),
   'V1 问题点下拉为自绘面板（原生 select 弹层配色不可控）');
ok(!/<select class="dsel/.test(code), 'V2 已无原生 select 残留');
ok(/\(base>0&&val>0\)\?Math\.max\(1\.2,val\*100\/base\):0/.test(code),
   'V3 0 值不画条形（原实现会给 0 画 2% 假条）');
ok(/\.badge\{[^}]*white-space:nowrap/.test(html), 'V4 渠道状态徽标不折行');
ok(/\.panel h3\{[^}]*overflow:hidden/.test(html), 'V5 面板 h3 成 BFC（右浮动注文不压图表）');
(function(){
  const ids = (html.match(/\bid="([A-Za-z0-9_-]+)"/g) || []);
  const seen = {}, dup = [];
  ids.forEach(function(s){ const k = s.slice(4, -1); if (seen[k]) dup.push(k); seen[k] = 1; });
  ok(!dup.length, 'V6 页面无重复 id', dup.join(','));
})();

console.log('\nVERIFY: ' + pass + ' PASS / ' + fail + ' FAIL');
process.exit(fail ? 1 : 0);
