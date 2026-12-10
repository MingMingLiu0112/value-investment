---
name: vi-price-alignment
description: 核对 F2 当前行情、股本桥、分红、事件材料性和财务更新是否与同一价值候选对齐。用于条件价资格、除权除息复核与缺口定位，不代批、不交易。
---

# F2：当前价格可比与条件决策

先冻结确切候选、descriptor、估值日、比较日、合格报价与手工批准的适用范围。按五维分别给结果与阻断原因：

| 维度 | 需要核对 |
| --- | --- |
| 报价 | 交易所、证券、币种、已完成交易日和原始收盘；观察价/已核验历史价不是当然的当前资格。 |
| 股本 | 起止股本与全期间行动、适用类别；股本金额不是股数，回购库存不是注销；没有公告不能直接证明未变化。 |
| 期间分配 | 预案、批准、实施公告、登记、除息、支付分别标注；用模型期间、分母和渠道核对内含与否，避免重复回加。 |
| 重大事件 | 完整原始公告窗口和精确候选材料性复核；不能拿盘中零条当全日覆盖，不能拿旧候选复核代签。 |
| 财务更新 | 新财报及经济影响；若改了模型输入，先得到可独立重放的新研究版本，再重新对齐。 |

**重放已有材料性签署**（[PR #5](https://github.com/MingMingLiu0112/value-investment/pull/5) 未合并快照）：签署始终绑定原研究包和一份确切扫描，不拼接扫描、不扩大签署时段。多份扫描时，只有能唯一定位原扫描，且其余扫描均在原区间内、原件完整性已验证、完整日历窗口已结束、覆盖完整、无公告也无阻断，才可能重放；仍逐项验证原签署的身份与时间。用[既有测试](https://github.com/MingMingLiu0112/value-investment/blob/e522ecd4b83867e612c478917bf139cfc24be9aa/tests/test_pending_candidate_alignment.py#L695)走查：包含于原区间的空补扫可重放；延长区间、出现公告或阻断时拒绝。材料性重放成功不代表整套估值获批或当前条件价放行。

**原件总额、模型内含和实际到账是三件事**（PR #5 未合并快照）：对固定总额、部分由发行人自行派发的深市实施公告，用原件明确列示的含税总额，不拿展示精度的每股金额乘股数重算。两个解析结果需对同一发行人、公告日期、分派基数、剔除回购股、登记／除息和代派计划日期一致，原件总额须为正且可定位。只有同一原件、日期及金额唯一匹配了模型内含回执，才将该笔从“尚未计入模型”的金额中排除，避免重复扣减；不能据此填发行人自行派发的到账日，也不能宣称期间分红已全覆盖或放行当前价。正例：原件总额匹配但付款仍待核；反例：改总额、日期或原件哈希后拒绝。不把中登计划付款日当实收。见[适配器](https://github.com/MingMingLiu0112/value-investment/blob/eb431de25afbf1841d2ea2afe03a78fe6a3b917c/src/value_investment_agent/application/research/f2_cash_entitlement_v2.py#L5-L36)及[原件与兑付边界测试](https://github.com/MingMingLiu0112/value-investment/blob/eb431de25afbf1841d2ea2afe03a78fe6a3b917c/tests/test_f2_cash_entitlement_v2.py#L38-L123)。

五维通过后仍须核对模型采用和显式价格政策、阈值理由及有效期；不能以旧历史政策自动续期、浏览器补公式或强加统一安全边际。保留 `UNASSESSABLE` 与经核查后 `NO_TRADE` 的区别，缺项不给当前条件价。历史未批准参考线 ≠ 当前可比值 ≠ 买入许可。

验证至少包含同候选五项齐备的正向走查和错配/漏覆盖的拒绝；合成正例只证合同，真实业务资格另验。输出候选绑定、五维、衍生结论和下一项待补证据，`action=no_order`。

入口：[五维对齐](../../../src/value_investment_agent/application/research/pending_candidate_alignment.py) · [E2 报价局部校验](../../../src/value_investment_agent/application/product/first_input_quote_alignment_v1.py) · [价格政策](../../../src/value_investment_agent/domain/decision/value_price_policy.py)。
