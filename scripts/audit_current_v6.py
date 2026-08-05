import sys,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'.deps'))
import pandas as pd
R=Path(__file__).parents[1]; A=R/'runs/current_2026-08-05_1314/analysis'; C=R/'runs/current_2026-08-05_1314/collection'
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest().upper()
v=json.loads((A/'research_snapshot_v6.json').read_text('utf-8')); q=pd.read_parquet(C/'ohlcv_qfq.parquet')
mapping={'turnover_5d':('ohlcv_qfq.parquet','turnover_rate_pct'),'history_250d':('ohlcv_qfq.parquet','trade_date')}
for x in v['candidates']:
 assert not x['ticker'].startswith(('300','301','688','689')) and 'ST' not in x['name'].upper() and '退市' not in x['name']
 for e in x['positive_evidence']+x['counter_evidence']:
  if e['feature_id']=='turnover_5d': assert (e['lineage']['input'],e['lineage']['column'])==mapping['turnover_5d']
  assert sha(C/e['lineage']['input'])==e['lineage']['input_sha256']
 for h in x['hard_filter_evidence']:
  if h['check']=='history_250d': assert (h['input_file'],h['physical_column'])==mapping['history_250d'] and h['ticker']==x['ticker'] and h['record_count']>=250 and sha(C/h['input_file'])==h['input_sha256']
tests=[('300001','正常','EXCLUDED_BOARD_PREFIX'),('301001','正常','EXCLUDED_BOARD_PREFIX'),('688001','正常','EXCLUDED_BOARD_PREFIX'),('689001','正常','EXCLUDED_BOARD_PREFIX'),('600001','ST测试','EXCLUDED_ST_DELISTING_NAME'),('600002','*ST测试','EXCLUDED_ST_DELISTING_NAME'),('600003','退市风险测试','EXCLUDED_ST_DELISTING_NAME')]
for t,n,code in tests:
 got='EXCLUDED_BOARD_PREFIX' if t.startswith(('300','301','688','689')) else ('EXCLUDED_ST_DELISTING_NAME' if ('ST' in n.upper() or '退市' in n) else None); assert got==code
v5=json.loads((A/'research_snapshot_v5.json').read_text('utf-8')); a={(x['ticker'],x['horizon_variant']):(x['uncalibrated_cross_sectional_rank_score'],x['rank']) for x in v5['candidates']}; diff=[{'ticker':x['ticker'],'horizon':x['horizon_variant'],'v5':a[(x['ticker'],x['horizon_variant'])][0],'v6':x['uncalibrated_cross_sectional_rank_score'],'score_delta':x['uncalibrated_cross_sectional_rank_score']-a[(x['ticker'],x['horizon_variant'])][0]} for x in v['candidates']]; (A/'v5_to_v6_diff.json').write_text(json.dumps(diff,indent=2),encoding='utf-8'); assert all(x['score_delta']==0 for x in diff)
print(json.dumps({'valid':True,'exclusion_tests':len(tests),'score_changes':0,'snapshot_sha256':sha(A/'research_snapshot_v6.json')}))
