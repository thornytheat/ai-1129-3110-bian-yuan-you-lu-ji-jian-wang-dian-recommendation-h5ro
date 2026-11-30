from collections import defaultdict
import hashlib
import json
from .contracts import DispatchFunnel
from .metrics import aggregate,judgments,measure


def trace(ticket,catalog,candidates,permit,ranked,decision=None):
    flow=DispatchFunnel(len(catalog.rows),len(candidates.results),len(permit.admitted),len(ranked.ordered),len(catalog.isolated))
    flow.verify()
    if len(permit.rejected)+len(permit.admitted)!=permit.considered:
        raise ValueError('准入判定数不一致')
    recalled_keys={postal_point.key for postal_point in candidates.results}
    allowed_keys={postal_point.key for postal_point in permit.admitted}
    blocked_keys={postal_point.key for postal_point in permit.rejected}
    if recalled_keys!=allowed_keys|blocked_keys or allowed_keys&blocked_keys:
        raise ValueError('业务待选和筛除记录未完成核对')
    shortlisted=[postal_point.key for postal_point in ranked.ordered]
    catalogued=shortlisted+[postal_point.key for postal_point in ranked.alternatives]
    if len(catalogued)!=len(set(catalogued)) or set(catalogued)!=allowed_keys:
        raise ValueError('有效记录展示不守恒')
    rows=defaultdict(list)
    for handoff_option in permit.rejected:
        rows[handoff_option.reasons[0]].append(handoff_option.key)
    signature=(catalog.stamp,ticket.as_of.isoformat(),ticket.text,ticket.parcel_requirements,
               [item.key for item in ticket.possibilities],
               ticket.answer.as_receipt() if ticket.answer is not None else None,
               ticket.top_k,shortlisted,sorted(rows))
    digest=hashlib.sha256(json.dumps(signature,ensure_ascii=False,sort_keys=True).encode('utf-8')).hexdigest()[:16]
    board=dict(available=flow.available,recalled=flow.recalled,admitted=flow.admitted,shown=flow.shown,isolated=flow.isolated)
    status='待补答' if decision and decision.get('results_withheld') else flow.status
    return {'dispatch_review_id':digest,'status':status,'counts':board,'first_causes':{cause:len(keys) for cause,keys in rows.items()},
            'not_recalled':flow.available-flow.recalled,'not_shown':len(ranked.alternatives),
            'selection_order':shortlisted,'snapshot_stamp':catalog.stamp,
            'pending_clarification': decision.get('clarification_id') if decision and decision.get('results_withheld') else None}


def evaluate_results(archive,forms,k):
    batch=[]
    for form in forms:
        case_id=form['key']
        answer=archive[case_id]
        accepted=[hit['id'] for hit in answer['results']]
        labels=judgments(form['label'],form['judgments'])
        batch.append(measure(accepted,answer['baseline'],labels,k))
    return aggregate(batch)
