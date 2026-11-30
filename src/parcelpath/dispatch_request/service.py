from .contracts import RequestError, DispatchOrder
from .parsing import MAX_TEXT, instant, fragments, tokenize, typed


FIELD_RULES = {'origin': ('text', '出发点'),
 'parcel': ('text', '寄件类型'),
 'ready': ('int', '出发分钟'),
 'weight': ('int', '克重'),
 'max_cost': ('int', '预算元'),
 'closed': ('tags', '停运道路')}
BUSINESS_LIMITS = {'ready': (0, 1439), 'weight': (1, 100000), 'max_cost': (1, 1000)}


def parse(payload):
    if not isinstance(payload,dict):
        raise RequestError({'request':'请求应为对象'})
    problems={}
    text=payload.get('text','')
    top_k=payload.get('top_k',8)
    parcel_requirements=payload.get('criteria')
    if not isinstance(text,str) or len(text)>MAX_TEXT:
        problems['text']=f'查询文本不得超过 {MAX_TEXT} 字符'
    if type(top_k) is not int or not 1<=top_k<=30:
        problems['top_k']='应为 1 至 30 的整数'
    try:
        moment=instant(payload.get('as_of'))
    except ValueError as error:
        problems['as_of']=str(error)
    if not isinstance(parcel_requirements,dict):
        raise RequestError({**problems,'criteria':'业务条件应为对象'})
    values={}
    for key,(kind,label) in FIELD_RULES.items():
        if key not in parcel_requirements:
            problems[key]=f'缺少{label}'
            continue
        try:
            values[key]=typed(parcel_requirements[key],kind)
        except ValueError as error:
            problems[key]=f'{label}{error}'
    for key,(lower,upper) in BUSINESS_LIMITS.items():
        if key in values and not lower<=values[key]<=upper:
            problems[key]=f'{FIELD_RULES[key][1]}应在 {lower} 到 {upper} 之间'
    for extra in sorted(parcel_requirements.keys()-FIELD_RULES.keys()):
        problems[extra]='未知业务条件'
    if problems:
        raise RequestError(problems)
    verify_business_fields(values)
    return DispatchOrder(text,moment,values,tokenize(text),top_k)


def describe_request(request):
    return {'text':request.text,'as_of':request.as_of.isoformat(),'top_k':request.top_k,
            'criteria':request.parcel_requirements,'terms':[{'term':span.term,'offset':[span.start,span.end],
             'excerpt':span.excerpt(request.text)} for span in request.terms]}


def verify_business_fields(business):
    invalid={}
    if len(business['closed'])>15:
        invalid['closed']='一次邮路重算最多登记 15 条停运路段'
    if invalid:
        raise RequestError(invalid)
