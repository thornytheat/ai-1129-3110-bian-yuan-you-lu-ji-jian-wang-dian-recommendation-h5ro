from dataclasses import dataclass, replace

from .dispatch_request.service import parse, describe_request
from .road_schedule.service import snapshot, snapshot_receipt
from .route_neighbors.service import retrieve
from .acceptance_window.service import assess, review_matrix, direct_coverage
from .dispatch_value.service import select, shortlist_tradeoffs, text_baseline
from .dispatch_value.clarification import decide
from .waybill_review.service import trace, evaluate_results
from .settings import case_records, source_records


def plan(request, view, recall, checked):
    direct = direct_coverage(request, checked)
    ruling = select(request, direct)
    decision = decide(request, view, recall, direct, ruling)
    if decision['state'] == 'ask':
        withheld = replace(ruling, ordered=(), alternatives=ruling.ordered + ruling.alternatives)
        return direct, withheld, decision
    return direct, ruling, decision


@dataclass(frozen=True)
class ReplaySession:
    request: object
    view: object
    recall: object
    eligibility: object
    selection: object
    decision: dict

    def receipt(self):
        delivery=self.selection.as_receipt()
        clarification=self.decision
        if clarification['state']=='ask':
            original=self.request.payload()
            clarification={**clarification,'reply':{**original,'criteria':{**original['criteria'],
                'answer':{'clarification_id':clarification['clarification_id']}}}}
        delivery.update(audit=trace(self.request,self.view,self.recall,self.eligibility,self.selection,self.decision),
                        rejections=[row.as_receipt() for row in self.eligibility.rejected],
                        review_by_dimension=review_matrix(self.eligibility),tradeoffs=shortlist_tradeoffs(self.selection),
                        baseline=text_baseline(self.eligibility,self.recall,self.request.top_k),
                        clarification=clarification)
        return delivery

    def stage(self, label):
        match label:
            case 'request':
                return describe_request(self.request)
            case 'snapshot':
                return snapshot_receipt(self.view)
            case 'recall':
                return self.recall.as_receipt()
            case 'eligibility':
                return self.eligibility.as_receipt()
            case 'ranking':
                return self.selection.as_receipt()
            case 'audit':
                return self.receipt()
        raise KeyError(label)


def run_search(document,history):
    query=parse(document)
    at=snapshot(history,query.as_of)
    suggested=retrieve(query,at)
    checked=assess(query,at,suggested)
    direct,selection,decision=plan(query,at,suggested,checked)
    return ReplaySession(query,at,suggested,direct,selection,decision)


def replay(documents,events,cutoff=5):
    if len(documents)>60 or cutoff not in range(1,31):
        raise ValueError('回放规模超出工作单限制')
    archive={}
    for doc in documents:
        tryout=doc['request']|{'top_k':cutoff}
        archive[doc['key']]=run_search(tryout,events).receipt()
    comparison=evaluate_results(archive,documents,cutoff)
    return comparison|dict(cutoff=cutoff,funnel_by_case={key:answer['audit']['counts'] for key,answer in archive.items()})


def sample_case(key):
    library={item['key']:item for item in case_records()}
    return library[key]


def sample_run(key):
    standard=sample_case(key)['request']
    return run_search(standard,source_records())
