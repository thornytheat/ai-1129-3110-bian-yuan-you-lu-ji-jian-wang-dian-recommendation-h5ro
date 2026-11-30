from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .flow import replay, run_search, sample_case, sample_run
from .settings import TITLE, ROLE, FORM, SCENARIO, case_records, source_records
from .dispatch_request.contracts import RequestError
from .dispatch_request.service import FIELD_RULES, describe_request, parse


class SearchBody(BaseModel):
    model_config=ConfigDict(extra='forbid')
    text: str=Field(default='',max_length=640)
    as_of: str=Field(description='带时区的业务查询时点')
    parcel_requirements: dict[str,Any]=Field(alias="criteria",description='业务条件；件类与重量可成对列出，或给等长列表')
    top_k: int=Field(default=8,ge=1,le=30,strict=True)


class ClarificationBody(BaseModel):
    """Re-submit the original order plus one answer; the order is re-scored on its own terms."""
    model_config=ConfigDict(extra='forbid')
    text: str=Field(default='',max_length=640)
    as_of: str=Field(description='沿用原单的带时区查询时点')
    parcel_requirements: dict[str,Any]=Field(alias="criteria",description='业务条件；件类与重量可成对列出，或给等长列表')
    top_k: int=Field(default=8,ge=1,le=30,strict=True)


app=FastAPI(title=TITLE,description=f'{ROLE}依据{FORM}开展检索和候选复核。{SCENARIO}。',version='1.0.0',redoc_url=None)
Stage=Literal['request','snapshot','recall','eligibility','ranking','audit']


@app.exception_handler(RequestError)
async def invalid_query(request:Request,error:RequestError):
    return JSONResponse(status_code=422,content={'code':'REQUEST_INVALID','fields':error.errors})


@app.get('/healthz')
def ready():
    return {'status':'ok','service':TITLE,'records_loaded':len(source_records())}


@app.get('/api/v1/schema')
def query_schema():
    return {'title':TITLE,'form':FORM,'fields':[{'name':name,'type':kind,'label':label} for name,(kind,label) in FIELD_RULES.items()],
            'clarification':{'dimensions':['parcel','weight'],
                             'states':['confirmed','direct','ask','answered'],
                             'rule':'所列件类与重量成对有效，拆开拼出的组合不参与筛选；直接推荐须接住全部组合；每单只问一次。'}}


@app.get('/api/v1/cases')
def cases():
    return [{'key':row['key'],'label':row['label'],'request':row['request']} for row in case_records()]


@app.get('/api/v1/cases/{key}/result')
def case_result(key:str,stage:Stage='audit'):
    try:
        return sample_run(key).stage(stage)
    except KeyError as error:
        raise HTTPException(404,detail='查询样例不存在') from error


@app.post('/api/v1/dispatch_request')
def understand(body:SearchBody):
    request=parse(body.model_dump(by_alias=True))
    return describe_request(request)|{'possibility_screen':_possibility_preview(request)}


def _possibility_preview(request):
    """Every listed pair stays separate; report what a direct recommendation would need."""
    return {'count':len(request.possibilities),
            'pairs':[item.as_receipt() for item in request.possibilities],
            'requires_full_coverage':len(request.possibilities)>1}


@app.post('/api/v1/road_schedule')
def catalog_preview(body:SearchBody):
    from .road_schedule.service import snapshot,snapshot_receipt
    request=parse(body.model_dump(by_alias=True))
    return snapshot_receipt(snapshot(source_records(),request.as_of))


@app.post('/api/v1/route_neighbors')
def candidates(body:SearchBody):
    return run_search(body.model_dump(by_alias=True),source_records()).stage('recall')


@app.post('/api/v1/acceptance_window')
def eligibility(body:SearchBody):
    return run_search(body.model_dump(by_alias=True),source_records()).stage('eligibility')


@app.post('/api/v1/dispatch_value')
def ranking(body:SearchBody):
    return run_search(body.model_dump(by_alias=True),source_records()).stage('ranking')


@app.post('/api/v1/waybill_review')
@app.post('/api/v1/search')
def search(body:SearchBody):
    return run_search(body.model_dump(by_alias=True),source_records()).receipt()


@app.post('/api/v1/clarification')
def answer(body:ClarificationBody):
    return run_search(body.model_dump(by_alias=True),source_records()).receipt()


@app.get('/api/v1/evaluate')
def evaluate(cutoff:int=Query(5,ge=1,le=30)):
    return replay(case_records(),source_records(),cutoff)
