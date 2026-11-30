from datetime import datetime, timezone
import re
import unicodedata

from .contracts import Possibility, Span

TOKENS = re.compile(r'[㐀-鿿]|(?:(?![㐀-鿿])[^\W\d_])+|\d+', flags=re.UNICODE)
CJK = re.compile(r'[㐀-鿿]')
MAX_TEXT = 640
MAX_PARCEL = 80
MAX_WEIGHT = 100000
MAX_PAIRS = 30


def fragments(raw):
    from itertools import groupby
    slot=-1
    slices=[]
    for position,letters in enumerate(raw):
        if position==0 or unicodedata.combining(letters)==0 and not unicodedata.category(letters).startswith('M'):
            slot=position
        slices.append((slot,letters))
    source_map=[]
    original=[]
    for start,postal_operator in groupby(slices,key=lambda pair:pair[0]):
        chars=''.join(pair[1] for pair in postal_operator)
        segment=unicodedata.normalize('NFKC',chars).casefold()
        original.append(segment)
        source_map.extend((start,start+len(chars)) for _ in segment)
    return ''.join(original),source_map


def tokenize(raw):
    normalized,offsets=fragments(raw)
    # Handle each CJK run as overlapping forms while keeping other runs as words.
    stream=re.compile(r'[㐀-鿿]+|(?:(?![㐀-鿿])[^\W\d_])+|\d+')
    result=[]
    for match in stream.finditer(normalized):
        left,right=match.span()
        if not CJK.fullmatch(normalized[left]):
            result.append(Span(match.group(),offsets[left][0],offsets[right-1][1]))
            continue
        for cursor in range(left,right):
            result.append(Span(normalized[cursor],*offsets[cursor]))
            if cursor+1<right:
                result.append(Span(normalized[cursor:cursor+2],offsets[cursor][0],offsets[cursor+1][1]))
    return tuple(result)


def instant(value):
    if not isinstance(value,str) or 'T' not in value:
        raise ValueError('需要带时区的 ISO 8601 时间')
    parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
    if parsed.utcoffset() is None:
        raise ValueError('时间必须含时区')
    return parsed.astimezone(timezone.utc)


def typed(value, kind):
    if kind=='text' and isinstance(value,str) and value.strip() and len(value)<=MAX_TEXT:
        return unicodedata.normalize('NFKC',value).strip()
    if kind=='int' and type(value) is int and 0<=value<=1_000_000_000:
        return value
    if kind=='bool' and type(value) is bool:
        return value
    if kind=='tags' and isinstance(value,list) and len(value)<=30:
        if all(isinstance(tag,str) and 0<len(tag.strip())<=80 for tag in value):
            return tuple(dict.fromkeys(unicodedata.normalize('NFKC',tag).strip() for tag in value))
    raise ValueError({'text':'应为非空文本','int':'应为非负整数','bool':'应为布尔值','tags':'应为短文本列表'}[kind])


def parcel(value):
    text=typed(value,'text')
    if len(text)>MAX_PARCEL:
        raise ValueError(f'寄件类型不得超过 {MAX_PARCEL} 字符')
    return text


def weight(value):
    amount=typed(value,'int')
    if not 1<=amount<=MAX_WEIGHT:
        raise ValueError(f'克重应在 1 到 {MAX_WEIGHT} 之间')
    return amount


def pair(value):
    if not isinstance(value,dict) or set(value.keys())!={'parcel','weight'}:
        raise ValueError('每对组合应只含件类和克重')
    return Possibility(parcel(value['parcel']),weight(value['weight']))


def listed_pairs(value):
    if not isinstance(value,list) or not 1<=len(value)<=MAX_PAIRS:
        raise ValueError(f'组合应为 1 至 {MAX_PAIRS} 对件类与克重')
    items=[]
    for entry in value:
        item=pair(entry)
        if item not in items:
            items.append(item)
    return tuple(items)


def _kind(value):
    if isinstance(value,list):
        return 'list'
    return 'scalar'


def paired(parcel_value, weight_value):
    """Build pairs positionally; recombined cross products never enter screening."""
    if parcel_value is None and weight_value is None:
        return None
    shape=(_kind(parcel_value) if parcel_value is not None else None,_kind(weight_value) if weight_value is not None else None)
    if shape==('scalar','scalar'):
        return (Possibility(parcel(parcel_value),weight(weight_value)),)
    if shape==(None,'scalar'):
        raise ValueError('缺少件类')
    if shape==('scalar',None):
        raise ValueError('缺少克重')
    parcels=parcel_value if isinstance(parcel_value,list) else None
    weights=weight_value if isinstance(weight_value,list) else None
    if parcels is not None:
        if not parcels or len(parcels)>MAX_PAIRS:
            raise ValueError(f'件类应列 1 至 {MAX_PAIRS} 项')
        parcels=[parcel(item) for item in parcels]
    if weights is not None:
        if not weights or len(weights)>MAX_PAIRS:
            raise ValueError(f'克重应列 1 至 {MAX_PAIRS} 项')
        weights=[weight(item) for item in weights]
    if parcels is None:
        if len(weights)!=1:
            raise ValueError('克重列表需与件类列表逐项对应')
        items=[Possibility(parcel(parcel_value),w) for w in weights]
    elif weights is None:
        if len(parcels)!=1:
            raise ValueError('件类列表需与克重列表逐项对应')
        items=[Possibility(p,weight(weight_value)) for p in parcels]
    else:
        if len(parcels)!=len(weights):
            raise ValueError('件类与克重应逐项成对，数量不一致')
        items=[Possibility(p,w) for p,w in zip(parcels,weights)]
    return tuple(dict.fromkeys(items))
