"""Complete period revenue/dealer disclosure; no forecast or eligibility grant."""
from decimal import Decimal
import re

from .quarter_operating_breakdown import _AMOUNT, _Original, _match
from .operating_event_terms import _GUARANTEE
from .parent_guarantee_event import _publication


def parse_period_operating_breakdown(pages, *, symbol):
    original = _Original(pages)
    header = _match(
        r"证券代码:(?P<symbol>\d{6})证券简称:[^:]+?公告编号:临(?P<publication_year>20\d{2})-\d{3}"
        r"(?P<issuer>[\u4e00-\u9fff]+股份有限公司)关于(?P<year>20\d{2})年"
        r"(?P<period>半年度|第一季度|年度)经营数据的公告" + _GUARANTEE +
        r"根据上海证券交易所《上市公司行业信息披露指引第十四号——食品制造\(2022年修订\)》的相关规定,现将"
        r"(?P=issuer)(?P=year)年(?P=period)主要经营数据(?P<unaudited>\(未经审计\))?公告如下:"
        r"一、主营业务经营情况(?P<body>.+)特此公告(?P=issuer)董事会(?P<date>[^。]+日)", original.text)
    if header['symbol'] != symbol or original.text.count('证券代码:') != 1:
        raise ValueError('PERIOD_OPERATING_BREAKDOWN_ISSUER_MISMATCH')
    year, period = header['year'], header['period']
    month, end = {'第一季度': ('3', '-03-31'), '半年度': ('6', '-06-30'), '年度': ('12', '-12-31')}[period]
    published = _publication(header['date'])
    if (published[:4] != header['publication_year'] or published <= year + end
            or (period != '年度' and published[:4] != year)
            or (period == '年度' and int(published[:4]) != int(year) + 1)):
        raise ValueError('PERIOD_OPERATING_BREAKDOWN_DATE_INVALID')
    if bool(header['unaudited']) != (period != '年度'):
        raise ValueError('PERIOD_OPERATING_BREAKDOWN_AUDIT_LAYOUT_UNSUPPORTED')
    rest = header['body']
    excerpts = original.evidence(original.text[:original.text.index(rest)], 'identity_period_and_basis')

    def consume(pattern, field):
        nonlocal rest
        m = re.match(pattern, rest)
        if m is None:
            raise ValueError('PERIOD_OPERATING_BREAKDOWN_' + field.upper() + '_LAYOUT_UNSUPPORTED')
        excerpts.extend(original.evidence(m[0], field))
        rest = rest[m.end():]
        return m

    groups = {}
    for section, key, column in [('一', 'product', '产品类别'), ('二', 'channel', '销售模式'), ('三', 'region', '地区分部')]:
        table = consume(r'\(' + section + r'\)主营业务收入按' + column + r'分类情况单位:元币种:人民币'
                        + column + year + '年1-' + month + r'月(?P<rows>.+?合计' + _AMOUNT + ')', key)
        rows = list(re.finditer(r'([\u4e00-\u9fff]{1,30})(' + _AMOUNT + ')', table['rows']))
        if not 2 <= len(rows) <= 30 or ''.join(r[0] for r in rows) != table['rows']:
            raise ValueError('PERIOD_OPERATING_BREAKDOWN_INCOMPLETE_ROWS')
        names = [r[1] for r in rows]
        supported_labels = {'product': ['液体乳', '奶粉及奶制品', '冷饮产品', '其他'],
                            'channel': ['经销', '直营'], 'region': ['华北', '华南', '华中', '华东', '其他']}
        if names != supported_labels[key] + ['合计']:
            raise ValueError('PERIOD_OPERATING_BREAKDOWN_LABEL_LAYOUT_UNSUPPORTED')
        values = [Decimal(r[2].replace(',', '')) for r in rows]
        if names[-1] != '合计' or len(set(names)) != len(names) or sum(values[:-1]) != values[-1]:
            raise ValueError('PERIOD_OPERATING_BREAKDOWN_TOTAL_NOT_RECONCILED')
        groups[key] = dict(rows=[dict(label=n, period_cny=str(v)) for n, v in zip(names[:-1], values[:-1])],
                           period_total_cny=str(values[-1]))
    if len({g['period_total_cny'] for g in groups.values()}) != 1:
        raise ValueError('PERIOD_OPERATING_BREAKDOWN_DIMENSIONS_DISAGREE')
    dealers = consume(r'二、经销商总数变化情况单位:个地区分部报告期末经销商数量较上年同期变化情况'
                      r'(?P<rows>.+)', 'dealers')
    number = r'(?:\d{1,3}(?:,\d{3})+|\d+)'
    rows = list(re.finditer(r'([\u4e00-\u9fff]{1,30})(' + number + r')(增加|减少)(' + number + ')', dealers['rows']))
    if not rows or ''.join(r[0] for r in rows) != dealers['rows']:
        raise ValueError('PERIOD_OPERATING_BREAKDOWN_DEALER_ROWS_UNSUPPORTED')
    names = [r[1] for r in rows]
    counts = [int(r[2].replace(',', '')) for r in rows]
    changes = [int(r[4].replace(',', '')) * (1 if r[3] == '增加' else -1) for r in rows]
    if (names != [r['label'] for r in groups['region']['rows']] + ['合计']
            or sum(counts[:-1]) != counts[-1] or sum(changes[:-1]) != changes[-1]
            or any(c - d < 0 for c, d in zip(counts, changes))):
        raise ValueError('PERIOD_OPERATING_BREAKDOWN_DEALER_TOTAL_NOT_RECONCILED')
    if rest:
        raise ValueError('PERIOD_OPERATING_BREAKDOWN_UNKNOWN_TERMS')
    excerpts.extend(original.evidence(header['issuer'] + '董事会' + header['date'], 'publication'))
    terms = dict(period_start=year + '-01-01', period_end=year + end, period_kind=period,
                 currency='CNY', revenue_unit='元', revenue_scope='主营业务收入', groups=groups,
                 audit_status='UNAUDITED_STATED' if header['unaudited'] else 'NOT_STATED',
                 dealers=dict(unit='个', comparison_basis='上年同期',
                              rows=[dict(label=n, period_end_count=c, change_yoy=d)
                                    for n, c, d in zip(names[:-1], counts[:-1], changes[:-1])],
                              period_end_total=counts[-1], change_yoy_total=changes[-1]))
    return dict(parser_version='period-operating-breakdown-v2', event_type='REPORTED_PERIOD_OPERATING_BREAKDOWN',
                symbol=symbol, issuer_name=header['issuer'], published_date=published, effective_date=None,
                terms=terms, affected_model_fields=['revenue_cny'],
                summary=f"{year}年{period}主营业务收入{groups['product']['period_total_cny']}元；期末经销商{counts[-1]}个。",
                implication='复核经营假设；不自动修改预测或授予价格资格。',
                limitations=['仅支持已核验的食品制造披露版式及产品、渠道、地区标签；其他标签或附加条款拒绝，不按证券代码限制。',
                             '三个收入维度不可相加，主营收入不等于合并营业收入或母公司现金。',
                             '经销商变化为较上年同期；不据此推断收入同比、销量、售价或季度增量。',
                             '未标未经审计不代表已审计；来源hash、披露索引绑定由调用方验证。'],
                evidence_excerpts=excerpts, physical_pages=sorted({e['physical_page'] for e in excerpts}),
                action='no_order')
