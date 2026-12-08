"""Complete, bounded multi-issue financing notices; no cash-receipt inference."""

import re

from .operating_event_terms import (
    _GUARANTEE, _Original, _PUBLICATION_DATE, _day, _financing_issuance, _match,
)

VERSION = "multi-issue-financing-v1"
_TITLE = (r"关于20[0-9]{2}年度第[一二三四五六七八九十、]+期"
          r"超短期融资券发行结果的公告")
_BANK = r"[\u4e00-\u9fff]{2,30}银行股份有限公司"
_BANKS = _BANK + r"(?:、" + _BANK + r")*"
_ISSUE_NAME = (r"名称{issuer}20[0-9]{{2}}年度第[一二三四五六七八九十]+期"
               r"超短期融资券简称[0-9]{{2}}[\u4e00-\u9fffA-Za-z]{{2,30}}SCP[0-9]{{3}}")
_DISCLOSURE = (r"公司本次超短期融资券发行有关的文件详见中国货币网"
               r"\(www.chinamoney.com.cn\)和上海清算所网站"
               r"\(www.shclearing.com.cn\)\。")


def _check_remaining_body(body, issuer, footer_text, row_fragments):
    """Account for every character outside the old parser's complete rows."""
    positions = []
    cursor = 0
    for fragment in row_fragments:
        start = body.find(fragment, cursor)
        if start < 0 or body.find(fragment, start + 1) >= 0:
            raise ValueError("MULTI_ISSUE_ROW_SPAN_AMBIGUOUS")
        positions.append((start, start + len(fragment)))
        cursor = start + len(fragment)
    gaps = [body[:positions[0][0]]]
    gaps.extend(body[end:positions[index + 1][0]]
                for index, (_, end) in enumerate(positions[:-1]))
    gaps.append(body[positions[-1][1]:])
    preamble = (
        re.escape(issuer) + r"\(简称“公司”\)于20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日"
        r"召开的20[0-9]{2}年年度股东大会审议并通过了《公司关于发行境内外债务融资工具的议案》,"
        r"同意公司增加[0-9]+亿元多品种债务融资工具\(DFI\)发行规模,"
        r"本次增加发行规模后多品种债务融资工具\(DFI\)项下所有产品的余额合计不超过"
        r"[0-9]+亿元人民币,详见公司刊登于上海证券交易所网站的相关公告。"
        r"根据中国银行间市场交易商协会\(简称“交易商协会”\)出具的编号为"
        r"“中市协注〔20[0-9]{2}〕DFI[0-9]+号”的《接受注册通知书》,"
        r"交易商协会接受公司债务融资工具注册。公司债务融资工具注册自"
        r"《接受注册通知书》落款之日起[0-9]+年内有效,公司在注册有效期内可分期发行"
        r"超短期融资券、短期融资券、中期票据、永续票据、资产支持票据、绿色债务融资工具等产品,"
        r"也可定向发行相关产品,详见公司刊登于上海证券交易所网站的相关公告。"
        r"公司成功发行了20[0-9]{2}年度第[一二三四五六七八九十、]+期超短期融资券,"
        r"现将发行结果公告如下:")
    name = _ISSUE_NAME.format(issuer=re.escape(issuer))
    if not re.fullmatch(r"(?:" + preamble + r")?(?:" + name + r")?", gaps[0]):
        raise ValueError("MULTI_ISSUE_UNRECOGNIZED_PREAMBLE")
    bank_tail = (r"簿记管理人" + _BANK + r"(?:主承销商" + _BANK + r")?"
                 r"(?:联席主承销商" + _BANKS + r")?")
    for index, gap in enumerate(gaps[1:], 1):
        # The signed footer can be emitted amid table cells by PDF text order.
        gap = gap.replace(footer_text, "", 1)
        gap = re.sub(_DISCLOSURE, "", gap, count=1)
        suffix = r"(?:" + name + r")?" if index < len(gaps) - 1 else ""
        if not re.fullmatch(r"(?:" + bank_tail + r")?" + suffix, gap):
            raise ValueError("MULTI_ISSUE_UNRECOGNIZED_REMAINING_TEXT")


def parse_multi_issue_financing_terms(pages, *, symbol):
    """Parse all physical pages of a supported issued-SCP table notice.

    Caller verifies PDF hash, source index and URL date. Issue face value is
    distinct from cash received; this parser grants no model or trade approval.
    """
    if not isinstance(symbol, str) or not re.fullmatch(r"[0-9]{6}", symbol):
        raise ValueError("MULTI_ISSUE_EXPECTED_SYMBOL_REQUIRED")
    original = _Original(pages, max_pages=5, max_chars=50000)
    text = original.text
    match = _match(
        r"证券代码:(?P<code>[0-9]{6})证券简称:[^:]{1,30}公告编号:临"
        r"(?P<year>20[0-9]{2})-(?P<number>[0-9]{3})"
        r"(?P<issuer>[\u4e00-\u9fffA-Za-z()]{2,80}股份有限公司)"
        r"(?P<title>" + _TITLE + r")" + re.escape(_GUARANTEE)
        + r"(?P<body>.+)", text,
    )
    if match["code"] != symbol or text.count("证券代码:") != 1:
        raise ValueError("MULTI_ISSUE_SYMBOL_MISMATCH")
    # Some PDF text streams place a page-three signature before the remaining
    # table cells. Bind the unique signed footer without reordering pages.
    footer_pattern = (r"特此公告。?" + re.escape(match["issuer"]) + r"董事会"
                      + _PUBLICATION_DATE.format(name="published"))
    footers = list(re.finditer(footer_pattern, match["body"]))
    if len(footers) != 1:
        raise ValueError("MULTI_ISSUE_SIGNED_FOOTER_REQUIRED")
    footer = footers[0]
    published = _day(footer["published"])
    if published[:4] != match["year"]:
        raise ValueError("MULTI_ISSUE_ANNOUNCEMENT_YEAR_MISMATCH")
    result = _financing_issuance(match["body"], published)
    if (len(result["financing_issues"]) < 2
            or len(result["financing_issues"]) != match["body"].count("代码")):
        raise ValueError("MULTI_ISSUE_ROWS_INCOMPLETE")
    _check_remaining_body(match["body"], match["issuer"], footer[0],
                          [fragment for fragment, _ in result["_evidence"]])
    heading = text.split(_GUARANTEE, 1)[0]
    evidence = original.evidence(heading, "issuer_code_and_heading")
    for fragment, field in result.pop("_evidence"):
        evidence.extend(original.evidence(fragment, field))
    evidence.extend(original.evidence(
        match["issuer"] + "董事会" + footer["published"],
        "issuer_and_publication_date"))
    result.update(parser_version=VERSION, symbol=symbol, issuer_name=match["issuer"],
                  announcement_number=match["year"] + "-" + match["number"],
                  published_date=published, action="no_order",
                  cash_received_cny=None, formal_eligibility=False,
                  model_inputs_changed=False, evidence_excerpts=evidence,
                  physical_pages=list(range(1, len(pages) + 1)))
    result["limitations"].append(
        "每页证据保留物理页码；发行面额不等于净收现，且不授予批准或模型消费资格。")
    return result
