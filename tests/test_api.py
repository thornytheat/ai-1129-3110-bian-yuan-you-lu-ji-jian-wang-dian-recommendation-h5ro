from fastapi.testclient import TestClient

from parcelpath.api import app
from parcelpath.settings import case_records

client=TestClient(app)


def test_openapi_document_exposes_business_domains():
    routes=client.get('/openapi.json').json()['paths']
    assert {'/api/v1/dispatch_request', '/api/v1/road_schedule', '/api/v1/route_neighbors', '/api/v1/acceptance_window', '/api/v1/dispatch_value', '/api/v1/waybill_review'}<=routes.keys()
    assert client.get('/docs').status_code==200


def test_case_and_post_serve_same_receipt():
    sample=client.get('/api/v1/cases/primary/result')
    actual=client.post('/api/v1/search',json=case_records()[0]['request'])
    assert sample.status_code==actual.status_code==200
    assert sample.json()==actual.json()
    assert sample.json()['results']


def test_typed_error_is_http_422():
    payload=case_records()[0]['request'].copy(); payload['criteria']={}
    response=client.post('/api/v1/search',json=payload)
    assert response.status_code==422
    assert response.json()['code']=='REQUEST_INVALID'
    assert set(response.json()['fields'])=={'closed', 'max_cost', 'origin', 'parcel', 'ready', 'weight'}


def test_unknown_case_returns_404():
    response=client.get('/api/v1/cases/unknown/result')
    assert response.status_code==404


def test_evaluate_keeps_empty_truth_count():
    response=client.get('/api/v1/evaluate?cutoff=2')
    assert response.status_code==200
    assert response.json()['cases']==3
    assert response.json()['empty_truth']==1


def test_clarification_endpoint_recomputes_answer():
    from parcelpath.settings import source_records
    base={'origin':'北岗','ready':630,'max_cost':18,'closed':[]}
    pairs=[{'parcel':'普邮','weight':450},{'parcel':'挂号','weight':300}]
    opening={'text':'北岗 普邮 中转','as_of':'2026-11-29T11:00:00+08:00','top_k':5,
             'criteria':{**base,'possibilities':pairs}}
    first=client.post('/api/v1/search',json=opening).json()
    assert first['clarification']['state']=='ask'
    identity=first['clarification']['clarification_id']
    answered=client.post('/api/v1/clarification',json={
        **opening,'criteria':{**base,'possibilities':pairs,
                              'answer':{'clarification_id':identity,'dimension':'parcel','value':'挂号'}}}).json()
    assert answered['clarification']['state']=='answered'
    assert answered['clarification']['previous_results_valid'] is False
    assert answered['results']


def test_schema_documents_clarification_rule():
    schema=client.get('/api/v1/schema').json()
    assert set(schema['clarification']['states'])=={'confirmed','direct','ask','answered'}
    assert '成对' in schema['clarification']['rule']


def test_possibility_preview_keeps_pairs_separate():
    base={'origin':'北岗','ready':630,'max_cost':18,'closed':[]}
    payload={'text':'北岗 普邮 中转','as_of':'2026-11-29T11:00:00+08:00','top_k':5,
             'criteria':{**base,'parcel':['普邮','大件'],'weight':[450,12000]}}
    body=client.post('/api/v1/dispatch_request',json=payload).json()
    preview=body['possibility_screen']
    assert preview['requires_full_coverage'] is True
    assert [item['id'] for item in preview['pairs']]==['普邮|450','大件|12000']
    assert '普邮|12000' not in {item['id'] for item in preview['pairs']}
