from collections import Counter

from .contracts import CutoffDecision, Eligibility
from .rules import screen, collection_requirements


def assess(request,view,recall):
    by_key={postal_point.key:postal_point for postal_point in view.rows}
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
        evidence=dict(route_offer.evidence)
        reasons=tuple(dict.fromkeys(screen(source,request.parcel_requirements,evidence)))
        if reasons:
            evidence['review_requirements']=collection_requirements(source,request.parcel_requirements,evidence)
        outcome=CutoffDecision(entry.key,entry.title,entry.revision,entry.group,reasons,route_offer.relevance,source,evidence)
        if outcome.allowed:
            admitted.append(outcome)
        else:
            rejected.append(outcome)
    return Eligibility(tuple(admitted),tuple(rejected))


def rejection_summary(result):
    tally=Counter(label for cutoff_check in result.rejected for label in cutoff_check.reasons)
    primary=Counter(cutoff_check.reasons[0] for cutoff_check in result.rejected)
    return {'candidate_count':result.considered,'passed_count':len(result.admitted),
            'rejected_count':len(result.rejected),'first_cause':dict(primary.most_common()),
            'all_causes':dict(tally.most_common())}


def compatible_ids(result):
    return tuple(cutoff_check.key for cutoff_check in result.admitted)


REVIEW_DIMENSIONS = {'受理限制': ['站点不接收该件类', '重量超限', '超预算'], '运输限制': ['停运后无可达路', '十分钟交接后错过班次']}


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
