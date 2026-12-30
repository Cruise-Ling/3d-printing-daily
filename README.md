# 3D打印行业每日资讯 / 3D Printing Industry Daily Briefing

> Automated daily briefing covering the global 3D printing industry.
> 自动聚合全球3D打印行业每日资讯。

🌐 **Live**: [cruise-ling.github.io/3d-printing-daily](https://cruise-ling.github.io/3d-printing-daily/)

---

## 七大分区 / Seven Sections

| 分区 Section | 色系 Color | 说明 Description |
|-------------|-----------|-----------------|
| 泛行业资讯 Industry | 🔵 Blue | 政策、市场、投融资、宏观趋势 Policy, market, investment, macro trends |
| 细分领域动态 Verticals | 🟠 Orange | 医疗、齿科、航天、建筑、新材料 Medical, dental, aerospace, construction, materials |
| 消费级赛道 Consumer | 🟢 Green | 消费级3D打印机、众筹、平台竞争 Consumer 3D printers, crowdfunding, platform competition |
| 海外资讯 Global | 🟣 Purple | 海外品牌动态、国际市场、技术突破 International brand news, global markets, breakthroughs |
| 用户口碑 Reviews | 🔷 Cyan | 横评、实测、社区讨论 Benchmarks, reviews, community discussions |
| 细分市场 Niche | 🔶 Dark Orange | 价格段、应用场景、区域市场 Price segments, use cases, regional markets |
| 场景×3D打印 Scenario | 🌊 Teal | 教育、文创、家居、食品等场景化应用 Education, creative, home, food & scenario apps |

## 数据来源 / Sources

**国内 / Domestic**: 南极熊 (nanjixiong.com), 3D打印资源库, 36氪, 搜狐, 网易, 腾讯新闻, 雪球, 财联社

**海外 / Global**: 3Dnatives, 3DPrint.com, VoxelMatters, Engineering.com, LinkedIn News

---

## 专题专栏 / Columns

| 专栏 Column | 页面 Page | 口径 Scope |
|-------------|-----------|-----------|
| K3 专栏 | [creality-k3.html](creality-k3.html) | K3 单机型用户声音 · 国内 + 海外，含评论评价与译文；情感与问题结构按**有效档**统计（泛讨论只计声量） |
| H3C 专栏 | [bambu-h3c.html](bambu-h3c.html) | 拓竹 Bambu Lab H3C 单机型用户声音 · 与 K3 同版式但**不同价位档**（16,499 起 / 国补 13,999），不跨档混算；用户声量 = 全部 − 媒体 − 官方，媒体稿与官方口径一律单列 |
| mBox 专栏 | [creality-mbox.html](creality-mbox.html) | mBox 公开声量 · 媒体 / 官方 / 渠道覆盖如实呈现，不做填充 |
| 软件专栏 | [software-columns.html](software-columns.html) | 3D 打印软件用户使用内容 · 按**用户实现路径**组织：找模型 → AI 生成 → 建模改模 → 切片 → 打印运维 → 分享变现；信源 = 官方论坛 + GitHub 缺陷单 |
| 全彩专栏 | [fullcolor-columns.html](fullcolor-columns.html) | 桌面全彩 3D 打印用户声音 · MJP / WJP 体素喷墨路线（≠ 多色 FDM），桌面 / 专业 / 工业分档；国内 + 海外；信源 = B站 / YouTube / Reddit / 什么值得买 / 国内外媒体 / 赛纳官网（官方降档不计入用户声量） |
| 光固化专栏 | [resin-line.html](resin-line.html) | 光固化产品线用户口碑 · **单页多机型**（`model` 全局筛选，不做一机型一页）· 支持国内 / 海外分列（**当前样本全部为海外，国内渠道待接入**）· 机型×问题点交叉矩阵 · 竞品被点名统计 · 主源为 Creality 官方论坛 Discourse 公开帖 + YouTube Data API；情感与问题点为 **AI 逐条语义复核**（12 类受控词表，保留人工改判通道，非需求方签字），证据与译文逐条留痕（齐全度见页面披露）；机型谱系 **59 个**（自有 33 + 口腔竞品 9 家 26）；7 个自动通道 = 官方论坛 / YouTube（含评论）/ Reddit（Arctic Shift，含 5 个口腔子版轮转）/ B站 / 什么值得买 / Google News 媒体层，另有豆包代采 5 个登录墙渠道；**媒体层 sourceType=媒体，恒不计声量**——「品牌 chip 的数字」不等于用户口碑条数；口腔设备口碑在公开网络天然稀薄（`r/dentallab` 约 3 帖/天），页面披露、禁外推；入库样本 ≠ 全量口碑 |

> 六个专栏统一归在「用户反馈」下，侧栏同源（`_nav.html`），任意两页之间可整页跳转。
> 六者各有独立采集器与口径，不做同一份数据换皮：
> `_k3_*`（K3）、`_h3c_items.json` + `_build_h3c.py`（H3C）、`_col_collect_sw.py` + `_col_stage_fix.py` + `_col_collect_github.py`（软件）、`_col_collect_mbox.py`（mBox）、`_col_collect_fc.py`（全彩）、`resin_config.json` + `_resin_collect.py` + `_resin_prelabel.py` + `_resin_daily.py` + `_resin_inject.py` + `_build_resin.py`（光固化，日更已并入工作日 10:00「专栏增量」链 Step 4.4）。
> 软件、mBox 与全彩三页由同一个壳 `_col_shell.html` + `_build_column.py` 生成（版式与 K3 同构），**源码共用、产物自包含**；
> K3 与 H3C 两页由 `_build_h3c.py` 从同一份引擎派生（单机型九分区），H3C 的全部差异集中在生成器的 CONFIG 与补丁表里。
> 全部条目统一「原文 + 机翻」双段：译文写独立字段 `titleCn` / `textCn`，原文零改动。

**两处口径约定（2026-10-20 定）**

1. **泛讨论不计情感**：提问 / 教程 / 公告类只计声量、进明细，不进情感结构与问题榜（K3 负面占比从 14.7% 修正为有效档口径）。
2. **GitHub 缺陷单不进总声量**：论坛条目是「用户声量」，GitHub issue 是「可复现缺陷单」，性质不同，单列但共用明细与结构面板 —— 混进去会把论坛可比基线打乱。

---

## 归档 / Archive

| 日期 Date | 简报 Briefing |
|-----------|--------------|
| 2026-12-30 (Wed) | [briefing_20261230.html](briefing_20261230.html) |
| 2026-12-29 (Tue) | [briefing_20261229.html](briefing_20261229.html) |
| 2026-12-28 (Mon) | [briefing_20261228.html](briefing_20261228.html) |
| 2026-12-25 (Fri) | [briefing_20261225.html](briefing_20261225.html) |
| 2026-12-24 (Thu) | [briefing_20261224.html](briefing_20261224.html) |
| 2026-12-23 (Wed) | [briefing_20261223.html](briefing_20261223.html) |
| 2026-12-22 (Tue) | [briefing_20261222.html](briefing_20261222.html) |
| 2026-12-21 (Mon) | [briefing_20261221.html](briefing_20261221.html) |
| 2026-12-18 (Fri) | [briefing_20261218.html](briefing_20261218.html) |
| 2026-12-17 (Thu) | [briefing_20261217.html](briefing_20261217.html) |
| 2026-12-16 (Wed) | [briefing_20261216.html](briefing_20261216.html) |
| 2026-12-15 (Tue) | [briefing_20261215.html](briefing_20261215.html) |
| 2026-12-14 (Mon) | [briefing_20261214.html](briefing_20261214.html) |
| 2026-12-11 (Fri) | [briefing_20261211.html](briefing_20261211.html) |
| 2026-12-10 (Thu) | [briefing_20261210.html](briefing_20261210.html) |
| 2026-12-09 (Wed) | [briefing_20261209.html](briefing_20261209.html) |
| 2026-12-08 (Tue) | [briefing_20261208.html](briefing_20261208.html) |
| 2026-12-07 (Mon) | [briefing_20261207.html](briefing_20261207.html) |
| 2026-12-04 (Fri) | [briefing_20261204.html](briefing_20261204.html) |
| 2026-12-03 (Thu) | [briefing_20261203.html](briefing_20261203.html) |
| 2026-12-02 (Wed) | [briefing_20261202.html](briefing_20261202.html) |
| 2026-12-01 (Tue) | [briefing_20261201.html](briefing_20261201.html) · 补录版 |
| 2026-11-30 (Mon) | [briefing_20261130.html](briefing_20261130.html) |
| 2026-11-27 (Fri) | [briefing_20261127.html](briefing_20261127.html) · 补录版 |
| 2026-11-26 (Thu) | [briefing_20261126.html](briefing_20261126.html) · 补录版 |
| 2026-11-25 (Wed) | [briefing_20261125.html](briefing_20261125.html) |
| 2026-11-24 (Tue) | [briefing_20261124.html](briefing_20261124.html) |
| 2026-11-23 (Mon) | [briefing_20261123.html](briefing_20261123.html) |
| 2026-11-20 (Fri) | [briefing_20261120.html](briefing_20261120.html) · 补录版 |
| 2026-11-19 (Thu) | [briefing_20261119.html](briefing_20261119.html) |
| 2026-11-18 (Wed) | [briefing_20261118.html](briefing_20261118.html) |
| 2026-11-17 (Tue) | [briefing_20261117.html](briefing_20261117.html) |
| 2026-11-16 (Mon) | [briefing_20261116.html](briefing_20261116.html) |
| 2026-11-13 (Fri) | [briefing_20261113.html](briefing_20261113.html) |
| 2026-11-12 (Thu) | [briefing_20261112.html](briefing_20261112.html) |
| 2026-11-11 (Wed) | [briefing_20261111.html](briefing_20261111.html) |
| 2026-11-10 (Tue) | [briefing_20261110.html](briefing_20261110.html) |
| 2026-11-09 (Mon) | [briefing_20261109.html](briefing_20261109.html) |
| 2026-11-06 (Fri) | [briefing_20261106.html](briefing_20261106.html) |
| 2026-11-05 (Thu) | [briefing_20261105.html](briefing_20261105.html) |
| 2026-11-04 (Wed) | [briefing_20261104.html](briefing_20261104.html) |
| 2026-11-03 (Tue) | [briefing_20261103.html](briefing_20261103.html) |
| 2026-11-02 (Mon) | [briefing_20261102.html](briefing_20261102.html) |
| 2026-10-30 (Fri) | [briefing_20261030.html](briefing_20261030.html) |
| 2026-10-29 (Thu) | [briefing_20261029.html](briefing_20261029.html) |
| 2026-10-28 (Wed) | [briefing_20261028.html](briefing_20261028.html) |
| 2026-10-27 (Tue) | [briefing_20261027.html](briefing_20261027.html) |
| 2026-10-26 (Mon) | [briefing_20261026.html](briefing_20261026.html) |
| 2026-10-23 (Fri) | [briefing_20261023.html](briefing_20261023.html) |
| 2026-10-22 (Thu) | [briefing_20261022.html](briefing_20261022.html) |
| 2026-10-21 (Wed) | [briefing_20261021.html](briefing_20261021.html) |
| 2026-10-20 (Tue) | [briefing_20261020.html](briefing_20261020.html) |
| 2026-10-19 (Mon) | [briefing_20261019.html](briefing_20261019.html) |
| 2026-10-16 (Fri) | [briefing_20261016.html](briefing_20261016.html) |
| 2026-10-15 (Thu) | [briefing_20261015.html](briefing_20261015.html) |
| 2026-10-14 (Wed) | [briefing_20261014.html](briefing_20261014.html) |
| 2026-10-13 (Tue) | [briefing_20261013.html](briefing_20261013.html) |
| 2026-10-12 (Mon) | [briefing_20261012.html](briefing_20261012.html) |
| 2026-10-09 (Fri) | [briefing_20261009.html](briefing_20261009.html) |
| 2026-10-08 (Thu) | [briefing_20261008.html](briefing_20261008.html) |
| 2026-09-30 (Wed) | [briefing_20260930.html](briefing_20260930.html) |
| 2026-09-29 (Tue) | [briefing_20260929.html](briefing_20260929.html) |
| 2026-09-28 (Mon) | [briefing_20260928.html](briefing_20260928.html) |
| 2026-09-24 (Thu) | [briefing_20260924.html](briefing_20260924.html) |
| 2026-09-23 (Wed) | [briefing_20260923.html](briefing_20260923.html) |
| 2026-09-22 (Tue) | [briefing_20260922.html](briefing_20260922.html) |
| 2026-09-21 (Mon) | [briefing_20260921.html](briefing_20260921.html) |
| 2026-09-18 (Fri) | [briefing_20260918.html](briefing_20260918.html) |
| 2026-09-17 (Thu) | [briefing_20260917.html](briefing_20260917.html) |
| 2026-09-16 (Wed) | [briefing_20260916.html](briefing_20260916.html) |
| 2026-09-15 (Tue) | [briefing_20260915.html](briefing_20260915.html) |
| 2026-09-14 (Mon) | [briefing_20260914.html](briefing_20260914.html) |
| 2026-09-11 (Fri) | [briefing_20260911.html](briefing_20260911.html) |
| 2026-09-10 (Thu) | [briefing_20260910.html](briefing_20260910.html) |
| 2026-09-09 (Wed) | [briefing_20260909.html](briefing_20260909.html) |
| 2026-09-08 (Tue) | [briefing_20260908.html](briefing_20260908.html) |
| 2026-09-07 (Mon) | [briefing_20260907.html](briefing_20260907.html) |
| 2026-09-04 (Fri) | [briefing_20260904.html](briefing_20260904.html) |
| 2026-09-03 (Thu) | [briefing_20260903.html](briefing_20260903.html) |
| 2026-09-02 (Wed) | [briefing_20260902.html](briefing_20260902.html) |
| 2026-09-01 (Tue) | [briefing_20260901.html](briefing_20260901.html) |
| 2026-08-31 (Mon) | [briefing_20260831.html](briefing_20260831.html) |
| 2026-08-28 (Fri) | [briefing_20260828.html](briefing_20260828.html) |
| 2026-08-27 (Thu) | [briefing_20260827.html](briefing_20260827.html) |
| 2026-08-26 (Wed) | [briefing_20260826.html](briefing_20260826.html) |
| 2026-08-25 (Tue) | [briefing_20260825.html](briefing_20260825.html) |
| 2026-08-24 (Mon) | [briefing_20260824.html](briefing_20260824.html) |
| 2026-08-21 (Fri) | [briefing_20260821.html](briefing_20260821.html) |
| 2026-08-20 (Thu) | [briefing_20260820.html](briefing_20260820.html) |
| 2026-08-19 (Wed) | [briefing_20260819.html](briefing_20260819.html) |
| 2026-08-18 (Tue) | [briefing_20260818.html](briefing_20260818.html) |
| 2026-08-17 (Mon) | [briefing_20260817.html](briefing_20260817.html) |
| 2026-08-14 (Fri) | [briefing_20260814.html](briefing_20260814.html) |
| 2026-08-13 (Thu) | [briefing_20260813.html](briefing_20260813.html) |
| 2026-08-12 (Wed) | [briefing_20260812.html](briefing_20260812.html) |
| 2026-08-11 (Tue) | [briefing_20260811.html](briefing_20260811.html) |
| 2026-08-10 (Mon) | [briefing_20260810.html](briefing_20260810.html) |
| 2026-08-07 (Fri) | [briefing_20260807.html](briefing_20260807.html) |
| 2026-08-06 (Thu) | [briefing_20260806.html](briefing_20260806.html) |
| 2026-08-05 (Wed) | [briefing_20260805.html](briefing_20260805.html) |
| 2026-08-04 (Tue) | [briefing_20260804.html](briefing_20260804.html) |
| 2026-08-03 (Mon) | [briefing_20260803.html](briefing_20260803.html) |
| 2026-07-31 (Fri) | [briefing_20260731.html](briefing_20260731.html) |
| 2026-07-30 (Thu) | [briefing_20260730.html](briefing_20260730.html) |
| 2026-07-29 (Wed) | [briefing_20260729.html](briefing_20260729.html) |
| 2026-07-27 (Mon) | [briefing_20260727.html](briefing_20260727.html) |
| 2026-07-24 (Fri) | [briefing_20260724.html](briefing_20260724.html) |
| 2026-07-23 (Thu) | [briefing_20260723.html](briefing_20260723.html) |
| 2026-07-22 (Wed) | [briefing_20260722.html](briefing_20260722.html) |
| 2026-07-21 (Tue) | [briefing_20260721.html](briefing_20260721.html) |
| 2026-07-20 (Mon) | [briefing_20260720.html](briefing_20260720.html) |
| 2026-07-17 (Fri) | [briefing_20260717.html](briefing_20260717.html) |
| 2026-07-15 (Wed) | [briefing_20260715.html](briefing_20260715.html) |
| 2026-07-14 (Tue) | [briefing_20260714.html](briefing_20260714.html) |
| 2026-07-13 (Mon) | [briefing_20260713.html](briefing_20260713.html) |
| 2026-07-10 (Fri) | [briefing_20260710.html](briefing_20260710.html) |
| 2026-07-09 (Thu) | [briefing_20260709.html](briefing_20260709.html) |
| 2026-07-08 (Wed) | [briefing_20260708.html](briefing_20260708.html) |
| 2026-07-07 (Tue) | [briefing_20260707.html](briefing_20260707.html) |
| 2026-07-03 (Fri) | [briefing_20260703.html](briefing_20260703.html) |
| 2026-07-02 (Thu) | [briefing_20260702.html](briefing_20260702.html) |
| 2026-07-01 (Wed) | [briefing_20260701.html](briefing_20260701.html) |
| 2026-06-30 (Tue) | [briefing_20260630.html](briefing_20260630.html) |
| 2026-06-29 (Mon) | [briefing_20260629.html](briefing_20260629.html) |
| 2026-06-26 (Fri) | [briefing_20260626.html](briefing_20260626.html) |
| 2026-06-25 (Thu) | [briefing_20260625.html](briefing_20260625.html) |
| 2026-06-24 (Wed) | [briefing_20260624.html](briefing_20260624.html) |
| 2026-06-23 (Tue) | [briefing_20260623.html](briefing_20260623.html) |
| 2026-06-22 (Mon) | [briefing_20260622.html](briefing_20260622.html) |
| 2026-06-19 (Fri) | [briefing_20260619.html](briefing_20260619.html) |
| 2026-06-18 (Thu) | [briefing_20260618.html](briefing_20260618.html) |
| 2026-06-17 (Wed) | [briefing_20260617.html](briefing_20260617.html) |
| 2026-06-16 (Tue) | [briefing_20260616.html](briefing_20260616.html) |
| 2026-06-15 (Mon) | [briefing_20260615.html](briefing_20260615.html) |
| 2026-06-12 (Fri) | [briefing_20260612.html](briefing_20260612.html) |
| 2026-06-11 (Thu) | [briefing_20260611.html](briefing_20260611.html) |
| 2026-06-10 (Wed) | [briefing_20260610.html](briefing_20260610.html) |
| 2026-06-09 (Tue) | [briefing_20260609.html](briefing_20260609.html) |
| 2026-06-08 (Mon) | [briefing_20260608.html](briefing_20260608.html) |
| 2026-06-05 (Fri) | [briefing_20260605.html](briefing_20260605.html) |
| 2026-06-04 (Thu) | [briefing_20260604.html](briefing_20260604.html) |
| 2026-06-03 (Wed) | [briefing_20260603.html](briefing_20260603.html) |
| 2026-06-02 (Tue) | [briefing_20260602.html](briefing_20260602.html) |
| 2026-06-01 (Mon) | [briefing_20260601.html](briefing_20260601.html) |
| 2026-05-29 (Fri) | [briefing_20260529.html](briefing_20260529.html) |
| 2026-05-28 (Thu) | [briefing_20260528.html](briefing_20260528.html) |
| 2026-05-27 (Wed) | [briefing_20260527.html](briefing_20260527.html) |
| 2026-05-22 (Fri) | [briefing_20260522.html](briefing_20260522.html) |
| 2026-05-21 (Thu) | [briefing_20260521.html](briefing_20260521.html) |
| 2026-05-20 (Wed) | [briefing_20260520.html](briefing_20260520.html) |
| 2026-05-19 (Tue) | [briefing_20260519.html](briefing_20260519.html) |
| 2026-05-18 (Mon) | [briefing_20260518.html](briefing_20260518.html) |
| 2026-05-17 (Sun) | [briefing_20260517.html](briefing_20260517.html) |
| 2026-05-16 (Sat) | [briefing_20260516.html](briefing_20260516.html) |
| 2026-05-15 (Fri) | [briefing_20260515.html](briefing_20260515.html) |
| 2026-05-14 (Thu) | [briefing_20260514.html](briefing_20260514.html) |
| 2026-05-13 (Wed) | [briefing_20260513.html](briefing_20260513.html) |
| 2026-05-12 (Tue) | [briefing_20260512.html](briefing_20260512.html) |
| 2026-05-11 (Mon) | [briefing_20260511.html](briefing_20260511.html) |
| 2026-05-10 (Sun) | [briefing_20260510.html](briefing_20260510.html) |
| 2026-05-09 (Sat) | [briefing_20260509.html](briefing_20260509.html) |
| 2026-05-08 (Fri) | [briefing_20260508.html](briefing_20260508.html) |
| 2026-05-07 (Thu) | [briefing_20260507.html](briefing_20260507.html) |
| 2026-05-06 (Wed) | [briefing_20260506.html](briefing_20260506.html) |
| 2026-05-05 (Tue) | [briefing_20260505.html](briefing_20260505.html) |
| 2026-05-04 (Mon) | [briefing_20260504.html](briefing_20260504.html) |
| 2026-05-03 (Sun) | [briefing_20260503.html](briefing_20260503.html) |
| 2026-05-02 (Sat) | [briefing_20260502.html](briefing_20260502.html) |
| 2026-05-01 (Fri) | [briefing_20260501.html](briefing_20260501.html) |

---

## 技术栈 / Tech Stack

- **自动化**: WorkBuddy Automation (每日 09:00 GMT+8)
- **格式**: 单页 HTML (375px mobile-first)
- **发布**: GitHub Pages
- **配色**: Deep blue gradient (`#1a237e` → `#3949ab`), seven-color section system

## License

MIT
