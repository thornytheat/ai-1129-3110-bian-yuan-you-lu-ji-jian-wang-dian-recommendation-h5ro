from datetime import datetime, timezone
import re
import unicodedata

from .contracts import Span

TOKENS = re.compile(r'[\u3400-\u9fff]|(?:(?![\u3400-\u9fff])[^\W\d_])+|\d+', flags=re.UNICODE)
CJK = re.compile(r'[\u3400-\u9fff]')
MAX_TEXT = 640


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
    stream=re.compile(r'[\u3400-\u9fff]+|(?:(?![\u3400-\u9fff])[^\W\d_])+|\d+')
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
