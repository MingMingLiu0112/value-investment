"""Retained meeting-procedure opinion text, never economic or signature approval."""
from copy import deepcopy
from datetime import date
from pathlib import Path
import re
import unicodedata

from pypdf import PdfReader

from .operating_event_terms import _day

VERSION = "shareholder-legal-opinion-v1"
EVENT = "REPORTED_SHAREHOLDER_MEETING_PROCEDURAL_LEGAL_OPINION"
MEETING = r"20[0-9]{2}年第[一二三四五六七八九十]+次临时股东会"
CONCLUSION = (
    "综上所述,本所律师认为,公司本次股东会的召集、召开程序符合"
    "法律、行政法规、规范性文件和《公司章程》的规定;本次股东会出席"
    "会议人员的资格、召集人资格合法有效;本次股东会的表决程序、表决"
    "结果合法有效。"
)
LIMIT = ("不对本次股东会所审议的议案内容以及该等议案所表述的事实或数据的"
         "真实性和准确性发表意见,亦不对会计、审计、公司投资价值分析等其他法律之外的专业事项发表意见。")


def _compact(value):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value))


def _fail(reason):
    raise ValueError("SHAREHOLDER_LEGAL_OPINION_" + reason)


def parse_shareholder_legal_opinion(pages, *, original_path: Path, symbol: str,
                                   meeting_anchor: dict, published_date: str) -> dict:
    """One cover + four numbered text pages + retained scanned signature page.

    Caller verifies hash/official URL/date of both originals. The legal document
    has no security code: identity must come from the separately parsed issuer
    resolution, not an issuer name inferred from the legal document itself.
    Unread signature/body clauses remain partial, even with the whole PDF retained.
    """
    if not isinstance(symbol, str) or re.fullmatch(r"[0-9]{6}", symbol) is None:
        _fail("SYMBOL_REQUIRED")
    anchor = meeting_anchor.get("terms", {})
    binding = meeting_anchor.get("binding", {})
    if (anchor.get("event_type") != "SHAREHOLDER_MEETING_RESOLUTION"
            or anchor.get("symbol") != symbol or anchor.get("action") != "no_order"
            or not isinstance(binding.get("path"), str) or not binding["path"]
            or re.fullmatch(r"[0-9a-f]{64}", str(binding.get("sha256", ""))) is None):
        _fail("BOUND_MEETING_IDENTITY_REQUIRED")
    issuer = anchor.get("issuer_name")
    if not isinstance(issuer, str) or not issuer.endswith("股份有限公司"):
        _fail("BOUND_MEETING_IDENTITY_REQUIRED")
    title = _compact(meeting_anchor.get("title", ""))
    match = re.fullmatch(re.escape(issuer) + "(?P<meeting>" + MEETING + ")决议公告", title)
    if match is None:
        _fail("BOUND_MEETING_TITLE_REQUIRED")
    meeting_name = match["meeting"]
    if (not isinstance(pages, (list, tuple)) or len(pages) != 6
            or any(not isinstance(p, str) for p in pages)
            or any(not p.strip() for p in pages[:5]) or pages[5].strip()
            or sum(map(len, pages)) > 30000):
        _fail("COMPLETE_SIX_PAGE_ORIGINAL_REQUIRED")
    # Do not discard the image-only closing page or pretend it was text-decoded.
    with Path(original_path).open("rb") as stream:
        pdf = PdfReader(stream)
        if len(pdf.pages) != 6 or not list(pdf.pages[5].images):
            _fail("RETAINED_SIGNATURE_IMAGE_REQUIRED")
    text_pages = []
    for number, page in enumerate(pages[1:5], 1):
        numbering = re.match(r"\s*([0-9]+)\s*[\r\n]+", page)
        if numbering is None or int(numbering[1]) != number:
            _fail("BODY_PAGE_SEQUENCE_MISMATCH")
        text_pages.append(_compact(page[numbering.end():]))
    cover = _compact(pages[0])
    heading = re.match(r"(?P<firm>[\u4e00-\u9fff]{2,60}律师事务所)关于"
                       + re.escape(issuer + meeting_name) + r"的法律意见书", cover)
    if heading is None:
        _fail("ISSUER_OR_MEETING_MISMATCH")
    firm = heading["firm"]
    expected = firm + "关于" + issuer + meeting_name + "的法律意见书致:" + issuer
    if not text_pages[0].startswith(expected):
        _fail("BODY_IDENTITY_MISMATCH")
    body = "".join(text_pages)
    dates = re.findall(r"本次股东会的现场会议于(20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日)", body)
    if len(dates) != 1 or _day(dates[0]) != anchor.get("meeting_date"):
        _fail("MEETING_DATE_MISMATCH")
    if (date.fromisoformat(anchor["meeting_date"]) > date.fromisoformat(published_date)
            or anchor.get("published_date") != published_date
            or anchor["meeting_date"][:4] != meeting_name[:4]):
        _fail("PUBLICATION_DATE_MISMATCH")
    sections = ["一、本次股东会的召集、召开程序", "二、本次股东会出席会议人员的资格、召集人资格",
                "三、本次股东会的表决程序、表决结果", "四、结论意见"]
    if any(body.count(s) != 1 for s in sections) or [body.index(s) for s in sections] != sorted(body.index(s) for s in sections):
        _fail("COMPLETE_BODY_SECTIONS_REQUIRED")
    if body.count(LIMIT) != 1 or body.count(CONCLUSION) != 1:
        _fail("PROCEDURAL_SCOPE_OR_CONCLUSION_UNVERIFIED")
    tail = "本法律意见书正本一式贰份,经本所盖章并由经办律师签字后生效。"
    if not body.endswith("四、结论意见" + CONCLUSION + tail):
        _fail("CONCLUSION_END_UNVERIFIED")
    return dict(parser_version=VERSION, event_type=EVENT, symbol=symbol,
        issuer_name=issuer, law_firm=firm, meeting_name=meeting_name,
        meeting_date=anchor["meeting_date"], published_date=published_date,
        publication_date_basis="CALLER_VERIFIED_OFFICIAL_INDEX_NOT_SIGNATURE_DATE",
        effective_date=None, document_signed_date=None,
        complete_original_retained=True, all_originals_parsed=False,
        parsing_scope="PROCEDURAL_OPINION_TEXT_ONLY_SIGNATURE_AND_OTHER_CLAUSES_UNVERIFIED",
        physical_pages=list(range(1, 7)),
        meeting_source_binding=deepcopy(binding),
        procedure_opinion_text_verified=True, signature_authenticity_verified=False,
        legal_effectiveness_verified=False, economic_materiality_approved=False,
        capital_change_verified=False, distribution_approval_granted=False,
        implementation_verified=False, payment_verified=False,
        affected_model_fields=[],
        summary="完整原件包含同公司同会议的程序合法性意见文本；签署及其他条款未自动核验。",
        implication="不是经济材料性签署、股本变动、分配批准或付款证明。",
        limitations=["法律意见不对议案内容、事实数据、投资价值发表意见。",
                     "扫描签署页保留但未自动识别或认证，不证明法律意见已经生效。"],
        evidence_excerpts=[dict(field="retained_legal_opinion_text", physical_page=i, text=p)
                           for i, p in enumerate(pages[:5], 1)],
        unparsed_sections=[dict(section="signature_page", physical_pages=[6],
                                reason="SCANNED_SIGNATURE_NOT_MACHINE_VERIFIED"),
                           dict(section="other_body_clauses", physical_pages=[2, 3, 4, 5],
                                reason="NO_FULL_CLAUSE_OR_ECONOMIC_VERIFICATION")],
        action="no_order")
