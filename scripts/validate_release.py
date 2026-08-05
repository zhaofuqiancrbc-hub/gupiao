import argparse, hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / '.deps'))
from jsonschema import Draft202012Validator

def fail(code, detail):
    print(json.dumps({'valid':False,'code':code,'detail':detail}, ensure_ascii=False)); sys.exit(1)
p=argparse.ArgumentParser(); p.add_argument('--kind',choices=['top20','feedback'],required=True); p.add_argument('--input',required=True); a=p.parse_args()
root=Path(__file__).parents[1]; data=json.loads(Path(a.input).read_text('utf-8'))
schema=json.loads((root/'schemas'/f'{"top20_output" if a.kind=="top20" else "feedback_learning"}.schema.json').read_text('utf-8'))
errs=sorted(Draft202012Validator(schema).iter_errors(data),key=lambda e:list(e.path))
if errs: fail('SCHEMA_INVALID','; '.join(f'{list(e.path)}:{e.message}' for e in errs[:8]))
if a.kind=='top20':
    n=len(data['candidates'])
    if data['shortfall'] != (n < data['requested_count']): fail('QA-A-001','shortfall/count mismatch')
    if data['shortfall'] and not data.get('shortfall_reason'): fail('QA-A-001','reason required')
    required={'pit','calendar','adjustment','suspension','limit_t1','cost','rumor','scope'}
    for c in data['candidates']:
        ids=[x['check_id'] for x in c['hard_filter_checks']]
        if set(ids)!=required or len(ids)!=len(set(ids)) or not all(x['pass'] for x in c['hard_filter_checks']): fail('QA-A-006',c['instrument_id'])
        for ev in c['positive_evidence']+c['counter_evidence']+c['catalysts']+c['invalidation_conditions']:
            for s in ev['source_refs']:
                if s['available_time'] > data['as_of_time']: fail('QA-A-003','future available_time')
else:
    if data['review']['training_eligible'] and not (data['label_status']=='matured' and data['review']['review_status']=='approved'): fail('QA-F-006','training gate')
print(json.dumps({'valid':True,'kind':a.kind},ensure_ascii=False))
