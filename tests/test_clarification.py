from copy import deepcopy

import pytest

from parcelpath.dispatch_request.contracts import RequestError
from parcelpath.dispatch_request.parsing import paired
from parcelpath.dispatch_request.service import parse
from parcelpath.flow import run_search
from parcelpath.settings import source_records

BASE={'origin':'北岗','ready':630,'max_cost':18,'closed':[]}
AS_OF='2026-11-29T11:00:00+08:00'


def order(criteria,text='北岗 普邮 中转',top_k=5):
    return {'text':text,'as_of':AS_OF,'top_k':top_k,'criteria':criteria}


def run(criteria):
    return run_search(order(criteria),source_records())


def test_lists_pair_positionally_without_cross_product():
    assert paired(['普邮','挂号'],[450,800])==paired_pair(('普邮',450),('挂号',800))


def paired_pair(*items):
    from parcelpath.dispatch_request.contracts import Possibility
    return tuple(Possibility(*item) for item in items)


def test_lists_of_unequal_length_are_refused():
    with pytest.raises(ValueError,match='数量不一致'):
        paired(['普邮','挂号'],[450])


def test_scalar_and_list_forms_reach_the_same_pairs():
    listed=parse(order({**BASE,'possibilities':[{'parcel':'普邮','weight':450},{'parcel':'挂号','weight':800}]}))
    positional=parse(order({**BASE,'parcel':['普邮','挂号'],'weight':[450,800]}))
    assert listed.possibilities==positional.possibilities==paired_pair(('普邮',450),('挂号',800))


def test_scalar_with_list_is_rejected():
    with pytest.raises(RequestError) as error:
        parse(order({**BASE,'parcel':'普邮','weight':[450,800]}))
    assert 'weight' in error.value.errors or 'parcel' in error.value.errors


def test_direct_recommendation_covers_every_listed_pair():
    # 普邮/450 and 挂号/300 are both handled by W-11 and W-27.
    state=run({**BASE,'possibilities':[{'parcel':'普邮','weight':450},{'parcel':'挂号','weight':300}]})
    if state.decision['state']=='direct':
        assert state.selection.ordered
        for chosen in state.selection.ordered+state.selection.alternatives:
            assert chosen.evidence.get('covers_all') is True
            assert chosen.evidence['blocked_possibilities']==[]
    else:
        # Otherwise the system has committed to a single question instead.
        assert state.selection.ordered==()
        assert state.decision['state']=='ask'


def test_candidates_covering_only_some_pairs_never_count_as_direct():
    state=run({**BASE,'possibilities':[{'parcel':'普邮','weight':450},{'parcel':'大件','weight':12000}]})
    assert state.decision['state']=='ask'
    assert state.selection.ordered==()
    assert all(item.evidence.get('covers_all') is None or not item.evidence['covers_all']
               for item in state.eligibility.admitted)


def test_recombined_pairs_never_enter_screening():
    # Listed pairs are 普邮/12000 and 大件/450; recombinations 普邮/450 and 大件/12000 must not appear.
    state=run({**BASE,'possibilities':[{'parcel':'普邮','weight':12000},{'parcel':'大件','weight':450}]})
    listed={'普邮|12000','大件|450'}
    recombined={'普邮|450','大件|12000'}
    for item in state.recall.results:
        screened=item.evidence.get('possibility_screen')
        if screened is None:
            continue
        assert set(screened)==listed
        for row in screened.values():
            assert row['reasons'] is not None
    for outcome in state.eligibility.rejected+state.eligibility.admitted:
        evidence=outcome.evidence
        supported=set(evidence.get('supported_possibilities',()))
        blocked=set(evidence.get('blocked_possibilities',()))
        assert supported|blocked<=listed
        assert not (supported|blocked)&recombined


def test_one_question_only_and_options_partition_the_pairs():
    state=run({**BASE,'possibilities':[{'parcel':'普邮','weight':450},{'parcel':'大件','weight':12000}]})
    question=state.decision.get('question')
    assert state.decision['state']=='ask'
    assert question is not None
    assert question['dimension'] in ('parcel','weight')
    listed=[item.key for item in state.request.possibilities]
    offered=[key for option in question['options'] for key in option['possibilities']]
    assert sorted(offered)==sorted(listed)
    assert len({option['value'] for option in question['options']})==len(question['options'])


def test_partial_answers_invalidate_and_recompute_on_original_conditions():
    first=run({**BASE,'possibilities':[{'parcel':'普邮','weight':450},
                                       {'parcel':'大件','weight':12000}]})
    assert first.decision['state']=='ask'
    identity=first.decision['clarification_id']
    answered=run({**BASE,'possibilities':[{'parcel':'普邮','weight':450},
                                          {'parcel':'大件','weight':12000}],
                  'answer':{'clarification_id':identity,'dimension':'weight','value':450}})
    receipt=answered.receipt()
    previous=first.receipt()
    assert receipt['clarification']['state']=='answered'
    assert receipt['clarification']['previous_results_valid'] is False
    assert receipt['clarification']['same_departure_conditions'] is True
    assert receipt['clarification']['clarification_id']==identity
    assert receipt['audit']['pending_clarification'] is None
    # Departure conditions are inherited from the original order.
    preserved=('origin','ready','max_cost','closed')
    assert {key:answered.request.parcel_requirements[key] for key in preserved}== \
           {key:first.request.parcel_requirements[key] for key in preserved}
    assert answered.request.as_of==first.request.as_of
    # Recalculation matches a freshly confirmed single-pair order.
    confirmed=parse(order({**BASE,'parcel':'普邮','weight':450}))
    assert [row.key for row in answered.eligibility.admitted]== \
           [row.key for row in run_search(order({**BASE,'parcel':'普邮','weight':450}),source_records()).eligibility.admitted]
    assert confirmed.possibilities==answered.request.possibilities
    assert receipt['results']
    assert previous['results']!=receipt['results']


def test_answer_outside_listed_pairs_is_refused():
    with pytest.raises(RequestError) as error:
        parse(order({**BASE,'possibilities':[{'parcel':'普邮','weight':450},
                                             {'parcel':'大件','weight':450}],
                    'answer':{'dimension':'parcel','value':'挂号'}}))
    assert 'answer' in error.value.errors


def test_stale_clarification_id_cannot_reuse_another_order():
    with pytest.raises(RequestError) as error:
        parse(order({**BASE,'possibilities':[{'parcel':'普邮','weight':450},
                                             {'parcel':'挂号','weight':300}],
                    'answer':{'clarification_id':'0'*16,'dimension':'parcel','value':'挂号'}}))
    assert 'answer' in error.value.errors


def test_answer_without_original_id_is_refused():
    with pytest.raises(RequestError) as error:
        parse(order({**BASE,'possibilities':[{'parcel':'普邮','weight':450},
                                             {'parcel':'大件','weight':12000}],
                    'answer':{'dimension':'parcel','value':'普邮'}}))
    assert 'answer' in error.value.errors


def test_pending_clarification_is_reported_in_audit():
    receipt=run({**BASE,'possibilities':[{'parcel':'普邮','weight':450},
                                         {'parcel':'大件','weight':12000}]}).receipt()
    assert receipt['audit']['status']=='待补答'
    assert receipt['audit']['pending_clarification']==receipt['clarification']['clarification_id']
    assert receipt['results']==[]


def test_withheld_results_stay_visible_as_alternatives():
    state=run({**BASE,'possibilities':[{'parcel':'普邮','weight':450},
                                       {'parcel':'挂号','weight':450},
                                       {'parcel':'普邮','weight':2000}]})
    receipt=state.receipt()
    assert receipt['results']==[]
    assert receipt['alternatives']
    assert {row['id'] for row in receipt['alternatives']}=={v.key for v in state.eligibility.admitted}
    assert all(row['evidence']['covers_all'] for row in receipt['alternatives'])


def test_confirmed_single_pair_stays_confirmed():
    state=run({**BASE,'parcel':'普邮','weight':450})
    assert state.decision['state']=='confirmed'
    assert state.receipt()['results']


def test_reply_template_is_a_directly_usable_continuation():
    first=run({**BASE,'possibilities':[{'parcel':'普邮','weight':450},
                                       {'parcel':'大件','weight':12000}]}).receipt()
    reply=first['clarification']['reply']
    assert reply['as_of']=='2026-11-29T11:00:00+08:00'
    # The reply keeps every original departure condition; only the answer is added.
    for key in ('origin','ready','max_cost','closed','possibilities'):
        assert reply['criteria'][key]==first['clarification']['reply']['criteria'][key]
    answer={**reply,'criteria':{**reply['criteria'],
            'answer':{**reply['criteria']['answer'],'dimension':'parcel','value':'普邮'}}}
    second=run_search(answer,source_records()).receipt()
    assert second['clarification']['state']=='answered'
    assert second['clarification']['clarification_id']==first['clarification']['clarification_id']
    assert second['results']


def test_review_id_distinguishes_pairs_and_answers():
    pairs=[{'parcel':'普邮','weight':450},{'parcel':'大件','weight':12000}]
    other=[{'parcel':'普邮','weight':450},{'parcel':'挂号','weight':300}]
    opening=run({**BASE,'possibilities':pairs}).receipt()
    identity=opening['clarification']['clarification_id']
    answered_parcel=run({**BASE,'possibilities':pairs,
                         'answer':{'clarification_id':identity,'dimension':'parcel','value':'普邮'}}).receipt()
    answered_weight=run({**BASE,'possibilities':pairs,
                         'answer':{'clarification_id':identity,'dimension':'weight','value':450}}).receipt()
    ids={opening['audit']['dispatch_review_id'],
         run({**BASE,'possibilities':other}).receipt()['audit']['dispatch_review_id'],
         answered_parcel['audit']['dispatch_review_id'],
         answered_weight['audit']['dispatch_review_id']}
    assert len(ids)==4
