"""Explain PE comparability without IO or granting investment eligibility."""
import hashlib
import json
from datetime import date
from decimal import Decimal
from statistics import median
from .industry_board_statistics_v1 import number

RULE_VERSION = 'pe-applicability-v1'
# Engineering warnings, not Huangyang formulae or universal industry standards.
POLICY = dict(version='pe-applicability-warning-v1', near_zero_to_median='0.05',
              min_unique_profit_periods=12, positive_profit_range_warning='10')
LABELS = {
 'REFERENCE_OK':'可作历史参照', 'CAUTION':'谨慎参照',
 'NOT_APPLICABLE':'当前PE不适用', 'UNKNOWN':'适用性待核'}

def assess_pe_applicability(entity, financial_context, series_diagnostics, research_policy):
    d = series_diagnostics
    current = d.get('current') or {}
    sources = d.get('source_refs') or []
    policy = research_policy or {}
    rows = {}
    conflicts = []
    invalid_periods = []
    dated_values = {}
    ambiguous_periods = set()
    for p in sorted(d.get('profit_points', []), key=lambda p:(p.get('date',''),str(p.get('earnings_ttm','')))):
        if p.get('date', '') > d.get('as_of', ''):
            continue
        period = p.get('earnings_report_period')
        v = number(p.get('earnings_ttm'))
        try:
            period_date = date.fromisoformat(period or '')
            if period_date > date.fromisoformat(p['date']):
                raise ValueError('future earnings period')
        except (ValueError, TypeError, KeyError):
            invalid_periods.append(str(period))
            continue
        if v is None:
            continue
        key = (period,p['date'])
        if key in dated_values and dated_values[key] != v:
            ambiguous_periods.add(period)
        dated_values[key] = v
        # A quarter is one earning observation, not dozens of independent weeks.
        if period in rows and rows[period] != v:
            conflicts.append(period)
        rows[period] = v
    for period in ambiguous_periods:
        rows.pop(period,None)
    values = list(rows.values())
    positive = [v for v in values if v > 0]
    earnings = number(current.get('earnings_ttm'))
    midpoint = Decimal(str(median(positive))) if positive else None
    ratio = earnings / midpoint if midpoint and earnings is not None else None
    spread = max(positive)/min(positive) if positive else None
    position = ((sum(v < earnings for v in values)+Decimal('.5')*sum(v == earnings for v in values))*100/len(values)
                if values and earnings is not None else None)
    warnings, missing, hard = [], [], []
    if earnings is not None and earnings <= 0:
        hard.append('NON_POSITIVE_EARNINGS')
    if current.get('reason') in {'INVALID_CAPITAL_INPUT','INVALID_EARNINGS_INPUT'} or d.get('scope_conflict'):
        hard.append('CAPITAL_OR_EARNINGS_SCOPE_CONFLICT')
    if d.get('unit_conflict'):
        hard.append('CURRENCY_OR_UNIT_CONFLICT')
    if d.get('unit_unverified'):
        missing.append('CURRENCY_OR_UNIT_UNVERIFIED')
    try:
        current_period = date.fromisoformat(current.get('earnings_report_period') or '')
        if earnings is None or current_period > date.fromisoformat(d['as_of']):
            raise ValueError('invalid current earnings period')
    except (ValueError, TypeError, KeyError):
        missing.append('CURRENT_TTM_PERIOD_OR_VALUE_MISSING')
    if not sources:
        missing.append('SOURCE_REFS_MISSING')
    if len(rows) < POLICY['min_unique_profit_periods']:
        missing.append('INSUFFICIENT_UNIQUE_PROFIT_PERIODS')
    if not policy.get('evidence_refs'):
        missing.append('BUSINESS_COMPARABILITY_POLICY_UNAVAILABLE')
    if not financial_context or financial_context.get('status') == 'NOT_EVALUATED':
        missing.append('FINANCIAL_CONTEXT_UNAVAILABLE')
    mode = policy.get('research_mode')
    if policy.get('cycle_review_required') or mode in {'INDUSTRY_ONLY_OBSERVATION','CYCLICAL_OBSERVATION','CYCLE_OBSERVATION'}:
        warnings.append('CYCLICAL_OR_CAPITAL_INTENSIVE_REVIEW_REQUIRED')
    elif mode in {'FINANCIAL_MODEL_RESEARCH','CLASSIFICATION_OBSERVATION','LIMITED_OBSERVATION','ENHANCED_OBSERVATION'}:
        warnings.append('SPECIAL_RESEARCH_POLICY_REVIEW_REQUIRED')
    if any(v <= 0 for v in values):
        warnings.append('HISTORICAL_NON_POSITIVE_EARNINGS')
    if ratio is not None and 0 < ratio <= Decimal(POLICY['near_zero_to_median']):
        warnings.append('NEAR_BREAKEVEN_EARNINGS')
    if spread is not None and spread >= Decimal(POLICY['positive_profit_range_warning']):
        warnings.append('LARGE_HISTORICAL_EARNINGS_RANGE')
    if conflicts:
        warnings.append('PROFIT_PERIOD_REVISION_CONFLICT')
    if ambiguous_periods:
        missing.append('SAME_DATE_PROFIT_CONFLICT')
    if invalid_periods:
        warnings.append('INVALID_PROFIT_PERIOD_EXCLUDED')
    warnings.extend(t['code'] for t in (financial_context or {}).get('tags', []))
    business_changes = [event for event in d.get('business_changes',[]) if
        isinstance(event,dict) and (event.get('source_refs') or event.get('source')) and
        event.get('date') and event['date'] <= d.get('as_of','')]
    if business_changes:
        warnings.append('KNOWN_BUSINESS_CHANGE')
    windows = d.get('windows') or {}
    states = {v.get('state') for v in windows.values() if v.get('eligible')}
    if {'BELOW_REFERENCE','ABOVE_REFERENCE'} <= states:
        warnings.append('WINDOW_POSITION_CONFLICT')
    status = 'NOT_APPLICABLE' if hard else 'UNKNOWN' if missing else 'CAUTION' if warnings else 'REFERENCE_OK'
    reasons = list(dict.fromkeys(hard+missing+warnings))
    return dict(status=status,summary=LABELS[status],reason_codes=reasons,
        evidence_refs=sources,policy_evidence_refs=policy.get('evidence_refs',[]),
        research_policy_scope='STATIC_RESEARCH_CONFIGURATION_NOT_CURRENT_RISK_FACT',
        research_policy=mode,rule_version=RULE_VERSION,
        satisfied_conditions=['SOURCE_BOUND_CURRENT_TTM','UNIQUE_PERIOD_EARNINGS_HISTORY','SOURCED_RESEARCH_POLICY'] if not missing and not hard else [],
        missing_evidence=missing,risk_factors=warnings,
        diagnostics=dict(unique_profit_periods=len(rows),positive_periods=len(positive),
            non_positive_periods=len(values)-len(positive),current_ttm=earnings,
            historical_positive_median=midpoint,current_to_positive_median=ratio,
            positive_profit_max_min_ratio=spread,earnings_percentile=position,
            profit_periods=rows,conflicting_periods=sorted(set(conflicts)),invalid_periods=sorted(set(invalid_periods)),
            profit_period_selection='LATEST_OBSERVATION_DATE_CURRENT_REVISION_NOT_PIT',
            ambiguous_periods=sorted(ambiguous_periods),
            policy_sha256=hashlib.sha256(json.dumps(policy,sort_keys=True,ensure_ascii=False).encode('utf-8')).hexdigest(),windows=windows,
            business_changes=business_changes,warning_policy=POLICY),
        limitation='历史盈利可比性仅用于研究参照，不证明未来盈利稳定或投资准入。')


def apply_research_purpose(statistics, applicability):
    observation = dict(statistics['retrospective_observation'])
    observation['attention_level'] = applicability['status']
    if applicability['status'] == 'NOT_APPLICABLE' or 'CURRENT_TTM_PERIOD_OR_VALUE_MISSING' in applicability['reason_codes']:
        observation.update(eligible=False,state='NOT_APPLICABLE')
        observation['reason_codes'] = list(dict.fromkeys(observation['reason_codes']+applicability['reason_codes']))
    observation['opportunity_label_eligible'] = observation['eligible'] and applicability['status'] == 'REFERENCE_OK'
    return observation
