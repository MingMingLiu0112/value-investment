"""Bounded public-source acquisition. Provider reports are never PIT evidence."""
from __future__ import annotations
import hashlib
import io
import json
import math
from decimal import Decimal, InvalidOperation
import time
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from .repository_v1 import ObservationRepository
from ...application.product.common import write_new_bytes
from datetime import datetime, timezone
from pathlib import Path
import requests

INDEX_CODES = {'CSI:000300':'000300','CSI:000905':'000905','CSI:000852':'000852','SSE:000001':'000001','SZSE:399001':'399001','SZSE:399006':'399006','CSI:000922':'000922'}

class PublicProviders:
    def __init__(self, root, allow_network=False, request_budget=300, cancelled=None, daily_request_budget=1000):
        self.root = Path(root)
        self.allow_network = allow_network
        self.request_budget = request_budget
        self.daily_request_budget = daily_request_budget
        self.cancelled = cancelled or (lambda: False)
        self.requests_used = 0
        self.cache_date = datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
        self._last_request = {}
        self.repo = ObservationRepository(self.root)

    def _get(self, url, params=None, *, data=None, headers=None):
        key = hashlib.sha256(json.dumps([url, params, data, self.cache_date], sort_keys=True).encode()).hexdigest()
        folder = self.root / 'runtime/valuation-observation-v1/raw'
        meta_path = folder / (key + '.json')
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding='utf-8'))
            body = (folder / meta['payload']).read_bytes()
            if hashlib.sha256(body).hexdigest() != meta['sha256']:
                raise ValueError('raw payload hash mismatch')
            return body, meta
        if self.cancelled():
            raise RuntimeError('CANCELLED')
        if not self.allow_network:
            raise RuntimeError('NETWORK_DISABLED_CACHE_MISS')
        host = urlsplit(url).hostname
        for attempt in range(2):
            if self.requests_used >= self.request_budget:
                raise RuntimeError('REQUEST_BUDGET_EXHAUSTED')
            if self.cancelled():
                raise RuntimeError('CANCELLED')
            budget_path = 'raw/budget-' + datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat() + '.json'
            # Reserve before sending, including failed requests and retries.
            from ...application.portfolio.private_journal_lock import InterProcessLock
            with InterProcessLock(folder / 'budget.lock', timeout_seconds=2):
                state = self.repo.read(budget_path) if self.repo.exists(budget_path) else {'used': 0, 'last': {}}
                if state['used'] >= self.daily_request_budget:
                    raise RuntimeError('DAILY_REQUEST_BUDGET_EXHAUSTED')
                delay = max(0, 1 - (time.time() - state['last'].get(host, 0)))
                if delay:
                    time.sleep(delay)
                state['used'] += 1
                state['last'][host] = time.time()
                self.repo.replace(budget_path, state)
            self.requests_used += 1
            try:
                sender = requests.post if data is not None else requests.get
                options = dict(params=params, timeout=(5, 20), allow_redirects=False)
                if data is not None:
                    options['data'] = data
                if headers:
                    options['headers'] = headers
                response = sender(url, **options)
                break
            except (requests.Timeout, requests.ConnectionError):
                if attempt == 1:
                    raise
        body = response.content
        sha = hashlib.sha256(body).hexdigest()
        folder.mkdir(parents=True, exist_ok=True)
        payload = sha + '.raw'
        if not (folder / payload).exists():
            write_new_bytes(folder / payload, body)
        meta = dict(url=response.url, retrieved_at=datetime.now(timezone.utc).isoformat(), sha256=sha, payload=payload, status_code=response.status_code)
        # Failed responses are evidence, never a successful cache entry.
        target = meta_path if response.status_code == 200 else folder / (key + '.failure.json')
        self.repo.immutable('raw/responses/' + key + '-' + hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest() + '.json', meta)
        self.repo.replace('raw/' + target.name, meta)
        if response.status_code != 200:
            raise RuntimeError(f'HTTP_{response.status_code}: {response.url}; sha256={sha}')
        return body, meta

    def _series(self, entity_id, kind, rows, ref, name=None):
        points = []
        for date, value in rows:
            try:
                pe = Decimal(str(value).replace(',', '').strip())
                day = str(date)[:10]
                datetime.strptime(day, '%Y-%m-%d')
            except (ValueError, TypeError, InvalidOperation):
                continue
            if pe.is_finite():
                points.append(dict(date=day, pe=format(pe, "f") if pe > 0 else None, market_cap=None, earnings_ttm=None, source_refs=[ref]))
        points = sorted({p['date']:p for p in points}.values(), key=lambda p:p['date'])
        return dict(descriptor=dict(method='provider_reported', pit=False, completeness='UNVERIFIED', date_semantics='provider_observation_date_not_verified_exchange_session', pe_field='PE_TTM' if kind == 'stock' else 'PE1', source_refs=[ref]), points=points, name=name or entity_id, entity_type=kind, entity_id=entity_id, latest_point_date=points[-1]['date'] if points else None, comparison_trade_date=None, lag_trading_sessions=None, freshness_status='UNVERIFIED')

    def stock_series(self, entity_id):
        code = entity_id.split(':')[-1]
        if len(code) != 6 or not code.isdigit():
            raise ValueError('six-digit stock code required')
        params = dict(openapi='1', dspName='iphone', tn='tangram', client='app', query='市盈率(TTM)', code=code, word='', resource_id='51171', market='ab', tag='市盈率(TTM)', chart_select='近十年', industry_select='', skip_industry='1', finClientType='pc')
        body, ref = self._get('https://finance.baidu.com/opendata', params)
        result = json.loads(body)['Result'][0]['DisplayData']['resultData']['tplData']['result']
        if str(result.get('code')) != code:
            raise ValueError('BAIDU_STOCK_IDENTITY_MISMATCH')
        chart = result['chartInfo'][0]['body']
        rows = [list(row.values()) if isinstance(row, dict) else row for row in chart]
        series = self._series(entity_id, 'stock', rows, ref, result.get('name') or None)
        series['descriptor']['provider_name_present'] = bool(result.get('name'))
        if not result.get('name'):
            try:
                name, name_ref = self.stock_name(entity_id)
                series['name'] = name
                series['descriptor']['name_source_refs'] = [name_ref]
            except Exception as exc:
                series['descriptor']['name_resolution_error'] = f'{type(exc).__name__}: {exc}'
        return series

    def _component_report(self, code, report_name, page_size):
        # AKShare stock_report_em uses these named Eastmoney reports. Keep bytes
        # and explicit pagination admission rather than positional DataFrame columns.
        params = dict(columns='ALL', source='WEB', client='WEB',
            filter=f'(SECURITY_CODE="{code}")', pageNumber='1', sortTypes='-1',
            reportName=report_name, sortColumns='TRADE_DATE' if report_name=='RPT_VALUEANALYSIS_DET' else 'REPORT_DATE',
            pageSize=str(page_size))
        body, ref = self._get('https://datacenter-web.eastmoney.com/api/data/v1/get', params)
        doc = json.loads(body, parse_float=Decimal)
        result = doc.get('result') or {}
        rows = result.get('data')
        if (doc.get('success') is False or result.get('pages') != 1 or
            not isinstance(rows, list) or not rows or type(result.get('count')) is not int or
            result['count'] != len(rows) or len(rows) > page_size):
            raise ValueError('COMPONENT_SOURCE_INCOMPLETE_OR_SCHEMA_CHANGED')
        return rows, [ref]

    def _archived_official_listing(self, entity_id):
        """Use one latest valid complete official batch per label, never merge vintages."""
        from urllib.parse import parse_qs
        from ...official_universe import parse_sse, parse_szse
        from .stock_components_v1 import parse_official_listing
        exchange, code = entity_id.split(':')
        if exchange not in {'SSE', 'SZSE'}:
            return None, []  # BSE selected-layer dates have a different basis.
        label = 'SZSE_A' if exchange=='SZSE' else 'SSE_8' if code.startswith('688') else 'SSE_1'
        if not hasattr(self, '_official_listing_cache'):
            self._official_listing_cache = {}
        if label not in self._official_listing_cache:
            index, errors, candidates, seen = {}, [], [], set()
            archives = sorted((self.root / 'runtime/daily-marketwide').glob('*/official-universe.json'), reverse=True)[:64]
            for archive in archives:
                try:
                    manifest_bytes = archive.read_bytes()
                    manifest = json.loads(manifest_bytes)
                    for source in manifest.get('sources', []):
                        if source.get('label') != label:
                            continue
                        observed = datetime.fromisoformat(source['fetched_at'])
                        if observed.tzinfo is None:
                            raise ValueError('OFFICIAL_LISTING_ARCHIVE_TIME_UNZONED')
                        candidates.append((observed, archive, manifest_bytes, source))
                except (ValueError, KeyError, TypeError, OSError) as exc:
                    errors.append(dict(source='official_listing_archive', label=label, archive=str(archive),
                                       reason=type(exc).__name__+': '+str(exc)[:250]))
            for _, archive, manifest_bytes, source in sorted(candidates, key=lambda c:c[0], reverse=True):
                sha, local = source.get('sha256', ''), None
                try:
                    if source.get('http_status', 200) != 200:
                        raise ValueError('OFFICIAL_LISTING_HTTP_STATUS_'+str(source.get('http_status')))
                    url = urlsplit(source.get('url', ''))
                    query = parse_qs(url.query)
                    if exchange == 'SSE':
                        valid = (url.hostname=='query.sse.com.cn' and url.path=='/sseQuery/commonQuery.do'
                            and query.get('sqlId')==['COMMON_SSE_CP_GPJCTPZ_GPLB_GP_L']
                            and query.get('STOCK_TYPE')==[label.split('_')[1]])
                    else:
                        valid = (url.hostname=='www.szse.cn' and url.path=='/api/report/ShowReport'
                            and query.get('CATALOGID')==['1110'] and query.get('TABKEY')==['tab1']
                            and query.get('SHOWTYPE')==['xlsx'])
                    if url.scheme!='https' or not valid:
                        raise ValueError('OFFICIAL_LISTING_SOURCE_IDENTITY_MISMATCH')
                    if len(sha)!=64 or any(c not in '0123456789abcdef' for c in sha):
                        raise ValueError('OFFICIAL_LISTING_HASH_INVALID')
                    if sha in seen:
                        errors.append(dict(source='official_listing_archive', label=label, archive=str(archive),
                                           sha256=sha, reason='DUPLICATE_REJECTED_ORIGINAL_SKIPPED'))
                        continue
                    local = archive.parent / 'official-raw' / (sha+'.bin')
                    if not local.is_file():
                        local = Path(source.get('local_path', ''))
                    if not local.is_file():
                        raise ValueError('OFFICIAL_LISTING_ORIGINAL_MISSING')
                    body = local.read_bytes()
                    if hashlib.sha256(body).hexdigest()!=sha:
                        raise ValueError('OFFICIAL_LISTING_HASH_MISMATCH')
                    seen.add(sha)  # De-duplicate parsing only after exact-byte verification.
                    rows = parse_szse(body) if exchange=='SZSE' else parse_sse(body, '主板' if label=='SSE_1' else '科创板')
                    ref = dict(source, local_path=str(local.resolve()),
                               manifest_path=str(archive.resolve()), manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest())
                    batch = {}
                    for row in rows:
                        if row.get('exchange')!=exchange or row.get('security_type')!='A股':
                            continue
                        key = exchange+':'+row['symbol']
                        value = parse_official_listing(key, row, [ref])
                        if key in batch:
                            raise ValueError('OFFICIAL_LISTING_DUPLICATE_SECURITY_OR_DATE_CONFLICT')
                        batch[key] = value
                    if not batch:
                        raise ValueError('OFFICIAL_LISTING_EMPTY_BATCH')
                    index = batch  # Atomic admission: never retain half a rejected batch.
                    break  # Older batches cannot fill holes or silently override dates.
                except Exception as exc:
                    reason = str(exc)
                    if 'Duplicate exchange codes' in reason:
                        reason = 'OFFICIAL_LISTING_DUPLICATE_SECURITY_OR_DATE_CONFLICT: '+reason
                    errors.append(dict(source='official_listing_archive', label=label, archive=str(archive),
                                       sha256=sha, local_path=str(local) if local else None,
                                       reason=type(exc).__name__+': '+reason[:250]))
            self._official_listing_cache[label] = (index, errors)
        index, errors = self._official_listing_cache[label]
        result = index.get(entity_id)
        return (dict(result, archive_gaps=list(errors)) if result is not None else None), errors

    def stock_listing(self, entity_id):
        # AKShare stock_individual_info_em: f189 = listing date, f57 = security code.
        from .stock_components_v1 import parse_listing
        import re
        if not re.fullmatch(r'(SSE|SZSE|BSE):[0-9]{6}', entity_id):
            raise ValueError('INVALID_STOCK_ID')
        archived, archive_errors = self._archived_official_listing(entity_id)
        if archived is not None:
            return archived
        exchange, code = entity_id.split(':')
        body, ref = self._get('https://push2.eastmoney.com/api/qt/stock/get',
            dict(fltt='2', invt='2', fields='f57,f58,f189', secid=('1.' if exchange=='SSE' else '0.')+code))
        doc = json.loads(body)
        if doc.get('rc') != 0:
            raise ValueError('LISTING_SOURCE_FAILED')
        result = parse_listing(entity_id, doc.get('data'), [ref])
        result['archive_gaps'] = archive_errors
        return result

    def stock_components_series(self, entity_id):
        from .stock_components_v1 import parse_components, financial_context
        import re
        if not re.fullmatch(r'(SSE|SZSE|BSE):[0-9]{6}', entity_id):
            raise ValueError('INVALID_STOCK_ID')
        code = entity_id.split(':')[1]
        market, market_refs = self._component_report(code, 'RPT_VALUEANALYSIS_DET', 5000)
        income, income_refs = self._component_report(code, 'RPT_DMSK_FN_INCOME', 200)
        # Optional fundamentals fail independently; they must not erase a usable PE series.
        extra, refs, errors = {}, {'income': income_refs}, []
        for kind, report in (('cashflow', 'RPT_DMSK_FN_CASHFLOW'), ('balance', 'RPT_DMSK_FN_BALANCE')):
            try:
                rows, source_refs = self._component_report(code, report, 200)
                financial_context(entity_id, income, rows if kind=='cashflow' else [],
                                  rows if kind=='balance' else [])
                extra[kind], refs[kind] = rows, source_refs
            except Exception as exc:
                errors.append(dict(source=kind, reason=type(exc).__name__+': '+str(exc)[:300]))
        try:
            listing = self.stock_listing(entity_id)
        except Exception as exc:
            listing = None
            errors.append(dict(source='listing', reason=type(exc).__name__+': '+str(exc)[:300]))
        return parse_components(entity_id, market, income, market_refs+income_refs,
            cashflow=extra.get('cashflow'), balance=extra.get('balance'), listing=listing,
            report_refs=refs, source_errors=errors)

    def stock_name(self, entity_id):
        import re
        code = entity_id.split(':')[-1]
        if not re.fullmatch(r'\d{6}', code):
            raise ValueError('INVALID_STOCK_ID')
        body, ref = self._get(f'https://vip.stock.finance.sina.com.cn/corp/go.php/vISSUE_ShareBonus/stockid/{code}.phtml')
        text = body.decode('gb18030')
        title = re.search(r'<title>(.*?)</title>', text, flags=re.S)
        match = re.search(r'([^<>_]+?)\('+code+r'\)', title.group(1) if title else '')
        if not match:
            raise ValueError('STOCK_NAME_SCHEMA_MISMATCH')
        return match.group(1).strip(), ref

    def index_series(self, entity_id):
        current = self._index_current(entity_id)
        descriptor = current['descriptor']
        descriptor.update(method_id='OFFICIAL_INDEX_' + descriptor.get('pe_field', 'PE1') + '_V1',
            method='provider_reported', amount_unit='CNY', earnings_measure='UNKNOWN',
            earnings_time_basis='PROVIDER_REPORTED_CURRENT_REVISION', capital_basis='PROVIDER_DEFINED_UNVERIFIED',
            numerator_denominator_available=False, method_verification_status='UNVERIFIED',
            method_gaps=['TTM_PERIOD_NOT_VERIFIED','LOSS_TREATMENT_NOT_VERIFIED','CAP_AND_EARNINGS_NOT_PROVIDED'],
            pit=False, historical_signal_eligible=False)
        if not entity_id.startswith('SZSE:'):
            try:
                current = self._index_history(entity_id)
            except Exception as exc:
                if self.cancelled():
                    raise InterruptedError('TASK_CANCELLED') from exc
                current['history_failure'] = dict(error_type=type(exc).__name__, reason=str(exc)[:400])
        current = self._retain_index_history(current)
        dates = [p['date'] for p in current['points']]
        current['descriptor'].update(history_start=min(dates) if dates else None,
            history_end=max(dates) if dates else None, history_point_count=len(dates),
            history_status='DATED_PROVIDER_OBSERVATIONS' if dates else 'NO_DATED_PE_HISTORY',
            history_completeness='UNVERIFIED', source_refs=current['descriptor'].get('source_refs',[]))
        return current

    def _index_history(self, entity_id):
        end = self.cache_date
        from ...domain.valuation_observation.contracts_v1 import months_before
        start = months_before(end, 96).isoformat()
        body, ref = self._get('https://www.csindex.com.cn/csindex-home/perf/index-perf',
            dict(indexCode=INDEX_CODES[entity_id], startDate=start.replace('-',''), endDate=end.replace('-','')))
        data = json.loads(body)['data']
        expected = {'CSI:000300':'CSI 300 Index','CSI:000905':'CSI Smallcap 500 Index','CSI:000852':'CSI 1000 Index','SSE:000001':'SSE Composite Index','CSI:000922':'CSI Dividend Index'}
        if not isinstance(data,list) or not data:
            raise ValueError('CSI_HISTORY_EMPTY')
        calendar = self.calendar()
        sessions = set(calendar['dates'])
        rows, rejected, seen = [], [], {}
        for item in data:
            if item.get('indexCode') != INDEX_CODES[entity_id] or item.get('indexNameEnAll') != expected[entity_id]:
                raise ValueError('CSI_HISTORY_IDENTITY_MISMATCH')
            day = datetime.strptime(item['tradeDate'],'%Y%m%d').date().isoformat()
            if not start <= day <= end:
                raise ValueError('CSI_HISTORY_DATE_OUTSIDE_REQUEST')
            value = item['peg']
            if day in seen and seen[day] != value:
                raise ValueError('CSI_HISTORY_CONFLICTING_DATE')
            seen[day] = value
            if day not in sessions:
                rejected.append(day)
                continue
            rows.append((day,value))
        result = self._series(entity_id,'index',rows,ref,expected[entity_id])
        result['descriptor'].update(method_id='CSI_PERF_PEG_PROVIDER_V1', pe_field='peg',
            method='provider_reported', provider_field_interpretation='AKShare labels peg rolling PE; formula not independently verified',
            amount_unit='CNY', earnings_measure='UNKNOWN', earnings_time_basis='PROVIDER_REPORTED_CURRENT_REVISION',
            capital_basis='PROVIDER_DEFINED_UNVERIFIED', numerator_denominator_available=False,
            method_verification_status='UNVERIFIED', method_gaps=['LOSS_TREATMENT_NOT_VERIFIED','CAP_AND_EARNINGS_NOT_PROVIDED','OFFICIAL_PEG_FORMULA_NOT_VERIFIED'],
            pit=False, historical_signal_eligible=False, requested_start=start,requested_end=end,
            excluded_non_session_dates=sorted(set(rejected)), excluded_non_session_count=len(set(rejected)), calendar_source_refs=calendar.get('source_refs',[]))
        if not result['points']:
            raise ValueError('CSI_HISTORY_NO_VALID_PE')
        return result

    def _retain_index_history(self, current):
        snapshot = self.repo.snapshot()
        if not snapshot:
            return current
        old_entity = next((e for e in snapshot['entities'] if e['entity_id']==current['entity_id'] and e['entity_type']=='index'),None)
        if not old_entity:
            return current
        reference = snapshot['series'].get(old_entity.get('default_series_id'))
        if not reference:
            return current
        old = self.repo.verified(reference)
        fields = ('pe_field','provider','earnings_measure','capital_basis','earnings_time_basis')
        # Legacy PE1 is only compatible with PE1, never the separate perf peg method.
        if old['descriptor'].get('pe_field') != current['descriptor'].get('pe_field'):
            return current
        for field in fields[1:]:
            if field in old['descriptor'] and field in current['descriptor'] and old['descriptor'][field] != current['descriptor'][field]:
                legacy_default = (field == 'earnings_time_basis' and old['descriptor'][field] == 'PROVIDER_REPORTED') or (field == 'capital_basis' and old['descriptor'][field] == 'PROVIDER_DEFINED')
                if not legacy_default:
                    return current
        merged = {}
        for item in old['points']:
            merged[item['date']] = dict(item, source_refs=item.get('source_refs',old['descriptor'].get('source_refs',[])))
        conflicts=[]
        for item in current['points']:
            point=dict(item,source_refs=item.get('source_refs',current['descriptor'].get('source_refs',[])))
            previous=merged.get(item['date'])
            if previous and any(previous.get(k)!=point.get(k) for k in ('pe','market_cap','earnings_ttm')):
                conflicts.append(dict(date=item['date'],retained=previous,incoming=point))
            else:
                merged[item['date']]=point if previous is None else dict(previous,source_refs=previous['source_refs']+point['source_refs'])
        current['points']=[merged[k] for k in sorted(merged)]
        current['history_conflicts']=conflicts
        current['descriptor']['retained_history_ref']=reference
        current['descriptor']['history_conflict_count']=len(conflicts)
        if conflicts:
            current.update(status='PARTIAL',reason='HISTORICAL_VALUE_CONFLICT_RETAINED_PREVIOUS')
        return current

    def _index_current(self, entity_id):
        import pandas as pd
        code = INDEX_CODES[entity_id]
        if entity_id.startswith('SZSE:'):
            body, ref = self._get('https://www.cnindex.com.cn/index/indexList', {'channelCode':'-1','rows':'2000','pageNum':'1'})
            matches = [r for r in json.loads(body)['data']['rows'] if r['indexcode'] == code]
            expected_name = {'399001':'Shenzhen Component Index','399006':'ChiNext Index'}[code]
            if len(matches)!=1 or matches[0]['indexfullename']!=expected_name:
                raise ValueError('GUOZHENG_IDENTITY_MISMATCH')
            row = matches[0]
            result = self._series(entity_id, 'index', [], ref, expected_name)
            result['descriptor'].update(provider='Guozheng', pe_field='peDynamic', limitation='Official list provides PE but no observed valuation date; not a historical point')
            result['undated_observation'] = dict(pe=str(row['peDynamic']), market_cap=str(row['totalMarketValue']), source_refs=[ref])
            return result
        body, ref = self._get(f'https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/file/autofile/indicator/{code}indicator.xls')
        frame = pd.read_excel(io.BytesIO(body))
        columns = {suffix: next((c for c in frame.columns if str(c).endswith(suffix)), None) for suffix in ['Date', 'Index Code', 'English Name(Full)', 'P/E1']}
        if not all(columns.values()):
            raise ValueError('CSINDEX_SCHEMA_MISMATCH: ' + repr(list(frame.columns)))
        observed = set(frame[columns['Index Code']].astype(str).str.replace(r'\.0$', '', regex=True).str.zfill(6))
        if observed != {code}:
            raise ValueError('INDEX_IDENTITY_MISMATCH: ' + repr(observed))
        names = set(frame[columns['English Name(Full)']].astype(str))
        expected = {'CSI:000300':'CSI 300 Index', 'CSI:000905':'CSI Smallcap 500 Index', 'CSI:000852':'CSI 1000 Index', 'SSE:000001':'SSE Composite Index', 'CSI:000922':'CSI Dividend Index'}
        if names != {expected[entity_id]}:
            raise ValueError('INDEX_NAME_MISMATCH: ' + repr(names))
        rows = [(pd.to_datetime(str(row[columns['Date']]), format='%Y%m%d').date().isoformat(), row[columns['P/E1']]) for _, row in frame.iterrows()]
        return self._series(entity_id, 'index', rows, ref, next(iter(names)))

    def dividend_events(self, entity_id):
        import pandas as pd
        code = entity_id.split(':')[-1]
        if len(code) != 6 or not code.isdigit():
            raise ValueError('six-digit stock code required')
        body, ref = self._get(f'https://vip.stock.finance.sina.com.cn/corp/go.php/vISSUE_ShareBonus/stockid/{code}.phtml')
        tables = pd.read_html(io.StringIO(body.decode('gb18030', errors='replace')))
        matches = []
        for table in tables:
            aliases = {'送股(股)':'送股', '转增(股)':'转增', '派息(税前)(元)':'派息'}
            columns = [aliases.get(str(c[-1] if isinstance(c, tuple) else c), str(c[-1] if isinstance(c, tuple) else c)) for c in table.columns]
            if {'公告日期', '送股', '转增', '派息', '进度', '除权除息日', '股权登记日', '红股上市日'} <= set(columns):
                table.columns = columns
                matches.append(table[['公告日期','送股','转增','派息','进度','除权除息日','股权登记日','红股上市日']])
        if len(matches) != 1:
            raise ValueError('SINA_DIVIDEND_SCHEMA_MISMATCH')
        frame = matches[0]
        events = []
        for row in frame.itertuples(index=False, name=None):
            if len(row) < 8:
                continue
            try:
                cash = str(Decimal(str(row[3])) / Decimal('10'))
                ex_date = datetime.strptime(str(row[5]), '%Y-%m-%d').date().isoformat()
            except (ValueError, TypeError, InvalidOperation):
                continue
            events.append(dict(entity_id=entity_id, announcement_date=str(row[0]), ex_date=ex_date, cash_per_share=cash, currency='CNY', cash_basis='gross_per_share', source_cash_unit='CNY_per_10_shares', status=str(row[4]), distribution_kind='unknown', source_refs=[ref], implementation_verified=False, share_basis_verified=False))
        return dict(events=events, completeness='UNVERIFIED', source_refs=[ref])

    def calendar(self):
        import pandas as pd
        import py_mini_racer
        from akshare.stock.cons import hk_js_decode
        body, ref = self._get('https://finance.sina.com.cn/realstock/company/klc_td_sh.txt')
        js = py_mini_racer.MiniRacer()
        js.eval(hk_js_decode)
        values = js.call('d', body.decode().split('=')[1].split(';')[0].replace('"', ''))
        dates = self.validate_calendar_dates(values)
        return dict(dates=dates, status='SOURCE_REPORTED_VALIDATED', compatibility_status='OK', schema_version='provider-calendar-v1', official=False, validation=['iso_date','unique','strictly_increasing'], method='provider_reported', source_refs=[ref], coverage_start=dates[0], coverage_end=dates[-1])

    @staticmethod
    def validate_calendar_dates(values):
        import pandas as pd
        if not isinstance(values, list) or not values:
            raise ValueError('CALENDAR_SCHEMA_EMPTY_OR_INVALID')
        dates = [pd.Timestamp(x).date().isoformat() for x in values]
        for day in dates:
            datetime.strptime(day, '%Y-%m-%d')
        if len(set(dates)) != len(dates) or dates != sorted(dates):
            raise ValueError('CALENDAR_DUPLICATE_OR_UNORDERED')
        return dates

    def _node(self, node):
        from akshare.utils import demjson
        base = 'https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.'
        body, ref = self._get(base + 'getHQNodeStockCount', {'node': node})
        raw_count = json.loads(body)
        if isinstance(raw_count, list):
            raise ValueError('UNKNOWN_VENDOR_NODE: ' + node)
        count = int(raw_count)
        if count > 10000:
            raise ValueError('NODE_COUNT_EXCEEDS_BOUND')
        rows, refs = [], [ref]
        for page in range(1, math.ceil(count / 80) + 1):
            body, ref = self._get(base + 'getHQNodeData', dict(page=str(page), num='80', sort='symbol', asc='1', node=node, symbol='', _s_r_a='page'))
            batch = demjson.decode(body.decode())
            if not isinstance(batch, list):
                raise ValueError('NODE_SCHEMA_MISMATCH')
            rows.extend(batch)
            refs.append(ref)
        unique = {r['symbol']:r for r in rows}
        return dict(rows=list(unique.values()), expected_count=count, complete=len(unique)==count, source_refs=refs)

    def official_universe(self):
        from ...official_universe import SZSE_URL, SSE_URL, BSE_URL, parse_szse, parse_sse, parse_bse_page
        rows, refs, failures = [], [], {}
        jobs = [('SZSE', SZSE_URL, {'SHOWTYPE':'xlsx','CATALOGID':'1110','TABKEY':'tab1'}, parse_szse)]
        for kind, board in [('1','主板'),('8','科创板')]:
            jobs.append(('SSE_' + kind, SSE_URL, dict(STOCK_TYPE=kind, sqlId='COMMON_SSE_CP_GPJCTPZ_GPLB_GP_L', COMPANY_STATUS='2,4,5,7,8', type='inParams', isPagination='true', **{'pageHelp.pageSize':'10000','pageHelp.pageNo':'1','pageHelp.beginPage':'1','pageHelp.endPage':'1'}), lambda raw, board=board:parse_sse(raw,board)))
        for label,url,params,parser in jobs:
            try:
                body,ref=self._get(url,params,headers={'Referer':'https://www.sse.com.cn/assortment/stock/list/share/','User-Agent':'Mozilla/5.0'})
                rows.extend(parser(body));refs.append(ref)
            except Exception as exc:
                failures[label]=f'{type(exc).__name__}: {exc}'
        try:
            declared = None
            for index in range(30):
                body,ref=self._get(BSE_URL,data={'page':str(index),'typejb':'T','xxfcbj[]':'2','xxzqdm':'','sortfield':'xxzqdm','sorttype':'asc'})
                page=parse_bse_page(body); refs.append(ref)
                current=(int(page['totalElements']),int(page['totalPages']))
                if declared is not None and current != declared:
                    raise ValueError('BSE_TOTAL_CHANGED')
                declared=current
                if current[1]>30 or int(page['number'])!=index:
                    raise ValueError('BSE_PAGE_BOUND_OR_SEQUENCE')
                for r in page['content']:
                    rows.append(dict(symbol=str(r['xxzqdm']),name=r['xxzqjc'],exchange='BSE',security_type='A股'))
                if index+1>=current[1]:
                    break
        except Exception as exc:
            failures['BSE']=f'{type(exc).__name__}: {exc}'
        rows=[dict(r,entity_id=r['exchange']+':'+r['symbol']) for r in rows if r['security_type']=='A股']
        if len({r['entity_id'] for r in rows})!=len(rows):
            raise ValueError('DUPLICATE_ORDINARY_A_IDENTITY')
        return dict(rows=rows, complete=not failures, failures=failures, source_refs=refs)

    def ordinary_a_universe(self):
        result = self._node('hs_a')
        rows = []
        for row in result['rows']:
            symbol = row['symbol']
            if symbol[:2] not in ('sh', 'sz', 'bj'):
                raise ValueError('UNEXPECTED_SECURITY_ID: ' + symbol)
            rows.append(dict(entity_id={'sh':'SSE:', 'sz':'SZSE:', 'bj':'BSE:'}[symbol[:2]] + symbol[2:], name=row['name'], quote=row, source_refs=result['source_refs']))
        return dict(rows=rows, vendor_node_complete=result['complete'], universe_complete=False, reason='Vendor hs_a membership is not proof of all three exchange ordinary-A coverage', source_refs=result['source_refs'])

    def ranking_inputs(self, as_of):
        try:
            return self._ranking_inputs(as_of)
        except Exception as exc:
            if self.cancelled():
                raise RuntimeError('CANCELLED') from exc
            return dict(as_of=str(as_of), rows=[], ranking_scope='COVERED_ONLY', universe_count=None, unresolved_count=None, universe_complete=False, status='UNRESOLVED', failures=[dict(stage='ranking_acquisition', error=f'{type(exc).__name__}: {exc}')], source_refs=[])

    def _ranking_inputs(self, as_of):
        self.cache_date = str(as_of)
        result = self.ordinary_a_universe()
        failures = []
        try:
            official = self.official_universe()
            failures.extend(dict(stage='official_universe:' + key, error=value) for key,value in official.get('failures', {}).items())
        except Exception as exc:
            if self.cancelled():
                raise RuntimeError('CANCELLED') from exc
            official = dict(rows=[], complete=False, source_refs=[])
            failures.append(dict(stage='official_universe', error=f'{type(exc).__name__}: {exc}'))
        try:
            ledger = self.dividend_ledger(as_of)
        except Exception as exc:
            if self.cancelled():
                raise RuntimeError('CANCELLED') from exc
            ledger = dict(rows=[], events=[], complete=False, source_refs=[])
            failures.append(dict(stage='dividend_ledger', error=f'{type(exc).__name__}: {exc}'))
        by_id = {r['entity_id']:r for r in official['rows']}
        events = {}
        for event in ledger['events']:
            events.setdefault(event['entity_id'], []).append(event)
        rows = [dict(r, identity=by_id.get(r['entity_id']), dividend_events=events.get(r['entity_id'], []), dividend_state='UNKNOWN', quote_date_verified=False) for r in result['rows']]
        return dict(as_of=str(as_of), rows=rows, ranking_scope='COVERED_ONLY', universe_count=len(rows), status='PARTIAL', failures=failures, actual_counts=dict(universe_rows=len(rows), official_identity_rows=len(official['rows']), dividend_events=len(ledger['events'])), official_universe=official, ledger_complete=ledger['complete'], source_refs=result['source_refs']+official.get('source_refs',[])+ledger['source_refs'], reason='Vendor quotes require same-session close verification; implementation originals and share basis not yet reconciled')

    def industry_series(self, industry_id, *, as_of, member_series=None):
        from .industry_sources_v1 import industry_series
        return industry_series(self, industry_id, as_of=as_of, member_series=member_series)

    def industry_preflight(self, as_of):
        url='https://www.swsresearch.com/institute-sw/api/index_analysis/index_analysis_report/'
        params=dict(page='1',page_size='50',index_type='一级行业',start_date=str(as_of),end_date=str(as_of),type='DAY',swindexcode='all')
        try:
            body,ref=self._get(url,params)
            data=json.loads(body)['data']
            rows=data['results']
            if not isinstance(rows,list) or any(not {'swindexcode','swindexname','bargaindate','pe'} <= set(row) for row in rows):
                raise ValueError('SW_REPORT_SCHEMA_MISMATCH')
            return dict(status='METHOD_VERIFICATION_PENDING',source_refs=[ref],observed_count=len(rows),
                declared_count=data['count'],rows=rows,as_of=str(as_of),taxonomy_requested='SW2021_L1',
                reason='官方报告已取得，但分类版本、盈利期间和亏损处理尚未核实；不冒充完整行业整体法历史。')
        except Exception as exc:
            if self.cancelled():
                raise InterruptedError('TASK_CANCELLED') from exc
            return dict(status='SOURCE_UNAVAILABLE',source_url=url,as_of=str(as_of),observed_count=None,
                taxonomy_requested='SW2021_L1',reason=type(exc).__name__+': '+str(exc)[:400])

    def industry_members(self, industry_id=None, **kwargs):
        if industry_id is None:
            body, ref = self._get('https://vip.stock.finance.sina.com.cn/q/view/newSinaHy.php')
            try:
                text = body.decode('utf-8')
            except UnicodeDecodeError:
                text = body.decode('gb18030')
            data = json.loads(text[text.index('{'):])
            industries = [dict(industry_id=k, name=v.split(',')[1], provider_count=int(v.split(',')[2])) for k,v in data.items()]
            return dict(industries=industries, taxonomy_id='SINA_INDUSTRY_CURRENT', source_refs=[ref])
        result = self._node(industry_id)
        return dict(industry_id=industry_id, members=result['rows'], complete=result['complete'], expected_count=result['expected_count'], taxonomy_id='SINA_INDUSTRY_CURRENT', membership_mode='current_constituents', effective_date=None, source_refs=result['source_refs'])

    def dividend_ledger(self, as_of, max_pages=30):
        # Full-market implemented-event acquisition; no supplier-yield preselection.
        import pandas as pd
        start = (pd.Timestamp(as_of) - pd.DateOffset(months=12)).date().isoformat()
        params = dict(sortColumns='EX_DIVIDEND_DATE,SECURITY_CODE', sortTypes='-1,1', pageSize='500', pageNumber='1', reportName='RPT_SHAREBONUS_DET', columns='ALL', source='WEB', client='WEB', filter=f"(EX_DIVIDEND_DATE>'{start}')(EX_DIVIDEND_DATE<='{as_of}')")
        rows, refs = [], []
        pages = 1
        for page in range(1, max_pages + 1):
            params['pageNumber'] = str(page)
            body, ref = self._get('https://datacenter-web.eastmoney.com/api/data/v1/get', params)
            data = json.loads(body)
            if not data.get('result'):
                raise ValueError('DIVIDEND_LEDGER_SCHEMA: ' + repr(data)[:400])
            result = data['result']
            pages = int(result['pages'])
            rows.extend(result['data'])
            refs.append(ref)
            if page >= pages:
                break
        events = [dict(entity_id=({'SH':'SSE:', 'SZ':'SZSE:', 'BJ':'BSE:'}.get(r['SECUCODE'].split('.')[-1], 'UNKNOWN:') + r['SECURITY_CODE']), name=r['SECURITY_NAME_ABBR'], ex_date=str(r['EX_DIVIDEND_DATE'])[:10], announcement_date=str(r['NOTICE_DATE'])[:10], cash_per_share=str(Decimal(str(r['PRETAX_BONUS_RMB']))/Decimal('10')) if r['PRETAX_BONUS_RMB'] is not None else None, implementation_status=r['ASSIGN_PROGRESS'], implementation_plan=r['IMPL_PLAN_PROFILE'], share_bonus_ratio=r['BONUS_RATIO'], capitalization_ratio=r['IT_RATIO'], implementation_verified=False, share_basis_verified=False, source_refs=refs) for r in rows]
        return dict(rows=rows, events=events, window_start_exclusive=start, window_end_inclusive=str(as_of), complete=page>=pages, pages=pages, acquired_pages=page, source_refs=refs, implementation_verified=False, method='provider_reported')

    def verify_dividend_implementation(self, entity_id, issuer_name, *, announcement_date, ex_date, cash_per_share, as_of):
        """Acquire official index + original; verify only explicitly parsed notice terms.

        Does not infer an absence of later share events from a cash-only notice.
        """
        import re
        from decimal import Decimal
        from ..filings.pdf_text import extract_pages
        code = entity_id.split(':')[-1]
        if len(code)!=6 or not code.isdigit():
            raise ValueError('INVALID_STOCK_ID')
        params = dict(pageNum='1', pageSize='30', column='sse' if entity_id.startswith('SSE:') else 'szse', tabName='fulltext', stock='', searchkey=issuer_name+' 实施', secid='', plate='', category='', trade='', seDate=announcement_date+'~'+announcement_date, sortName='time', sortType='desc', isHLtitle='true')
        body, index_ref = self._get('https://www.cninfo.com.cn/new/hisAnnouncement/query', data=params)
        index = json.loads(body)
        rows = [r for r in index.get('announcements',[]) if r.get('secCode')==code and '实施' in r.get('announcementTitle','') and ('分红' in r['announcementTitle'] or '权益分派' in r['announcementTitle'])]
        if index.get('hasMore') or len(rows)!=1:
            raise ValueError('OFFICIAL_IMPLEMENTATION_INDEX_AMBIGUOUS_OR_INCOMPLETE')
        row=rows[0]
        adjunct=row['adjunctUrl']
        if not re.fullmatch(r'finalpage/\d{4}-\d{2}-\d{2}/\d{10}\.PDF',adjunct):
            raise ValueError('OFFICIAL_PDF_PATH_INVALID')
        if adjunct.split('/')[1] != announcement_date:
            raise ValueError('OFFICIAL_PUBLICATION_DATE_MISMATCH')
        body, pdf_ref=self._get('https://static.cninfo.com.cn/'+adjunct)
        if not body.startswith(b'%PDF'):
            raise ValueError('OFFICIAL_ORIGINAL_NOT_PDF')
        pages=extract_pages(self.root/'runtime/valuation-observation-v1/raw'/pdf_ref['payload'],limit=4)
        text=re.sub(r'\s+', '', ''.join(pages)).replace('Ａ', 'A')
        if issuer_name not in text or ('证券代码：'+code) not in text or not any(term in text for term in ('股东会审议通过', '股东大会审议通过')):
            raise ValueError('IMPLEMENTATION_IDENTITY_APPROVAL_MISMATCH')
        amounts=re.findall(r'A股每股现金红利(?:人民币)?([0-9.]+)元（含税）',text)
        dates=re.findall(r'A股(\d{4}/\d{1,2}/\d{1,2})[－—-](\d{4}/\d{1,2}/\d{1,2})(\d{4}/\d{1,2}/\d{1,2})',text)
        if not amounts or not dates or Decimal(amounts[0])!=Decimal(str(cash_per_share)):
            raise ValueError('IMPLEMENTATION_AMOUNT_OR_DATE_SCHEMA_MISMATCH')
        record, observed_ex, payment=[datetime.strptime(v,'%Y/%m/%d').date().isoformat() for v in dates[0]]
        if observed_ex!=ex_date or not record<observed_ex or observed_ex>str(as_of) or announcement_date>str(as_of):
            raise ValueError('IMPLEMENTATION_DATE_MISMATCH')
        result=dict(entity_id=entity_id, issuer_name=issuer_name, announcement_date=announcement_date, ex_date=observed_ex, record_date=record, payment_date=payment, cash_per_share=str(Decimal(amounts[0])), currency='CNY', cash_basis='gross_per_share', implementation_verified=True, share_basis_verified=False, share_basis_status='NOTICE_RECORD_DATE_BASIS_VERIFIED_CURRENT_DATE_CONVERSION_UNRESOLVED', current_share_conversion_factor=None, as_of=str(as_of), source_refs=[index_ref,pdf_ref], evidence_pages=list(range(1,len(pages)+1)), evidence_excerpt=pages[0], method='official_notice_terms', pit=False, action='no_order', formal_eligibility=False)
        digest=hashlib.sha256(json.dumps(result,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        artifact=self.repo.immutable('raw/verified-implementation/'+digest+'.json',result)
        return dict(result, artifact_ref=artifact)

    def probe(self):
        results = {}
        jobs = [('stock:SSE:600036', lambda:self.stock_series('SSE:600036')), ('dividend:SSE:600036', lambda:self.dividend_events('SSE:600036'))]
        jobs += [(key, lambda key=key:self.index_series(key)) for key in INDEX_CODES]
        for key, call in jobs:
            if self.cancelled():
                break
            try:
                result = call()
                results[key] = dict(status='OK', count=len(result.get('points', result.get('events', []))), result=result)
            except Exception as exc:
                results[key] = dict(status='FAILED', error=f'{type(exc).__name__}: {exc}')
        return dict(results=results, requests_used=self.requests_used, method='provider_reported', pit=False)
