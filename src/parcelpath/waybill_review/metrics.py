from math import fsum,log2
from .contracts import Judgment


def judgments(label, ratings):
    if not isinstance(ratings,dict):
        raise ValueError('缺少评审标注映射')
    mapped={}
    for identifier,tier in ratings.items():
        if type(tier) is not int or tier not in range(4):
            raise ValueError('相关性等级非法')
        mapped[identifier]=tier
    return Judgment(mapped,label)


def prefix(rows,count):
    if count<1:
        raise ValueError('评估长度应大于零')
    visited=set()
    output=[]
    for key in rows:
        if key not in visited:
            visited.add(key)
            output.append(key)
            if len(output)==count:
                break
    return output


def discount(labels):
    gains=[2**value-1 for value in labels]
    return fsum(gain/log2(slot) for slot,gain in enumerate(gains,2))


def measure(production,baseline,judgment,top_k):
    first=prefix(production,top_k)
    raw=judgment.graded
    positive_count=sum(tier>0 for tier in raw.values())
    result=dict(case=judgment.label,status='无正例',unjudged=sum(value not in raw for value in first),
                nDCG=None,baseline_nDCG=None,recall=None,precision=None)
    if positive_count:
        ideal=discount(sorted(raw.values(),reverse=True)[:top_k])
        labels=[raw.get(handoff_option,0) for handoff_option in first]
        detected=sum(level>0 for level in labels)
        comparison=[raw.get(handoff_option,0) for handoff_option in prefix(baseline,top_k)]
        result.update(status='已评估',nDCG=discount(labels)/ideal,baseline_nDCG=discount(comparison)/ideal,
                      recall=detected/positive_count,precision=detected/len(labels) if labels else 0.0)
    else:
        result['unjudged']=len(first)
    return result


def aggregate(review):
    n=sum(entry['nDCG'] is not None for entry in review)
    global_scores={}
    for kind in ('nDCG','baseline_nDCG','recall','precision'):
        selected=[score[kind] for score in review if score[kind] is not None]
        global_scores[kind]=fsum(selected)/n if n else None
    return dict(cases=len(review),judged=n,empty_truth=len(review)-n,averages=global_scores,per_case=review)
