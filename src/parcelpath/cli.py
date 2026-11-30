import argparse
from dataclasses import dataclass
import json
import sys

from .flow import replay,run_search,sample_case
from .settings import TITLE,case_records,read_json,source_records
from .dispatch_request.contracts import RequestError

STAGES=('request','snapshot','recall','eligibility','ranking','audit')


@dataclass(frozen=True)
class Operation:
    name: str
    help: str
    flags: tuple

    def declare(self,subs):
        sub=subs.add_parser(self.name,help=self.help)
        for name,settings in self.flags:
            sub.add_argument(name,**settings)


LEDGER=('--ledger',{'help':'覆盖台账文件'})
STAGE=('--stage',{'choices':STAGES,'default':'audit'})
OPERATIONS=(Operation('cases','查看内置单据',()),
            Operation('search','查询示例单据',(('case',{'nargs':'?','default':'primary'}),LEDGER,STAGE)),
            Operation('clarify','对查询单提交一次补答',(('request',{}),('--answer',{'required':True,'help':'补答 JSON'}),LEDGER)),
            Operation('inspect','核对请求文件',(('request',{}),LEDGER,STAGE)),
            Operation('evaluate','复盘推荐排序',(LEDGER,('--cutoff',{'type':int,'default':5}))))


def execute(options):
    if options.op=='cases':
        return [{k:v for k,v in doc.items() if k!='judgments'} for doc in case_records()]
    catalog=source_records(options.ledger)
    if options.op=='evaluate':
        return replay(case_records(),catalog,options.cutoff)
    if options.op=='clarify':
        base=read_json(options.request)
        answer=json.loads(options.answer)
        if not isinstance(answer,dict) or not isinstance(base,dict) or not isinstance(base.get('criteria'),dict):
            raise ValueError('补答请求应含原单与补答对象')
        return run_search({**base,'criteria':{**base['criteria'],'answer':answer}},catalog).receipt()
    payload=sample_case(options.case)['request'] if options.op=='search' else read_json(options.request)
    return run_search(payload,catalog).stage(options.stage)


def main(argv=None):
    parser=argparse.ArgumentParser(prog='parcelpath',description=TITLE)
    commands=parser.add_subparsers(dest='op',required=True)
    for tool in OPERATIONS:
        tool.declare(commands)
    try:
        data=execute(parser.parse_args(argv))
    except RequestError as error:
        data=dict(code='REQUEST_INVALID',fields=error.errors)
    except (ValueError,OSError,KeyError) as error:
        data=dict(code='OPERATION_FAILED',reason=str(error))
    error=isinstance(data,dict) and 'code' in data
    stream=sys.stderr if error else sys.stdout
    json.dump(data,stream,ensure_ascii=False,indent=None if error else 2,allow_nan=False)
    print(file=stream)
    return int(error)*2


if __name__=='__main__':
    raise SystemExit(main())
