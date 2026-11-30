from collections import Counter
from dataclasses import replace

from .contracts import CutoffDecision, Eligibility
from .rules import screen, collection_requirements


def _possibility_screen(possibility, postal_point, request, base):
    requirements=request.requirements_for(possibility)
    reasons=tuple(dict.fromkeys(screen(postal_point,requirements,base)))
    return requirements,reasons


def assess(request,view,recall):
    by_key={postal_point.key:postal_point for postal_point in view.rows}
    possibilities=request.possibilities
    admitted=[]
    rejected=[]
    seen=set()
    for route_offer in recall.results:
        if route_offer.key in seen:
            raise ValueError(f'重复候选 {route_offer.key}')
        entry=by_key.get(route_offer.key)
        if entry is None:
            raise ValueError(f'候选未出现在查询时刻快照 {route_offer.key}')
        seen.add(entry.key)
        source=entry.business_row()
        base=dict(route_offer.evidence)
        if len(possibilities)==1:
            requirements,reasons=_possibility_screen(possibilities[0],source,request,base)
            evidence=base
            if reasons:
                evidence['review_requirements']=collection_requirements(source,requirements,base)
        else:
            table={}
            for possibility in possibilities:
                requirements,reasons=_possibility_screen(possibility,source,request,base)
                table[possibility.key]={'parcel':possibility.parcel,'weight':possibility.weight,
                                        'admitted':not reasons,'reasons':list(reasons)}
            supported=[key for key,row in table.items() if row['admitted']]
            blocking=[key for key,row in table.items() if not row['admitted']]
            evidence=dict(base,possibility_screen=table,supported_possibilities=supported,
                          blocked_possibilities=blocking,covers_all=not blocking)
            reasons=()
            if not supported:
                reasons=tuple(dict.fromkeys(reason for row in table.values() for reason in row['reasons']))
                evidence['review_requirements']=[dict(possibility=key,
                    **collection_requirements(source,request.requirements_for(next(p for p in possibilities if p.key==key)),base))
                    for key in table]
        outcome=CutoffDecision(entry.key,entry.title,entry.revision,entry.group,reasons,route_offer.relevance,source,evidence)
        if outcome.allowed:
            admitted.append(outcome)
        else:
            rejected.append(outcome)
    return Eligibility(tuple(admitted),tuple(rejected))


def direct_coverage(request, checked):
    """件类或克重未确认时，只有接住每一组所列组合的网点才可直接推荐。"""
    if len(request.possibilities) <= 1:
        return checked
    covering = tuple(item for item in checked.admitted if item.evidence.get('covers_all'))
    partial = tuple(replace(item, reasons=('未覆盖全部单列组合',),
                            evidence=dict(item.evidence, review_requirements={
                                'blocked_possibilities': item.evidence['blocked_possibilities'],
                                'supported_possibilities': item.evidence['supported_possibilities']}))
                    for item in checked.admitted if not item.evidence.get('covers_all'))
    return Eligibility(covering, checked.rejected + partial)


def rejection_summary(result):
    tally=Counter(label for cutoff_check in result.rejected for label in cutoff_check.reasons)
    primary=Counter(cutoff_check.reasons[0] for cutoff_check in result.rejected)
    return {'candidate_count':result.considered,'passed_count':len(result.admitted),
            'rejected_count':len(result.rejected),'first_cause':dict(primary.most_common()),
            'all_causes':dict(tally.most_common())}


def compatible_ids(result):
    return tuple(cutoff_check.key for cutoff_check in result.admitted)


REVIEW_DIMENSIONS = {'受理限制': ['站点不接收该件类', '重量超限', '超预算'],
                     '运输限制': ['停运后无可达路', '十分钟交接后错过班次'],
                     '组合覆盖': ['未覆盖全部单列组合']}


def review_matrix(batch):
    groups={}
    dimensions={reason:dimension for dimension,reasons in REVIEW_DIMENSIONS.items() for reason in reasons}
    for outcome in batch.rejected:
        if not outcome.reasons:
            continue
        for reason in outcome.reasons:
            category=dimensions.get(reason,'需人工复核')
            record=groups.setdefault(category,{'records':set(),'reasons':set(),'critical':[]})
            record['records'].add(outcome.key)
            record['reasons'].add(reason)
            if reason==outcome.reasons[0]:
                record['critical'].append(outcome.key)
    return [{'domain':name,'candidate_ids':sorted(evidence['records']),'reasons':sorted(evidence['reasons']),
             'primary_count':len(evidence['critical']),
             'related_count':len(evidence['records']),
             'needs_joint_review':len(evidence['reasons'])>1,
             'all_records_blocked':len(evidence['critical'])==len(evidence['records']),
             'first_blocked_ids':sorted(evidence['critical'])} for name,evidence in sorted(groups.items())]
