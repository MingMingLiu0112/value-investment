"""Source-bound interim distribution lifecycle; never grant F2 or payment."""
from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re
from urllib.parse import urlparse


PROPOSAL = "REPORTED_INTERIM_DIVIDEND_PROPOSAL"
APPROVAL = "REPORTED_INTERIM_DIVIDEND_SHAREHOLDER_APPROVAL"
IMPLEMENTATION = "REPORTED_INTERIM_DIVIDEND_IMPLEMENTATION_SCHEDULE"
_TITLE = re.compile(r"(?:^|关于)(20\d{2})年中期利润分配预案的公告$")


def _day(value):
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if not isinstance(value, str) or not re.fullmatch(r"20\d{2}-\d{2}-\d{2}", value):
        raise ValueError("INTERIM_FOLLOWUP_DATE_INVALID")
    return date.fromisoformat(value)


def _source(row, fact, symbol, comparison_date):
    """Check the already replayed native fact against its announcement identity."""
    if (row.get("status") != "SOURCE_TERMS_VERIFIED_REQUIRES_CANDIDATE_REVIEW"
            or row.get("unresolved") != [] or len(row.get("facts", [])) != 1
            or fact is not row["facts"][0] or row.get("action") != "no_order"):
        raise ValueError("INTERIM_FOLLOWUP_COMPLETE_SINGLE_SOURCE_REQUIRED")
    binding = fact.get("binding")
    if (not isinstance(binding, dict) or set(binding) != {"path", "sha256"}
            or not isinstance(binding["path"], str) or not binding["path"]
            or not isinstance(binding["sha256"], str)
            or re.fullmatch(r"[0-9a-f]{64}", binding["sha256"]) is None):
        raise ValueError("INTERIM_FOLLOWUP_SOURCE_BINDING_INVALID")
    identity = row.get("announcement_id")
    url = urlparse(fact.get("source_url", ""))
    published = datetime.fromisoformat(row["published_at"])
    available = datetime.fromisoformat(fact["source_available_at"])
    if (not isinstance(identity, str) or re.fullmatch(r"\d+", identity) is None
            or row.get("source_url") != fact.get("source_url")
            or url.scheme != "https" or url.hostname != "static.cninfo.com.cn"
            or url.path != f"/finalpage/{published.date().isoformat()}/{identity}.PDF"
            or published.utcoffset() is None or available.utcoffset() is None
            or published.date() > comparison_date or published > available
            or fact["terms"].get("published_date") != published.date().isoformat()
            or fact["terms"].get("action") != "no_order"):
        raise ValueError("INTERIM_FOLLOWUP_SOURCE_IDENTITY_OR_CLOCK_MISMATCH")
    inner = fact["terms"].get("terms") or {}
    if inner.get("symbol") != symbol or inner.get("published_date") != published.date().isoformat():
        raise ValueError("INTERIM_FOLLOWUP_ISSUER_OR_DATE_MISMATCH")
    return dict(announcement_id=identity, title=row["title"], published_at=row["published_at"],
                binding=deepcopy(binding), source_url=fact["source_url"],
                source_available_at=fact["source_available_at"])


def read_interim_distribution_followup(analysis, operating_events, comparison_date):
    """Join native agenda facts without inventing a proposal-ID or amount link.

    A vote that cites only the agenda title/year cannot establish that a particular
    proposal's amount survived unchanged. The returned amount is proposal-only.
    """
    end = _day(comparison_date)
    candidate = analysis["review_binding"]["candidate_binding"]
    descriptor = analysis["input_descriptor_sha256"]
    symbol = analysis["symbol"]
    if (not isinstance(candidate, dict) or set(candidate) != {"path", "sha256"}
            or not isinstance(candidate["path"], str) or not candidate["path"]
            or not isinstance(candidate["sha256"], str)
            or re.fullmatch(r"[0-9a-f]{64}", candidate["sha256"]) is None
            or not isinstance(descriptor, str) or re.fullmatch(r"[0-9a-f]{64}", descriptor) is None
            or not isinstance(symbol, str) or re.fullmatch(r"\d{6}", symbol) is None
            or analysis.get("action") != "no_order" or not isinstance(operating_events, list)):
        raise ValueError("INTERIM_FOLLOWUP_EXACT_CANDIDATE_REQUIRED")
    proposals, approvals, implementation_candidates = [], [], []
    for row in operating_events:
        if (row.get("candidate_binding") != candidate
                or row.get("input_descriptor_sha256") != descriptor):
            raise ValueError("INTERIM_FOLLOWUP_CANDIDATE_OR_DESCRIPTOR_MISMATCH")
        facts = row.get("facts", [])
        for fact in facts:
            kind = fact.get("terms", {}).get("event_type")
            if kind not in {PROPOSAL, APPROVAL, IMPLEMENTATION}:
                continue
            source = _source(row, fact, symbol, end)
            terms = fact["terms"]["terms"]
            if kind == PROPOSAL:
                title = _TITLE.search(row["title"])
                if (title is None or terms.get("kind") != "INTERIM_PROPOSAL_DATED_SHARES"
                        or terms.get("proposal_only") is not True):
                    raise ValueError("INTERIM_FOLLOWUP_PROPOSAL_IDENTITY_INVALID")
                try:
                    per_share = Decimal(terms["proposed_cash_per_share_cny"])
                except (KeyError, InvalidOperation, TypeError) as error:
                    raise ValueError("INTERIM_FOLLOWUP_PROPOSAL_AMOUNT_INVALID") from error
                if not per_share.is_finite() or per_share <= 0:
                    raise ValueError("INTERIM_FOLLOWUP_PROPOSAL_AMOUNT_INVALID")
                proposals.append(dict(source, fiscal_year=int(title[1]),
                    proposed_cash_per_share_cny=str(per_share),
                    dated_share_basis=terms.get("period_end"),
                    proposal_only=True))
            elif kind == APPROVAL:
                year = terms.get("fiscal_year")
                meeting = _day(terms.get("meeting_date"))
                if (type(year) is not int or terms.get("decision") != "APPROVED"
                        or meeting > end or meeting > _day(terms["published_date"])
                        or terms.get("implementation_verified") is not False
                        or terms.get("payment_verified") is not False):
                    raise ValueError("INTERIM_FOLLOWUP_APPROVAL_IDENTITY_INVALID")
                approvals.append(dict(source, fiscal_year=year,
                    meeting_date=meeting.isoformat(), agenda_decision="APPROVED",
                    approved_cash_per_share_cny=None))
            else:
                # A schedule for another fiscal plan cannot fill this proposal's gap.
                implementation_candidates.append(dict(source, terms=deepcopy(terms)))
    if len(proposals) != 1 or len(approvals) != 1:
        return dict(status="PROPOSAL_OR_APPROVAL_UNRESOLVED", reason_codes=[
            "EXACT_SINGLE_PROPOSAL_AND_APPROVAL_REQUIRED"], proposals=proposals,
            approvals=approvals, implementation_candidates=implementation_candidates,
            candidate_binding=deepcopy(candidate), input_descriptor_sha256=descriptor,
            symbol=symbol, comparison_date=end.isoformat(), implementation_verified=False,
            actual_payment_verified=False, current_price_basis_compatible=False,
            formal_eligibility=False, action="no_order")
    proposal, approval = proposals[0], approvals[0]
    if (proposal["fiscal_year"] != approval["fiscal_year"]
            or _day(proposal["published_at"][:10]) > _day(approval["meeting_date"])
            or _day(approval["published_at"][:10]) < _day(approval["meeting_date"])):
        raise ValueError("INTERIM_FOLLOWUP_AGENDA_CHRONOLOGY_MISMATCH")
    matching_implementations = []
    for item in implementation_candidates:
        years = re.findall(r"(20\d{2})年(?:中期|半年度)权益分派实施公告$", item["title"])
        native_year = item["terms"].get("dividend_fiscal_year")
        if (years and years[0] != str(proposal["fiscal_year"])
                or native_year is not None and str(native_year) != str(proposal["fiscal_year"])):
            continue
        # An undated schedule remains a review candidate, never a verified link.
        matching_implementations.append(item)
    return dict(status="IMPLEMENTATION_MISSING" if not matching_implementations else "IMPLEMENTATION_REQUIRES_EXACT_REVIEW",
        reason_codes=["IMPLEMENTATION_MISSING" if not matching_implementations else "IMPLEMENTATION_EXACT_TERMS_NOT_RECONCILED",
                      "APPROVAL_DOES_NOT_IDENTIFY_PROPOSAL_ORIGINAL_OR_AMOUNT"],
        proposal=proposal, approval=approval, implementation_candidates=implementation_candidates,
        agenda_match=dict(fiscal_year=proposal["fiscal_year"],
            scope="SAME_YEAR_AGENDA_TITLE_ONLY_NOT_EXACT_PROPOSAL_OR_AMOUNT_APPROVAL",
            exact_proposal_original_cross_reference=False, approved_cash_per_share_cny=None),
        candidate_binding=deepcopy(candidate), input_descriptor_sha256=descriptor,
        symbol=symbol, comparison_date=end.isoformat(), implementation_verified=False,
        actual_payment_verified=False, share_capital_verified=False,
        current_price_basis_compatible=False, formal_eligibility=False, action="no_order")
