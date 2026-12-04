"""Full bounded DFI registration layouts; no issuance or cash inference."""

from .operating_event_terms import _Original, _day
from decimal import Decimal
import re

SCHEMA = "financing-registration-terms-v1"
_ISSUER = r"(?P<issuer>[\u4e00-\u9fff]{4,50}股份有限公司)"
_MONEY = r"(?P<amount>[0-9]+(?:\.[0-9]+)?)亿元人民币"
_USE = r"(?:补充公司营运资金|偿还金融机构借款)(?:、(?:补充公司营运资金|偿还金融机构借款))?(?:及法律法规允许的其他用途)?"

_APPLICATION_SENTENCES = (
    r"证券代码:[0-9]{6}证券简称:[\u4e00-\u9fff]{1,12}公告编号:临?20[0-9]{2}-[0-9]{3}{issuer}关于申请注册发行多品种债务融资工具\(DFI\)的公告本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或者重大遗漏,并对其内容的真实性、准确性和完整性承担法律责任。",
    r"为进一步满足{issuer}\(简称“公司”\)业务发展的资金需求,降低融资成本,根据相关法律法规的规定,公司拟申请注册发行多品种债务融资工具\(DFI\)\(简称“本次发行”\)。",
    r"发行方案、授权事项等具体如下:一、发行方案\(一\)发行主体发行主体为公司。",
    r"\(二\)发行产品发行产品包括多品种债务融资工具\(DFI\)项下所有产品\(包括但不限于超短期融资券、短期融资券、中期票据、永续票据、资产支持票据、乡村振兴票据、绿色债务融资工具等\),具体发行产品根据公司需求、市场情况和相关监管机构审批确定。",
    r"\(三\)发行规模多品种债务融资工具\(DFI\)项下所有债务融资工具的余额合计不超过[0-9]+(?:\.[0-9]+)?亿元人民币。",
    r"\(四\)发行利率根据公司主体信用评级及资金市场利率水平、供求关系等确定。",
    r"\(五\)发行期限多品种债务融资工具\(DFI\)项下所有产品发行期限均最长不超过[0-9]+年。",
    r"\(六\)发行时间根据公司实际资金需求情况,在相关监管机构审批、备案或注册有效期内一次性或分期发行。",
    r"\(七\)发行方式采用公开或定向发行方式。",
    r"\(八\)发行对象多品种债务融资工具\(DFI\)面向全国银行间债券市场的机构投资者\(国家法律、法规禁止的购买者除外\)。",
    r"\(九\)募集资金用途募集资金将用于" + _USE + r"。",
    r"\(十\)增信措施根据市场情况和相关监管机构要求确定。",
    r"二、本次发行相关的授权事项为了及时把握市场有利时机,高效完成注册、发行相关事宜,拟提请股东会授权公司董事会并由董事会转授权总裁或其授权人士办理本次发行多品种债务融资工具\(DFI\)的全部事项,包括但不限于:\(一\)在法律、法规允许的范围内,根据市场条件和公司需求,决定本次发行的发行时机,制定本次发行的具体发行方案,修订和调整本次发行的发行条款,包括但不限于发行品种、分期发行额度、发行期限、发行利率、发行币种、发行方式、还本付息的期限及方式、增信措施、根据实际情况决定募集资金用途及资金使用安排等。",
    r"\(二\)就本次发行作出所有必要和附带的行动及步骤,包括但不限于聘请主承销商及其他有关中介机构,代表公司向有关监管机构申请办理本次发行相关的审批、登记、备案等程序及监管机构要求的其他调整事项,签署与本次发行相关的所有合同、协议及其他法律文件,为本次发行选定债券受托管理人和存续期管理人,制定债券持有人会议规则及办理发行、登记、上市、交易等有关的其他事项。",
    r"\(三\)决定或办理与本次发行相关的其他事宜。",
    r"\(四\)授权期限自公司股东会审议通过之日起[0-9]+个月内有效。",
    r"如果公司在授权有效期内取得监管部门的发行批准、许可、备案或登记的,则公司可在该等批准、许可、备案或登记确认的有效期内完成有关发行。",
    r"三、相关的审批程序本次发行多品种债务融资工具\(DFI\)相关事项已经公司第[一二三四五六七八九十]+届董事会审计委员会会议和第[一二三四五六七八九十]+届董事会第[一二三四五六七八九十]+次会议审议通过,尚需提交公司20[0-9]{2}年年度股东会审议批准,并获得有关监管部门的发行批准、许可、备案或登记后实施。",
    r"公司将按照有关法律法规的规定及时披露债务融资工具的注册、发行、兑付情况。",
)
_ACCEPTANCE_SENTENCES = (
    r"证券代码:[0-9]{6}证券简称:[\u4e00-\u9fff]{1,12}公告编号:临?20[0-9]{2}-[0-9]{3}{issuer}关于收到中国银行间市场交易商协会《接受注册通知书》的公告本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或者重大遗漏,并对其内容的真实性、准确性和完整性承担法律责任。",
    r"{issuer}\(简称“公司”\)于20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日召开的20[0-9]{2}年年度股东会审议并通过了《公司关于申请注册发行多品种债务融资工具\(DFI\)的议案》,同意公司注册发行余额合计不超过[0-9]+(?:\.[0-9]+)?亿元人民币的多品种债务融资工具\(DFI\),详见公司刊登于上海证券交易所网站的相关公告。",
    r"公司于近日收到中国银行间市场交易商协会\(简称“交易商协会”\)出具的编号为“中市协注〔20[0-9]{2}〕DFI[0-9]+号”《接受注册通知书》,交易商协会接受公司债务融资工具注册。",
    r"现将《接受注册通知书》的相关事项公告如下:一、公司债务融资工具注册自本通知书落款之日起[0-9]+年内有效,由(?:[\u4e00-\u9fff]+银行股份有限公司、)*[\u4e00-\u9fff]+银行股份有限公司和[\u4e00-\u9fff]+银行股份有限公司联席主承销。",
    r"二、公司在注册有效期内可分期发行超短期融资券、短期融资券、中期票据、永续票据、资产支持票据、绿色债务融资工具等产品,也可定向发行相关产品。",
    r"每期发行时应确定当期主承销商、发行产品、发行规模、发行期限等要素。",
    r"发行完成后,公司将通过交易商协会认可的途径披露发行结果。",
    r"公司将根据上述《接受注册通知书》要求,按照债务融资工具注册发行的有关规定择机发行,并按照相关规定及时履行信息披露义务。",
)


def _fullmatch_body(text, patterns, footer, issuer):
    sentences = re.findall(r"[^。]*。", text[:footer.start()])
    if len(sentences) != len(patterns) or any(
            re.fullmatch(pattern.replace("{issuer}", re.escape(issuer)), sentence) is None
            for pattern, sentence in zip(patterns, sentences)):
        raise ValueError("FINANCING_REGISTRATION_FULL_BODY_UNSUPPORTED")
    if text[:footer.start()] != "".join(sentences) + "特此公告" or text[footer.start():] != footer[0]:
        raise ValueError("FINANCING_REGISTRATION_FULL_BODY_UNSUPPORTED")


def _one(pattern, text):
    matches = list(re.finditer(pattern, text))
    if len(matches) != 1:
        raise ValueError("FINANCING_REGISTRATION_UNSUPPORTED_OR_AMBIGUOUS_TERMS")
    return matches[0]


def parse_financing_registration_terms(pages, *, symbol):
    """Consume every sentence of a recognized bounded original.

    Caller owns original/hash, issuer index and publication date verification.
    """
    original = _Original(pages, max_pages=4)
    text = original.text
    header = _one(r"证券代码:(?P<symbol>[0-9]{6})证券简称:.{1,20}?公告编号:临?20[0-9]{2}-[0-9]{3}", text)
    if header["symbol"] != symbol:
        raise ValueError("FINANCING_REGISTRATION_SYMBOL_MISMATCH")
    application = "关于申请注册发行多品种债务融资工具(DFI)的公告" in text[:250]
    acceptance = "关于收到中国银行间市场交易商协会《接受注册通知书》的公告" in text[:250]
    if application == acceptance:
        raise ValueError("FINANCING_REGISTRATION_LAYOUT_UNSUPPORTED")
    if re.search(r"(?:已完成发行|发行已完成|募集资金.{0,12}(?:到账|到位|收到|划入)|"
                 r"(?:资金|款项).{0,8}(?:到账|到位|划入)|实际(?:发行|募集|到账))", text):
        raise ValueError("FINANCING_REGISTRATION_COMPLETION_CLAIM_UNSUPPORTED")
    sections = re.findall(r"(?<![一二三四五六七八九十])([一二三四五六七八九十]+)、", text)
    if application and (sections not in ([], ["一", "二", "三"])
                        or re.search(r"\(十[一二三四五六七八九十]+\)", text)):
        raise ValueError("FINANCING_REGISTRATION_EXTRA_SECTION_UNSUPPORTED")
    if acceptance and sections not in ([], ["一", "二"]):
        raise ValueError("FINANCING_REGISTRATION_EXTRA_SECTION_UNSUPPORTED")
    title = ("关于申请注册发行多品种债务融资工具(DFI)的公告" if application
             else "关于收到中国银行间市场交易商协会《接受注册通知书》的公告")
    issuer = _one(_ISSUER + re.escape(title), text)["issuer"]
    footer = _one(re.escape(issuer) + r"董事会(?P<date>二[〇○零一二三四五六七八九]{3}年[一二三四五六七八九十]{1,3}月[一二三四五六七八九十]{1,3}日)$", text)
    _fullmatch_body(text, _APPLICATION_SENTENCES if application else _ACCEPTANCE_SENTENCES, footer, issuer)
    signed = _day(footer["date"])
    evidence = original.evidence(header[0], "issuer_code") + original.evidence(footer[0], "issuer_and_signed_date")
    if application:
        _one(r"拟申请注册发行多品种债务融资工具\(DFI\)", text)
        cap = _one(r"余额合计不超过" + _MONEY, text)
        term = _one(r"发行期限均最长不超过(?P<years>[0-9]+)年", text)
        purpose = _one(r"募集资金将用于(?P<use>[^。]+)。\(十\)增信措施", text)
        pending = _one(r"尚需提交公司20[0-9]{2}年年度股东会审议批准[，,]并获得有关监管部门的发行批准、许可、备案或(?:登记|注册)后实施", text)
        if not 0 < int(term["years"]) <= 100 or not re.fullmatch(_USE, purpose["use"]):
            raise ValueError("FINANCING_REGISTRATION_UNKNOWN_TERM")
        evidence += original.evidence(cap[0], "proposed_outstanding_cap")
        evidence += original.evidence(term[0], "proposed_max_product_term")
        evidence += original.evidence(purpose[0], "proposed_use")
        evidence += original.evidence(pending[0], "approval_pending")
        return dict(schema_version=SCHEMA, event_type="REPORTED_DFI_REGISTRATION_APPLICATION",
            parsing_scope="FULL_RECOGNIZED_ORIGINAL", all_originals_parsed=True,
            symbol=symbol, issuer_name=issuer, document_signed_date=signed,
            proposed_outstanding_cap_cny=str(Decimal(cap["amount"]) * 100000000),
            proposed_max_product_term_years=int(term["years"]), proposed_use=purpose["use"],
            registration_notice_number=None, registration_validity_years=None,
            accepted_registration_amount_cny=None, issued_amount_cny=None, cash_received_cny=None,
            registration_status="APPLICATION_PENDING_APPROVAL",
            evidence_excerpts=evidence, physical_pages=list(range(1, len(pages) + 1)),
            formal_eligibility=False, model_inputs_changed=False, action="no_order")
    number = _one(r"编号为[“\"]?(?P<number>中市协注〔20[0-9]{2}〕DFI[0-9]+号)[”\"]?《接受注册通知书》", text)
    accepted = _one(r"交易商协会接受公司债务融资工具注册", text)
    validity = _one(r"注册自本通知书落款之日起(?P<years>[0-9]+)年内有效", text)
    future = _one(r"每期发行时应确定当期主承销商、发行产品、发行规模、发行期限等要素", text)
    _one(r"择机发行", text)
    if not 0 < int(validity["years"]) <= 20:
        raise ValueError("FINANCING_REGISTRATION_UNKNOWN_TERM")
    evidence += original.evidence(number[0], "registration_notice_number")
    evidence += original.evidence(accepted[0], "registration_accepted")
    evidence += original.evidence(validity[0], "registration_validity")
    evidence += original.evidence(future[0], "future_issue_terms")
    return dict(schema_version=SCHEMA, event_type="REPORTED_DFI_REGISTRATION_ACCEPTANCE",
        parsing_scope="FULL_RECOGNIZED_ORIGINAL", all_originals_parsed=True,
        symbol=symbol, issuer_name=issuer, document_signed_date=signed,
        proposed_outstanding_cap_cny=None, proposed_max_product_term_years=None,
        proposed_use=None, registration_notice_number=number["number"],
        registration_validity_years=int(validity["years"]),
        accepted_registration_amount_cny=None, issued_amount_cny=None, cash_received_cny=None,
        registration_status="REGISTRATION_ACCEPTED_ISSUANCE_NOT_PROVEN",
        evidence_excerpts=evidence, physical_pages=list(range(1, len(pages) + 1)),
        formal_eligibility=False, model_inputs_changed=False, action="no_order")
