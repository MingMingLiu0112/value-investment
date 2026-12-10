---
name: vi-web-acceptance
description: 验收 value-investment 的现有 Windows 8001 Web、G1 公司研究和 W1 模块工作台。用于用户实机操作、发布身份、API/UI 一致性和回退；不授权部署。
---

# G1/W1：从真实操作证明交付

1. 先对比目标提交、工作树、构建产物、运行版本和行为配置。入口以 [CLI 目录](../../../config/current-cli-entrypoints-v2.json) 为准；本项目正式本地 Web 默认用 8001，不因方便另造页面、状态库或端口。区分 API 自检、同 SHA CI、Windows 浏览器实机；`DIRTY` 或 `MISMATCH` 必须显式记录。未接入 Windows 时，只报能亲自核验的内容和项目记录。
2. 用既有入口按“用户动作 → 后端响应 → 页面证据 → 刷新结果”验收。典型路线：`/strategy/value` 选公司 → 查模型适用与公司事实 → 打开准确研究任务 → 查三情景和来源，或实质拒绝 → 查 F2 五维及未放行状态 → 刷新同一任务与结果。按任务范围选择实际操作；不为验证刷新另开付费任务。
3. 用 `/project` 展示当前模块目录的独立输入、流程和输出，列未完成缺口、拒绝理由、来源及验收办法；不同阶段或个股的案例放证据区，不用历史样本替代当前模块通过。金额、模型状态、事件与交易资格由后端产出，UI 不进行二次计算；保留未知与可定位原因。
4. 回执记前后端与运行身份、命令/环境、关联输入和结果版本、实际动作、状态和未测项。只读复核不写注册；若明确授权恢复，先备份并验证受保护来源与指针，隔离演练且用既有发布流程。Excel 是兼容/历史路径，不能以候选文件替换正式入口或覆盖手工记录。

**已登记研究的价格面板**（[PR #5](https://github.com/MingMingLiu0112/value-investment/pull/5) 未合并快照）：从当前估值取研究回执 SHA，传给单独加载的价格核验面板，不能只按股票代码对齐。预期 SHA 已知时，返回不同或缺失均应隐藏该面板的结果，提示重新读取研究，不另开模型任务。用同一证券的同回执可见、异回执隐藏作正反例；缺失 SHA 另验。已有[组件测试](https://github.com/MingMingLiu0112/value-investment/blob/e522ecd4b83867e612c478917bf139cfc24be9aa/web/tests/first-research-input-panel.test.tsx#L1164)覆盖同／异回执，[拒绝逻辑](https://github.com/MingMingLiu0112/value-investment/blob/e522ecd4b83867e612c478917bf139cfc24be9aa/web/src/components/FirstResearchInputPanel.tsx#L1491)同时覆盖已知预期但返回缺失。这不证明无预期 SHA 的路径已绑定，也不是 Windows 实机结果。

**旧 E1 解释的只读验收**（[PR #5](https://github.com/MingMingLiu0112/value-investment/pull/5) 未合并）：原生解释优先。旧 v1 可消费结果缺理由或反证时，只沿本次封存后继的回执 → 编译规格 → 假设原件补展示；核对同一证券、版本、状态、运行目录边界及原件哈希，并要求后继估值自身引用同一份假设。用正确来源可展开、同证券但错误哈希或估值未引用则只报不可核验作对照。保留三情景原始精度和空值，不从数值变化推断原因；刷新仍开同一任务与尝试，不写封存、不重跑。见[读取逻辑](https://github.com/MingMingLiu0112/value-investment/blob/a5526ce29aa33085df1c9838eadd030ed4dc29e1/src/value_investment_agent/presentation/web_api/value_workbench_routes.py#L105-L184)、[API 正反例](https://github.com/MingMingLiu0112/value-investment/blob/a5526ce29aa33085df1c9838eadd030ed4dc29e1/tests/web_api/test_value_transparent_workbench.py#L134-L194)和[项目记录的 8001 验收](https://github.com/MingMingLiu0112/value-investment/blob/a5526ce29aa33085df1c9838eadd030ed4dc29e1/docs/current/core-value-development-plan.md#L1450-L1453)。该实机记录对应 `1633dcfa`，配置仍为 `DIRTY`；[当前快照 Core CI](https://github.com/MingMingLiu0112/value-investment/actions/runs/47600527388) 和 [Web CI](https://github.com/MingMingLiu0112/value-investment/actions/runs/47600527421) 分开记，不作当前业务或人工批准的证明。

**并发时的只读验收**（PR #5 未合并快照）：发布者写入新尝试和切换可见指针不是同一步。读单个任务和读历史都应在同一把已有任务锁下读取可变状态，释放锁后再展开不可变产物；锁忙限时返回，不把正在写入判成损坏。正常用真实写入者停在指针切换前，验证 GET 不会读出中间状态；负例用写入者退出留下孤立版本，验证 GET 仍提示显式恢复、不创建目录或锁、不改文件。见[只读锁](https://github.com/MingMingLiu0112/value-investment/blob/eb431de25afbf1841d2ea2afe03a78fe6a3b917c/src/value_investment_agent/application/research/task_state_read_lock_v1.py#L9-L36)及[并发与恢复测试](https://github.com/MingMingLiu0112/value-investment/blob/eb431de25afbf1841d2ea2afe03a78fe6a3b917c/tests/web_api/test_value_task_read_lock.py#L71-L197)。[Core CI](https://github.com/MingMingLiu0112/value-investment/actions/runs/48022128665) 和 [Web CI](https://github.com/MingMingLiu0112/value-investment/actions/runs/48022128836) 属同一开发提交，不能当 Windows 锁或该提交已发布的证明。

验收分开报：代码/定向测试、分支 CI、Windows 行为、业务研究门、人工验收。HTTP 200 或 CI 绿灯不证明用户能操作，更不证明投资批准，`action=no_order`。

入口：[进度模块目录](../../../web/src/config/strategyArchitecture.v1.ts) · [运行身份 API](../../../src/value_investment_agent/presentation/web_api/runtime_identity.py) · [Web 验收](../../../docs/current/web-first-full-product-acceptance.md) · [恢复记录](../../../docs/current/closure-runtime-and-recovery.md)。
