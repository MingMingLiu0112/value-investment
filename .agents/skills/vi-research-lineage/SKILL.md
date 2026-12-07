---
name: vi-research-lineage
description: 编译或审核 E2 新公司首编和 E1 既有研究后继。用于公告、财报或明确假设修订驱动的增量复核、冷重放与不可变版本差异。
---

# E1/E2：首编和有证据的后继

- **没有可消费旧候选走 E2。** 绑定证券、财务主体、C 画像、D2 封存经营及现金研究、来源清单和模型输入。用现有共享编译器；保留局部事实或模型不适用的拒绝，不从历史候选借批准、不写股票代码特例。
- **已有候选走 E1。** 冻结前驱与确切输入，识别真实新财报/公告、规则变更或有依据的假设修订。逐项写“原事实／假设 → 新证据 → 改变、保留或拒绝 → 逐年经营、分配和估值影响 → 重开条件”。有能力改变决策的是证据，不是价格变动、打印精度、延长有效期或改元数据。历史假设重放不得称作新公告。
- **按版本冷重放。** 核对证券、候选及 descriptor、来源字节、规则、会计口径和上海交易时点。来源变化/时间倒退/同名跨版本/损坏均明确拒绝。锁定的原件、批准回执和旧结果不覆盖、不改日期、不重签。先用同一共享内核独立复算前驱与后继，再用既有注册、API 和公司页核对消费的确切版本。
- **交付不同层级的结果。** 事实已接入、经济假设已采用、F1 有条件估值、F2 当前可比及人工批准分别记录。若没有有效的经济变化，可以保留已有研究并解释为何无需新候选；确实缺材料性的不得标“无影响”。

## 长期跟踪：公告发现不等于研究更新

- 跟踪名单独立于筛选与准入。区分“只读已登记证据”“明确发起公开公告核查”和“有证据的 E1 重算”。首次核查只说首次发现，不把存量公告写成今天发布；只有核验同一发行人的完整窗口和前次成功基线后，才能说覆盖期内无新增或变更。拉取失败、原件损坏或已见公告消失不得写成无变化；保留最后可信基线和待核事项，不自动重算或放行。
- 给有限窗口做跨期验收：固定起日、按上海日期推进的结束日和含首尾的上限会耗尽。正例用整 93 天及原件可重验的同窗复查；反例用第 94 天、缺页或换起日却接旧回执。若需跨窗，应另建可追溯的接续回执，核对发行人、连续覆盖、重叠去重及未结事项；不能改旧回执或静默截断。接续是验收要求，不是现有能力。
- [PR #5](https://github.com/MingMingLiu0112/value-investment/pull/5) 未合并快照：[窗口与前驱约束](https://github.com/MingMingLiu0112/value-investment/blob/a5526ce29aa33085df1c9838eadd030ed4dc29e1/src/value_investment_agent/application/research/long_term_public_task_v1.py#L73-L125)、[正反例](https://github.com/MingMingLiu0112/value-investment/blob/a5526ce29aa33085df1c9838eadd030ed4dc29e1/tests/test_long_term_public_update_v1.py#L74-L155)。[项目记载的 Windows 8001 验收](https://github.com/MingMingLiu0112/value-investment/blob/a5526ce29aa33085df1c9838eadd030ed4dc29e1/docs/current/core-value-development-plan.md#L1414-L1420)覆盖同窗复查、刷新读回及零新增模型费用；不覆盖跨窗续接、材料性、正式准入或 F2。

入口：[E1 测试](../../../tests/test_first_research_input_update_v1.py) · [E2 首编交付测试](../../../tests/test_first_input_delivery_v1.py) · [证据政策](../../../docs/data-and-evidence-policy.md)。
