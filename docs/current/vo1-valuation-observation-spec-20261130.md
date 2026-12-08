# Codex 开发任务：VO1 高股息与三层估值观察台

> 交付对象：在 `value-investment` 项目内工作的 Codex。
> 文档日期：2026-11-30，Asia/Shanghai。
> 任务性质：新增可运行的后端能力和前端页面；本文件是开发规格，不代表功能已经实现。
> 功能编号：`VO1`；页面名称：**高股息与估值观察台**。
> 建议入口：`/strategy/value/valuation`；API 前缀：`/api/v1/valuation-observation`。
> 复用本地服务时的目标 URL：`http://localhost:8001/strategy/value/valuation`，须实现并实际启动后才可访问。
> 核心目标：用真实数据展示高股息前 30 名股票、这些股票对应的完整行业，以及 7 个主要指数的估值趋势，让用户理解黄阳方法、看到计算依据和模块开发进度。

---

## 0. 给 Codex 的执行指令

请在现有项目内完整实现本模块，完成数据采集、算法、持久化、API、页面、真实数据运行及验收。不要只交一份计划、空页面或静态截图。

用户已授权本模块的公共数据研究与页面开发。按阶段持续推进；常规可逆实现和公共数据处理不需要再次逐项确认。遇到来源限制时，完成可推进的部分，明确记录剩余缺口，不把整个页面开发停在等待私人持仓、IPS 或 G3 输入上。

执行原则：

1. 先读取实际工作区的 `AGENTS.md`、当前阶段说明、相关源码和依赖锁文件，确认本地分支及未提交改动。保留用户已有工作，不强行切分支或回退提交。
2. 本文对仓库的核验基于 GitHub `main` 的固定提交 `ad913f8c977a3ba0eba5e2a7cc5094673b02d0bb`。它是核验基线，不是要求开发时退回的版本。实际 HEAD 有变化时，按相同架构意图适配，并在交付说明中记录差异。
3. 新功能采用独立扩展能力 `VO1`，复用现有 Web 服务、认证、图表库及数据采集能力。保留现有 11 个主链模块的 v1 契约。
4. 每阶段必须产生可打开、可操作、可验证的成果。先用少量真实对象跑通纵向链路，再按同一算法扩展到完整目标。
5. 始终保持 `action="no_order"`、`formal_eligibility=false`。本模块产出估值观察和研究线索，不生成可执行买卖指令，也不改变仓位、风控或交易系统。
6. 生产页面使用真实数据。测试夹具可以使用合成数值，但不能作为首页演示数据冒充已完成的数据覆盖。
7. 公开数据自动采集是主要路径。CSV/JSON 导入是补充能力；不要把收集全市场公开数据的工作转交给用户手工完成。
8. 报告工程完成度和数据完成度时分别列出真实数量。没有拿到的曲线不能计入“已完成曲线”。

### 0.1 一句话验收目标

用户打开现有 Web 工作台，就能按股息率看到真实 Top30，点击任何股票查看其 PE 趋势与分红依据，切换到该股票所在完整行业和主要指数，查看相同逻辑的估值图及计算口径，并知道每一步数据或开发还缺什么。

### 0.2 本期范围

| 本期必须完成 | 后续扩展，不能成为本期前置依赖 |
|---|---|
| 定义范围内的高股息排名，目标前 30 名 | 个性化组合推荐、持仓优化、自动交易 |
| 30 个入选股票的历史图和数据依据入口 | 对历史每一天重建 Top30 组合并回测收益 |
| 对应行业去重后，使用行业完整成分计算估值 | 全市场所有股票的完整八年基本面研究 |
| 7 个指数的 PE 趋势及来源说明 | 从 PE 直接预测未来收益或上涨概率 |
| 黄阳均值及标准差参考线、经验分位、利润与市值观察 | 用参数优化寻找“最佳买卖线” |
| 缓存、增量刷新、断点续跑、真实进度、缺失提示 | 新建通用任务平台、账户体系或云服务 |
| 现有工作台和架构页的明显入口 | 将 VO1 强行迁入 11 模块 v1 枚举 |

---

## 1. 已核验的项目落点

下列是本次核验到的现有结构，开发时再次核对本地版本。标为“新增”的路径是本任务建议，不是当前已存在的功能。[P1–P7]

| 区域 | 已存在的能力 | 本任务如何接入 |
|---|---|---|
| 后端 | Python，FastAPI；分为 Domain / Application / Infrastructure / Presentation | 在同一包分层新增 `valuation_observation` 能力 |
| Web 入口 | `src/value_investment_agent/presentation/web_api/app.py` 的 `create_app(...)` | 在 SPA fallback 之前注册新增路由 |
| 主链目录 | `config/value-mainline-modules-v1.json`，严格 11 个 ID | 保持其结构；VO1 使用独立配置和扩展入口 |
| 研究任务 | `application/research/transparent_task_v1.py` 等任务机制 | 复用幂等、取消、超时、原子写入等机制；增加适配批次实体的薄任务服务 |
| 前端 | Umi Max 4、React 18、Ant Design 5、ProComponents | 直接在 `web/` 内实现，不新建 Next/Vite 项目 |
| 图表 | `lightweight-charts`，核验时为 `^5.2.1` | 复用现有依赖及 HistoricalPrice 页面用法，不再引入 ECharts/Recharts |
| 路由 | `web/.umirc.ts` | 注册 `/strategy/value/valuation` |
| API 客户端 | `web/src/services/api.ts` | 复用请求、错误和本地会话处理；保留 `no_order` 校验 |
| 导航与架构页 | `Workbench.tsx`、ValueWorkbench、StrategyArchitecture | 增加入口、VO1 扩展卡及实际数据进度 |
| 本地服务 | `scripts/current/start_web_workbench.ps1`，既有 8001 入口 | 复用原服务；不另起 8000/8002，也不常驻第二套 worker |

### 1.1 不能直接当作现成功能的部分

- 现有 `CninfoDividendAdapter.fetch(symbols)` 以派息日、系统当前时间回看约 365 天，得到旧 `dps_ttm`；本任务需要的是指定交易日、按除息日、12 个日历月的独立口径。不得静默改变旧字段语义。
- `m2_market_data.py` 的年度东方财富分红字段可能包含分红预案，不能直接作为已除息现金股息率。
- 现有沪市筛选或既有候选池不是全 A 股范围。不能把已有筛选池的前 30 名命名成全市场高股息 Top30。
- 现有 `TransparentTaskService` 对 `symbol` 有六位股票代码约束，操作枚举也固定。不能给行业、指数或全市场任务塞一个假的 `000000` 股票代码。
- 现有 2026 年交易日辅助函数不能承担八年历史交易日历。
- 现有财务拼装器可能允许预测假设；历史 PE 的披露利润必须排除预测段。
- 部分现有图表页面已有 ResizeObserver、卸载清理和时间转换逻辑，应复用，但现有 `useApi` 可能在新请求期间保留旧数据，新增页必须处理实体切换时的串图风险。

---

## 2. 产品对象与默认配置

### 2.1 三层对象

| 层级 | 选取方法 | 要展示什么 |
|---|---|---|
| 个股 | 固定交易日 D 的高股息榜单前 30 名 | 排名、行业、股息率、分红事件、PE、历史参考区间、利润与市值走势 |
| 行业 | 取 Top30 对应的行业并去重 | 完整行业的 PE、成分数量、亏损覆盖、利润与市值走势；允许展开该行业内的入榜股票 |
| 指数 | 固定的 7 个指数 | 指数 PE、历史区间、数据来源、成分/权重口径及可取得的基础序列 |

**行业范围不是“入榜股票的行业子组合”。** 例如 Top30 里有 8 家银行，银行行业图应按所选行业分类的全部银行成分计算，不能把这 8 家之和称作银行行业估值。

### 2.2 高股息榜单范围

默认范围 ID：`CN_A_ORDINARY_EX_ST_DELISTING_V1`。

- 包含沪、深、北交易所普通 A 股；不包含 ETF、基金、REIT、可转债、优先股和 B/H 股证券行。
- 默认排除 ST、*ST、退市整理期证券；采用 D 日已知的风险状态，不用今天的状态改写历史排名。
- 当前排名要求同一 D 日的已验证收盘价。停牌且没有满足该口径的有效报价时，作为明确排除项记录；有待确认的行情缺口是未知，不能伪装成规则排除。
- 金融公司允许入榜。不能因为现有内在价值模型不支持银行，就从这个公共数据榜单删掉银行。
- 不额外套用现有“PE 小于 15”“盈利质量得分”“精选 114 家”等条件。
- 不要求利润为正才参加分红排名。亏损但有现金派发的公司可以出现，PE 显示不适用并保留风险标记。
- 仅对已知、合格且股息率大于 0 的证券排名；不足 30 家时展示实际数量，不补虚拟记录。
- 页面标题应写明过滤范围，例如“沪深北普通 A 股高股息前30｜剔除 ST 与退市整理”。不要用含糊的“全 A”掩盖筛选条件。

### 2.3 默认指数列表

内部实体键必须由 `entity_type + entity_id` 共同确定，不能只用六位代码。

| 显示名称 | 内部 `entity_id` | 角色 |
|---|---|---|
| 沪深300 | `CSI:000300` | 大盘核心宽基 |
| 中证500 | `CSI:000905` | 中盘宽基 |
| 中证1000 | `CSI:000852` | 小盘宽基 |
| 上证综指 | `SSE:000001` | 沪市综合观察 |
| 深证成指 | `SZSE:399001` | 深市主要指数 |
| 创业板指 | `SZSE:399006` | 创业板观察 |
| 中证红利 | `CSI:000922` | 红利比较基准，界面不要归类为宽基大盘 |

`stock/SZSE:000001` 与 `index/SSE:000001` 是不同对象。发布机构和供应商代码映射放在后端配置，不根据代码前缀临时猜测接口。

### 2.4 行业分类

默认目标是申万 2021 版一级行业：`taxonomy_id=SW2021`、`level=L1`，使用已有合法可访问来源。每条映射必须有行业 ID、名称、分类版本、来源和生效信息。

若实际来源无法提供该体系，可以启用独立命名的供应商一级行业配置，并在全页显示分类名称；不得把新浪或其他供应商当前行业名标成“申万一级”。一次快照只使用一种分类体系，不能把不同体系拼成一张行业列表。无法分类的股票仍保留榜单行，标记“行业待确认”。

对 2021 版分类之前的历史，不得把今天的映射伪装成当年官方分类。没有版本一致的历史成员资料时，按第 6 节的“当前成分回看”视图展示。

---

## 3. 黄阳的原算法：必须在算法说明页讲清楚

原始依据是用户提供全文的《指数与行业的市盈率趋势图，制作方法和分析思路》。文章的主要价值是把价格、市值和盈利放在同一条可解释链路上，并强调低估值可能来自盈利恶化。[H1]

### 3.1 个股市盈率

设日期 t 的不复权股价为 P，匹配口径的总股数为 N，滚动净利润为 E：

```text
市值 M(t) = P(t) × N(t)
滚动净利润 E_TTM(t) = 最近四个单季度利润之和
PE(t) = M(t) / E_TTM(t)
```

原文按周观察市值和 PE。TTM 代表最近四个已取得的单季度会计期间，并不是在每天都拥有一份“截至今天过去 365 天”的精确利润表。

### 3.2 行业或指数

```text
组合市值 = Σ 成分公司市值
组合滚动利润 = Σ 成分公司滚动利润
组合 PE = 组合市值 / 组合滚动利润
```

先加总分子和分母，再相除。它不是个股 PE 的算术平均。

### 3.3 八年参考线

作者取约八年的 PE 样本，计算均值和标准差：

```text
中线 = 历史 PE 均值 μ
高位参考线 = μ + σ
低位参考线 = μ - σ
```

作者倾向把区间内视为相对合理、上方视为较高、下方视为较低。八年是作者经验选择；原文没有提供参数优化、样本外检验或统一行业标准证明。

### 3.4 原文的分析逻辑

1. 同时观察市值和利润，判断估值变化主要来自价格端还是盈利端。
2. 对经营、利润较稳定的公司，历史 PE 对照更容易解释。
3. 低 PE 可能持续很久，并不等于短期上涨；如果利润继续下降，股价也可能继续下跌。
4. 大盘、行业、个股需要联动观察；最后仍应回到业务和盈利可持续性。
5. 作者首先将该图定位为风险观察工具。这一定位可以借用。

### 3.5 原文与本模块的实施差异

| 项目 | 原文做法或表述 | 本模块明确采用的做法 |
|---|---|---|
| 历史利润 | 按自然季度匹配季度业绩，并在新财报出来后回溯改算过去 | 默认使用历史日期当时已披露的版本；事后回算另立口径 |
| 正态分布 | 根据图形判断稳定企业 PE 近似正态，进一步解释涨跌可能性 | 不预设 PE 正态；均值和标准差仅作描述，不输出上涨/下跌概率 |
| 一个标准差 | 引用正态分布约 68.27% 的区间性质 | 显示本样本实际落在区间内的比例；不把理论比例当本样本结论 |
| 高低位 | 高线、低线近似解释为高估和低估 | 产品文案使用“高于/低于历史参考区间”，避免宣称内在价值已确定 |
| 权重 | 认为加权与否影响不大，趋势基本相同 | 权重、股本和成分规则会改变结果；分别标识不同算法，不保证形态相同 |
| 八年窗口 | 个人经验选择 | 默认八年，同时可选三、五、十年，明确实际覆盖范围 |
| 参数与分位 | 原文主要使用均值和标准差 | 明确采用样本标准差 `ddof=1`；经验分位为本项目新增辅助指标 |
| 买卖用途 | 文章有概率化行情解释 | 本模块只输出观察状态与研究标记，不将穿线直接转为买卖动作 |

**Codex 不需要为了复刻文章，预先开发正态分布检验器、概率预测模型或交易回测引擎。** 正态检验通过也不能单独证明未来方向可预测。当前任务是透明展示经过时间口径修正的观察数据。

---

## 4. 高股息 Top30 的精确定义

### 4.1 时间和公式

设 D 为上海时区下最近一个已经完成的 A 股交易日。盘中刷新默认仍取上一完成交易日；显式历史 D 必须由交易日历验证。

```text
现金事件窗口 = (D 往前 12 个日历月, D]
DPS_TTM_EX(D) = 窗口内符合条件的税前每股现金分红之和
DY_TTM_EX(D) = DPS_TTM_EX(D) / D 日不复权收盘价
basis_id = CN_A_GROSS_CASH_EXDATE_TTM_CURRENT_SHARE_V1
```

所有日度/周度点统一以 D 日正式收盘时点为 `point_at` 和 `information_cutoff`，使用 Asia/Shanghai。盘后采集可以取得 D 日数据，但 D 日收盘后才公开的新信息不能归入 D 日当时已知状态。未来如增加盘后研究快照，需要另立快照类型，不能覆盖收盘口径。

日历月减法必须明确月末规则，例如闰年日期不能用固定 365 天替代。榜单统一报价日、信息截止时间和股份基准；每个数值可回溯到其原始事件。

排名名固定为：**税前已除息现金股息率 TTM**。除息已经发生但支付日尚未到时，可以纳入这个指标，但不能称为投资者已经收到的钱。

### 4.2 现金事件资格

纳入条件同时满足：

- 有可以核验的实施依据，实施公告在 D 的信息截止时间之前已经公开；
- 除息日落在窗口内，且不晚于 D；
- 对应 A 股普通股份的现金派发，币种和每股基准可确定；
- 该事件最新已知状态没有取消、撤回或被另一个版本替代。

以下不能直接计入：尚未实施的年度预案、未来除息派发、只送股不派现金、年度“分红总额”与其明细重复汇总、无法确认税前/税后或每股/每十股单位的值。

### 4.3 去重、特别分红、股本变动

1. 每个派发批次是一个事件。预案、股东大会通过、实施公告是同一事件的状态版本，不能累计三次。
2. 一个年度可能有年度、中期及特别分红；不能只按报告年度去重。
3. “每 10 股派 3 元”换成每股 0.3 元。默认含普通和特别现金分红，分别保留 `regular/special/unknown` 分类及金额。
4. 特别分红参与原始现金股息率排名，但展示显著标记。分类不完整时，不提供声称完整的“剔除特别分红股息率”。
5. 历史每股派息换算到 D 日普通股股份基准。纯送转、拆并股可使用专门的股份转换因子。例如每旧股派 1 元后 1 拆 2，当前每股对应该笔现金为 0.5 元。
6. 同日现金加送转要从该事件的权益登记股份基准开始换算，不能因为发生日相同而漏掉股份转换。
7. 不得直接使用包含现金除权影响的完整前复权/后复权因子换算现金股息；否则会重复调整现金影响。
8. 增发、配股、回购和注销不是现有持有人自动按比例取得更多股份，不能把总股本所有变化都当送转因子。复杂事件不能可靠处理时，标记该股该窗口的计算缺口，保留原始事件以便补齐。

### 4.4 未知不等于零

事件状态至少分为：

| 状态 | 含义 | 能否排序 |
|---|---|---|
| `KNOWN_POSITIVE` | 窗口现金事件完整、金额可计算且大于零 | 可以 |
| `KNOWN_ZERO` | 在明确覆盖的证券与时间范围内完成检索，确认无合格事件 | 可以判定不进入正股息榜 |
| `UNKNOWN` | 查询失败、分页截断、覆盖不明、单位或股份换算不确定 | 不可按零处理 |

允许用完整分页的全市场事件台账确认某股没有事件，前提是适配器保存“查询范围完整”的证据。一次接口返回空值或一次请求报错不足以证明零分红。

### 4.5 排名和完整性

按未舍入的 `DY_TTM_EX` 降序排列，同值按标准证券 ID 升序。仅展示时转成百分数并四舍五入。

快照必须返回：

```text
universe_count                   原始普通 A 股数量
rule_excluded_count              明确规则排除数量
ranking_candidate_count          定义范围内待判定数量
price_resolved_count             行情状态已判定数量
dividend_resolved_count          分红状态已判定数量
rankable_positive_count          可排名且正股息的数量
unresolved_count                 未解决数量
excluded_by_reason               排除原因分布
ranking_scope                    VERIFIED_DEFINED_UNIVERSE / COVERED_ONLY
rank_snapshot_id                 固定本次名单的版本
```

只有定义范围内的排名输入全部可判定，才能展示该范围的 Top30。否则显示“已覆盖样本前30”，同时显示覆盖数量和未完成原因。明确规则排除与数据未知分别统计。

先拿供应商股息率前 100 名，再验证其中 30 名，不能证明本模块定义下的全范围 Top30。供应商排序可以帮助安排采集优先级，但不能替代全范围完整性判断。

### 4.6 不改变排名的风险标记

可按已取得的事实展示：特别分红占比、利润为负、利润下滑、上市不足一年、分类未知、财报时效不足、股本事件待处理。标记依据缺失时显示未知，不自动生成“分红可持续”结论。

不要把现金股息率与 `E/P` 当作两个独立现金收益直接相加；分红来自利润或资产分配，两者不是天然可加的回报来源。

---

## 5. 个股 PE 与历史可得时间

### 5.1 财报口径

基线利润使用**合并报表归属于母公司股东的净利润**，字段为 `NET_PROFIT_ATTRIBUTABLE_PARENT`，不是含少数股东损益的净利润，也不是母公司单体利润。

默认保持该基线跨对象可解释。对存在优先股、永续资本工具等的公司，标记 `ordinary_share_earnings_approximation=true`；取得可靠调整数据时，普通股股东利润作为另一条明确命名的指标，不能无说明替换基线。金融行业的 PE 曲线仍可显示，但需要盈利质量和资本结构解释，不能单凭低 PE 推导便宜。

累计财报转换为 TTM：

```text
E_TTM(y, q) = 本年截至 q 的累计归母利润
              + 上年全年归母利润
              - 上年截至 q 的累计归母利润
```

全年报告直接使用全年值。四个单季度求和与上述桥接法在同一会计口径、同一版本基础下应一致。禁止把四份累计数直接相加。

输入必须在币种、合并范围和会计口径上可比。若发生重大重组或比较期重述，保留版本和断点说明；没有可比输入就输出缺口，不强行混算。扣非净利润可以后续作为另一指标，不能替换归母基线却仍叫同一条 PE。

### 5.2 每一份报表的时间字段

必须区分：

- `report_period_end`：会计期间结束日；
- `published_at`：该版本公开披露时间；
- `available_at`：本模块允许使用该版本的首个交易时点；
- `retrieved_at`：本系统实际取得时间；
- `revision_id`：原始或更正版本；
- `pit_status`：历史可得性证据状态。

对于只知道公告日期、不知道时分秒的记录，采用保守规则：下一交易日开始可用；有可靠盘前/盘中时间戳时按已记录规则处理。日期与时间统一使用 Asia/Shanghai；不能用报告期末代替公告时间。

```text
在历史时点 t：
1. 只选 available_at <= t 的已披露实际报表版本；
2. 同一报告期选当时最新版本，而不是今天数据库里的最终版本；
3. 从已知且可比的财务期间构造 TTM；
4. 用 t 日股价、t 日股份和该 TTM 计算 PE。
```

更正公告公布后只影响其可得时点之后的生产历史状态；已归档的“当时已知”输入不能被今天的更正值覆盖。可以另外保留事后修订视图。

### 5.3 股价、股本与 A/H 公司

基线资本口径：`A_PRICE_ISSUER_TOTAL_COMMON_SHARES`。

```text
M_A_implied(t) = A 股不复权收盘价(t) × 发行人全部普通股总股数(t)
PE(t) = M_A_implied(t) / 归母利润_TTM_asof(t)
```

对 A/H 公司，它表示按 A 股价格推算的发行人普通股总市值，并不等于 A/H 两地实际市值之和。页面用“按 A 股价格计的总市值”说明。

禁止：A 股部分市值除以整个发行人利润；流通市值除以全部利润；复权股价乘今天总股本回填八年历史。若供应商只能提供不同口径的市值，必须另建 `capital_basis`，不可混入该基线。

历史股份必须有生效日期。送转、拆并股、增发、回购注销分别记录；这与股息率中“同一持有人股份转换”是两个不同问题，不能共用未经区分的总股本倍率。

### 5.4 异常和缺失

| 情况 | PE 输出 | 页面行为 |
|---|---|---|
| 归母利润大于 0，分子有效 | 计算正 PE | 正常显示 |
| 归母利润小于等于 0 | `null`，`NON_POSITIVE_EARNINGS` | 不按负 PE 排名或解释低估 |
| 价格、历史股本、利润任一缺失 | `null`，具体 reason_code | 断线和缺口说明 |
| 利润极小导致 PE 很大 | 保留原始数值、标记极端值 | 不默默删值、缩尾后重算参考线 |
| 披露期之间利润无变化 | 沿用上一次合法的 TTM | 这是财报频率造成的阶梯，不是数据插值 |
| 价格或 PE 历史断点 | 保留缺口 | 不按零、线性插值或随意前向填充 |

图表为可读性提供缩放或隐藏极端值时，只改变显示范围；统计量仍说明其原始样本，不暗中改算法。

---

## 6. 行业和指数的聚合方法

### 6.1 原算法主系列：包含亏损的整体法

本模块自算主系列固定为：`HY_AGGREGATE_NET_V1`。

```text
S(t) = 该日期按指定成分规则得到的完整集合
M_group(t) = Σ M_i(t), i 属于 S(t)
E_group(t) = Σ E_i(t), i 属于 S(t)，保留负利润
PE_group(t) = M_group(t) / E_group(t)，仅在 E_group(t) > 0 时有效
```

这最直接对应文章“市值相加、利润相加”的算法。组内公司使用相同资本和利润口径；组内亏损公司市值与亏损一并保留。

可同时提供 `HY_AGGREGATE_POSITIVE_ONLY_V1` 对照：只在 `E_i>0` 的集合上同时汇总分子和分母。两条线名称、集合和统计各自独立。不能保留亏损公司市值，却只从分母删除亏损后继续称为整体法。

示例仅用于测试：两家公司市值各 100，利润 10 和 -5，则整体法 `200/5=40`；盈利样本法 `100/10=10`。未命名的 `200/10=20` 不属于上述任一方法。

### 6.2 完整成分与覆盖率

每个日期至少输出：成分总数、价格/股本覆盖数、利润覆盖数、盈利数、亏损数、未知数，以及在可计算条件下的市值覆盖比例。

- **完整行业/完整自算指数**要求参与集合的必需输入全部可判定。缺失利润不能按 0 加入。
- 可以额外画“已覆盖成分样本”，但其 `membership_basis`、标题和分母集合必须与完整行业区分；不得拿其参考线代表完整行业。
- “时间序列有效周占比”与“成分覆盖率”是不同指标。第 7 节的时间覆盖阈值不能被用来允许漏掉 20% 行业公司后仍称完整行业。
- 市值覆盖率分母本身无法取得时返回 null，不用已知子集当作完整分母计算 100%。

### 6.3 成分时间模式

| `membership_basis` | 使用方法 | 展示限制 |
|---|---|---|
| `HISTORICAL_EFFECTIVE_MEMBERS` | 使用历史生效区间里的当时成分 | 可以称“历史行业/指数成分口径” |
| `CURRENT_MEMBERS_BACKCAST` | 固定快照 D 的成员，回看其历史数据 | 显示“按当前成分回看”；不声称还原历史可投资集合 |
| `CURRENT_CLASSIFICATION_LISTED_ASOF_BACKCAST` | 固定 D 日行业分类，每个 t 只取其中当时已经上市的公司 | 显示“按当前行业分类回看当时已上市公司”；不称为当年官方行业集合 |
| `PROVIDER_DEFINED` | 使用供应商已发布估值及其规则 | 显示供应商方法；不假设是本项目整体法 |

成分覆盖是另一维度：`coverage_basis=COMPLETE / COVERED_SUBSET / UNKNOWN`。部分样本仍保留它原有的历史/当前成员规则；每个日期记录应有集合与实际参与集合，不能用“子集”抹掉时间规则。

历史成分记录至少有 `valid_from` 和 `valid_to`，边界统一为左闭右开；来源若使用其他边界，在适配层转换并测试。必须包含历史调出/退市成员，不能只取当前成分做历史行业。

当前成分回看遇到某公司尚未上市或缺少当时数据时，完整固定篮子序列在该日没有完整值；若另算“当时已上市子集”，必须再独立命名，不能让成员数量无说明地改变。

为避免一个新上市成员使整个行业早期全部空白，在缺少历史行业成员数据时，明确允许实现 `CURRENT_CLASSIFICATION_LISTED_ASOF_BACKCAST` 作为可用的独立降级视图：每期应有集合是当前分类中当时已上市的公司，仍要求该应有集合输入完整。显示每期成员数和变化，并说明当前分类及幸存者偏差。这里的 COMPLETE 仅指该回看规则的集合完整，不等于完整还原历史行业，也不能认定为全流程历史 PIT。

### 6.4 指数官方值、供应商值与自算值

三者是不同系列：

1. 指数发布机构直接提供的估值：保存其具体方法和版本，优先作为官方对照；
2. 第三方提供的历史估值：标记 `PROVIDER_REPORTED`，不能改名为官方；
3. 本模块按成分和财报计算的整体法：保存分子、分母、历史成员和算法版本。

自算结果与官方结果不一致不必自动视为错误，先比较权重、亏损剔除、股本口径、盈利口径和调样日期。对未知方法差异给出说明，不为了数值相同随意调参。

指数点位不能代替指数 PE。只取得 PE 而没有可核验市值和利润的来源，可以展示 PE 图；市值/利润子图显示具体不可得原因，不用 `指数点位 ÷ PE` 冒充公司利润。

### 6.5 必须分别保存的口径维度

不要用一个 `is_pit=true` 覆盖所有事实，至少分别保存：

```text
earnings_time_basis = ASOF_DISCLOSED / ECONOMIC_PERIOD_EX_POST / PROVIDER_REPORTED
membership_basis   = HISTORICAL_EFFECTIVE_MEMBERS / CURRENT_MEMBERS_BACKCAST / ...
capital_basis      = A_PRICE_ISSUER_TOTAL_COMMON_SHARES / PROVIDER_DEFINED / ...
coverage_basis     = COMPLETE / COVERED_SUBSET / UNKNOWN
earnings_measure   = TTM / LAST_FISCAL_YEAR / FORWARD / UNKNOWN
```

财报当时可得，不意味着当前行业成员在历史上也可得；有历史日期的供应商 PE 也不意味着财报版本和成员都已通过 PIT 核验。

盈利期间口径也不能省略。只有方法已明确时才标为 TTM；未知时显示“供应商 PE，盈利期间口径未确认”。静态、TTM、预测 PE 不拼接、不共用参考线。本期自算默认 TTM，其他来源只作为明确命名的独立对照；`FORWARD` 系列不混入默认历史风险观察。

---

## 7. 趋势图、参考线和经验分位

### 7.1 默认图表设置

| 设置 | 默认值 | 说明 |
|---|---|---|
| 显示/统计窗口 | 8 年 | 可选 3 / 5 / 8 / 10 年 |
| 频率 | 周 | 每个自然周选择该周最后一个已完成交易日；当前未结束周使用 D，并标记临时周末点 |
| 财报时间口径 | `ASOF_DISCLOSED` | 缺乏证据时另列供应商序列，不能假装验证通过 |
| 参考线模式 | `CURRENT_WINDOW_FIXED` | 忠实保留作者当前窗口的水平参考线外观 |
| 标准差 | 样本标准差，`ddof=1` | 原文未说明其软件具体参数，这是项目明确选择 |
| 经验分位 | 中位秩经验分位 | 本项目新增的描述性辅助指标 |
| 统计最低样本 | 104 个有效正 PE 周且其占预期周数不低于 80% | 工程显示门槛，可配置；不是统计显著性或行业标准 |

预期周数从该对象合法存在且口径可比较的期间计算，并单独记录实际跨度。上市较晚导致不足八年与上市后数据缺失分开说明。即使满足 104 周，只有三年数据也必须显示“实际三年”，不能显示“八年完整”。

分别保存 `requested_window`、`effective_statistics_window` 和 `data_coverage`。预期周数由已声明的统计窗口、交易日历及对象合法存在区间确定，不能按第一条取得的数据自动缩短。某公司本来存在八年、但只拿到后三年数据时，八年统计仍存在前五年缺口；可以让用户切换到三年，或明确选择“按实际短窗口统计”，并同步修改图例和元数据，不能继续写八年参考。

“数据已取得周数”与“有效正 PE 周数”分开：利润为负时数据可能完整，但 PE 不适用；不能把这种情况全称为采集缺失。分位和参考线仅描述有效正 PE 样本，须显示该条件和样本比例。

不足参考线门槛时仍显示已取得的原始 PE 曲线；隐藏不可靠的参考区间和高低状态，并显示具体缺口。只有一个真实点时是快照，不计为趋势曲线完成。

### 7.2 当前窗口固定线：复现作者的观察方式

对当前 D 的窗口内有效正 PE 样本 `x1...xn`：

```text
μ = sum(x) / n
s = sqrt(sum((x - μ)^2) / (n - 1))
upper = μ + s
lower = μ - s
```

在整张当前图上画三条水平参考线，并固定显示：**“当前窗口回看参考线；不表示历史当时已知的信号。”**

它适合说明今天的 PE 在所选历史样本中的位置。因为整窗均值会用到较早时点之后的数据，不能用历史碰线图证明当年能够提前预测行情。

### 7.3 滚动历史参考线：另一个明确开关

`ROLLING_ASOF` 模式在每个历史 t 上使用 `[t-W, t)` 的有效样本计算参考线，不使用 t 之后的数据。此模式下均值和上下线均是随时间变化的曲线，不是三条水平线。

- 只有输入利润和成员也满足所需历史可得口径时，才显示“当时可得历史参考”。供应商序列上只能显示“按该已提供序列滚动计算”，不能宣称全部 PIT 已验证。
- 为图中最早日期也计算完整八年滚动线，可能需要更早八年的数据。本期不强行要求所有对象有十六年历史；历史不足时前段参考线留空或明确为短窗口，禁止倒灌未来样本。
- 窗口、参考线模式、利润时间口径和系列 ID 分别选择；不能把一次切换同时悄悄改变多个方法。

### 7.4 状态和经验分位

```text
BELOW_REFERENCE：当前 PE < lower，且 lower > 0、参考线有效
WITHIN_REFERENCE：当前 PE 位于有效参考区间内
ABOVE_REFERENCE：当前 PE > upper
NOT_APPLICABLE：PE 非正、缺失、参考线不足或标准差退化

percentile_midrank(x) = (count(sample < x) + 0.5 × count(sample == x)) / n
```

经验分位范围为 0–1，前端显示百分数。它解释为“在所选历史样本中的位置”，不是上涨概率。全部相同的样本中位秩为 50%；标准差为 0 时不输出具有判断意义的高低区间。

若 `lower<=0`，保留计算结果并标记低参考线对正 PE 没有可用界限；不把负线强行改成 0 后继续叫原算法。此时低位判断关闭，其他统计按其有效性显示。

另输出实际样本中落在 `[μ-s, μ+s]` 的比例 `observed_band_coverage`。不要固定写 68.27%，也不要输出“有 68% 概率上涨”等文案。

### 7.5 利润与市值图

优先同时提供两种视图：

1. 原值及单位：市值、TTM 归母利润；鼠标悬停可查看精确值；
2. 同基期归一化：选择两者都有合法正值的同一日期作为 100，比较变化方向。

```text
M_index(t) = M(t) / M(base) × 100
E_index(t) = E(t) / E(base) × 100
```

基准日期在页面可见。利润跨零或基准利润不正时，不强行画误导性的归一化线；回到分别显示原值与缺口说明。行业/指数调样、公司重组等会改变分子分母范围，必须给断点提示。

可以解释“市值增长快于利润导致估值扩张”，但不能仅凭图形归因于某类资金护盘、政策动机或必然回调。

---

## 8. 数据来源、能力预检与降级

以下来自实际项目和一手接口文档核验，不代表已经在用户机器上跑通，也不承诺免费来源一定覆盖八年全部 PIT 数据。[D1–D7]

### 8.1 适配器选择顺序

1. 优先复用项目已经可用、口径合格的公开接口及已缓存原始证据。
2. 官方证券名单、财报和实施公告用于身份及关键事件核验；批量结构化数据可来自已有合法可访问适配器。
3. 对已有授权的 Tushare 等数据源可以直接复用权限；不能自动购买、升级套餐或把新增付费授权设为整个模块的必需前提。
4. 单一来源缺失时，尝试已允许的其他来源；保留来源边界。不要跨来源无标记拼成一条“统一官方”序列。
5. 确实无法自动取得的历史片段，允许标准 CSV/JSON 导入；这一能力不能替代当前公开数据的自动采集实现。

### 8.2 重要接口事实

| 来源 | 核验到的事实 | 对开发的约束 |
|---|---|---|
| AKShare 中证估值接口 | 新文档使用 `index_value_csindex`；旧名为 `stock_zh_index_value_csindex`；接口说明仅返回近期数据 | 运行时检测实际版本和可调用名称；不能把该接口写成八年数据来源 |
| 同一接口的 PE1/PE2 | 文档分别为总股本、计算用股本口径 | 不能解释成静态 PE / TTM PE；保留原生定义 |
| AKShare 指数成分接口 | 当前成分与历史样本接口能力不同 | 不从“返回一张成分表”推断掌握全部历史调样 |
| 项目现有巨潮分红封装 | 当前按支付日统计旧 `dps_ttm` | 新增除息日口径适配，旧使用方保持语义 |
| 东方财富年度分红快照 | 可包含报告年度预案 | 只能作候选/核对，不能直接充当主榜分红台账 |
| Tushare `dividend` | `cash_div_tax` 是税前，`cash_div` 是税后；有除息、支付、实施等字段；有权限和返回量限制 | 明确税前映射，拆分查询并检查截断，保留事件版本 |
| Tushare `daily_basic` | `dv_ttm` 有其自己的分红期间定义；股本为万股、市值为万元 | 不用它直接替换本模块事件算法；统一单位后才能计算 |
| Tushare `index_dailybasic` | 文档标注 Tushare 社区计算，指数支持情况要逐个核验 | 不是指数公司官方估值；逐指数检查实际可用日期 |
| Tushare `index_member_all` | 有入选/调出日期，默认可能仅取当前记录 | 取历史时需包含旧记录并检查分页，不用当前列表回填 |
| Tushare `income` | 有公告、实际公告、报告类型、更新字段 | 分清累计/单季/合并/母公司/更正；这些字段本身不保证完整历史版本档案 |

AKShare 在 2026-11 的文档更新不能成为升级整个项目的理由。先读取本机安装版本、锁文件和函数签名，做兼容封装及少量真实请求；不要抄最新教程后盲目升级依赖。[D1–D2]

### 8.3 必须产生的能力预检报告

每个候选来源记录：

```text
provider_id, installed_version, interface_name, auth_state,
fields_verified, units_verified, date_range_observed,
pagination_verified, event_coverage_scope,
earnings_time_basis_supported, membership_basis_supported,
pit_evidence_status, probe_at, failure_reason
```

预检范围应包括：普通工业股、含特别或多次分红的股票、金融或 A/H 公司、一个完整行业、7 个指数各自的可用性。少量代表样本足以验证适配器契约；不要先全市场重复试错。

### 8.4 允许的降级与禁止的降级

| 情况 | 允许行为 | 不允许行为 |
|---|---|---|
| 只有三年真实 PE | 展示实际三年，标 `SHORT_HISTORY` | 补假数据凑八年 |
| 有供应商 PE，无完整财报版本 | 显示供应商方法与可得性未验证标记 | 标成已验证 `ASOF_DISCLOSED` |
| 无历史行业成员 | 提供“当前成分回看”或“按当前分类回看当时已上市公司”的独立视图 | 命名为真实历史行业指数 |
| 仅部分股票分红已核验 | 展示已覆盖样本前30及缺口 | 称全范围 Top30 |
| 某指数只有点位，无 PE | 保留卡片，说明缺失 PE | 把点位当估值画线 |
| 上游暂时失败 | 展示旧成功数据和失败时间，继续其他来源/对象 | 用失败空数据覆盖旧快照 |
| 无原始市值/利润 | PE 图可用；子图说明不可得 | 反推一套无来源的财务数值 |

---

## 9. 数据合同与持久化

### 9.1 统一约定

- 金额内部统一人民币元，股份统一股，每股分红为元/股；原始单位与换算因子同时保留。
- 财务数值及比率在计算层使用 Decimal 或同等级精度方案，不以展示时四舍五入的值再次计算。
- API 金额、比率、PE 使用十进制字符串或 null。`"0.075"` 表示 7.5%，不是 0.075%；前端仅在图表坐标和格式化时转 Number。
- 日期 `YYYY-MM-DD`，时间戳使用含 `+08:00` 的 ISO 8601。交易日期按上海业务日期处理，不能被浏览器 UTC 转换偏移一天。
- 所有领域记录有 `schema_version`、`method_version`、`source_refs`；证据文件保存来源 URL/接口请求摘要、抓取时间及内容哈希。不把 token、cookie 等凭据保存到结果或日志。
- `null` 必须配 `reason_code`。未知、非适用、尚未采集和真正的 0 分别表达。
- 来源值、标准化值、聚合值分层保存，禁止对原始文件原地覆盖。

### 9.2 核心记录

| 记录 | 必需字段，除通用字段外 |
|---|---|
| `SecurityIdentity` | `entity_type=stock, entity_id, issuer_id, exchange, symbol, name, share_class, listing_date, delisting_date, risk_status_asof` |
| `DividendEvent` | `event_id, event_version, issuer_id, share_class, fiscal_period, payment_batch_id, status, gross_cash_per_share, currency, entitlement_basis_date, announcement_at, implementation_announcement_at, record_date, ex_date, pay_date, distribution_kind` |
| `ShareEvent` | `event_id, effective_at, event_kind, holder_share_conversion_factor, issuer_common_shares_after, applicability`；两个股本字段不能互相代替 |
| `FinancialVersion` | `issuer_id, report_period_end, period_type, statement_scope, earnings_basis, amount, currency, published_at, available_at, retrieved_at, revision_id, pit_status` |
| `MembershipInterval` | `group_id, member_entity_id, taxonomy_id, taxonomy_version, valid_from, valid_to, membership_basis, source_refs` |
| `QuoteObservation` | `entity_id, trade_date, close_unadjusted, quote_verified, trading_status, observed_at, source_refs` |
| `RankRow` | `rank, stock_id, name, industry_id, close, dps_ttm_ex, dividend_yield, ordinary_dps, special_dps, unclassified_dps, flags, dividend_event_ids, chart_readiness, default_series_id, latest_pe, earnings_measure, percentile_midrank, valuation_status, sparkline_points, summary_window_years, summary_band_mode` |
| `ValuationPoint` | `date, market_cap, earnings_ttm, pe, reason_code, constituent_counts, data_coverage, input_version_refs, point_evidence_id` |
| `SeriesDescriptor` | `series_id, entity_type, entity_id, method_id, earnings_basis, earnings_measure, earnings_time_basis, membership_basis, coverage_basis, capital_basis, provider_id, frequency, actual_start, actual_end` |
| `BandPoint` | `date, mean, stddev, lower, upper, percentile_midrank, valid_n, expected_n, span_start, span_end, observed_band_coverage, status` |
| `SnapshotManifest` | `snapshot_id, rank_snapshot_id, as_of_trade_date, information_cutoff, created_at, universe_scope, taxonomy, method_versions, source_capabilities, coverage, entity_manifest, action=no_order` |

分位计算遇到舍入后的相等值不能伪造并列；使用规范化未舍入值比较。供应商原始精度有限时保留其精度声明。

### 9.3 可得性标记

`pit_status` 至少区分：`VERIFIED_SOURCE_VERSIONS`、`DECLARED_BY_PROVIDER`、`UNVERIFIED`、`NOT_APPLICABLE`。

今天取得的历史原始公告，只要版本、公开时间和内容可核验，可以用于重建历史可得性；不要求 `retrieved_at<=历史日期`。相反，今天取得的“最终更正财报”不能因带一个旧报告期就冒充当年已知版本。

### 9.4 存储建议

复用项目已有持久化/原子写入工具；以下为新增能力建议目录，不要求引入新的数据库：

```text
runtime/valuation-observation-v1/
  current.json
  latest-attempt.json
  tasks/<task_id>/task.json
  tasks/<task_id>/checkpoints.json
  runs/<run_id>/manifest.json
  runs/<run_id>/ranking.json
  runs/<run_id>/industries.json
  runs/<run_id>/indices.json
  runs/<run_id>/series/<safe_series_key>.json
  runs/<run_id>/evidence/<evidence_id>.json
  runs/<run_id>/validation.json
  raw/<provider>/<partition>/<content_id>.json
  cache/<method_version>/<input_fingerprint>.json
```

路径文件名使用服务端安全键，不把用户传入的实体名直接拼成文件路径。可沿用项目现成数据库或文件仓库，但保持以下行为：

- 每次发布的快照不可变；新的数据形成新版本。
- 验证通过后用项目已有原子替换方式更新 `current.json`。
- 最新一次任务状态写 `latest-attempt.json`；一次失败不能抹掉上一个可用快照。
- 首次只有部分真实数据时可以发布明确标为 `PARTIAL` 的快照。后续不能用覆盖更差且无解释的数据静默替换旧快照。
- 新旧对象数据允许复用缓存，但必须满足快照的报价日、方法和来源一致性要求。若只能使用旧日期，卡片单独标其日期，不能混成同日榜单。
- 历史名次不是本期交付目标。`rank_snapshot_id` 表示当前名单固定；给这 30 家画历史图不等于历史 Top30 组合回测。

**阶段发布合同：** `RANK_PUBLISH` 完成后先发布一个含真实榜单、各实体 PENDING 状态的不可变 PARTIAL 快照；至少在首批曲线完成后再发布一个新快照。其后按合理批次发布进展，保持同一 `rank_snapshot_id`，更新任务的 `latest_published_snapshot_id`。每次阶段发布也要通过对应合同检查，最后的 `VALIDATE_PUBLISH` 才进行完整目标验收。旧 snapshot 中的 series 文件不得原地补写；新快照可以引用已存在的不可变数据文件。

这样用户可以先看榜单，再看逐批出现的真实图表，而无需等全部历史采集完成。页面读取固定 snapshot，发现新快照后整套切换，避免半旧半新。

**并发发布规则：** 所有 current 指针更新持有短时发布锁，并校验预期发布代次。补齐任务可以保存新快照，但只有其 `rank_snapshot_id` 仍对应当前排名时，才可推进 `current.json`；旧排名被替换后，旧任务晚完成不能把当前页面回退到旧名单。`latest-attempt.json` 按任务创建序列识别最新尝试，旧任务的晚到状态不能覆盖更新的任务身份。

### 9.5 分层缓存和失效

缓存键至少包含实体、数据截止时间、财务版本、股份版本、成员版本、来源、算法版本、窗口和参考线模式。不要只用股票代码作为唯一缓存键。

更新报价只重算受影响的当前市值与统计；更新财报从其可得时点之后重算；更新分红事件只重算涉及的 TTM 窗口；历史修订分别重建相应时间模式。缓存命中和重新获取数量进入任务进度。

---

## 10. 构建流程、任务与增量刷新

### 10.1 主流程图

```mermaid
flowchart TD
  A["确定交易日与数据能力"] --> B["取得沪深北证券范围"]
  B --> C["价格、分红与股份事件标准化"]
  C --> D{"排名输入完整？"}
  D -->|是| E["固定该范围 Top30"]
  D -->|否| F["固定已覆盖样本榜单并记录缺口"]
  E --> G["解析对应行业与七个指数"]
  F --> G
  G --> H["取得股票及完整行业所需历史"]
  H --> I["计算 PE、参考线与分位"]
  I --> J{"合同与数据检查通过？"}
  J -->|是| K["发布有明确完整度的快照"]
  J -->|否| L["保留旧快照并显示失败原因"]
  K --> M["页面按股票、行业、指数查看"]
```

### 10.2 分两个采集层次

**第一层：当前排名所需的全范围数据。** 获取证券身份、统一日期价格、过去十二个日历月涉及的现金与股份事件。可用批量接口时优先批量，不为每个字段逐只重复请求。

**第二层：历史图表所需数据。** 对固定 Top30、对应行业完整成员的历史并集，以及需要自算的指数成员按能力补齐历史。行业成员并集可能有数百至数千家公司，不能把工作量按 30 家估计。指数有合格现成估值序列时优先复用，不为了凑自算形式重复拉取全部公司。

两层独立缓存。最新榜单可以先显示真实结果，历史图按对象逐步补齐。用户看到的是具体覆盖变化，不是一个长时间不变的“加载中”。

### 10.3 任务步骤

| step_id | 步骤 | 完成证据 |
|---|---|---|
| `CAPABILITY_PROBE` | 来源和字段预检 | 接口能力报告，逐指数结果 |
| `UNIVERSE_RESOLVE` | 证券范围及过滤 | 原始数量、过滤原因、未知项 |
| `RANK_INPUTS` | 同日价格及分红台账 | 报价/事件覆盖数、去重检查 |
| `RANK_PUBLISH` | 计算并固定名单 | 排名快照 ID、口径、完整性 |
| `GROUP_RESOLVE` | 行业映射与完整成分 | 涉及行业数、成员总数、历史模式 |
| `HISTORY_FETCH` | 历史价格/财报/成员或估值 | 按对象的已取、待取、失败数量 |
| `SERIES_BUILD` | PE、分位和图表序列 | 每个对象的计算与缺口结果 |
| `VALIDATE_PUBLISH` | 验证并发布快照 | 通过项、失败项、发布版本 |

进度字段：`planned_count, success_count, failed_count, skipped_count, pending_count, cache_hit_count, current_entity, last_heartbeat, failure_reasons`。计划数量未知时用“正在发现对象”，不能捏造 80% 或预计完成时间。

### 10.4 状态、幂等与恢复

任务状态沿用项目可解释状态词：`QUEUED / RUNNING / SUCCESS / PARTIAL / BLOCKED / FAILED / CANCELLED`。

- `SUCCESS`：该次计划工作完成，目标数据达到该次明示范围要求。
- `PARTIAL`：有可用成果，同时仍有对象或完整性缺口。
- `BLOCKED`：明确外部条件导致无法继续该范围，例如已有来源权限不满足；其他独立对象仍可继续。
- `FAILED`：计算、合同或运行发生错误，需保留错误和检查点。
- `CANCELLED`：用户取消后停止新请求，保存已完成结果；不抹除缓存。

同一 `request_key` 和相同请求体返回同一个任务；相同键但不同请求体返回 409，不静默改变旧任务。并发对同一构建范围加锁或合并请求，不重建另一个任务平台。

重试只处理可恢复失败；继续从检查点接续。重启服务后任务不能永远显示 RUNNING，应根据已有任务机制恢复或转成可继续状态。GET 不承担恢复写入。

**实际执行器：** 首版在 POST 持久化任务后，沿用现有服务内执行方式，通过 FastAPI `BackgroundTasks` 调用新增 VO1 Application runner；retry/resume 经同一调度入口。同步阻塞采集不要放进事件循环，按 FastAPI 支持的同步后台执行方式运行。runner 使用已有文件锁模式保证单任务只有一个执行者，分批保存检查点，受可配置的单次运行时间与请求预算约束。

启动时检查遗留 RUNNING 任务；确认原执行者已经中断后，持久化为可恢复状态，允许继续。此恢复发生在服务启动生命周期或显式任务操作中，不由 GET 发起。不要仅写 QUEUED 状态却没有 runner，也不要求引入 Redis、Celery 或第二套常驻 worker。

### 10.5 请求预算

默认应用侧保护值可设：每来源并发 2、请求速率不高于每秒 1 次、单批 300 个外部请求、每日 1000 次，均为**可配置的开发默认值，不是供应商承诺额度**。已有供应商约束更严格时取更严格值。

一个批次完成且仍有当日预算时，任务可自动继续下一批，不要求用户每 300 次确认一次。达到当日预算时保存检查点并显示需要等待的条件；恢复继续任务，而不是重新全量抓取。首次全范围历史建设可能需要多个批次，不得把一次小批完成声称为全模块完成。

网络/临时 5xx 进行少量退避重试；429 按来源反馈暂停，鉴权失败或验证码不能靠换请求头、账户或高频重试绕过。为每次请求设置超时，单一来源失败隔离到该来源或对象。

### 10.6 刷新触发

- 页面 GET 只读取已发布结果和任务状态，不自动触发全市场采集。
- “更新全部”启动当前交易日完整计划；“补齐缺失”沿用已有排名快照和 D，继续未完成对象。
- 切换股票、行业、窗口和图表模式只读取已有结果；不为每次点击产生公网采集任务。
- 后端可在构建时预计算 3/5/8/10 年和两种参考线的衍生结果；也可在 GET 中对已有本地数据做有界只读计算，但不写缓存、不访问公网。
- 自动定时刷新不是本期必要条件。若复用已有调度器，关闭时页面和手动刷新仍完整可用。

---

## 11. API 合同

以下接口为**待新增**设计，不能在交付说明中当作已存在。沿用 FastAPI、项目统一响应和本地认证风格。若本地代码已有更合适的等价路由，可调整具体名字，但保持本文的行为与字段，并同步前端。

### 11.1 端点列表

| 方法与路径，统一前缀 `/api/v1/valuation-observation` | 用途 |
|---|---|
| `GET /catalog` | 支持的实体、指数、方法、窗口、行业体系与能力，不采集 |
| `GET /overview` | 当前快照、数据覆盖、最新任务、工程里程碑状态 |
| `GET /ranking?snapshot_id=...` | 固定快照的 Top30、过滤和完整性 |
| `GET /industries?snapshot_id=...` | 对应行业、完整成员数量、入榜成员数量和曲线状态 |
| `GET /indices?snapshot_id=...` | 7 个指数的卡片、可用系列和覆盖 |
| `GET /entities/{entity_type}/{entity_id}?snapshot_id=...` | 实体详情、实际可用系列、关联行业/指数、股票分红事件及计划 |
| `GET /entities/{entity_type}/{entity_id}/series` | 指定系列的 PE、统计、基础数据和缺口 |
| `GET /evidence/{point_evidence_id}` | 某点的公式、输入版本、财报与来源 |
| `POST /tasks` | 显式创建刷新或补齐任务 |
| `GET /tasks/{task_id}` | 读取任务、检查点进度和可执行动作 |
| `POST /tasks/{task_id}/cancel` | 停止新请求并保留已完成结果 |
| `POST /tasks/{task_id}/retry` | 重试可恢复失败 |
| `POST /tasks/{task_id}/resume` | 从已保存检查点继续 |

读取公共已发布数据沿用现有公共 GET 风格；任务私有明细及写操作沿用现有本地会话 `X-Local-Session` 和 `local_auth.authorize(...)`。不要在新模块绕过旧认证，也不要为公开榜单额外引入私人投资档案门槛。

### 11.2 图表请求参数

```text
snapshot_id      必填，首次从 overview 获得后固定
series_id        必填，必须在当前实体的系列目录中存在
window_years     3 | 5 | 8 | 10，默认 8
band_mode        CURRENT_WINDOW_FIXED | ROLLING_ASOF
frequency        weekly，本期只需实现 weekly
```

`earnings_time_basis`、`membership_basis`、`capital_basis` 随 `series_id` 返回，不能由前端猜测或重写。所选口径不可用时返回可用备选和原因；由用户确认切换或在首次加载时明确展示默认来源，不能无提示降级。

同样返回 `earnings_measure` 和 `coverage_basis`，以分清静态/TTM 以及完整/子集。榜单摘要固定使用明确显示的默认 8 年、当前窗口参考线，并随行返回摘要设置；股票详情可以独立切换窗口，不让表中“8年分位”偷偷变成别的窗口。

### 11.3 创建任务请求示例

以下是请求结构示例，不是实际运行凭证：

```json
{
  "operation": "REFRESH_ALL",
  "request_key": "vo1-20261130-manual-001",
  "payload": {
    "as_of_trade_date": null,
    "universe_scope": "CN_A_ORDINARY_EX_ST_DELISTING_V1",
    "top_n": 30,
    "taxonomy_id": "SW2021",
    "window_years": [3, 5, 8, 10],
    "index_ids": [
      "CSI:000300", "CSI:000905", "CSI:000852",
      "SSE:000001", "SZSE:399001", "SZSE:399006", "CSI:000922"
    ]
  }
}
```

`as_of_trade_date=null` 由服务端解析为最近已完成交易日，并记录实际 D。补齐操作使用 `operation=COMPLETE_MISSING`，必须携带 `base_snapshot_id`，不改变已有榜单的交易日和入选集合。若刷新导致新名单，形成新的排名快照并提示用户切换。

首次接受请求时，保存原始请求的规范化摘要，并把 null 解析为具体 D，生成不可变任务计划，绑定 `information_cutoff`、配置/方法版本、目标范围及排名基准。之后同一 request key 即使跨交易日重试，也返回原任务和原 D，不重新按系统当前日期解析。retry/resume 沿用原计划；配置发生变化需要新任务。

`COMPLETE_MISSING` 的 `base_snapshot_id` 放在 `payload` 内，由该快照继承 D、入选集合和口径。不能让补齐任务悄悄切换到新的行业分类或算法版本。

### 11.4 响应外壳示例

```json
{
  "schema_version": "valuation_observation.v1",
  "action": "no_order",
  "formal_eligibility": false,
  "data": {
    "snapshot_id": "<server-generated-id>",
    "as_of_trade_date": "<YYYY-MM-DD>",
    "information_cutoff": "<ISO8601+08:00>",
    "readiness": "PARTIAL",
    "ranking_scope": "COVERED_ONLY",
    "coverage": {
      "ranking_candidates": 0,
      "ranking_resolved": 0,
      "stock_curves_ready": 0,
      "stock_curves_target": 30,
      "industry_curves_ready": 0,
      "industry_curves_target": 0,
      "index_curves_ready": 0,
      "index_curves_target": 7
    }
  }
}
```

其中占位符和 0 仅展示响应结构，**不能原样写入生产初始快照伪装运行结果**。实际尚未发现数量时用 null/未知状态，而非捏造目标为 0 后显示全部完成。

### 11.5 图表响应必须支持的字段

```text
identity:
  snapshot_id, rank_snapshot_id, entity_type, entity_id, series_id
method:
  method_id, earnings_time_basis, membership_basis, capital_basis,
  earnings_basis, earnings_measure, coverage_basis,
  band_mode, window_years, stddev_ddof,
  requested_window, effective_statistics_window
coverage:
  actual_start, actual_end, expected_points, observed_points,
  valid_positive_pe_points, missing_points, non_positive_earnings_points,
  full_window_available, constituent_coverage
summary:
  latest_pe, mean, median, stddev, lower, upper, percentile_midrank,
  observed_band_coverage, observation_state, flags
points[]:
  date, pe, market_cap, earnings_ttm, normalized_market_cap,
  normalized_earnings, mean, lower, upper, reason_code, point_evidence_id
```

`market_cap` 或 `earnings_ttm` 来源不可得时保持 null；每个子图说明缺失原因。不同来源值不能悄悄填进同一个 `series_id`。

#### 实体详情与榜单响应归属

`GET /entities/{entity_type}/{entity_id}` 返回 `identity`、`available_series[]`、`default_series_id`、`industry_links[]`、`index_links[]`、`coverage`。股票对象另返回：

```text
implemented_dividend_events[]   已有实施依据的已发生事件，含是否计入当前TTM
planned_dividend_events[]       已知未来/待实施计划，不计主股息率
dividend_history_actual_start / dividend_history_actual_end
eligible_window_event_ids[]
```

事件字段至少包含每股税前现金、除息日、实施/支付状态、普通/特别/未知分类、股份转换及来源。历史只有一年时注明实际一年，不把当前 TTM 台账称为八年分红史。

`GET /ranking` 一次返回表格所需的股息字段、默认系列的当前 PE/分位/状态以及后端生成的缩略点，避免首屏对 30 行各发多组请求。摘要或缩略尚未完成时带明确状态，后续快照逐批补齐。

#### 任务 DTO

创建任务返回 202 和可轮询的任务 DTO；查询及 cancel/retry/resume 返回同一形状的最新状态：

```text
task_id, operation, scope, status,
created_at, started_at, finished_at, last_heartbeat,
current_step, completed_steps, total_steps,
progress_counts, steps[], base_snapshot_id,
latest_published_snapshot_id, allowed_actions[], resumable,
error_code, error_detail
```

`scope` 使用真正的批次或实体类型，不伪造股票 symbol。新增 VO1 DTO 和类型守卫，不能直接套用现有要求六位 symbol、固定任务 ID/元数据的 `validWorkbenchTask`。

前端采用约3秒串行轮询、不重叠请求；非活动状态停止轮询。动作按钮根据 `allowed_actions` 启用，PARTIAL 或 BLOCKED 是否可继续由服务端返回，不能看到状态就无条件循环重试。

#### Overview DTO

除当前快照与覆盖外，明确返回 `engineering_milestones[]` 和 `runtime_progress`。每个工程里程碑含 `milestone_id, title, status, updated_at, evidence_refs`；运行进度包含第10.3节计数、最新任务和实际数据覆盖。架构卡直接消费这两组字段。

### 11.6 错误行为

- 未创建任何快照：200 返回 `EMPTY` 与初始化操作入口，不伪造样例。
- 不存在的实体、快照或系列：404，并说明具体对象。
- 参数不合法、未来交易日或不支持的窗口：422。
- 幂等键冲突、同范围锁冲突：409，前端给可理解提示。
- 无本地会话的受保护操作：沿用已有认证状态。
- 上游失败发生在任务中：任务记录具体对象与可恢复性，不让已发布 GET 页面整体 500。

错误也保留统一外壳，例如 `action="no_order"`、`formal_eligibility=false`、`status="ERROR"`、可读 `detail` 与结构化 `error.code/message/retryable`。现有客户端会检查 action；不能直接返回 FastAPI 默认的裸 `{"detail":...}` 导致前端把真实404/409/422误报为响应合同不符。按现有 helper 接受的字段实现并补契约测试。

---

## 12. 后端实现清单

以下为建议拆分；允许按现有代码风格合并很薄的文件，避免为了目录数量制造抽象层。

| 新增路径，相对仓库根目录 | 责任 |
|---|---|
| `src/value_investment_agent/domain/valuation_observation/contracts_v1.py` | 实体、口径、状态、输入输出及版本合同 |
| `src/value_investment_agent/domain/valuation_observation/dividend_rank_v1.py` | 事件窗口、单位/股份转换、去重、排名和完整性 |
| `src/value_investment_agent/domain/valuation_observation/pe_series_v1.py` | 当时已披露 TTM、PE、周采样、参考线和分位 |
| `src/value_investment_agent/domain/valuation_observation/aggregation_v1.py` | 完整行业/指数集合及亏损口径聚合 |
| `src/value_investment_agent/application/valuation_observation/build_v1.py` | 两层采集计划、实体去重、计算、验证与发布 |
| `src/value_investment_agent/application/valuation_observation/read_model_v1.py` | 已发布快照及页面查询；不隐式联网 |
| `src/value_investment_agent/application/valuation_observation/task_v1.py` | 适配 scope/entity 的有限任务生命周期 |
| `src/value_investment_agent/infrastructure/valuation_observation/providers_v1.py` | 已有适配器复用、兼容封装、能力预检 |
| `src/value_investment_agent/infrastructure/valuation_observation/repository_v1.py` | 原始证据、缓存、检查点和快照仓库 |
| `src/value_investment_agent/presentation/web_api/valuation_observation_routes.py` | 薄 FastAPI 路由、参数和认证处理 |
| `scripts/current/build_valuation_observation.py` | 薄 CLI，仅解析参数并调用 Application |
| `config/valuation-observation-v1.json` | 默认对象、窗口、来源、预算、行业体系、参数版本 |
| `config/valuation-observation-progress-v1.json` | M1–M6 的工程状态和实际验证证据引用，供 overview 读取 |

### 12.1 修改已有文件

1. `presentation/web_api/app.py`：注册 VO1 路由，位置在 SPA fallback 之前。
2. `config/current-cli-entrypoints-v2.json`：按照现有登记格式增加新 CLI。
3. `web/` 内相应路由、导航、API 与页面入口：详见下一节。
4. 最小必要的开发说明、阶段目标或模块能力文档：记录新增功能的真实状态。

**不直接修改** `config/value-mainline-modules-v1.json` 和 `domain/research/module_run_v1.py` 的 11 模块枚举以塞进 VO1。若本地新版本已提供扩展注册机制，优先使用；否则本任务以扩展卡形式接入。

### 12.2 复用边界

- Domain 中不调用网络、不读写运行文件、不依赖 React 或 FastAPI。
- Provider 负责字段转换和原始来源，不能在采集器里夹带高股息排名或投资结论。
- Route 只负责参数、认证和调用，不在端点内写上百行采集流程。
- CLI 与 API 调用同一个 Application 服务，不能两套计算逻辑。
- 任务机制优先提取/调用现有可复用小单元，不把股票任务的完整私有 schema 复制成新的通用平台。
- 金融行业/公开证据不足等既有研究状态，只影响相关解释，不阻止合法的公开估值曲线读取。

### 12.3 配置建议

```json
{
  "schema_version": "valuation_observation.config.v1",
  "feature_id": "VO1",
  "enabled": true,
  "top_n": 30,
  "universe_scope": "CN_A_ORDINARY_EX_ST_DELISTING_V1",
  "taxonomy": {"id": "SW2021", "level": "L1"},
  "dividend_basis": "CN_A_GROSS_CASH_EXDATE_TTM_CURRENT_SHARE_V1",
  "self_calculated_pe_method": "HY_AGGREGATE_NET_V1",
  "stock_capital_basis": "A_PRICE_ISSUER_TOTAL_COMMON_SHARES",
  "earnings_time_basis": "ASOF_DISCLOSED",
  "frequency": "weekly",
  "window_years_default": 8,
  "window_years_supported": [3, 5, 8, 10],
  "band_mode_default": "CURRENT_WINDOW_FIXED",
  "stddev_ddof": 1,
  "min_band_valid_weeks": 104,
  "min_band_time_coverage": "0.80",
  "index_ids": ["CSI:000300", "CSI:000905", "CSI:000852", "SSE:000001", "SZSE:399001", "SZSE:399006", "CSI:000922"],
  "network_budget": {
    "concurrency_per_provider": 2,
    "requests_per_second_max": 1,
    "requests_per_batch_max": 300,
    "requests_per_day_max": 1000
  },
  "action": "no_order"
}
```

来源凭据沿用现有环境配置，不出现在这个 JSON 中。工程显示门槛不代表统计可靠性已经被证明。

---

## 13. 前端页面与交互规格

### 13.1 文件落点

| 文件 | 工作 |
|---|---|
| `web/.umirc.ts` | 增加 `/strategy/value/valuation` 路由到 `./ValuationObservatory` |
| `web/src/components/Workbench.tsx` | 顶部价投导航对该子路由保持选中；不能只按 pathname 完全相等判断 |
| `web/src/pages/ValueWorkbench/index.tsx` | 添加明显的“高股息与估值观察台”入口及当前覆盖摘要 |
| `web/src/pages/ValuationObservatory/index.tsx`，新增 | 页面协调、快照选择、四个区域/标签页 |
| `web/src/pages/ValuationObservatory/valuation-observatory.css`，新增 | 响应式布局、图表高度、状态和空态 |
| `web/src/types/valuationObservatory.ts`，新增 | 与 API 合同对应的 TypeScript 类型 |
| `web/src/services/api.ts` | 新增 typed 查询和任务动作，复用认证/错误处理 |
| `web/src/components/valuation/`，新增 | 按下表拆分可复用组件 |
| `web/src/pages/StrategyArchitecture/index.tsx` 等架构页 | VO1 独立扩展卡；保持旧 11 模块布局兼容 |

建议组件：`DividendRankingTable`、`ValuationTrendChart`、`EarningsMarketCapChart`、`IndustryValuationPanel`、`IndexValuationCards`、`ValuationPointEvidenceDrawer`、`ValuationRunControls`。如组件很薄可合并，不以拆文件数量作为进度。

### 13.2 页面信息层次

页面顶部固定给出：

- 数据交易日、最新发布/最新尝试时间；
- 排名口径和实际市场覆盖；
- 已完成股票曲线 `x/30`、行业 `y/z`、指数 `k/7`；
- “更新全部”“补齐缺失”“查看任务”操作；
- 当前数据模式/来源局限的简短提示。

主区域四个标签页：**高股息前30、对应行业、大盘与红利指数、算法与进度**。也可以把指数摘要卡放在页面上方，但不让 7 张卡挤成不可读的小字。

### 13.3 高股息前30

表格至少包含：

| 字段 | 交互或说明 |
|---|---|
| 排名、代码、名称 | 默认按未舍入股息率固定排名；可检索 |
| 所属行业 | 可点击定位对应行业；未知时不删股票 |
| 税前已除息现金股息率 TTM | 百分比，悬停显示分子/分母及截止日 |
| 近12月每股现金分红 | 显示元/股，标记特别分红或分类未知 |
| 当前 PE | 无有效值显示原因，不显示 0 |
| 历史分位及参考状态 | 必须随当前系列/窗口更新，标明实际覆盖 |
| 8 年趋势缩略图 | 有真实数据才显示；不足或缺失给状态 |
| 数据/风险标记 | 特别分红、利润非正、历史不足等 |

默认选择榜单第一只可查看的股票，不写死茅台或银行示例。选择某行后，详情区至少显示：

1. PE 趋势及均值、上下一个标准差；
2. 分位、中位数、有效样本数和实际区间覆盖；
3. 市值与 TTM 利润同基期图，数据可得时；
4. 分红事件表/柱图：除息日、每股现金、普通/特别、实施来源；未来计划另列且不计主指标；
5. 所属行业和相关指数入口；
6. 历史点证据抽屉入口。

30 只股票均应有可访问的详情，不允许只有第一只联动成功。可以提供“30股趋势总览”小图列表，采用 SVG 轻量缩略或按视口懒加载；不要同时挂载 30×3 个完整 Canvas 图表。

### 13.4 对应行业

行业列表显示名称、分类版本、Top30 入选数、完整行业成员数、当前 PE、历史分位、数据状态。点击后查看行业整体图，并明确：

- 使用全部成分还是已覆盖子集；
- 历史成员还是当前成员回看；
- 是否包含亏损公司；
- 该点的分子、分母、盈利/亏损/缺失数量；
- 当前行业中哪些股票出现在 Top30。

不要用 Top30 的入榜家数代替行业成员数。支持从个股跳入所属行业，并保留返回原股票的上下文。

### 13.5 大盘与红利指数

7 个对象始终在目录中可见。每张卡至少显示最新 PE、当前系列来源、历史参考状态、实际日期范围和简短趋势。

点击查看完整图；可切换“自算整体法/官方/供应商”中实际存在的系列，并在切换后同时刷新统计与方法说明。只有卡片而没有多期真实值的对象不能计入曲线完成数。

用户需要比较时，优先并排显示各自的 PE/分位图；若多条不同对象放在同一图，应清楚标识单位与方法。不同指数的 PE 绝对数值高低不直接代表可互换的投资便宜程度。

### 13.6 证据抽屉

点击某日期后，先显示可理解的计算卡：

```text
日期 → 市值及股本口径 → 当时已知 TTM 利润 → PE 计算结果
```

下面显示财报期间、实际公开/可用日期、版本、行业成分或来源方法及原文链接。哈希、完整 JSON 和调试字段放入“高级信息”，不要把开发实现细节铺满主流程。

若点来自只提供 PE 的供应商，只显示已取得的方法和原值来源，明确分子/分母不可核验；不能补一套假的财报拼装明细。

### 13.7 图表工程要求

- 采用项目已锁定的 `lightweight-charts` v5 API，参考 `HistoricalPrice/index.tsx` 的 `createChart`、`addSeries` 等模式，不把最新文档版本当成本机版本。[F1]
- 容器 resize 后图表尺寸跟随；组件卸载移除 chart、observer 和监听器。
- 数据按业务日期去重并升序，非法/NaN/Infinity 在服务端及渲染入口拒绝。
- 真实缺失需要断线；验证库的 whitespace 行为，若仍跨缺口连线则拆连续区间系列。禁止把 null 转成 0。
- 当前固定线可以使用水平线；滚动模式必须使用逐日期的均值/上/下序列。
- 提供图例开关、缩放复位、悬停、表格/CSV 查看。低/中/高状态有文字，不只靠红绿颜色。
- 沿用 `web/src/utils/chartTime.ts` 的上海日期习惯，不创建时区漂移。
- 前端只负责显示和交互；TTM、股息率、排名、统计、聚合均由后端输出。

### 13.8 防串图与快照一致性

请求身份至少包括：`snapshot_id + entity_type + entity_id + series_id + window_years + band_mode`。

切换时取消旧请求或用序列号丢弃旧响应；响应 identity 与当前选择不匹配时不渲染。允许保留上一张图作为灰色加载背景，但必须明确显示原实体，不能出现“B 公司标题下面是 A 公司图”。

刷新产生新快照后，提示“新数据可用”；一次性切换榜单、详情、行业和统计的 snapshot。若用户正在查看旧快照，可保留该视图，不把旧榜单与新排名拼在一起。

### 13.9 关键状态与移动端

| 状态 | 用户应看到 |
|---|---|
| 首次没有数据 | 模块说明、目标范围、一个明确初始化按钮 |
| 正在采集 | 哪个步骤、对象计数、已发布数据、取消动作 |
| 部分完成 | 已有真实图，缺口数量、原因和补齐入口 |
| 统计样本不足 | 原始曲线仍可见，参考线关闭原因 |
| 负利润 | PE 不适用，利润事实可见 |
| 最新刷新失败 | 保留旧图、旧数据日期和最新失败提示 |
| 所选方法不支持 | 实际可用方法列表，不自动换口径冒充成功 |

在 1440px 桌面宽度能清楚看表和主图；390px 移动端改为上下布局，表格可控横向滚动，操作按钮不挤出屏幕。加载、空态和失败提示同样验收。

---

## 14. 架构页、开发进度与数据进度

### 14.1 架构中的位置

在现有价投架构页增加“公共研究扩展：VO1 高股息与估值观察台”卡片，可跳转页面。说明它向现有筛选、研究和跟踪流程提供观察数据，但不绕过原有资格与交易规则。

具体在 `web/src/pages/StrategyArchitecture/index.tsx` 的既有11模块区域之后渲染独立 `VO1ExtensionCard`，可作为新增组件文件。不要把 VO1 塞入旧 Stage 的固定 ID 过滤，也不要把它传给只接受旧模块的 `ModuleRuntimePanel`。卡片读取 `/overview`，展示工程里程碑和运行覆盖；只有跳转链接的静态卡不满足进度要求。

架构卡应说明：VO1 使用公开行情、财报与分红生成三层图表；用户查看方法和证据后，可以进入现有筛选、研究或跟踪流程，后续仍沿用原有资格、风控和人工决策。具体旧模块映射以本地目录名称为准，不臆造原模块职责。

### 14.2 两种进度必须分开

**工程里程碑：** 合同/算法、来源适配、后端快照、API、前端交互、真实数据验收。每项状态来自已有开发记录和验证凭证，显示最近更新时间及相关测试/交付项。可使用现有项目状态配置格式，不新建审批平台。

默认落到 `config/valuation-observation-progress-v1.json`，记录第15节 M1–M6 的 `milestone_id/status/updated_at/evidence_refs`，由后端读取到 `engineering_milestones[]`。缺少运行/测试凭证时状态为 `NOT_VERIFIED`；不能仅因文件或页面存在就写 COMPLETE。若本地已有等价能力注册文件可复用，但必须在交付说明给出真实路径。

**数据运行进度：** 排名范围已判定数量、30 股曲线数量、完整行业曲线数量、7 指数曲线数量、实际历史跨度、待补原因，来自真实运行 manifest。

不要把“代码写完”显示成“数据已齐”，不要把“任务步骤 8/8 执行过”显示成“全部目标成功”。一次预算耗尽或外部来源缺失应进入数据待补状态，工程能力仍可继续开发和验证。

### 14.3 不采用的进度做法

- 按文件数估算完成百分比；
- 静态写死 `progress=100`；
- 只展示哈希、日志路径而没有可见功能结果；
- 每完成一个可逆小步骤就要求用户再次批准继续；
- 因一个指数缺源，停止其余股票、行业及页面开发。

---

## 15. 实施里程碑：按可见成果推进

各阶段先报告结果，再继续下一阶段。它们是组织开发的节点，不是每一步都需要用户批准的门槛。遇到实际无法解决的外部数据限制，列出受影响对象和可替代路径，继续完成其他已授权工作。

| 阶段 | 必须完成的工作 | 用户能看见的成果 | 进入下一阶段的条件 |
|---|---|---|---|
| M1：真实纵向链路 | 核验本地结构；最小来源预检；领域合同；接通一个真实股票与一个真实指数的后端和图表 | 8001 下能打开新页面，有真实数值、方法和来源；允许范围尚小 | 不是 mock；请求、计算、存储、API、图表链路已跑通 |
| M2：高股息榜单 | 全范围身份与同日价格；事件台账；股份换算；排名与覆盖；固定名单 | 真实 Top30 或明确的已覆盖样本前30；点击股票有分红依据 | 所有未知/排除可解释；能继续补齐，不以供应商预案榜冒充 |
| M3：个股与行业 | 30 股历史；去重行业；完整成员或明确独立降级视图；周统计 | 每只入榜股票有详情；行业页能看成员数、整体图和入榜股票 | 曲线数量与真实数据对应；行业没有只算入榜子集 |
| M4：七指数 | 七对象适配、方法隔离、历史覆盖、对照系列 | 7 个对象均可进入；有数据的显示实际曲线；缺口逐项列明 | 不混点位和 PE，不混 PE1/PE2 或静态/TTM；尽力补齐真实序列 |
| M5：可控交互 | 两种参考线；窗口切换；证据抽屉；任务取消/恢复；架构卡 | 页面流程清楚，可检查为什么高/低、怎么算、进度在哪里 | 身份切换、旧数据保留、失败与移动端均正确 |
| M6：实际验收 | 有意义的单元/契约测试；真实运行；浏览器核验；更新说明 | 可访问 URL、实际覆盖表、截图或检查记录、运行命令 | 按下表逐项给证据；工程与数据未完成项不混报 |

### 15.1 建议先后次序

先写最小领域算法和真实数据适配，立刻让页面显示一条真实链路；随后扩大数据范围。不要先搭建复杂状态平台、补齐所有历史资料或写几十页新架构文档，最后才做可见页面。

首轮真实验证选择可取得的代表对象，不硬编码为永久名单。完成最小验证后必须继续扩展到用户目标，不能把“一个股票跑通”作为最终交付。

### 15.2 导入补充能力

对自动来源确实缺失的资料，提供 CSV/JSON 模板和校验 CLI。模板覆盖事件、财务版本、行情股本、成员区间或供应商估值，至少包含日期、单位、来源和方法字段。

按实际所需类型实现，不新增庞大通用导入平台；没有必要仅为 Parquet 加一个大依赖。输入先验证重复键、日期关系、区间重叠、数值和来源，再形成标准记录。导入没有历史版本证据的数据仍为未验证口径。

---

## 16. 必要测试与数值验收

测试重点是金融含义、时间因果、数据完整性和实际交互，避免只写“函数返回自身预期格式”的镜像测试。以下测试值均为合成夹具，不是当前真实行情。

### 16.1 领域测试

| ID | 场景 | 预期结果 |
|---|---|---|
| D01 | 窗口内每股现金 0.5 元和 1 元，无股份变动，D 日价格 20 元 | `DPS=1.5`，`DY=0.075`，页面 7.50% |
| D02 | 一笔预案、决议、实施记录属于同一派发；另一笔为同年度独立中期派发 | 第一笔只计一次；第二笔正常另计 |
| D03 | 已公告但除息日在 D 之后；另一笔已除息但支付日在 D 之后 | 前者不计入；后者按已除息口径计入并不称已到账 |
| D04 | 每旧股现金 1 元，随后 1 拆 2，D 价 10 元 | 当前每股历史现金 0.5 元，股息率 5%，不是 10% |
| D05 | 同日送转加派现；另有增发或回购 | 按权益基准正确换算；增发/回购不作为持有人送转因子 |
| D06 | 每10股派3元，加每股特别现金0.2元，D价10元 | 总股息率5%；分类完整时普通3%、特别2%；unknown 不被当普通 |
| D07 | 查询报错、分页截断、完整空事件三种来源状态 | 前两者未知；只有覆盖已确认的空事件可为零 |
| D08 | 窗口跨闰年及事件恰在左右边界 | 使用日历12月；左开右闭符合定义 |
| D09 | 多个股息率显示后都为5.00%，未舍入值不同 | 排名按未舍入值；真正同值按证券ID稳定排序 |
| D10 | 1000个应判定对象只有999个解决，即使当前30行齐全 | `ranking_scope=COVERED_ONLY`，不能声称完整范围Top30 |
| P01 | 本期累计90，上年全年100，上年同期70，市值2400 | TTM=120，PE=20；不是三数相加 |
| P02 | 夹具中10月30日收盘后发布新TTM120，旧TTM100，市值2400 | 30日收盘PE=24；下一个交易日可用新报表后PE=20 |
| P03 | 更正报表后来发布；今天取到旧原公告和新更正稿 | 历史当时视图不提前使用更正；获取时间不冒充公开时间 |
| P04 | 同日发布年报与一季报，累计和单季报表均存在 | 按已知版本、期间与报表类型构造一致TTM，不重复、不混合 |
| P05 | 归母利润0或负数；另有接近零的正利润 | 前者PE=null；后者保留极端正PE并标记，不偷偷删除 |
| P06 | A/H公司仅有A股部分市值，但利润是整个发行人 | 拒绝错误组合；按明确股份/利润口径重新计算或返回缺口 |
| P07 | 前复权价格与当前总股本被用于过去历史点 | 合同/输入检查拒绝该基线，不产生伪历史PE |
| G01 | 两公司市值100、100，利润10、1 | 整体法PE=200/11，约18.181818；不是PE均值55 |
| G02 | 两公司市值100、100，利润10、-5 | 整体法40，盈利样本法10；各有独立series_id |
| G03 | 行业有40家公司，Top30里只有其中6家 | 行业应有集合为40，不把6家作为完整行业 |
| G04 | 历史成员调入/调出、退市、当前分类回看等情况 | 遵守模式和生效边界；不存在的历史上市期不作为查询失败 |
| S01 | 统计基础函数输入[10,12,14] | 均值12，样本标准差2，上14下10；中位秩分位12为50% |
| S02 | 样本全部相同、样本不足、均值减标准差非正 | 退化/不足状态正确，不能自动发出低估结论 |
| S03 | 对旧日期之后追加一段未来价格/财报 | 固定当前窗口线可以变化；旧日滚动当时参考线不受未来值影响 |
| S04 | 请求8年但仅最后3年有数据，另一个公司上市仅3年 | 资料缺失和合法存在不足区分；实际统计窗口和覆盖分母明确 |
| S05 | 同一来源有静态PE、TTM PE、预测PE | 分别命名和计算，不拼接、不共用参考线 |

S01 是统计基础函数单元测试，可以使用测试专用低门槛；生产图仍执行 104 周等配置。不要为了让三点测试通过而放宽真实页面的默认门槛。

### 16.2 API、任务和缓存测试

1. 普通 GET 不访问公网、不创建任务、不恢复写盘。
2. 受保护任务操作使用现有本地认证；所有成功业务响应保持 `action=no_order`。
3. 同幂等键同请求得到原任务；不同请求返回 409。
4. `stock/SZSE:000001` 与 `index/SSE:000001` 不发生缓存、路由或图表串用。
5. 某来源失败只影响对应对象；取消和恢复不重抓已完成成功批次。
6. 新任务失败不覆盖旧发布快照；首次部分成果正确标为 PARTIAL。
7. 输入版本、成员规则或方法改变时，旧缓存不能冒充新口径结果。
8. 补齐任务沿用指定排名快照；刷新新名单必须产生新版本。
9. 原有 11 模块 API 和目录契约仍通过相关回归检查。
10. 新排名发布后，旧排名补齐任务再完成，不得回退 current 或 latest-attempt 指针。
11. 同一个含 null 日期的请求跨交易日重复提交，仍返回同一任务与首次解析的 D。
12. POST 后任务确实进入 runner；服务中断后能够识别并恢复，不出现永久 QUEUED/RUNNING 假进度。

建议测试目录采用项目实际约定，例如 `tests/test_valuation_observation_*.py`；不要为本任务改动大量无关测试。

### 16.3 前端测试与真实浏览器核验

建议新增 `web/tests/valuation-observatory-api.test.ts` 与 `web/tests/valuation-observatory.test.tsx`，按项目已有测试模式调整。

重点检查：

- 股票快速 A→B 切换，A 的晚响应不能出现在 B 标题下；行业/指数同理。
- 不同窗口、参考线、series、snapshot 切换时统计与图同步。
- null PE、负利润、单点、长缺口、超大 PE 不导致白屏或伪造零线。
- 7 指数及所有 Top30 行有入口；默认选中来自真实榜单。
- 参考线模式切换后，固定线和滚动线确实不同，且文案正确。
- 新旧快照、任务失败与旧成功数据并存时，日期和状态清晰。
- 图表卸载/重复进入不泄漏监听器或叠加 Canvas。
- 1440px 桌面和390px移动端都能使用表、图、证据抽屉与操作按钮。

SSR/DOM 测试通过不代表 Canvas 已画出来。必须在现有服务中实际打开页面核验图表和交互；使用项目已有浏览器工具即可，不要求仅为本模块引入新测试框架。

---

## 17. 真实数据与最终验收清单

### 17.1 工程验收

- [ ] 既有 8001 服务内可打开 `/strategy/value/valuation`，旧价投导航正常。
- [ ] 工作台与架构页均有明显 VO1 入口。
- [ ] 新接口、CLI、页面使用同一套算法与快照。
- [ ] 数据口径、系列身份、版本、日期和单位可检查。
- [ ] 刷新、取消、重试/恢复、缓存和失败保留旧数据正常。
- [ ] 不需要私人 IPS/持仓就能查看公共数据图表。
- [ ] 没有增加第二套常驻服务或图表框架。
- [ ] 旧 11 模块合同和相关功能保持兼容。
- [ ] 有意义的算法、契约和前端测试通过，浏览器实际可见曲线。

### 17.2 数据验收

下表必须用真实数字填报；目标不是用空卡片满足数量。

| 对象 | 目标 | 最终填报字段 |
|---|---|---|
| 高股息排名 | 定义范围可完整判定，目标30行 | universe、排除、已判定、未知、排名范围、实际行数 |
| 个股趋势 | 当前入榜30只均有可查看曲线 | 真实曲线数/目标数、八年达标数、短历史数、缺口原因 |
| 对应行业 | 去重后每个行业有完整定义的曲线或明确替代模式 | 行业总数、完整历史数、当前分类回看数、子集数、不可用数 |
| 指数趋势 | 7个对象均有真实多期PE | 真实曲线数/7、每条来源、实际跨度、TTM/其他口径 |
| 基础解释 | 可以核验的分子、分母、分红和来源 | 可核验点数、供应商仅PE点数、缺少内容 |
| 参考线 | 根据明示窗口和有效样本计算 | 有效对象数、短窗口数、关闭原因 |

八年是默认目标，不是伪造数据的理由。短历史、供应商历史可得性不明、当前分类回看等属于有说明的可用结果；是否达到八年目标单独报告。只有一个数值的卡片不能算“趋势图已完成”。

如果数据源确实阻塞，最终可以是“工程完成、数据部分完成”，但必须说明阻塞来源、对象、已尝试的合法自动替代、实际覆盖和继续方式。不能把 PARTIAL 报告成整个用户目标已完成，也不能因部分数据缺失不实现页面、算法和可用对象。

### 17.3 每种典型对象抽查

至少选择：

- 一家派息记录普通且利润稳定的公司；
- 一家有多次/特别分红或股份转换的公司；
- 一家金融或 A/H 公司；
- 一个包含多家入榜股票的完整行业；
- 一个宽基指数和红利指数。

对这些对象从原始数据到图表点逐层核对，记录差异解释。抽查的证券由真实榜单和实际来源决定；本文不预先指定当前高股息前30名。

---

## 18. 运行命令与交付格式

### 18.1 现有命令

在仓库根目录运行以下已核验的前端命令；运行环境和包管理方式以实际锁文件为准：

```bash
npm run typecheck --prefix web
npm test --prefix web
npm run build --prefix web
```

后端使用项目实际 Python 环境执行新增和直接受影响测试：

```bash
python -m pytest tests/test_valuation_observation_*.py
```

上面的测试文件名是本任务建议；以真正创建的文件为准。先跑新增/受影响范围，再按项目既有必要门禁补充，不因没有具体风险而重复全仓测试或历史哈希核验。

上述通配符命令用于 Bash。Windows PowerShell 使用实际服务解释器并展开测试文件，避免把通配符原样传给 pytest：

```powershell
Set-Location D:\GPTProject\value-investment
$vo1Tests = @(Get-ChildItem .\tests\test_valuation_observation_*.py -File |
    Select-Object -ExpandProperty FullName)
if ($vo1Tests.Count -eq 0) { throw '未找到 VO1 测试文件。' }
& 'D:\APP\Python313\python.exe' -m pytest @vo1Tests
```

若本地启动脚本已更换解释器，上述路径同步改为重新核验的实际路径，不用系统里碰巧叫 python 的其他环境。

Windows 本地用户环境优先复用：

```powershell
Set-Location D:\GPTProject\value-investment
powershell -ExecutionPolicy Bypass -File .\scripts\current\start_web_workbench.ps1
```

核验基线中的启动脚本使用 `D:\APP\Python313\python.exe`，端口只允许 8001；开发时先读实际脚本，若本地已有服务则优先复用，不重复启动。不要因为本文出现一个路径就覆写用户环境或改端口。

### 18.2 新 CLI 的目标接口

以下命令在实现后必须可用，当前它们是验收要求：

```bash
python scripts/current/build_valuation_observation.py --probe-only --allow-public-network
python scripts/current/build_valuation_observation.py --as-of latest-completed-session --top-n 30 --allow-public-network
python scripts/current/build_valuation_observation.py --resume <task_id> --allow-public-network
```

参数应支持使用现有缓存运行、有限预算、结构化结果路径及非零错误退出；与 API 的网络权限/来源约束保持一致。`--probe-only` 不触发全量历史抓取。

对应 Windows 首次预检示例，仍以实际服务解释器为准：

```powershell
& 'D:\APP\Python313\python.exe' .\scripts\current\build_valuation_observation.py --probe-only --allow-public-network
```

若新增导入子命令，提供 `--help`、模板和一条可运行示例。输出路径和日志使用仓库既有约定；开发临时文件、截图和测试日志放 `.tmp/`，不污染仓库根目录。

### 18.3 Codex 最终交付说明

最终回答必须包含以下具体内容，不只说“已实现”：

1. **可访问入口**：实际 URL、启动/复用方式和当前服务状态。
2. **用户可见变化**：Top30、股票详情、行业、指数、参考线、证据和进度实际做到什么。
3. **关键实现文件**：新增/修改路径及其职责；记录本地 HEAD 与本文核验基线的差异。
4. **算法确认**：分红窗口、TTM、当时可得时间、亏损聚合、成员模式和参考线设置。
5. **真实覆盖表**：按第17.2节填数字、日期、来源和缺口，不留虚构示例。
6. **验证结果**：执行过的命令、结果、浏览器检查环境及关键页面证据；未执行项目明确列出。
7. **尚未完成项**：具体对象、原因、是否影响页面使用、下一步可执行动作。

不在最终交付里伪称八年全部数据、七指数全部 PIT 或全市场 Top30 已核验，除非实际证据支持。不要把“需要用户再次批准继续普通开发”当作默认收尾。

---

## 19. 参考依据与查证入口

### 19.1 黄阳原文

- [H1] 黄阳：《指数与行业的市盈率趋势图，制作方法和分析思路》。本规格依据用户在当前项目讨论中粘贴的全文；原始链接：[微信公众号文章](https://mp.weixin.qq.com/s/zkr_NV2ibxiq4DiyLmc0uA)。本文第3节已将必要算法完整写明，Codex 不需要先重新抓取公众号才能开始开发。

本文保留作者的观察框架，但明确修正历史信息时点、正态分布推论和权重口径。104周、80%时间覆盖、请求预算、经验分位、工程里程碑均为本项目设计选择，不是作者原算法或中国A股投资行业统一强制标准。

### 19.2 仓库核验

固定核验提交：`ad913f8c977a3ba0eba5e2a7cc5094673b02d0bb`，GitHub `main` 记录的提交时间为 2026-11-17 21:57:45 +08:00。开发时以实际本地 HEAD 为准。

- [P1] [项目仓库与固定核验版本](https://github.com/MingMingLiu0112/value-investment/tree/ad913f8c977a3ba0eba5e2a7cc5094673b02d0bb)
- [P2] [FastAPI 入口](https://github.com/MingMingLiu0112/value-investment/blob/ad913f8c977a3ba0eba5e2a7cc5094673b02d0bb/src/value_investment_agent/presentation/web_api/app.py)
- [P3] [价投工作台路由](https://github.com/MingMingLiu0112/value-investment/blob/ad913f8c977a3ba0eba5e2a7cc5094673b02d0bb/src/value_investment_agent/presentation/web_api/value_workbench_routes.py)
- [P4] [现有主链目录](https://github.com/MingMingLiu0112/value-investment/blob/ad913f8c977a3ba0eba5e2a7cc5094673b02d0bb/config/value-mainline-modules-v1.json)
- [P5] [Web 路由配置](https://github.com/MingMingLiu0112/value-investment/blob/ad913f8c977a3ba0eba5e2a7cc5094673b02d0bb/web/.umirc.ts)
- [P6] [前端依赖及脚本](https://github.com/MingMingLiu0112/value-investment/blob/ad913f8c977a3ba0eba5e2a7cc5094673b02d0bb/web/package.json)
- [P7] [既有历史行情图表页面](https://github.com/MingMingLiu0112/value-investment/blob/ad913f8c977a3ba0eba5e2a7cc5094673b02d0bb/web/src/pages/HistoricalPrice/index.tsx)

### 19.3 数据和图表一手文档

- [D1] [AKShare 官方指数接口文档](https://github.com/akfamily/akshare/blob/main/docs/data/index/index.md)：近期中证估值、PE1/PE2定义、指数样本接口。
- [D2] [AKShare 官方变更日志](https://github.com/akfamily/akshare/blob/main/docs/changelog.md)：新旧接口名及版本变化，开发时应与实际安装版本核对。
- [D3] [Tushare 分红送股接口](https://tushare.pro/document/2?doc_id=103)：税前/税后现金字段、实施与除息日期。
- [D4] [Tushare 每日指标接口](https://tushare.pro/document/2?doc_id=32)：股息率定义、股本和市值单位。
- [D5] [Tushare 指数每日指标](https://tushare.pro/document/2?doc_id=128)：来源性质、可用指标和支持范围。
- [D6] [Tushare 申万行业成分](https://tushare.pro/document/2?doc_id=335)：入选、调出及当前/历史记录。
- [D7] [Tushare 利润表接口](https://tushare.pro/document/2?doc_id=33)：财报期间、公告时间、报表类型和归母利润。
- [F1] [Lightweight Charts 官方文档](https://tradingview.github.io/lightweight-charts/docs)：渲染和交互参考。官网文档可能高于项目锁定版本，具体 API 以现有依赖为准。

---

## 20. 开工前和交付前的短检查

**开工前：** 确认真实仓库版本 → 识别可复用实现 → 探测少量真实数据 → 固定口径 → 做出纵向可见结果。

**交付前：** 检查任意股票是否都可查看 → 行业是否使用正确完整集合 → 七指数是否真的有 PE 曲线 → 历史时点是否使用后来信息 → 界面是否解释方法与数据缺口 → 原有工作台是否正常。

最终目标是一个用户能看懂、能追溯、能持续更新的公共研究观察台：**用同一套透明方法连接高股息股票、行业和指数，把黄阳的观察逻辑变成可核验的软件能力。**

## 21. 2026-11-30 评审补充合同（本轮实施生效）

1. **行业真实工作集**：预检记录去重行业成员并集证券数、预计外部请求数、可复用缓存数、来源权限与历史跨度。按真实工作集调度；不把完整行业当成入榜30股子集。未知数量为null，不估算成实际完成。
2. **两种补齐**：COMPLETE_MISSING只补指定rank_snapshot_id的曲线和证据，名单与D不变；补充排名输入使用REBUILD_RANKING（或新的REFRESH_ALL），即使D相同也生成新rank_snapshot_id。旧名单补齐不得覆盖新名单指针。
3. **当前值时效**：所有系列输出latest_point_date、comparison_trade_date、lag_trading_sessions（无法验证交易日历则null）、freshness_status。最后一点不等于D时不称当日PE；历史参考线有效不自动使当前观察有效。
4. **发行人去重**：整体法以issuer_id为利润归属键，显式选择股份口径；同一发行人多证券行重复时拒绝或按预先声明的唯一代表规则合并。不能重复汇总全公司利润与总市值。供应商系列保留其方法，不补造发行人成分。
5. **周点唯一性**：每自然周仅一个点，当前周点为最后已完成交易日并标provisional_week；后续日替换本周点而不追加第二点。默认临时周点参与当前窗口统计，滚动参考严格排除当前点；所有窗口与模式使用一致周采样及披露规则。
6. **8001资源隔离**：VO1单一实际runner、来源速率和每日请求预算受限；有界网络超时、分批检查点、取消停止新请求。后台执行不代表资源隔离已验收；实测刷新期间旧/daily、/project仍可读取，不能占满共享线程池。重启恢复只在启动或显式操作执行，GET零联网零写盘。

以上仅补充实现合同，不改变排名、PIT、完整性门槛或no_order边界。实施及验收进度仅在docs/current/core-value-development-plan.md维护；本文件为规格，不是第二台账。
