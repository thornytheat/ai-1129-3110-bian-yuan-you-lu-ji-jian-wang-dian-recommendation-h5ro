import json

from parcelpath.cli import main


def test_cli_json_success(capsys):
    assert main(['search','primary'])==0
    result=json.loads(capsys.readouterr().out)
    assert result['results']
    assert 'W-11' in result['audit']['selection_order']


def test_cli_unknown_case_is_an_error(capsys):
    assert main(['search','absent'])==2
    captured=capsys.readouterr()
    assert json.loads(captured.err)['code']=='OPERATION_FAILED'
    assert captured.out==''


def test_cli_evaluate(capsys):
    assert main(['evaluate','--cutoff','3'])==0
    result=json.loads(capsys.readouterr().out)
    assert result['cutoff']==3
    assert result['judged']==2


def test_cli_custom_request_does_not_mutate_samples(capsys,tmp_path):
    import parcelpath.settings as settings
    payload=settings.case_records()[0]['request']; payload['top_k']=1
    path=tmp_path/'request.json'
    path.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
    assert main(['inspect',str(path)])==0
    result=json.loads(capsys.readouterr().out)
    assert len(result['results'])==1
    assert settings.case_records()[0]['request']['top_k']>1


def test_cli_clarify_recomputes_from_request_file(capsys,tmp_path):
    from parcelpath.flow import run_search
    from parcelpath.settings import source_records
    base={'origin':'北岗','ready':630,'max_cost':18,'closed':[]}
    pairs=[{'parcel':'普邮','weight':450},{'parcel':'大件','weight':12000}]
    payload={'text':'北岗 普邮 中转','as_of':'2026-11-29T11:00:00+08:00','top_k':5,
             'criteria':{**base,'possibilities':pairs}}
    opening=run_search(payload,source_records()).receipt()
    identity=opening['clarification']['clarification_id']
    path=tmp_path/'request.json'
    path.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
    answer=json.dumps({'clarification_id':identity,'dimension':'parcel','value':'普邮'},
                      ensure_ascii=False)
    assert main(['clarify',str(path),'--answer',answer])==0
    result=json.loads(capsys.readouterr().out)
    assert result['clarification']['state']=='answered'
    assert result['clarification']['clarification_id']==identity
    assert result['results']
