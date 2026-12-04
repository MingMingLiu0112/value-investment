"""Retained actual board disclosures; synthetic mutations are TEST_ONLY."""
import os
import re
from pathlib import Path
from hashlib import sha256
import pytest
from value_investment_agent.infrastructure.filings.board_resolution_terms_v1 import parse_board_resolution_terms as parse

ORIGINALS = {'1225644520': {'ref': {'id': 'cninfo:1225644520', 'path': 'runtime/value-600887-event-recovery/20261115T162847755446Z/600887-1225644520.pdf', 'sha256': '6649a6b67908e1306edaa84092c38bdb74f1bb091cb613f2bc404baea27bb87e', 'source_url': 'https://static.cninfo.com.cn/finalpage/2026-10-30/1225644520.PDF'}, 'published': '2026-10-30', 'pages': ['1\r\n证券代码：600887 证券简称：伊利股份 公告编号：临 2026-080\r\n内蒙古伊利实业集团股份有限公司\r\n第十二届董事会第二次会议决议公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 一、董事会会议召开情况\r\n内蒙古伊利实业集团股份有限公司（简称“公司”）第十二届董事会\r\n第二次会议于 2026 年 10 月 28 日（星期三）以通讯方式召开。本次会议\r\n通知于 2026 年 10 月 18 日以邮件方式发出，会议应当出席的董事十一名，\r\n实际出席会议的董事十一名。会议符合《公司法》《公司章程》的规定，\r\n合法有效。\r\n二、董事会会议审议情况\r\n会议审议并通过了以下议案，形成如下决议：\r\n（一）审议并通过了《公司 2026 年第三季度报告》（具体内容详见\r\n上海证券交易所网站 www.sse.com.cn）；\r\n本议案已经董事会审计委员会审议通过，并同意提交董事会审议。\r\n表决结果：同意11票，反对0票，弃权0票。\r\n（二）审议并通过了《公司 2026 年中期利润分配预案》（具体内容\r\n详见上海证券交易所网站 www.sse.com.cn）；\r\n本议案已经董事会审计委员会审议通过，并同意提交董事会审议。\r\n表决结果：同意11票，反对0票，弃权0票。\r\n本议案需提交股东会审议。\r\n（三）审议并通过了《公司关于召开 2026 年第二次临时股东会的议\r\n案》。\r\n董事会提议于 2026 年 11 月 20 日（星期五）召开公司 2026 年第二', '2\r\n次临时股东会，会议通知详见上海证券交易所网站（www.sse.com.cn）。\r\n表决结果：同意11票，反对0票，弃权0票。\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二○二六年十月三十日']}, '1225511485': {'ref': {'id': 'cninfo:1225511485', 'path': 'runtime/d2-full-event-window-20261011/600887-v1/600887-1225511485.pdf', 'sha256': '77b0025534be78d6cd5d8efeae8d0b43b77d03921a214820280bbe8a02d0d63d', 'source_url': 'https://static.cninfo.com.cn/finalpage/2026-08-27/1225511485.PDF'}, 'published': '2026-08-27', 'pages': ['1\r\n证券代码：600887 证券简称：伊利股份 公告编号：临 2026-054\r\n内蒙古伊利实业集团股份有限公司\r\n第十二届董事会第一次会议决议公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 一、董事会会议召开情况\r\n内蒙古伊利实业集团股份有限公司（简称“公司”）第十二届董事会\r\n第一次会议于 2026 年 8 月 25 日（星期二）上午 9:00 在公司五楼会议室\r\n以现场和通讯相结合的方式召开。本次会议通知于 2026 年 8 月 15 日以\r\n邮件方式发出，会议应当出席的董事十一名，实际出席会议的董事十一\r\n名。会议由董事长潘刚先生主持，财务负责人、董事会秘书列席了会议。\r\n会议符合《公司法》《公司章程》的规定，合法有效。\r\n二、董事会会议审议情况\r\n会议审议并通过了以下议案，形成如下决议：\r\n（一）审议并通过了《公司 2026 年半年度报告及摘要》（具体内容\r\n详见上海证券交易所网站 www.sse.com.cn）；\r\n本议案已经董事会审计委员会审议通过，并同意提交董事会审议。\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n（二）审议并通过了《公司关于<2026 年半年度募集资金存放、管理\r\n与实际使用情况的专项报告>的议案》（具体内容详见上海证券交易所网\r\n站 www.sse.com.cn）；\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n（三）审议并通过了《公司关于计提资产减值准备的议案》（具体\r\n内容详见上海证券交易所网站 www.sse.com.cn）。\r\n本议案已经董事会审计委员会审议通过，并同意提交董事会审议。', '2\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二〇二六年八月二十七日']}, '1225511466': {'ref': {'id': 'cninfo:1225511466', 'path': 'runtime/d2-full-event-window-20261011/600887-v1/600887-1225511466.pdf', 'sha256': '154e9f61da262b53a84d6d3123c8439f81ad1ab7ffcbe66249c3cd280745235e', 'source_url': 'https://static.cninfo.com.cn/finalpage/2026-08-27/1225511466.PDF'}, 'published': '2026-08-27', 'pages': ['1\r\n证券代码：600887 证券简称：伊利股份 公告编号：临 2026-058\r\n内蒙古伊利实业集团股份有限公司\r\n第十二届董事会临时会议决议公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 一、董事会会议召开情况\r\n内蒙古伊利实业集团股份有限公司（简称“公司”）第十二届董事会\r\n临时会议于2026年8月25日（星期二）以通讯方式召开。本次会议通知于\r\n2026年8月25日以邮件方式发出，会议应当出席的董事十一名，实际出席\r\n会议的董事十一名。会议符合《公司法》《公司章程》的规定，合法有效。\r\n二、董事会会议审议情况\r\n会议逐项审议通过了以下议案，形成如下决议：\r\n（一）审议并通过了《关于以集中竞价交易方式回购公司股份方案\r\n的议案》；\r\n详细内容请见公司在上海证券交易所网站（www.sse.com.cn）上同\r\n日公布的《内蒙古伊利实业集团股份有限公司关于以集中竞价交易方式\r\n回购公司股份方案的公告》。\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n本议案需提交股东会审议。\r\n（二）审议并通过了《公司关于召开 2026 年第一次临时股东会的议\r\n案》。\r\n董事会提议于 2026 年 9 月 16 日（星期三）召开公司 2026 年第一次\r\n临时股东会，会议通知详见上海证券交易所网站（www.sse.com.cn）。', '2\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二〇二六年八月二十七日']}, '1225338019': {'ref': {'id': 'cninfo:1225338019', 'path': 'runtime/direct-cash-600887-recovery-20261117T172437931869Z-073bd450-full-window/600887-1225338019.pdf', 'sha256': '11bb247612e678aea2c72cb7199457401bb5df3b224110c3290fff6913011337', 'source_url': 'https://static.cninfo.com.cn/finalpage/2026-05-30/1225338019.PDF'}, 'published': '2026-05-30', 'pages': ['1\r\n证券代码：600887 证券简称：伊利股份 公告编号：临 2026-040\r\n内蒙古伊利实业集团股份有限公司\r\n第十二届董事会临时会议决议公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 一、董事会会议召开情况\r\n内蒙古伊利实业集团股份有限公司（简称“公司”）第十二届董事\r\n会临时会议于2026年5月29日（星期五）以通讯方式召开。本次会议通知\r\n于2026年5月24日以邮件方式发出，会议应当出席的董事十一名，实际出\r\n席会议的董事十一名。会议符合《公司法》《公司章程》的规定，合法有\r\n效。\r\n二、董事会会议审议情况\r\n会议审议并通过了以下议案，形成如下决议：\r\n审议并通过了《内蒙古伊利实业集团股份有限公司第六期长期服务\r\n计划》。\r\n《内蒙古伊利实业集团股份有限公司长期服务计划》（简称“长期\r\n服务计划”）已于2020年9月25日经公司2020年第一次临时股东大会审议\r\n通过。\r\n根据长期服务计划的相关规定，公司第六期长期服务计划具体内容\r\n如下：\r\n1、第六期长期服务计划的资金来源为员工的合法薪酬与奖金额度，\r\n资金总额为285,700,000元；\r\n2、第六期长期服务计划股票来源于二级市场购买；\r\n3、第六期长期服务计划标的股票的锁定期为12个月，自公司公告标\r\n的股票登记至当期计划时起计算；', '2\r\n4、第六期长期服务计划经公司董事会审议通过后6个月内完成购买；\r\n5、第六期长期服务计划参与人的持有情况如下：\r\n持有人 持有份额（份）\r\n占第六期长期服务计划\r\n总份额的比例（%）\r\n潘刚、王晓刚、闫俊荣、张丽、\r\n张聪、张占强、邱向敏（共 7 人）\r\n85,420,000 29.90\r\n其他员工 387 人 200,280,000 70.10\r\n合计 394 人 285,700,000 100\r\n董事潘刚、王晓刚、闫俊荣、张丽、张聪回避了对该议案的表决，\r\n表决结果：同意 6 票，反对 0 票，弃权 0 票，回避 5 票。\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二○二六年五月三十日']}, '1225322140': {'ref': {'id': 'cninfo:1225322140', 'path': 'runtime/direct-cash-600887-recovery-20261117T172437931869Z-073bd450-full-window/600887-1225322140.pdf', 'sha256': '3c8c40174619b2bb9e6a083dd62476d64d0dcf98b0cae8c5dd11ce849b1b7917', 'source_url': 'https://static.cninfo.com.cn/finalpage/2026-05-22/1225322140.PDF'}, 'published': '2026-05-22', 'pages': ['1\r\n证券代码：600887 证券简称：伊利股份 公告编号：临 2026-037\r\n内蒙古伊利实业集团股份有限公司\r\n第十二届董事会临时会议决议公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 一、董事会会议召开情况\r\n内蒙古伊利实业集团股份有限公司（简称“公司”）第十二届董事会\r\n临时会议于2026年5月21日（星期四）以通讯方式召开。本次会议通知于\r\n2026年5月20日以邮件方式发出，会议应当出席的董事十一名，实际出席\r\n会议的董事十一名。会议符合《公司法》《公司章程》的规定，合法有效。\r\n二、董事会会议审议情况\r\n会议审议并通过了以下议案，形成如下决议：\r\n（一）审议并通过了《关于选举公司第十二届董事会董事长及确定\r\n执行董事的议案》；\r\n根据《公司法》《公司章程》的有关规定，公司董事会选举潘刚为公\r\n司第十二届董事会董事长，确认潘刚、王晓刚、闫俊荣、张丽、张聪为\r\n公司执行董事。\r\n表决结果：同意11票，反对0票，弃权0票。\r\n（二）审议并通过了《关于公司董事会专门委员会换届选举的议案》。\r\n根据《公司法》《上市公司治理准则》《公司章程》的有关规定，\r\n由公司董事长提名，公司董事会选举以下董事为公司第十二届董事会专\r\n门委员会委员及主任委员（召集人）：选举潘刚、王晓刚、闫俊荣、张\r\n丽、高振宇、吕刚、马剑（独立董事）、范文娟（独立董事）为战略与\r\n可持续发展委员会委员，并选举潘刚为战略与可持续发展委员会主任委\r\n员；选举王颖（独立董事）、张宏（独立董事）、潘刚为提名委员会委', '2\r\n员，并选举王颖为提名委员会主任委员；选举张宏（独立董事）、王颖\r\n（独立董事）、范文娟（独立董事）为薪酬与考核委员会委员，并选举\r\n张宏为薪酬与考核委员会主任委员；选举范文娟（独立董事）、张宏（独\r\n立董事）、王颖（独立董事）为审计委员会委员，并选举范文娟为审计\r\n委员会主任委员。\r\n表决结果：同意11票，反对0票，弃权0票。\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二○二六年五月二十二日']}, '1225259570': {'ref': {'id': 'cninfo:1225259570', 'path': 'runtime/direct-cash-600887-recovery-20261117T172437931869Z-073bd450-full-window/600887-1225259570.pdf', 'sha256': '7369a05f737a7c786b226237a5149d59b0a243619bc005a5a94e660bae94f697', 'source_url': 'https://static.cninfo.com.cn/finalpage/2026-04-30/1225259570.PDF'}, 'published': '2026-04-30', 'pages': ['1\r\n证券代码：600887 证券简称：伊利股份 公告编号：临 2026-019\r\n内蒙古伊利实业集团股份有限公司\r\n第十一届董事会第九次会议决议公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 一、董事会会议召开情况\r\n内蒙古伊利实业集团股份有限公司（简称“公司”）第十一届董事会第\r\n九次会议于 2026 年 4 月 28 日（星期二）上午在公司五楼会议室以现场方\r\n式召开。本次会议通知于 2026 年 4 月 18 日以邮件方式发出，会议应当出\r\n席的董事十一名，实际出席会议的董事十一名，其中董事高振宇先生因事\r\n未能亲自出席本次会议，委托董事吕刚先生代为出席并行使表决权。会议\r\n由董事长潘刚先生主持，董事会秘书列席了会议。会议符合《公司法》《公\r\n司章程》的有关规定，合法有效。\r\n二、董事会会议审议情况\r\n会议审议并通过了以下议案，形成如下决议：\r\n（一）审议并通过了《公司 2025 年年度报告及摘要》（具体内容详\r\n见上海证券交易所网站 www.sse.com.cn）；\r\n本议案已经董事会审计委员会审议通过，并同意提交董事会审议。\r\n表决结果：同意11票，反对0票，弃权0票。\r\n（二）审议并通过了《公司 2025 年度董事会工作报告》；\r\n表决结果：同意11票，反对0票，弃权0票。\r\n本议案需提交股东会审议。\r\n（三）审议并通过了《公司 2026 年度经营计划与投资方案》；\r\n表决结果：同意11票，反对0票，弃权0票。\r\n（四）审议并通过了《公司 2025 年度财务决算与 2026 年度财务预\r\n算方案》；', '2\r\n表决结果：同意11票，反对0票，弃权0票。\r\n（五）审议并通过了《公司 2025 年度利润分配预案》（具体内容详见\r\n上海证券交易所网站 www.sse.com.cn）；\r\n本议案已经董事会审计委员会审议通过，并同意提交董事会审议。\r\n表决结果：同意11票，反对0票，弃权0票。\r\n本议案需提交股东会审议。\r\n（六）审议并通过了《公司 2025 年度内部控制评价报告》（具体内\r\n容详见上海证券交易所网站 www.sse.com.cn）；\r\n本议案已经董事会审计委员会审议通过，并同意提交董事会审议。\r\n表决结果：同意11票，反对0票，弃权0票。\r\n（七）审议并通过了《公司 2025 年度内部控制审计报告》（具体内\r\n容详见上海证券交易所网站 www.sse.com.cn）；\r\n本议案已经董事会审计委员会审议通过，并同意提交董事会审议。\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n（八）审议并通过了《公司 2025 年度可持续发展报告》（具体内容\r\n详见上海证券交易所网站 www.sse.com.cn）；\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n（九）审议并通过了《公司 2025 年度独立董事述职报告》（具体内\r\n容详见上海证券交易所网站 www.sse.com.cn）；\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n本议案需提交股东会审议。\r\n（十）审议并通过了《公司董事会审计委员会 2025 年度履职情况报\r\n告》（具体内容详见上海证券交易所网站 www.sse.com.cn）；\r\n本议案已经董事会审计委员会审议通过，并同意提交董事会审议。\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n（十一）审议并通过了《关于确认公司高级管理人员 2025 年度薪酬', '3\r\n的议案》；\r\n本议案已经董事会薪酬与考核委员会审议通过，并同意提交董事会\r\n审议。\r\n董事潘刚、赵成霞、王晓刚回避了该议案的表决，表决结果：同意 8\r\n票，反对 0 票，弃权 0 票，回避 3 票。\r\n（十二）审议并通过了《关于公司董事会换届选举非独立董事的议\r\n案》；\r\n鉴于公司第十一届董事会任期已满，需换届选举。为保证公司各项\r\n工作的顺利进行，根据《公司法》《公司章程》的有关规定，公司董事会\r\n提名潘刚、王晓刚、闫俊荣、高振宇、吕刚为公司第十二届董事会非独\r\n立董事候选人（附：公司第十二届董事会非独立董事候选人简历）。上述\r\n被提名人作为公司第十二届董事会非独立董事候选人需提交公司 2025\r\n年年度股东会选举。\r\n本议案已经董事会提名委员会审议通过，并同意提交董事会审议。\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n本议案需提交股东会审议。\r\n（十三）审议并通过了《关于公司董事会换届选举独立董事的议案》；\r\n鉴于公司第十一届董事会任期已满，需换届选举。为保证公司各项\r\n工作的顺利进行，根据《公司法》《公司章程》的有关规定，公司董事会\r\n提名张宏、马剑、王颖、范文娟为公司第十二届董事会独立董事候选人\r\n（附：公司第十二届董事会独立董事候选人简历）。上述被提名人作为公\r\n司第十二届董事会独立董事候选人，任职资格已经上海证券交易所审核\r\n无异议。\r\n本议案已经董事会提名委员会审议通过，并同意提交董事会审议。\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n本议案需提交股东会审议。', '4\r\n上述非独立董事候选人、独立董事候选人经公司股东会选举通过后，\r\n将与经公司职工代表大会选举产生的职工代表董事共同组成公司第十二\r\n届董事会。\r\n（十四）审议了《关于公司董事会董事津贴的议案》；\r\n结合公司实际情况和长远发展，公司第十二届董事会非独立董事津\r\n贴拟定为 25 万元人民币/年，独立董事津贴拟定为 30 万元人民币/年。\r\n本议案已经董事会薪酬与考核委员会审议，全体委员回避了该议案\r\n的表决，直接提交董事会审议。\r\n公司全体董事回避了该议案的表决，该议案将直接提交股东会审议。\r\n表决结果：同意 0 票，反对 0 票，弃权 0 票，回避 11 票。\r\n（十五）审议并通过了《公司关于授权全资子公司内蒙古惠商融资\r\n担保有限公司 2026 年为产业链上下游合作伙伴提供担保的议案》（具体\r\n内容详见上海证券交易所网站 www.sse.com.cn）；\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n本议案需提交股东会审议。\r\n（十六）审议并通过了《公司关于为全资子公司提供担保的议案》\r\n（具体内容详见上海证券交易所网站 www.sse.com.cn）；\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n本议案需提交股东会审议。\r\n（十七）审议并通过了《公司关于为控股子公司提供担保的议案》\r\n（具体内容详见上海证券交易所网站 www.sse.com.cn）；\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n本议案需提交股东会审议。\r\n（十八）审议并通过了《公司关于为呼和浩特市伊兴奶业投资管理\r\n有限公司提供担保的议案》（具体内容详见上海证券交易所网站\r\nwww.sse.com.cn）；', '5\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n本议案需提交股东会审议。\r\n（十九）审议并通过了《公司关于申请注册发行多品种债务融资工\r\n具（DFI）的议案》（具体内容详见上海证券交易所网站 www.sse.com.cn）；\r\n本议案已经董事会审计委员会审议通过，并同意提交董事会审议。\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n本议案需提交股东会审议。\r\n（二十）审议并通过了《公司关于子公司开展期货和衍生品套期保\r\n值业务的议案》（具体内容详见上海证券交易所网站 www.sse.com.cn）；\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n本议案需提交股东会审议。\r\n（二十一）审议并通过了《公司关于<2025 年度募集资金存放、管理\r\n与实际使用情况的专项报告>的议案》（具体内容详见上海证券交易所网\r\n站 www.sse.com.cn）；\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n（二十二）审议了《公司董事薪酬管理办法》（具体内容详见上海\r\n证券交易所网站 www.sse.com.cn）；\r\n本议案已经董事会薪酬与考核委员会审议，全体委员回避了该议案\r\n的表决，直接提交董事会审议。\r\n公司全体董事回避了该议案的表决，该议案将直接提交股东会审议。\r\n表决结果：同意 0 票，反对 0 票，弃权 0 票，回避 11 票。\r\n（二十三）审议并通过了《公司高级管理人员薪酬管理办法》（具\r\n体内容详见上海证券交易所网站 www.sse.com.cn）；\r\n本议案已经董事会薪酬与考核委员会审议通过，并同意提交董事会\r\n审议。\r\n董事潘刚、赵成霞、王晓刚回避了该议案的表决，表决结果：同意 8', '6\r\n票，反对 0 票，弃权 0 票，回避 3 票。\r\n（二十四）审议并通过了《公司董事、高级管理人员所持公司股份\r\n及 其 变 动 管 理 制 度 》 （ 具 体 内 容 详 见 上 海 证 券 交 易 所 网 站\r\nwww.sse.com.cn）；\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n（二十五）审议并通过了《公司 2023 年持股计划（第三期）》；\r\n《内蒙古伊利实业集团股份有限公司 2023 年持股计划》（简称\r\n“《2023 年持股计划》”）已于 2023 年 8 月 15 日经公司 2023 年第一\r\n次临时股东大会审议通过，根据《2023 年持股计划》和相关股东大会决\r\n议，该持股计划将分十期实施，由公司董事会根据股东大会的授权审议\r\n后续各期持股计划。\r\n根据《2023 年持股计划》的规定，公司董事会拟订 2023 年持股计划\r\n（第三期）具体内容如下：\r\n1、2023 年持股计划（第三期）的资金来源：根据《2023 年持股计\r\n划》规定，本期持股计划奖励金扣除个人所得税后划入资金账户的资金\r\n总额为人民币 225,018,899.80 元；\r\n2、2023 年持股计划（第三期）股票来源于二级市场购买；\r\n3、2023 年持股计划（第三期）的存续期为 24 个月，自公司公告标\r\n的股票登记至当期持股计划之日起算；\r\n4、2023 年持股计划（第三期）所获标的股票的锁定期为 12 个月，\r\n自公司公告标的股票登记至当期持股计划之日起算；\r\n5、2023 年持股计划（第三期）经董事会审议通过后 6 个月内完成购\r\n买；\r\n6、2023 年持股计划（第三期）参与人的持有情况如下：\r\n持有人 持有份额（份） 占持股计划总份额的比例（%）\r\n潘刚、赵成霞、王晓刚、赵英、\r\n王燕芳、邱向敏（共 6 人）\r\n67,279,761.15 29.90', '7\r\n其他员工 390 人 157,739,138.65 70.10\r\n合计 396 人 225,018,899.80 100\r\n董事潘刚、赵成霞、王晓刚、赵英、王燕芳回避了该议案的表决，表\r\n决结果：同意 6 票，反对 0 票，弃权 0 票，回避 5 票。\r\n（二十六）审议并通过了《公司关于续聘会计师事务所的议案》（具\r\n体内容详见上海证券交易所网站 www.sse.com.cn）；\r\n本议案已经董事会审计委员会审议通过，并同意提交董事会审议。\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n本议案需提交股东会审议。\r\n（二十七）审议并通过了《公司 2026 年第一季度报告》（具体内容\r\n详见上海证券交易所网站 www.sse.com.cn）；\r\n本议案已经董事会审计委员会审议通过，并同意提交董事会审议。\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n（二十八）审议并通过了《公司关于召开 2025 年年度股东会的议\r\n案》。\r\n董事会提议于 2026 年 5 月 20 日（星期三）召开公司 2025 年年度股\r\n东会，会议通知详见上海证券交易所网站（www.sse.com.cn）。\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二○二六年四月三十日', '8\r\n内蒙古伊利实业集团股份有限公司\r\n第十二届董事会董事候选人简历\r\n一、第十二届董事会非独立董事候选人简历\r\n1、潘 刚，男，1970 年 7 月出生，汉族，经济学博士。公司董事长\r\n兼总裁。\r\n2、王晓刚，男，1973 年 8 月出生，汉族，工程硕士。历任公司监事\r\n会主席、董事、信息工程部总经理。现任公司董事、副总裁、工会委员会\r\n主席。\r\n3、闫俊荣，女，1972 年 1 月出生，汉族，大学本科。历任公司董事、\r\n冷饮事业部质量副总监、总裁办公室总监、总裁办公室副主任。现任公\r\n司总裁助理兼管理推进办公室主任。\r\n4、高振宇，男，1979 年 12 月出生，汉族，大学本科。历任内蒙古\r\n自治区呼和浩特市委办公室会议科科长、呼和浩特市委办公室副主任，\r\n呼和浩特市委副秘书长，呼和浩特市市政府驻京联络处党支部书记、主\r\n任。现任公司董事、内蒙古金融投资集团有限公司党委书记、董事长，\r\n呼和浩特投资有限责任公司董事长、总经理。\r\n5、吕 刚，男，1969 年 8 月出生，汉族，管理学硕士。历任公司独\r\n立董事、大连海特生态农业有限公司总裁、大连瑞昌融资租赁有限公司\r\n总经理。现任公司董事、大连连程企业管理发展有限公司总经理。\r\n二、第十二届董事会独立董事候选人简历\r\n1、张 宏，男，1960 年 5 月出生，汉族，工商管理硕士。历任中国\r\n建设银行信托投资公司证券部副总经理、国际业务部副总经理，北京国\r\n利能源投资有限公司副总经理，华澳国际信托有限公司总裁、监事长、\r\n董事长。\r\n2、马 剑，男，1971 年 2 月出生，汉族，工商管理硕士。历任北京', '9\r\n光大汇晨养老服务有限公司创始人、执行总裁。现任北京星剑康养产业\r\n有限公司总经理、北京时光智友科技发展有限公司董事长、北京怀柔熹\r\n年汇养老服务有限公司董事长。\r\n3、王 颖，女，1983 年 10 月出生，汉族，民商法硕士。历任华夏\r\n幸福基业股份有限公司商业事业部法务副总监、北京圆歌文化产业集团\r\n有限公司法务总监。现任北京中科中电能源科技有限公司法务总监。\r\n4、范文娟，女，1983 年 12 月出生，汉族，管理学博士。历任内蒙\r\n古农业大学经济管理学院会计系副主任、党支部书记。现任内蒙古农业\r\n大学经济管理学院会计学专业副教授、硕士研究生导师。\r\n高振宇先生与公司 5%以上股东呼和浩特投资有限责任公司存在关联\r\n关系，其他人员与公司其他董事、高级管理人员及持股 5%以上的股东不\r\n存在关联关系。以上人员不存在《公司法》《上海证券交易所股票上市\r\n规则》及《公司章程》的有关规定中不得担任董事的情形，未曾受到中\r\n国证监会及其他有关部门的处罚和证券交易所的惩戒，不存在因涉嫌犯\r\n罪被司法机关立案侦查或者涉嫌违法违规被中国证监会立案调查的情况，\r\n不存在重大失信等不良记录。']}, '1225259487': {'ref': {'id': 'cninfo:1225259487', 'path': 'runtime/direct-cash-600887-recovery-20261117T172437931869Z-073bd450-full-window/600887-1225259487.pdf', 'sha256': '6829d0971e65815a891631e7b3412de5d982195a6e7c37670cefefaccbfcad3f', 'source_url': 'https://static.cninfo.com.cn/finalpage/2026-04-30/1225259487.PDF'}, 'published': '2026-04-30', 'pages': ['1\r\n证券代码：600887 证券简称：伊利股份 公告编号：临 2026-033\r\n内蒙古伊利实业集团股份有限公司\r\n第十一届董事会临时会议决议公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 一、董事会会议召开情况\r\n内蒙古伊利实业集团股份有限公司（简称“公司”）第十一届董事会\r\n临时会议于2026年4月28日（星期二）在公司五楼会议室以现场方式召开。\r\n本次会议通知于2026年4月28日以邮件方式发出，会议应当出席的董事十\r\n一名，实际出席会议的董事十一名，其中董事高振宇先生因事未能亲自出\r\n席本次会议，委托董事吕刚先生代为出席并行使表决权。会议由董事长潘\r\n刚先生主持，董事会秘书列席了会议。会议符合《公司法》《公司章程》\r\n的规定，合法有效。\r\n二、董事会会议审议情况\r\n会议审议并通过了以下议案，形成如下决议：\r\n（一）审议并通过了《公司关于续聘总裁的议案》；\r\n因公司经营管理需要，根据《公司法》《上海证券交易所股票上市规\r\n则》（简称“《股票上市规则》”）及《公司章程》的有关规定，经公司董\r\n事会提名，续聘潘刚先生为公司总裁，任期五年。\r\n本议案已经董事会提名委员会审议通过，并同意提交董事会审议。\r\n董事潘刚先生回避了对该议案的表决，表决结果：同意 10 票，反对\r\n0 票，弃权 0 票，回避 1 票。\r\n（二）审议并通过了《公司关于续聘副总裁的议案》；\r\n因公司经营管理需要，根据《公司法》《股票上市规则》及《公司章\r\n程》的有关规定，经公司总裁提名，续聘王晓刚先生为公司副总裁，任\r\n期五年。', '2\r\n本议案已经董事会提名委员会审议通过，并同意提交董事会审议。\r\n董事王晓刚先生回避了对该议案的表决，表决结果：同意 10 票，反\r\n对 0 票，弃权 0 票，回避 1 票。\r\n（三）审议并通过了《公司关于续聘董事会秘书的议案》；\r\n因公司经营管理需要，根据《公司法》《股票上市规则》及《公司章\r\n程》的有关规定，经公司董事长提名，续聘邱向敏先生为公司董事会秘\r\n书，任期五年。\r\n本议案已经董事会提名委员会审议通过，并同意提交董事会审议。\r\n表决结果：同意 11 票，反对 0 票，弃权 0 票。\r\n（四）审议并通过了《公司关于聘任财务负责人的议案》。\r\n赵成霞女士因到龄退休辞去公司财务负责人职务，为保障公司财务\r\n管理工作的有序开展，根据《公司法》《股票上市规则》及《公司章程》\r\n的有关规定，经公司总裁提名，聘任张占强先生为公司财务负责人，任\r\n期五年。\r\n本议案已经董事会提名委员会、审计委员会审议通过，并同意提交\r\n董事会审议。\r\n表决结果：同意11票，反对0票，弃权0票。\r\n具体内容详见公司于 2026 年 4 月 30 日在上海证券交易所网站\r\n（http://www.sse.com.cn）披露的《公司关于续聘高级管理人员及变更\r\n财务负责人的公告》。\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二○二六年四月三十日']}}

EXPECTED = {"1225644520": (3, True), "1225511485": (3, True), "1225511466": (2, True),
            "1225338019": (1, True), "1225322140": (2, False), "1225259570": (28, False), "1225259487": (4, False)}

@pytest.mark.parametrize("key", ORIGINALS)
def test_real_derived_complete_or_explicit_partial(key):
    f = ORIGINALS[key]
    r = parse(f["pages"], symbol="600887")
    count, complete = EXPECTED[key]
    assert len(r["terms"]["agendas"]) == count
    assert r["source_terms_complete"] is complete
    assert r["status"] == ("SOURCE_TERMS_VERIFIED" if complete else "PARTIALLY_VERIFIED_SOURCE_TERMS")
    assert bool(r["unresolved_clauses"]) is not complete
    assert r["published_date"] == f["published"]
    assert r["terms"]["economic_impact_status"] == "UNASSESSED"
    assert r["terms"]["execution_status"] == "NOT_EVIDENCED_BY_RESOLUTION"
    assert r["effective_date"] is None and r["action"] == "no_order"
    assert "approved" not in r and "capital_continuity" not in r
    for agenda in r["terms"]["agendas"]:
        assert sum(agenda["votes"].values()) == r["terms"]["represented_directors"]
    for e in r["evidence_excerpts"]:
        assert e["text"] in f["pages"][e["physical_page"] - 1]
    assert r["physical_pages"] == list(range(1, len(f["pages"]) + 1))


def compact(key="1225644520"):
    return [str(i) + "\n" + re.sub(r"\s+", "", re.sub(r"^\s*[0-9]+\s*[\r\n]+", "", p))
            for i, p in enumerate(ORIGINALS[key]["pages"], 1)]


def mutate(old, new, key="1225644520"):
    pages = compact(key)
    for i, p in enumerate(pages):
        if old in p:
            pages[i] = p.replace(old, new, 1)
            return pages
    raise AssertionError(old)


@pytest.mark.parametrize("old,new", [
    ("600887", "600888"),
    ("临2026-080", "临2025-080"),
    ("2026年10月28日", "2026年10月29日"),
    ("2026年10月18日", "2026年10月29日"),
    ("二○二六年十月三十日", "二○二六年十月二十七日"),
    ("实际出席会议的董事十一名", "实际出席会议的董事十名"),
    ("同意11票", "同意10票"),
    ("同意11票，反对0票", "同意10票，反对1票"),
    ("（二）审议", "（四）审议"),
    ("表决结果：同意11票，反对0票，弃权0票。", ""),
    ("2026年11月20日", "2026年11月21日"),
])
def test_identity_dates_sequence_and_vote_conflicts_reject(old, new):
    with pytest.raises(ValueError):
        parse(mutate(old, new), symbol="600887")


@pytest.mark.parametrize("anchor", ["表决结果：", "本议案需提交股东会审议。", "特此公告"])
def test_unknown_additional_terms_cannot_be_complete(anchor):
    pages = mutate(anchor, "另有资本增资与资金用途条款待核。" + anchor)
    r = parse(pages, symbol="600887")
    assert r["status"] == "PARTIALLY_VERIFIED_SOURCE_TERMS"
    assert not r["source_terms_complete"]
    assert any("资本增资" in u["text"] for u in r["unresolved_clauses"])


def test_unrecognized_appendix_retained_partial():
    pages = compact() + ["3\n附加安排：新增转股权利。"]
    r = parse(pages, symbol="600887")
    assert "BOARD_TERMS_APPENDIX_UNVERIFIED" in r["reason_codes"]
    assert r["physical_pages"] == [1, 2, 3]


def test_annual_recusal_not_passage_and_appendix_not_skipped():
    r = parse(ORIGINALS["1225259570"]["pages"], symbol="600887")
    a = r["terms"]["agendas"][13]
    assert a["stated_disposition"] == "DELIBERATED_ONLY"
    assert a["votes"] == dict(yes=0, no=0, abstain=0, recused=11)
    assert "BOARD_TERMS_APPENDIX_UNVERIFIED" in r["reason_codes"]
    assert any("225,018,899.80" in a["original_text"] for a in r["terms"]["agendas"])
    assert "funds_received_cny" not in r["terms"]


def test_shared_clauses_resolve_without_swallowing_economic_terms():
    r = parse(ORIGINALS['1225259570']['pages'], symbol='600887')
    agendas = r['terms']['agendas']
    assert sum(a['source_terms_complete'] for a in agendas) == 24
    assert 'BOARD_TERMS_RECUSAL_DETAILS_UNVERIFIED' not in r['reason_codes']
    assert r['status'] == 'PARTIALLY_VERIFIED_SOURCE_TERMS'
    assert [a['ordinal'] for a in agendas if not a['source_terms_complete']] == [12, 13, 14, 25]
    facts = agendas[10]['clause_facts']
    recusal = next(f for f in facts if f['kind'] == 'DIRECTOR_RECUSAL_AS_DISCLOSED')
    assert recusal['names'] == ['潘刚', '赵成霞', '王晓刚']
    assert next(f for f in facts if f['kind'] == 'COMMITTEE_OPINION_AS_DISCLOSED')['disposition'] == 'PASSED_REFERRED_TO_BOARD'
    full_recusal = agendas[21]
    assert full_recusal['source_terms_complete']
    assert full_recusal['shareholder_submission_stated'] is True
    assert full_recusal['stated_disposition'] == 'DELIBERATED_ONLY'
    assert any(f.get('disposition') == 'ALL_RECUSED_REFERRED_TO_BOARD' for f in full_recusal['clause_facts'])
    assert any(f.get('proposed_date') == '2026-05-20' for f in agendas[27]['clause_facts'])
    assert any('25万元' in u['text'] for u in r['unresolved_clauses'])
    assert any('分十期实施' in u['text'] for u in r['unresolved_clauses'])
    assert any(f.get('budget_cny') == '225018899.80' for f in agendas[24]['clause_facts'])


def test_service_plan_budget_and_prior_authorization_are_disclosed_facts():
    r = parse(ORIGINALS['1225338019']['pages'], symbol='600887')
    assert not r['unresolved_clauses']
    a = r['terms']['agendas'][0]
    assert next(f for f in a['clause_facts'] if f['kind'] == 'DIRECTOR_RECUSAL_AS_DISCLOSED')['names'] == ['潘刚', '王晓刚', '闫俊荣', '张丽', '张聪']
    assert a['source_terms_complete']
    budget = next(f for f in a['clause_facts'] if f['kind'] == 'EMPLOYEE_PLAN_BUDGET_AND_TERMS_AS_RESOLVED')
    assert budget['budget_cny'] == '285700000'
    assert budget['named_units'] == '85420000' and budget['other_units'] == '200280000'
    assert budget['total_holder_count'] == 394 and budget['unit_scope'] == 'PLAN_UNITS_NOT_ISSUER_SHARES'
    assert budget['lock_months'] == 12 and budget['purchase_deadline_months_after_board_resolution'] == 6
    assert budget['execution_status'] == 'RESOLUTION_ONLY_NOT_PAYMENT_OR_PURCHASE_VERIFIED'
    authorization = next(f for f in a['clause_facts'] if f['kind'] == 'PRIOR_PLAN_AUTHORIZATION_AS_DISCLOSED')
    assert authorization['authorization_date'] == '2020-09-25'
    assert authorization['independently_verified'] is False


@pytest.mark.parametrize('old,new', [
    ('285,700,000元', '285,700,001元'),
    ('85,420,000', '85,420,001'),
    ('共7人', '共8人'),
    ('合计394人', '合计395人'),
    ('29.90', '30.90'),
    ('锁定期为12个月', '锁定期为0个月'),
    ('通过后6个月', '通过后0个月'),
    ('2020年9月25日', '2027年9月25日'),
    ('《内蒙古伊利实业集团股份有限公司第六期', '《其他股份有限公司第六期'),
])
def test_plan_arithmetic_dates_and_term_conflicts_reject(old, new):
    with pytest.raises(ValueError):
        parse(mutate(old, new, key='1225338019'), symbol='600887')


@pytest.mark.parametrize('old,new', [
    ('员工的合法薪酬与奖金额度', '发行人新增借款'),
    ('股票来源于二级市场购买', '股票来源于新增股份发行'),
    ('2、第六期', '新增保底收益条款。2、第六期'),
    ('表决结果：', '新增担保100元。表决结果：'),
])
def test_unknown_plan_terms_remain_partial(old, new):
    pages = mutate(old, new, key='1225338019')
    r = parse(pages, symbol='600887')
    assert r['status'] == 'PARTIALLY_VERIFIED_SOURCE_TERMS'
    assert r['unresolved_clauses']


def test_consistent_plan_budget_changes_not_fixed_to_original_amount():
    pages = compact('1225338019')
    for old, new in [('285,700,000', '285,700,100'), ('200,280,000', '200,280,100')]:
        pages = [p.replace(old, new) for p in pages]
    r = parse(pages, symbol='600887')
    assert r['source_terms_complete']
    fact = next(f for f in r['terms']['agendas'][0]['clause_facts'] if 'budget_cny' in f)
    assert fact['budget_cny'] == '285700100' and fact['other_units'] == '200280100'


def test_incentive_duration_cannot_be_shorter_than_lock():
    with pytest.raises(ValueError, match='PLAN_DURATION_CONFLICT'):
        parse(mutate('存续期为24个月', '存续期为6个月', key='1225259570'), symbol='600887')


def test_appointment_gap_does_not_hide_later_committee_or_recusal_facts():
    r = parse(ORIGINALS['1225259487']['pages'], symbol='600887')
    assert len(r['unresolved_clauses']) == 4
    assert all('任期五年' in u['text'] for u in r['unresolved_clauses'])
    first = r['terms']['agendas'][0]
    assert next(f for f in first['clause_facts'] if f['kind'] == 'DIRECTOR_RECUSAL_AS_DISCLOSED')['names'] == ['潘刚']
    assert any(f.get('published_date') == '2026-04-30' for f in r['terms']['agendas'][3]['clause_facts'])


@pytest.mark.parametrize('old,new,reason', [
    ('董事潘刚、赵成霞、王晓刚回避', '董事潘刚、赵成霞回避', 'RECUSAL_COUNT_CONFLICT'),
    ('董事潘刚、赵成霞、王晓刚回避', '董事潘刚、潘刚、王晓刚回避', 'RECUSAL_NAMES_CONFLICT'),
    ('同意8票，反对0票，弃权0票，回避3票', '同意9票，反对0票，弃权0票，回避2票', 'RECUSAL_COUNT_CONFLICT'),
    ('2026年5月20日', '2026年5月21日', 'PROPOSED_MEETING_DATE_CONFLICT'),
])
def test_new_clause_conflicts_fail_closed(old, new, reason):
    with pytest.raises(ValueError, match=reason):
        parse(mutate(old, new, key='1225259570'), symbol='600887')


def test_recusal_names_are_not_pinned_to_real_people():
    pages = mutate('董事潘刚、赵成霞、王晓刚回避', '董事李明、张华、陈林回避', key='1225259570')
    a = parse(pages, symbol='600887')['terms']['agendas'][10]
    assert a['source_terms_complete']
    assert next(f for f in a['clause_facts'] if f['kind'] == 'DIRECTOR_RECUSAL_AS_DISCLOSED')['names'] == ['李明', '张华', '陈林']


def test_unknown_clause_between_known_clauses_remains_partial():
    pages = mutate('董事潘刚、赵成霞、王晓刚回避', '追加借款计划100元。董事潘刚、赵成霞、王晓刚回避', key='1225259570')
    r = parse(pages, symbol='600887')
    assert not r['terms']['agendas'][10]['source_terms_complete']
    assert any(u['scope'] == 'agenda_11' and u['text'] == '追加借款计划100元。' for u in r['unresolved_clauses'])


def test_new_title_and_consistent_vote_counts_not_pinned_to_symbol():
    pages = [p.replace("600887", "600999").replace("内蒙古伊利实业集团股份有限公司", "测试食品股份有限公司")
             .replace("十一名", "十名").replace("同意11票", "同意10票")
             .replace("公司2026年第三季度报告", "公司新增业务议案") for p in compact()]
    r = parse(pages, symbol="600999")
    assert r["source_terms_complete"]
    assert r["terms"]["agendas"][0]["title"] == "公司新增业务议案"
    assert r["terms"]["agendas"][0]["votes"]["yes"] == 10
    assert r["terms"]["economic_impact_status"] == "UNASSESSED"


@pytest.mark.parametrize("mode", ["missing", "reversed", "duplicated", "title"])
def test_complete_page_sequence(mode):
    p = ORIGINALS["1225644520"]["pages"]
    changed = {"missing": p[:1], "reversed": p[::-1], "duplicated": p + p[-1:], "title": ["董事会会议决议公告"]}[mode]
    with pytest.raises(ValueError):
        parse(changed, symbol="600887")


@pytest.mark.parametrize("key", ORIGINALS)
def test_real_pdf_explicit_opt_in(key):
    root = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not root:
        pytest.skip("Explicit F2_FINANCING_REAL_ROOT required")
    from value_investment_agent.infrastructure.filings.pdf_text import extract_pages
    f = ORIGINALS[key]
    p = Path(root) / f["ref"]["path"]
    assert sha256(p.read_bytes()).hexdigest() == f["ref"]["sha256"]
    assert parse(extract_pages(p), symbol="600887") == parse(f["pages"], symbol="600887")
