from .contracts import RequestError, DispatchOrder, ClarificationAnswer, Possibility
from .parsing import MAX_TEXT, instant, tokenize, typed, parcel, weight, pair, listed_pairs, paired
import hashlib
import json

FIELD_RULES = {'origin': ('text', '出发点'),
 'parcel': ('text', '寄件类型'),
 'weight': ('int', '克重'),
 'ready': ('int', '出发分钟'),
 'max_cost': ('int', '预算元'),
 'closed': ('tags', '停运道路'),
 'possibilities': ('pairs', '待确认组合'),
 'answer': ('answer', '补答')}
BUSINESS_LIMITS = {'ready': (0, 1439), 'max_cost': (1, 1000)}
REQUIRED_FIELDS = ('origin', 'ready', 'max_cost', 'closed')
ANSWER_KEYS = frozenset({'clarification_id', 'dimension', 'value', 'pair'})


def clarification_id(moment, base, pairs):
    body = json.dumps([moment.isoformat(), base['origin'], base['ready'], base['max_cost'],
                       list(base['closed']), *(item.key for item in pairs)],
                      ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(body.encode('utf-8')).hexdigest()[:16]


def _answer(raw):
    if not isinstance(raw, dict):
        raise ValueError('补答应为对象')
    unknown = sorted(raw.keys() - ANSWER_KEYS)
    if unknown:
        raise ValueError(f'补答含未知字段 {", ".join(unknown)}')
    has_pair = 'pair' in raw
    has_dimension = 'dimension' in raw or 'value' in raw
    if has_pair and has_dimension:
        raise ValueError('补答只能给一对组合或一个确认项')
    if has_pair:
        return ClarificationAnswer(None, None, pair(raw['pair']), raw.get('clarification_id'))
    dimension = raw.get('dimension')
    if dimension not in ('parcel', 'weight'):
        raise ValueError('补答确认项应为件类或克重')
    if 'value' not in raw:
        raise ValueError('补答缺少确认值')
    value = parcel(raw['value']) if dimension == 'parcel' else weight(raw['value'])
    return ClarificationAnswer(dimension, value, None, raw.get('clarification_id'))


def _narrow(pairs, answer):
    if answer is None:
        return pairs
    if answer.pair is not None:
        if answer.pair not in pairs:
            raise ValueError('补答组合不在原单列出的件类与克重之内')
        return (answer.pair,)
    if answer.dimension == 'parcel':
        narrowed = tuple(item for item in pairs if item.parcel == answer.value)
    else:
        narrowed = tuple(item for item in pairs if item.weight == answer.value)
    if not narrowed:
        raise ValueError('补答与单列组合不一致，排除后没有剩余组合')
    return narrowed


def _scalar_filter(pairs, values):
    narrowed = pairs
    if 'parcel' in values:
        narrowed = tuple(item for item in narrowed if item.parcel == values['parcel'])
    if 'weight' in values:
        narrowed = tuple(item for item in narrowed if item.weight == values['weight'])
    if not narrowed:
        raise ValueError('单列件类与克重没有对应的成对组合')
    return narrowed


def parse(payload):
    if not isinstance(payload, dict):
        raise RequestError({'request': '请求应为对象'})
    problems = {}
    stamp = payload.get('as_of')
    text = payload.get('text', '')
    top_k = payload.get('top_k', 8)
    parcel_requirements = payload.get('criteria')
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        problems['text'] = f'查询文本不得超过 {MAX_TEXT} 字符'
    if type(top_k) is not int or not 1 <= top_k <= 30:
        problems['top_k'] = '应为 1 至 30 的整数'
    try:
        moment = instant(payload.get('as_of'))
    except ValueError as error:
        problems['as_of'] = str(error)
    if not isinstance(parcel_requirements, dict):
        raise RequestError({**problems, 'criteria': '业务条件应为对象'})

    values = {}
    for key in REQUIRED_FIELDS:
        if key not in parcel_requirements:
            problems[key] = f'缺少{FIELD_RULES[key][1]}'
            continue
        try:
            values[key] = typed(parcel_requirements[key], FIELD_RULES[key][0])
        except ValueError as error:
            problems[key] = f'{FIELD_RULES[key][1]}{error}'
    for key, (lower, upper) in BUSINESS_LIMITS.items():
        if key in values and not lower <= values[key] <= upper:
            problems[key] = f'{FIELD_RULES[key][1]}应在 {lower} 到 {upper} 之间'
    for extra in sorted(parcel_requirements.keys() - FIELD_RULES.keys()):
        problems[extra] = '未知业务条件'

    pairs = ()
    has_parcel = 'parcel' in parcel_requirements
    has_weight = 'weight' in parcel_requirements
    has_listed = 'possibilities' in parcel_requirements
    if has_listed and (has_parcel or has_weight):
        problems['possibilities'] = '待确认组合与单列件类或克重不能同时给出'
    elif has_listed:
        try:
            pairs = listed_pairs(parcel_requirements['possibilities'])
        except ValueError as error:
            problems['possibilities'] = str(error)
    elif has_parcel or has_weight:
        try:
            pairs = paired(parcel_requirements.get('parcel'), parcel_requirements.get('weight'))
        except ValueError as error:
            problems['parcel' if has_parcel else 'weight'] = str(error)
            problems.setdefault('parcel', '缺少件类')
    else:
        problems['parcel'] = '缺少寄件类型'
        problems['weight'] = '缺少克重'
    try:
        answer = _answer(parcel_requirements['answer']) if 'answer' in parcel_requirements else None
    except ValueError as error:
        problems['answer'] = str(error)
        answer = None
    if problems:
        raise RequestError(problems)

    original = pairs
    try:
        if answer is not None and len(original) == 1:
            raise ValueError('补答只用于尚未确认件类或重量的查询单')
        pairs = _scalar_filter(pairs, {key: values[key] for key in ('parcel', 'weight') if key in values})
        if answer is not None:
            if answer.clarification_id is None:
                raise ValueError('补答应携带原单编号，以沿用原单的出发条件')
            expected = clarification_id(moment, values, original)
            if answer.clarification_id != expected:
                raise ValueError('补答编号与原单不符，不能沿用原单的出发条件')
        pairs = _narrow(pairs, answer)
    except ValueError as error:
        raise RequestError({'answer': str(error)})
    if len(values['closed']) > 15:
        raise RequestError({'closed': '一次邮路重算最多登记 15 条停运路段'})

    requirements = {key: values[key] for key in ('origin', 'ready', 'max_cost', 'closed')}
    if len(pairs) == 1:
        requirements['parcel'] = pairs[0].parcel
        requirements['weight'] = pairs[0].weight
    return DispatchOrder(text, moment, requirements, tokenize(text), top_k,
                         possibilities=pairs, original_possibilities=original, answer=answer,
                         stamp=stamp if isinstance(stamp, str) else None)


def describe_request(request):
    identity = clarification_id(request.as_of, request.parcel_requirements, request.original_possibilities) \
        if request.unconfirmed or request.asked else None
    return {'text': request.text, 'as_of': request.stamp or request.as_of.isoformat(), 'top_k': request.top_k,
            'criteria': request.parcel_requirements,
            'possibilities': [item.as_receipt() for item in request.possibilities],
            'unconfirmed': request.unconfirmed,
            'clarification_id': identity,
            'terms': [{'term': span.term, 'offset': [span.start, span.end],
                       'excerpt': span.excerpt(request.text)} for span in request.terms]}


def verify_business_fields(business):
    invalid = {}
    if len(business['closed']) > 15:
        invalid['closed'] = '一次邮路重算最多登记 15 条停运路段'
    if invalid:
        raise RequestError(invalid)
