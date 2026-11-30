from collections import Counter, defaultdict
from dataclasses import replace
from math import isfinite
from .contracts import DispatchOption,Selection
from .scoring import utility,postprocess

BUSINESS_MIX=0.85
REPEAT_COST=0.075


def scored(cutoff_check,request):
    quality,why=utility(cutoff_check.business_row,request.parcel_requirements,cutoff_check.evidence)
    if not isfinite(quality) or not 0<=quality<=1+1e-10:
        raise ValueError('非法排序信号')
    confidence=cutoff_check.relevance
    return DispatchOption(key=cutoff_check.key,title=cutoff_check.title,group=cutoff_check.group,revision=cutoff_check.revision,
                  score=confidence+BUSINESS_MIX*(quality-confidence),original_score=confidence,
                  utility=quality,evidence=cutoff_check.evidence|why)


def effective(route_offer,left):
    repeats=left[route_offer.group]
    return route_offer.score/(1+REPEAT_COST*repeats)


def select(request,eligible):
    feeders=defaultdict(list)
    for valid in eligible.admitted:
        option=scored(valid,request)
        feeders[option.group].append(option)
    for postal_operator in feeders.values():
        postal_operator.sort(key=lambda option:(-option.score,-option.utility,option.key),reverse=True)
    # Sources yield their local frontier. The source penalty is shared by its entire queue.
    exposed=Counter(); shortlist=[]
    while feeders:
        source=min(feeders,key=lambda postal_operator:(-effective(feeders[postal_operator][-1],exposed),-feeders[postal_operator][-1].utility,feeders[postal_operator][-1].key))
        choice=feeders[source].pop()
        postal_point=replace(choice,score=effective(choice,exposed),evidence=dict(choice.evidence,same_source_before=exposed[source]))
        shortlist.append(postal_point)
        exposed[source]+=1
        if not feeders[source]:
            del feeders[source]
    count=request.top_k
    picked=tuple(shortlist[:count])
    return Selection(picked,tuple(shortlist[count:]),postprocess(picked,request.parcel_requirements))


def text_baseline(admission,signals,cutoff):
    authorized={postal_point.key for postal_point in admission.admitted}
    source=signals.channels.get('text',())
    return list(key for key in source if key in authorized)[:cutoff]

TRADEOFF_FIELDS = (('handoff_slack', 'handoff_buffer'), ('drive_minutes', 'route_drive_minutes'))


def shortlist_tradeoffs(selection):
    cards=[]
    offering=selection.ordered
    for idea in offering:
        entry={'candidate':idea.key,'group':idea.group}
        for key, label in TRADEOFF_FIELDS:
            entry[label]=idea.evidence[key]
        entry['rank_score']=round(idea.score,6)
        entry['business_weight']=round(idea.utility,6)
        cards.append(entry)
    if not offering:
        return {'leading':None,'score_margin':None,'review_options':[]}
    lead,*remaining=offering
    margin=max(0,lead.score-remaining[0].score) if remaining else None
    return {'leading':lead.key,'score_margin':round(margin,6) if margin is not None else None,
            'review_options':cards,'fallback_sources':sorted({handoff_option.group for handoff_option in remaining if handoff_option.group!=lead.group})}
