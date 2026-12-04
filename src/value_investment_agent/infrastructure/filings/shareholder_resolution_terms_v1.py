"""Bounded shareholder vote facts, separate from capital and cash implementation."""

from decimal import Decimal, ROUND_HALF_UP, localcontext
import re

from .operating_event_terms import _Original, _day

VERSION = "shareholder-resolution-terms-v1"
_DAY = r"20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日"
_COUNT = r"(?:[1-9][0-9]{0,2}(?:,[0-9]{3})+|[0-9]+)"
_PERCENT = r"(?:100|[0-9]{1,2})\.[0-9]{4}"
_COLUMNS = "表决情况:股东类型同意反对弃权票数比例(%)票数比例(%)票数比例(%)A股"
_ROW = re.compile(
    r"(?P<index>[0-9]+(?:\.[0-9]{2})?)[、]?议案名称:(?P<name>[^:]{1,120}?)"
    r"审议结果:通过" + re.escape(_COLUMNS)
    + r"(?P<yes>" + _COUNT + r")(?P<yes_pct>" + _PERCENT + r")"
    + r"(?P<no>" + _COUNT + r")(?P<no_pct>" + _PERCENT + r")"
    + r"(?P<abstain>" + _COUNT + r")(?P<abstain_pct>" + _PERCENT + r")"
)


def _one(pattern, text, error):
    matches = list(re.finditer(pattern, text))
    if len(matches) != 1:
        raise ValueError(error)
    return matches[0]


def _span(original, name, start, end):
    points = original.positions[start:end]
    if not points:
        raise ValueError("SHAREHOLDER_RESOLUTION_EMPTY_SPAN")
    return dict(section=name, normalized_start=start, normalized_end=end,
                text=original.text[start:end],
                physical_pages=sorted({page for page, _ in points}))


def parse_shareholder_resolution_terms(pages, *, symbol):
    """Extract complete vote table rows; keep other original sections partial."""
    if not isinstance(symbol, str) or not re.fullmatch(r"[0-9]{6}", symbol):
        raise ValueError("SHAREHOLDER_RESOLUTION_EXPECTED_SYMBOL_REQUIRED")
    original = _Original(pages, max_pages=8, max_chars=30000)
    text = original.text
    heading = _one(
        r"^证券代码:(?P<symbol>[0-9]{6})证券简称:[^:]{1,30}公告编号:临"
        r"(?P<year>20[0-9]{2})-(?P<number>[0-9]{3})"
        r"(?P<issuer>[\u4e00-\u9fff]{2,70}股份有限公司)"
        r"(?P<title>20[0-9]{2}年第[一二三四五六七八九十]+次临时股东会决议公告)",
        text, "SHAREHOLDER_RESOLUTION_IDENTITY_UNVERIFIED")
    if heading["symbol"] != symbol or text.count("证券代码:") != 1:
        raise ValueError("SHAREHOLDER_RESOLUTION_ISSUER_MISMATCH")
    footer = _one(r"特此公告" + re.escape(heading["issuer"]) + r"董事会(?P<date>" + _DAY + r")$",
                  text, "SHAREHOLDER_RESOLUTION_FOOTER_UNVERIFIED")
    meeting = _one(r"股东会召开的时间:(?P<date>" + _DAY + r")", text,
                   "SHAREHOLDER_RESOLUTION_MEETING_DATE_UNVERIFIED")
    attendance = _one(r"出席会议的股东所持有表决权的股份总数\(股\)(?P<count>" + _COUNT + r")3、",
                      text, "SHAREHOLDER_RESOLUTION_ATTENDANCE_UNVERIFIED")
    published = _day(footer["date"])
    held = _day(meeting["date"])
    represented = int(attendance["count"].replace(",", ""))
    if (not held <= published or published[:4] != heading["year"]
            or held[:4] != heading["year"] or represented <= 0):
        raise ValueError("SHAREHOLDER_RESOLUTION_DATE_OR_ATTENDANCE_INVALID")
    vote_start = _one(r"二、议案审议情况\(一\)非累积投票议案", text,
                      "SHAREHOLDER_RESOLUTION_VOTE_SECTION_UNVERIFIED")
    vote_end = _one(r"\(二\)涉及重大事项,5%以下股东的表决情况", text,
                    "SHAREHOLDER_RESOLUTION_VOTE_SECTION_UNVERIFIED")
    if not heading.end() < meeting.start() < vote_start.start() < vote_end.start() < footer.start():
        raise ValueError("SHAREHOLDER_RESOLUTION_SECTION_ORDER_INVALID")
    vote_text = text[vote_start.end():vote_end.start()]
    rows = list(_ROW.finditer(vote_text))
    if not rows:
        raise ValueError("SHAREHOLDER_RESOLUTION_VOTE_ROWS_MISSING")
    intro = vote_text[:rows[0].start()]
    names = [row["name"] for row in rows]
    if (len(rows) == 1 and not intro and
            re.fullmatch(r"《公司20[0-9]{2}年中期利润分配预案》", names[0])):
        if names[0].split("公司", 1)[1][:4] != held[:4]:
            raise ValueError("SHAREHOLDER_RESOLUTION_AGENDA_YEAR_MISMATCH")
        kind = "INTERIM_DISTRIBUTION_PROPOSAL_APPROVED"
    elif (re.fullmatch(r"1\.00《关于以集中竞价交易方式回购公司股份方案的议案》", intro)
            and len(rows) >= 2 and all(row["index"] == f"1.{i:02d}" for i, row in enumerate(rows, 1))
            and all("回购股份" in name or "本次回购股份" in name for name in names)):
        kind = "REPURCHASE_PLAN_APPROVED"
    else:
        raise ValueError("SHAREHOLDER_RESOLUTION_AGENDA_UNSUPPORTED")
    cursor = rows[0].start()
    agenda = []
    unresolved = []
    with localcontext() as context:
        context.prec = 60
        for row in rows:
            if row.start() != cursor:
                raise ValueError("SHAREHOLDER_RESOLUTION_UNPARSED_VOTE_TEXT")
            cursor = row.end()
            votes = [int(row[key].replace(",", "")) for key in ("yes", "no", "abstain")]
            percents = [Decimal(row[key]) for key in ("yes_pct", "no_pct", "abstain_pct")]
            if sum(votes) != represented or votes[0] * 2 <= represented:
                raise ValueError("SHAREHOLDER_RESOLUTION_VOTES_NOT_RECONCILED")
            computed = [Decimal(vote) * 100 / represented for vote in votes]
            reconciled = [value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP) == reported
                          for value, reported in zip(computed, percents)]
            for column, reported, calculated, verified in zip(
                    ("yes", "no", "abstain"), percents, computed, reconciled):
                if not verified:
                    span = _span(original, "unresolved_vote_percentage",
                                 vote_start.end() + row.start(), vote_start.end() + row.end())
                    unresolved.append(dict(**span, agenda_index=row["index"], column=column,
                                           reported_percent=str(reported),
                                           computed_percent=str(calculated),
                                           difference_percentage_points=str(reported - calculated)))
            agenda.append(dict(index=row["index"], name=row["name"],
                               yes_votes=votes[0], no_votes=votes[1], abstentions=votes[2],
                               reported_percentages=[str(percent) for percent in percents],
                               computed_percentages=[str(value) for value in computed],
                               ratio_verified=all(reconciled), decision="APPROVED"))
    if cursor != len(vote_text):
        raise ValueError("SHAREHOLDER_RESOLUTION_UNPARSED_VOTE_TEXT")
    if kind == "REPURCHASE_PLAN_APPROVED":
        special = _one(r"议案1为特别决议事项,已获得出席会议股东或股东代表所持有效表决权股份总数的2/3以上通过。",
                       text[vote_end.start():footer.start()], "SHAREHOLDER_RESOLUTION_SPECIAL_VOTE_UNVERIFIED")
        if any(item["yes_votes"] * 3 <= represented * 2 for item in agenda):
            raise ValueError("SHAREHOLDER_RESOLUTION_SPECIAL_VOTE_CONFLICT")
    else:
        special = None
    return dict(parser_version=VERSION, event_type="SHAREHOLDER_MEETING_RESOLUTION",
                parsing_scope="PARTIALLY_VERIFIED_SOURCE_TERMS", all_originals_parsed=False,
                symbol=symbol, issuer_name=heading["issuer"],
                announcement_number=heading["year"] + "-" + heading["number"],
                meeting_date=held, published_date=published, represented_votes=represented,
                resolution_kind=kind, agenda_items=agenda, special_resolution_verified=special is not None,
                ratio_verified=not unresolved, unresolved_sections=unresolved,
                implementation_verified=False, payment_verified=False,
                capital_change_verified=False, affected_model_fields=None,
                action="no_order", physical_pages=list(range(1, len(pages) + 1)),
                evidence_excerpts=[dict(field="complete_original_page", physical_page=i, text=page)
                                   for i, page in enumerate(pages, 1)],
                unparsed_sections=[
                    _span(original, "meeting_context", heading.end(), vote_start.start()),
                    _span(original, "minority_vote_and_legal_opinion", vote_end.start(), footer.start()),
                ],
                limitations=["股东会批准方案不证明回购注销、登记股本变动、权益分派实施或付款。"])
