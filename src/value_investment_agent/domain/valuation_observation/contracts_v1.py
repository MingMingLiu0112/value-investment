"""VO1 pure contracts. Decimal values serialize as lossless strings; timestamps require zones."""
from datetime import date, datetime, time
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation
from calendar import monthrange

def decimal(value):
    if isinstance(value, (float, bool)):
        raise ValueError("Use exact decimal strings, integers or Decimal")
    try:
        result = Decimal(value)
    except (InvalidOperation, TypeError) as exc:
        raise ValueError("Invalid decimal") from exc
    if not result.is_finite():
        raise ValueError("Non-finite value")
    return result

def instant(value):
    result = value if isinstance(value, datetime) else datetime.fromisoformat(value)
    if result.utcoffset() is None:
        raise ValueError("Timezone required")
    return result.astimezone(ZoneInfo("Asia/Shanghai"))

def day(value):
    return value if type(value) is date else date.fromisoformat(value)

def months_before(value, months=12):
    value = day(value)
    index = value.year * 12 + value.month - 1 - months
    year, month = divmod(index, 12)
    return date(year, month + 1, min(value.day, monthrange(year, month + 1)[1]))

def serialize(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: serialize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialize(v) for v in value]
    return value

def result(**values):
    return dict(values, action="no_order", formal_eligibility=False)

def latest(rows, cutoff, key):
    cutoff = instant(cutoff)
    selected = {}
    for row in rows:
        available = instant(row["available_at"])
        if available > cutoff:
            continue
        identity = row[key]
        old = selected.get(identity)
        if old is None or available > instant(old["available_at"]):
            selected[identity] = row
        elif available == instant(old["available_at"]) and row != old:
            raise ValueError("Conflicting versions at identical availability")
    return selected


def close_at(value):
    """Shanghai formal close; trading-session membership is supplied by the caller."""
    return datetime.combine(day(value), time(15), ZoneInfo("Asia/Shanghai"))


def require_close(as_of, cutoff):
    if instant(cutoff) != close_at(as_of):
        raise ValueError("Cutoff must be the as_of Shanghai formal close")


FINANCIAL_FIELDS = ("issuer_id", "currency", "scope", "earnings_basis", "accounting_basis")


def financial_identity(row):
    """Explicit, comparable consolidated attributable earnings, never parent-only."""
    if any(not isinstance(row.get(k), str) or not row[k].strip() for k in FINANCIAL_FIELDS):
        raise ValueError("Missing explicit financial identity/basis")
    if row["scope"] != "CONSOLIDATED" or row["earnings_basis"] != "ATTRIBUTABLE_TO_PARENT":
        raise ValueError("Unsupported earnings scope/basis")
    return tuple(row[k] for k in FINANCIAL_FIELDS)
