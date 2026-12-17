---
name: vi-public-intake
description: 核对 A 股公开数据、公告和全市场覆盖，运行或审查 A/B 四通道筛选与候选证据。适用于补证、来源冲突、样本遗漏与时点错误；不用于授予正式估值准入。
---

# A/B：公开事实和候选证据

1. 确定证券、报告期、财务主体、知识截止时点和交易日历。分开保存事件或报告的有效日、原始发布时间和系统观察/可用时间；后来取得的旧文件不是当时可用的事实。来源优先交易所、巨潮、发行人原件；聚合源可索引或交叉检查，不能静默替代原件。
2. 固定原始字节、来源 URL、哈希、页/表/行、会计主体、币种和单位，再提取事实。检查报告是否完整、期间是否相邻、比较栏是否错读、OCR 数字/符号是否正确、财务数值是否勾稽。原件空白、抓取失败、范围不清都不转写成零。部分覆盖可以显示，但不得当完整事实。
3. 分开报告公司数：官方名单、可用市场观察、财务可筛、各通道入列、正式准入。按交易所/板块保留覆盖与失败理由；保留四通道（质量复利、股东现金回报、低估、周期）的各自理由和拒绝，合并证券身份时保留多通道归属，不以单一 PE/PB 或数据缺失统一排名。
4. 只读任务检查既有来源和回执，不触发采集；明确允许有界刷新时，只补能改变筛选、模型适用、材料性或估值的缺口。把验证、运行、恢复和冷重放当成不同操作，并交付下一次重开触发条件。

## 估值数据接入：区分观察和可复算证据

以下是 [PR #5 的开发快照](https://github.com/MingMingLiu0112/value-investment/pull/5) 中 VO1 的做法，尚未合并。它适用于校验候选数据源，不赋予批量采集、留存授权、正式筛选或交易资格。

- **先复用取数层。** 普通核查不打开网络；只在获准采集时请求，按北京时间自然日分隔请求缓存。复读先验原始回包 SHA-256；每次发送（包括重试）先扣预算。非成功响应保留为失败证据，不进入成功缓存。取得时间只证明何时收到，不证明当时可用于历史决策。[实现](https://github.com/MingMingLiu0112/value-investment/blob/eb431de25afbf1841d2ea2afe03a78fe6a3b917c/src/value_investment_agent/infrastructure/valuation_observation/providers_v1.py#L19-L104) · [离线、篡改和共享预算测试](https://github.com/MingMingLiu0112/value-investment/blob/eb431de25afbf1841d2ea2afe03a78fe6a3b917c/tests/test_valuation_observation_providers.py#L4-L51)。
- **先验口径，再验数值。** 对齐主体与证券身份、交易日、原始收盘价、股本范围、收益期间、会计分母和报告可用时间；TTM、静态、预测值不得混成一条序列。只拿到展示值，没有同口径原始输入或公式的，标为供应商观察，不用于历史信号或正式过关。原文件若只存临界处的低精度文本，不要把显示精度解释为底层精度，须用可核原值判线。不同来源拼出的 PE/PB 也先分别校验，不能因两个数都非空就当成同口径。[观察口径与冲突保留](https://github.com/MingMingLiu0112/value-investment/blob/eb431de25afbf1841d2ea2afe03a78fe6a3b917c/src/value_investment_agent/infrastructure/valuation_observation/providers_v1.py#L316-L391) · [时点与股本正反例](https://github.com/MingMingLiu0112/value-investment/blob/eb431de25afbf1841d2ea2afe03a78fe6a3b917c/tests/test_valuation_observation_domain.py#L170-L222)。
- **验收正反例。** 正例：同一系列、同口径的已封存记录验哈希可复读，交易日内的新点可追加。反例：同日不同值保留旧点并记冲突；换了指标方法就保持独立序列；身份不符拒绝，非交易日不收为历史点。[系列测试](https://github.com/MingMingLiu0112/value-investment/blob/eb431de25afbf1841d2ea2afe03a78fe6a3b917c/tests/test_valuation_observation_providers.py#L231-L271)。[同 SHA Core CI](https://github.com/MingMingLiu0112/value-investment/actions/runs/48022128665) 是开发分支结果；不证明新的来源授权、实时覆盖或 Windows 已上线。保持 `action=no_order`。

## 行情缺行：先区分未交易，再判断漏采

- 在取行情前，独立冻结同市场、同证券类型、同交易场次的应有证券名册与日历。记录名册的适用时点、实际可用时间、来源凭证和可留存范围。即使供应商另给一份名册，也不能自动推断它覆盖全市场或拥有再使用许可。不要用回包行数、今日名单或仅有的历史汇总数来补分母。
- 对每个名册有而行情无的证券，分别记录原始未返回、已知不交易、仍无法解释。只有能绑定到这只证券及目标场次、在截止前可取得且仍有效的交易所或发行人证据，才能在当时视角归为已知不交易。停牌、没有退市整理期、正式摘牌和实际复牌是不同事件；日期没有精确时间就保留日精度。事后披露可解释历史，但不能倒填旧批次。
- [中基健康当日停牌公告](https://vip.stock.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?CompanyCode=10001223&gather=1&id=12754396)与[后续复牌公告](https://money.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=12757897&stockid=000972)是公开反例：股权登记日停牌，前一交易日收盘价和下一交易日除权开盘参考价都不能当作停牌日的新成交。另见[岭南终止上市决定公告](https://money.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=12730071&stockid=002717)：不进入退市整理期不等于公告日已摘牌。
- **验收正反例（方法，非 CI 或实机通过声明）。** 在一份授权且时点已核的样本上，有证据的停牌项可解释原始缺行，但不再造报价，不缩小原始名册分母；另删一条未有同场次停牌证据的行情，该项必须仍列未解释，不得标为 `FRESH` 或替换上次已验发布。若名册、可用时间或留存许可未核，纵使全部缺行事后有解释也只能保留旧发布。此做法不新增筛选阈值或交易权限。

验收：完整原件可重放到同一事实和筛选理由；少一个交易所、错列、未来已知、源字节改变，其受影响决策明确降级，不拖停其他可独立模块。输出覆盖表、证据角色、入列/拒绝理由和生效时点，保持 `action=no_order`。

入口：[证据政策](../../../docs/data-and-evidence-policy.md) · [筛选合同实现](../../../src/value_investment_agent/application/discovery/value_module_adapter_v1.py) · [定向测试](../../../tests/test_value_module_adapter_v1.py)。
