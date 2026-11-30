from copy import deepcopy
from datetime import timedelta

from parcelpath.flow import run_search,sample_run
from parcelpath.settings import case_records,source_records
from parcelpath.road_schedule.service import reconcile_snapshots


def test_future_change_eventually_visible():
    base=sample_run('primary'); source=source_records()
    later={**case_records()[0]['request'],'as_of':(base.request.as_of+timedelta(hours=6)).isoformat()}
    current=run_search(later,source)
    diff=reconcile_snapshots(base.view,current.view)
    assert 'W-11' in diff['updated']
    assert diff['new_stamp']!=diff['old_stamp']


def test_different_criteria_produce_distinct_run_id():
    before=sample_run('primary').receipt(); after=sample_run('secondary').receipt()
    assert before['audit']['dispatch_review_id']!=after['audit']['dispatch_review_id']


def test_no_malformed_row_leaks_to_candidates():
    flow=sample_run('primary')
    hidden={ev.key for ev in flow.view.isolated}
    assert {'W-11-CONFLICT', 'W-11-REVIEW'}<=hidden
    assert hidden.isdisjoint(flow.receipt()['audit']['selection_order'])
