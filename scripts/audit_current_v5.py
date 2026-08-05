import json,hashlib,sys
from pathlib import Path
import pandas as pd
R=Path(__file__).parents[1]; A=R/'runs/current_2026-08-05_1314/analysis'; C=R/'runs/current_2026-08-05_1314/collection'
v5=json.loads((A/'research_snapshot_v5.json').read_text('utf-8')); v3=json.loads((A/'research_snapshot_v3.json').read_text('utf-8'))
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest().upper()
assert all(not x['ticker'].startswith(('300','301','688','689')) and 'ST' not in x['name'].upper() and '退市' not in x['name'] for x in v5['candidates'])
for x in v5['candidates']:
 for e in x['positive_evidence']+x['counter_evidence']:
  assert e['lineage']['ticker']==x['ticker']; assert sha(C/e['lineage']['input'])==e['lineage']['input_sha256']; assert e['assertion_result'] is True
  if e['feature_id'] in ('r5','r20','r60'):
   n=int(e['feature_id'][1:]); d=pd.read_parquet(C/'ohlcv_qfq.parquet'); dates=d[d.ticker==x['ticker']].sort_values('trade_date').trade_date
   assert str(dates.iloc[-n-1].date())==e['lineage']['window_start']
old={(x['ticker'],x['horizon_variant']):x for x in v3['candidates']}; diff=[]
for x in v5['candidates']:
 o=old.get((x['ticker'],x['horizon_variant'])); diff.append({'ticker':x['ticker'],'name':x['name'],'horizon':x['horizon_variant'],'v3_score':o['uncalibrated_cross_sectional_rank_score'] if o else None,'v5_score':x['uncalibrated_cross_sectional_rank_score'],'score_delta':round(x['uncalibrated_cross_sectional_rank_score']-o['uncalibrated_cross_sectional_rank_score'],2) if o else None,'v3_rank':o['rank'] if o else None,'v5_rank':x['rank']})
(A/'v3_to_v5_diff.json').write_text(json.dumps(diff,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps({'valid':True,'candidates':len(v5['candidates']),'diff_rows':len(diff),'snapshot_sha256':sha(A/'research_snapshot_v5.json')}))
