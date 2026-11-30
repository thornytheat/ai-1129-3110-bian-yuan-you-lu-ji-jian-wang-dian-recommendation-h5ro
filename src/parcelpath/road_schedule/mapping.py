from contextlib import closing
from sqlite3 import connect
from datetime import timezone
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import math

from .contracts import Isolation, PostalStation, PostalRoadMap

SCHEMA = {'node': 'text',
 'routes': [('text', 'text', 'text', 'int')],
 'types': ['text'],
 'cutoff': 'int',
 'capacity': 'int',
 'last_mile': 'text',
 'fee': 'int',
 'reliability': 'number'}


def utc(value):
    if not isinstance(value,str):
        raise ValueError('记录缺少带时区时间')
    when=datetime.fromisoformat(value.replace('Z','+00:00'))
    if when.utcoffset() is None:
        raise ValueError('记录时间无时区')
    return when


def canonical(data):
    return json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def matches(value, spec):
    if spec == 'bool':
        return type(value) is bool
    if spec == 'int':
        return type(value) is int and 0<=value<=1_000_000_000
    if spec == 'number':
        return type(value) in (float,int) and math.isfinite(value) and 0<=value<=1_000_000_000
    if spec == 'text':
        return isinstance(value,str) and 0<len(value.strip())<=640
    if isinstance(spec,list) and isinstance(value,list):
        return len(value)<=48 and all(matches(handoff_option,spec[0]) for handoff_option in value)
    if isinstance(spec,tuple) and isinstance(value,list):
        return len(value)==len(spec) and all(matches(handoff_option,rules) for handoff_option,rules in zip(value,spec))
    return False


def record(key, payload, published, start, end):
    details=payload.get('facts')
    if not isinstance(details,dict) or any(not matches(details.get(field),typ) for field,typ in SCHEMA.items()):
        raise ValueError('业务字段缺失或类型异常')
    clean={field:details[field] for field in SCHEMA}
    errors=verify_facts(clean)
    if errors:
        raise ValueError('、'.join(errors))
    metadata=[payload.get(field) for field in ('title','index_text','group')]
    if not all(matches(value,'text') for value in metadata):
        raise ValueError('缺少名称、检索文本或来源')
    return PostalStation(key,payload['revision'],published,start,end,payload['status'],*metadata,clean)





LATEST_ROWS='''
    SELECT entity, signed, fingerprint, live_from, live_to, payload
    FROM (
        SELECT *, DENSE_RANK() OVER (PARTITION BY entity ORDER BY revision DESC, signed DESC) AS precedence
        FROM revisions WHERE signed <= ? AND live_from <= ? AND (live_to IS NULL OR ? < live_to)
    ) AS effective
    WHERE precedence=1 ORDER BY entity, fingerprint
'''


def staging_rows(source, flags, moment):
    for entry in source:
        entity=entry.get('id') if isinstance(entry,dict) else None
        if not matches(entity,'text'):
            flags.add(('未标识记录','标识缺失'))
            continue
        try:
            signed=utc(entry.get('published_at'))
            if signed>moment:
                continue
            begin=utc(entry.get('effective_from'))
            expire=utc(entry['effective_to']) if entry.get('effective_to') is not None else None
            revision=entry.get('revision')
            if expire is not None and expire<=begin:
                raise ValueError('生效区间倒置')
            if type(revision) is not int or revision<1 or entry.get('status') not in ('live','retired'):
                raise ValueError('修订或状态无效')
            payload=canonical(entry)
            stamp=lambda dt:dt.astimezone(timezone.utc).isoformat()
            yield entity,revision,stamp(signed),stamp(begin),stamp(expire) if expire else None,hashlib.sha256(payload.encode()).hexdigest(),payload
        except (TypeError,ValueError) as problem:
            flags.add((entity,str(problem)))


def materialize(events, moment):
    from itertools import groupby
    issues=set()
    accepted=[]
    with closing(connect(':memory:')) as ledger:
        ledger.execute('CREATE TABLE revisions(entity, revision, signed, live_from, live_to, fingerprint, payload)')
        ledger.executemany('INSERT INTO revisions VALUES (?, ?, ?, ?, ?, ?, ?)',staging_rows(events,issues,moment))
        now=moment.astimezone(timezone.utc).isoformat()
        cursor=ledger.execute(LATEST_ROWS,(now,now,now))
        for entity,postal_operator in groupby(cursor,key=lambda postal_point:postal_point[0]):
            choices={rev[2]:rev for rev in postal_operator}
            if len(choices)>1:
                issues.add((entity,'同一修订存在冲突'))
                continue
            _,signed,checksum,begin,expire,payload=choices.popitem()[1]
            data=json.loads(payload)
            if data['status']=='retired':
                issues.add((entity,'已下架'))
                continue
            try:
                accepted.append(record(entity,data,utc(signed),utc(begin),utc(expire) if expire else None))
            except ValueError as error:
                issues.add((entity,str(error)))
    fingerprint=hashlib.sha256(canonical([(a.key,a.revision,a.title,a.group,a.index_text,a.facts) for a in accepted]).encode()).hexdigest()
    return PostalRoadMap(tuple(accepted),tuple(Isolation(*entry) for entry in sorted(issues)),fingerprint)


def verify_facts(postal_point):
    checks=[(0<postal_point['cutoff']<=1440,'班次截单值无效'),
            (.0<=postal_point['reliability']<=1,'妥投率异常'),
            (all(a!=b and c>0 for a,b,_,c in postal_point['routes']),'道路端点或耗时错误')]
    return [label for allowed,label in checks if not allowed]
