"""Versioned date binding for two native issuer financing announcement layouts."""

from copy import deepcopy
from datetime import date, datetime
import re
from urllib.parse import urlparse

from ...quote_sessions import CHINA


SCHEMA = "operating-event-dates-v2"
SUPPORTED = {
    "REPORTED_ISSUER_FINANCING_ISSUANCE",
    "REPORTED_ISSUER_FINANCING_REDEMPTION",
}


def bind_operating_event_dates_v2(*, terms, published, available_at, source_url):
    """Keep native terms intact while distinguishing signing and listing dates.

    Caller verifies issuer, announcement identity, original bytes and bound window.
    """
    if (not isinstance(terms, dict) or terms.get("event_type") not in SUPPORTED
            or terms.get("parser_version") != "operating-event-terms-v2"
            or terms.get("action") != "no_order"):
        raise ValueError("OPERATING_EVENT_DATE_LAYOUT_UNSUPPORTED")
    try:
        signed = date.fromisoformat(terms["published_date"])
        listing = published if isinstance(published, date) and not isinstance(published, datetime) else date.fromisoformat(published)
        available = datetime.fromisoformat(available_at)
        url = urlparse(source_url)
        match = re.fullmatch(r"/finalpage/(\d{4}-\d{2}-\d{2})/\d+\.PDF", url.path, re.I)
        if (url.scheme != "https" or url.hostname != "static.cninfo.com.cn"
                or url.query or url.fragment or not match
                or date.fromisoformat(match[1]) != listing
                or available.utcoffset() is None
                or not signed <= listing <= available.astimezone(CHINA).date()):
            raise ValueError
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise ValueError("OPERATING_EVENT_DOCUMENT_DATE_MISMATCH") from error
    bound = deepcopy(terms)
    bound["contract_version"] = SCHEMA
    bound["document_signed_date"] = signed.isoformat()
    bound["published_date"] = listing.isoformat()
    bound["source_available_at"] = available_at
    return bound
