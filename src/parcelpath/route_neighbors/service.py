from itertools import groupby
from math import fsum,isfinite,sqrt
from .contracts import RouteCandidate, RecallResult
from .matching import lexical, signal

WEIGHTS={'text': 3, 'domain': 6}
CONSTANT=16


def ranked_channel(scores):
    table=sorted(((amount,key) for key,amount in scores.items() if amount>0 and isfinite(amount)),key=lambda handoff_option:(-handoff_option[0],handoff_option[1]))
    placing={}
    for place,tier in groupby(enumerate(table,1),key=lambda postal_point:postal_point[1][0]):
        first,*peers=tier
        placing[first[1][1]]=first[0]
        placing.update(dict((peer[1][1],first[0]) for peer in peers))
    return placing


def fuse(metrics, weights=None, constant=CONSTANT):
    strengths=WEIGHTS if weights is None else weights
    weights_total=fsum(strengths.values())
    if constant<0 or weights_total<=0 or not isfinite(weights_total) or any(weight<0 for weight in strengths.values()):
        raise ValueError('排名权重无效')
    indices={label:ranked_channel(stream) for label,stream in metrics.items() if strengths.get(label,0)>0}
    keys=set().union(*indices.values())
    values={}; parts={}
    for key in sorted(keys):
        ranks={label:channel[key] for label,channel in indices.items() if key in channel}
        parts[key]=ranks
        values[key]=fsum(strengths[lane]/sqrt(rank) for lane,rank in ranks.items())/weights_total
    return values,parts,indices


def retrieve(search,state):
    signal_map={}; annotations={}
    history=tuple(handoff_option.business_row() for handoff_option in state.rows)
    for postal_point in history:
        ref=postal_point['id']
        signal_map[ref],annotations[ref]=signal(postal_point,search.parcel_requirements,history)
    lanes=dict(text=lexical(search,state.rows),domain=signal_map)
    aggregate,positions,ordered=fuse(lanes)
    ready=[RouteCandidate(ref,rating,positions[ref],{name:lanes[name][ref] for name in positions[ref]},annotations[ref]) for ref,rating in aggregate.items()]
    ready.sort(key=lambda route_offer:(-route_offer.relevance,route_offer.key))
    queue={name:tuple(board.keys()) for name,board in ordered.items()}
    return RecallResult(tuple(ready),queue,len(history))
