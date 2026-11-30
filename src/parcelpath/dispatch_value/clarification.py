"""未确认件类与重量时的补问决策。

单上列出的件类与重量成对有效，拆开拼出的组合不进入筛选。直接推荐只能使用
同时接住每一组所列组合的网点；否则本轮必须补问一项。能直接推荐时，仅当某个
确认项的作答会淘汰部分组合、并带来更高业务价值时才发问。一次单据只发一问。
"""
from dataclasses import replace

from ..acceptance_window.service import assess, direct_coverage
from ..dispatch_request.service import clarification_id
from .service import select

ASK_DIMENSIONS = ('parcel', 'weight')
GAIN_EPSILON = 1e-9


def _splits(pairs):
    splits = {}
    for dimension in ASK_DIMENSIONS:
        values = []
        for item in pairs:
            value = getattr(item, dimension)
            if value not in values:
                values.append(value)
        if len(values) > 1:
            groups = [(value, tuple(item for item in pairs if getattr(item, dimension) == value))
                      for value in values]
            splits[dimension] = (values, groups)
    return splits


def branch_lead(request, pairs, view, recall):
    """Leading candidate when only this subset of listed pairs remains."""
    probe = replace(request, possibilities=tuple(pairs), original_possibilities=tuple(pairs), answer=None)
    admitted = direct_coverage(probe, assess(probe, view, recall))
    ruling = select(probe, admitted)
    return ruling.ordered[0] if ruling.ordered else None


def _partial_handling(request, pairs, view, recall):
    records = []
    for item in pairs:
        lead = branch_lead(request, (item,), view, recall)
        records.append({'possibility': item.key, 'leading': lead.key if lead is not None else None})
    return records


def _question_record(request, pairs, split, baseline, view, recall):
    values, groups = split
    total = len(pairs)
    listed = [item.key for item in pairs]
    weighted = 0.0
    options = []
    base = baseline.utility if baseline is not None else 0.0
    for value, part in groups:
        lead = branch_lead(request, part, view, recall)
        if lead is not None:
            weighted += max(0.0, lead.utility - base) * len(part) / total
        kept = [item.key for item in part]
        options.append({'value': value, 'possibilities': kept,
                        'excluded_possibilities': [key for key in listed if key not in kept],
                        'leading': lead.key if lead is not None else None,
                        'expected_utility': round(lead.utility, 6) if lead is not None else None})
    all_feasible = all(option['leading'] is not None for option in options)
    return {'expected_gain': weighted, 'dimension': None, 'values': values, 'options': options,
            'fully_resolves': all(len(part) == 1 for _, part in groups),
            'all_options_feasible': all_feasible}


def decide(request, view, recall, checked, selection):
    pairs = request.possibilities
    base = request.parcel_requirements
    originals = request.original_possibilities or pairs
    identity = clarification_id(request.as_of, base, originals)
    current = [item.as_receipt() for item in pairs]
    if request.answer is not None:
        kept = {item.key for item in pairs}
        excluded = [item.as_receipt() for item in originals if item.key not in kept]
        resolved = len(pairs) == 1
        return {'state': 'answered', 'clarification_id': identity,
                'answered': request.answer.as_receipt(),
                'original_possibilities': [item.as_receipt() for item in originals],
                'possibilities': current, 'excluded_possibilities': excluded,
                'previous_results_valid': False, 'recomputed': True,
                'same_departure_conditions': True, 'remaining_ambiguity': not resolved,
                'note': None if resolved else '补答后仍有组合未确认；本单不再补问'}
    if len(pairs) == 1:
        return {'state': 'confirmed', 'possibilities': current}
    direct_lead = selection.ordered[0] if selection.ordered else None
    best = None
    for dimension, split in _splits(pairs).items():
        record = _question_record(request, pairs, split, direct_lead, view, recall)
        record['dimension'] = dimension
        if best is None or record['expected_gain'] > best['expected_gain'] + GAIN_EPSILON:
            best = record
        elif abs(record['expected_gain'] - best['expected_gain']) <= GAIN_EPSILON:
            if record.get('fully_resolves') and not best.get('fully_resolves'):
                best = record
                continue
            if best.get('fully_resolves') and not record.get('fully_resolves'):
                continue
            if record['all_options_feasible'] and not best['all_options_feasible']:
                best = record
                continue
            if best['all_options_feasible'] and not record['all_options_feasible']:
                continue
            order = (record.get('fully_resolves', False), -ord(dimension[0]),
                     record['expected_gain'])
            prior = (best.get('fully_resolves', False), -ord(best['dimension'][0]),
                     best['expected_gain'])
            if order > prior:
                best = record
    handling = _partial_handling(request, pairs, view, recall)
    if best is not None and best.get('fully_resolves'):
        # A fully resolving question settles the order in one turn; prefer it when gain ties.
        best['preferred'] = True
    if best is None or (direct_lead is not None and best['expected_gain'] <= GAIN_EPSILON):
        reason = '直接推荐已接住全部组合' if direct_lead is not None else '全部组合等价，无需补问'
        return {'state': 'direct', 'clarification_id': identity, 'possibilities': current,
                'question': None, 'reason': reason, 'partial_handling': handling,
                'results_withheld': False}
    question = {'clarification_id': identity, 'dimension': best['dimension'],
                'options': best['options']}
    reason = '没有网点能同时接住全部组合' if direct_lead is None else '补答可提高推荐准确度，少走一段绕行'
    return {'state': 'ask', 'clarification_id': identity, 'possibilities': current,
            'question': question, 'reason': reason, 'results_withheld': True,
            'partial_handling': handling}
