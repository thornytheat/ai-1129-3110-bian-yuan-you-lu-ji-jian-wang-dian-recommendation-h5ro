from pathlib import Path
import json

TITLE='边远邮路寄件网点推荐'
ROLE='乡镇揽投调度员'
FORM='寄件中转单'
SCENARIO='道路图最短路、停运边与班次、截单和中转代价'
SAMPLE_DATA=Path(__file__).resolve().parents[2]/'sample_data'
CATALOG_FILE=SAMPLE_DATA/'乡邮交通班次台账.json'
CASE_FILE=SAMPLE_DATA/'reference_requests.json'
WORKBENCH=Path(__file__).resolve().parents[2]/'workbench'


def read_json(path):
    with Path(path).open(encoding='utf-8') as stream:
        return json.load(stream,parse_constant=invalid_constant)


def invalid_constant(value):
    raise ValueError(f'JSON 中禁止非有限值 {value}')


def source_records(path=None):
    rows=read_json(path or CATALOG_FILE)
    if not isinstance(rows,list):
        raise ValueError('业务台账应为 JSON 列表')
    return rows


def case_records():
    rows=read_json(CASE_FILE)
    if not isinstance(rows,list) or len({row['key'] for row in rows})!=len(rows):
        raise ValueError('样例编号重复或格式错误')
    return rows
