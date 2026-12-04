"""Board agenda/vote facts, with explicit incomplete semantic coverage."""
from datetime import date
import re

from .operating_event_terms import _Original, _match, _day, _GUARANTEE, _PUBLICATION_DATE

CN = '一二三四五六七八九十'
DAY = r'20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日'


def _integer(text):
    if text.isdigit():
        return int(text)
    if text == '十':
        return 10
    if '十' in text:
        a, b = text.split('十')
        return (CN.index(a) + 1 if a else 1) * 10 + (CN.index(b) + 1 if b else 0)
    return CN.index(text) + 1


def parse_board_resolution_terms(pages, *, symbol):
    original = _Original(pages, max_pages=12, max_chars=100000)
    m = _match(
        r'证券代码:(?P<symbol>[0-9]{6})证券简称:[^:]{1,30}公告编号:临(?P<year>20[0-9]{2})-[0-9]{3}'
        r'(?P<issuer>[\u4e00-\u9fff]{2,80}股份有限公司)'
        r'(?P<meeting>第[' + CN + r']+届董事会(?:第[' + CN + r']+次会议|临时会议))决议公告'
        + _GUARANTEE + r'(?P<body>.+?)特此公告(?P=issuer)董事会'
        + _PUBLICATION_DATE.format(name='published') + r'(?P<appendix>.*)', original.text)
    if m['symbol'] != symbol or original.text.count('证券代码:') != 1:
        raise ValueError('BOARD_TERMS_ISSUER_MISMATCH')
    published = _day(m['published'])
    intro, separator, body = m['body'].partition('二、董事会会议审议情况')
    if not separator:
        raise ValueError('BOARD_TERMS_AGENDA_MISSING')
    info = _match('一、董事会会议召开情况' + re.escape(m['issuer']) + r'\(简称“公司”\)'
        + re.escape(m['meeting']) + r'于(?P<date>' + DAY + r')\(星期(?P<weekday>[一二三四五六日天])\)'
        r'(?P<mode>以通讯方式|(?:上午(?:[0-9]{1,2}:[0-9]{2})?)?在公司五楼会议室以(?:现场方式|现场和通讯相结合的方式))召开。'
        r'本次会议通知于(?P<notice>' + DAY + r')以邮件方式发出,会议应当出席的董事(?P<expected>[' + CN + r']+|[0-9]+)名,'
        r'实际出席会议的董事(?P<actual>[' + CN + r']+|[0-9]+)名'
        r'(?P<proxy>,其中董事[\u4e00-\u9fff]{2,10}先生因事未能亲自出席本次会议,委托董事[\u4e00-\u9fff]{2,10}先生代为出席并行使表决权)?。'
        r'(?P<host>会议由董事长[\u4e00-\u9fff]{2,10}先生主持,(?:财务负责人、)?董事会秘书列席了会议。)?'
        r'会议符合《公司法》《公司章程》的(?:有关)?规定,合法有效。', intro)
    meeting_date, notice = _day(info['date']), _day(info['notice'])
    if not notice <= meeting_date <= published or published[:4] != m['year']:
        raise ValueError('BOARD_TERMS_DATE_CONFLICT')
    if '一二三四五六日'[date.fromisoformat(meeting_date).weekday()] != info['weekday'].replace('天', '日'):
        raise ValueError('BOARD_TERMS_WEEKDAY_CONFLICT')
    expected, actual = _integer(info['expected']), _integer(info['actual'])
    if not 0 < actual == expected <= 50:
        raise ValueError('BOARD_TERMS_ATTENDANCE_UNSUPPORTED')
    opening = re.match(r'会议(?:审议并通过|逐项审议通过)了以下议案,形成如下决议:', body)
    if not opening:
        raise ValueError('BOARD_TERMS_AGENDA_OPENING_UNSUPPORTED')
    body = body[opening.end():]
    markers = list(re.finditer(r'\(([' + CN + r']+)\)(?=审议)', body))
    if markers:
        if markers[0].start() != 0 or [_integer(x[1]) for x in markers] != list(range(1, len(markers) + 1)):
            raise ValueError('BOARD_TERMS_AGENDA_SEQUENCE_CONFLICT')
        blocks = [body[x.end():markers[i + 1].start() if i + 1 < len(markers) else len(body)] for i, x in enumerate(markers)]
    else:
        blocks = [body]
    excerpts = original.evidence(intro, 'meeting_identity_date_attendance')
    unresolved, agendas = [], []
    vote_pattern = r'表决结果:同意(?P<yes>[0-9]+)票,反对(?P<no>[0-9]+)票,弃权(?P<abstain>[0-9]+)票(?:,回避(?P<recused>[0-9]+)票)?。'
    # Only these complete clauses have semantic coverage. Everything else is
    # retained verbatim as unresolved, never silently skipped or called no-effect.
    clauses = [
        r'\(具体内容详见上海证券交易所网站www\.sse\.com\.cn\)[;。]',
        r'本议案已经董事会(?:审计|薪酬与考核|提名)委员会(?:、审计委员会)?审议通过,并同意提交董事会审议。',
        r'本议案需提交股东会审议。',
        r'详细内容请见公司在上海证券交易所网站\(www\.sse\.com\.cn\)上同日公布的《[^《》]+》。',
        r'董事会提议于' + DAY + r'\(星期[一二三四五六日天]\)召开公司20[0-9]{2}年(?:第[' + CN + r']+次临时|年度)股东会,会议通知详见上海证券交易所网站\(www\.sse\.com\.cn\)。',
        r'本议案已经董事会(?:审计|薪酬与考核|提名)委员会审议,全体委员回避了该议案的表决,直接提交董事会审议。',
        r'公司全体董事回避了该议案的表决,该议案将直接提交股东会审议。',
        r'董事[\u4e00-\u9fff]{2,10}(?:、[\u4e00-\u9fff]{2,10})*回避了(?:对)?该议案的表决,',
        r'具体内容详见公司于' + DAY + r'在上海证券交易所网站\(http://www\.sse\.com\.cn\)披露的《[^《》]+》。',
    ]
    for index, block in enumerate(blocks, 1):
        head = re.match(r'审议(?P<passed>并通过)?了《(?P<title>[^《》]{1,300})》', block)
        votes = list(re.finditer(vote_pattern, block))
        if head is None or len(votes) != 1 or block.count('表决结果') != 1:
            raise ValueError('BOARD_TERMS_AGENDA_OR_VOTE_UNSUPPORTED')
        vote = votes[0]
        counts = {k: int(vote[k] or 0) for k in ('yes', 'no', 'abstain', 'recused')}
        if sum(counts.values()) != actual:
            raise ValueError('BOARD_TERMS_VOTE_TOTAL_CONFLICT')
        if head['passed'] and (counts['yes'] == 0 or counts['no'] or counts['abstain']):
            raise ValueError('BOARD_TERMS_PASSAGE_UNSUPPORTED')
        if vote.start() < head.end():
            raise ValueError('BOARD_TERMS_VOTE_ORDER_CONFLICT')
        before = block[head.end():vote.start()]
        after = block[vote.end():]
        # The title terminator belongs to the structural heading.
        before = re.sub(r'^[;。]', '', before, count=1)
        facts = []
        recusal_count = None
        for part in (before, after):
            remaining = part
            while remaining:
                recognized = next((x for pattern in clauses if (x := re.match(pattern, remaining))), None)
                if recognized is None:
                    # Preserve every gap; later known clauses do not erase the
                    # unsupported economic text preceding them.
                    next_matches = [x for pattern in clauses if (x := re.search(pattern, remaining))]
                    cut = min((x.start() for x in next_matches), default=len(remaining))
                    unresolved.append(dict(scope=f'agenda_{index}', reason_code='BOARD_TERMS_ADDITIONAL_CLAUSES_UNVERIFIED', text=remaining[:cut]))
                    remaining = remaining[cut:]
                    continue
                clause = recognized[0]
                fact = dict(original_text=clause, kind='DISCLOSURE_REFERENCE')
                if clause.startswith('董事') and '回避了' in clause:
                    raw_names = clause[len('董事'):clause.index('回避了')]
                    names = [re.sub(r'(先生|女士)$', '', n) for n in raw_names.split('、')]
                    if (recusal_count is not None or len(set(names)) != len(names)
                            or any(not re.fullmatch(r'[\u4e00-\u9fff]{2,4}', n) for n in names)):
                        raise ValueError('BOARD_TERMS_RECUSAL_NAMES_CONFLICT')
                    recusal_count = len(names)
                    fact.update(kind='DIRECTOR_RECUSAL_AS_DISCLOSED', names=names)
                elif clause.startswith('公司全体董事回避'):
                    if recusal_count is not None:
                        raise ValueError('BOARD_TERMS_RECUSAL_NAMES_CONFLICT')
                    recusal_count = actual
                    fact.update(kind='ALL_DIRECTORS_RECUSED_AS_DISCLOSED', count=actual,
                                shareholder_submission_stated=True)
                elif clause.startswith('本议案已经董事会'):
                    fact.update(kind='COMMITTEE_OPINION_AS_DISCLOSED',
                                committee=clause[len('本议案已经董事会'):clause.index('审议')],
                                disposition='ALL_RECUSED_REFERRED_TO_BOARD' if '全体委员回避' in clause else 'PASSED_REFERRED_TO_BOARD')
                elif clause == '本议案需提交股东会审议。':
                    fact.update(kind='SHAREHOLDER_SUBMISSION_REQUIRED')
                if recognized[0].startswith('董事会提议于'):
                    proposed = re.search('(' + DAY + r')\(星期([一二三四五六日天])\)', recognized[0])
                    proposed_date = _day(proposed[1])
                    if (proposed_date < meeting_date or
                            '一二三四五六日'[date.fromisoformat(proposed_date).weekday()] != proposed[2].replace('天', '日')):
                        raise ValueError('BOARD_TERMS_PROPOSED_MEETING_DATE_CONFLICT')
                    fact.update(kind='SHAREHOLDER_MEETING_PROPOSED', proposed_date=proposed_date)
                if clause.startswith('具体内容详见公司于'):
                    reference_date = _day(re.search(DAY, clause)[0])
                    if reference_date > published:
                        raise ValueError('BOARD_TERMS_REFERENCE_DATE_CONFLICT')
                    fact.update(published_date=reference_date)
                facts.append(fact)
                remaining = remaining[recognized.end():]
        if recusal_count is not None and recusal_count != counts['recused']:
            raise ValueError('BOARD_TERMS_RECUSAL_COUNT_CONFLICT')
        if counts['recused'] and recusal_count is None:
            # A vote count alone does not validate the identities/authority of recusers.
            unresolved.append(dict(scope=f'agenda_{index}', reason_code='BOARD_TERMS_RECUSAL_DETAILS_UNVERIFIED', text=block))
        agendas.append(dict(ordinal=index, title=head['title'], original_text=block,
                            clause_facts=facts,
                            source_terms_complete=not any(u['scope'] == f'agenda_{index}' for u in unresolved),
                            stated_disposition='PASSED_AS_DISCLOSED' if head['passed'] else 'DELIBERATED_ONLY',
                            votes=counts, shareholder_submission_stated=True if ('本议案需提交股东会审议。' in after or any(f.get('shareholder_submission_stated') for f in facts)) else None,
                            execution_status='NOT_EVIDENCED_BY_RESOLUTION'))
        excerpts.extend(original.evidence(block, f'agenda_{index}'))
    if m['appendix']:
        unresolved.append(dict(scope='appendix', reason_code='BOARD_TERMS_APPENDIX_UNVERIFIED', text=m['appendix']))
        excerpts.extend(original.evidence(m['appendix'], 'unverified_appendix'))
    excerpts.extend(original.evidence(m['issuer'] + '董事会' + m['published'], 'publication'))
    status = 'PARTIALLY_VERIFIED_SOURCE_TERMS' if unresolved else 'SOURCE_TERMS_VERIFIED'
    return dict(parser_version='board-resolution-terms-v1', event_type='REPORTED_BOARD_RESOLUTION_TERMS',
                symbol=symbol, issuer_name=m['issuer'], published_date=published, effective_date=None,
                status=status, source_terms_complete=not unresolved, unresolved_clauses=unresolved,
                reason_codes=sorted({u['reason_code'] for u in unresolved}),
                terms=dict(meeting_name=m['meeting'], meeting_date=meeting_date, notice_date=notice,
                           expected_directors=expected, represented_directors=actual,
                           attendance_original=intro, proxy_statement=info['proxy'], agendas=agendas,
                           execution_status='NOT_EVIDENCED_BY_RESOLUTION', economic_impact_status='UNASSESSED'),
                affected_model_fields=[],
                summary=f'{meeting_date}董事会披露{len(agendas)}项议案及表决；条款状态{status}。',
                implication='议案和表决事实须另做经济影响及实施证据核验；不是执行、资金到账或股本连续性证明。',
                limitations=['空affected_model_fields表示本组件不映射经济数值，不表示无经济或资本影响。',
                             '未知正文及附件保留partial，调用方不得提升为全公告解析完成。',
                             '金额仅保留原文，不推算资金；来源hash及披露索引须由调用方绑定。'],
                evidence_excerpts=excerpts, physical_pages=sorted({e['physical_page'] for e in excerpts}), action='no_order')
