import sys,json,hashlib,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'.deps'))
import pandas as pd,numpy as np
R=Path(__file__).parents[1]; C=R/'runs/current_2026-08-05_1314/collection'; O=R/'runs/current_2026-08-05_1314/analysis'; O.mkdir(parents=True,exist_ok=True)
q=pd.read_parquet(C/'ohlcv_qfq.parquet').sort_values(['ticker','trade_date']); raw=pd.read_parquet(C/'ohlcv_raw.parquet').sort_values(['ticker','trade_date']); intra=pd.read_parquet(C/'intraday_features_research_pool.parquet'); uni=pd.read_parquet(C/'universe.parquet')
asof='2026-08-05T13:18:56+08:00'; hist='2026-08-04T15:00:00+08:00'; src='AKShare stock_zh_a_hist / Eastmoney'; url='https://quote.eastmoney.com/'
def rank(s): return s.rank(pct=True)
fs=[]
for t,g in q.groupby('ticker'):
 g=g.tail(260); rr=raw[raw.ticker==t].tail(260); c=g.close.astype(float); hi=g.high.astype(float); lo=g.low.astype(float)
 if len(g)<250: continue
 x=intra[intra.ticker==t]
 if x.empty: continue
 x=x.iloc[0]; ret=lambda n:float(c.iloc[-1]/c.iloc[-1-n]-1)
 fs.append(dict(ticker=str(t).zfill(6),name=x['name'],r5=ret(5),r20=ret(20),r60=ret(60),ma20_dev=float(c.iloc[-1]/c.tail(20).mean()-1),amt_strength=float(rr.turnover_cny.tail(5).mean()/rr.turnover_cny.tail(20).mean()),turnover=float(g.turnover_rate_pct.tail(5).mean()),drawdown=float((c/c.cummax()-1).tail(60).min()),vol=float(c.pct_change().tail(20).std()*math.sqrt(252)),intraday_ret=float(x.intraday_return_vs_0804_close_pct/100),intraday_amt=float(x.intraday_turnover_vs_20d_avg),available=x.as_of_time))
fall=pd.DataFrame(fs).set_index('ticker'); bp=fall.index.to_series().str.startswith(('300','301','688','689')); bn=fall.name.astype(str).str.upper().str.contains('ST|退市',regex=True); excluded=fall[bp|bn].copy(); excluded['reason']=np.where(bp[bp|bn],'EXCLUDED_BOARD_PREFIX','EXCLUDED_ST_DELISTING_NAME'); f=fall[~(bp|bn)].copy(); f['turn_pct']=rank(f.turnover); f['liq_pct']=rank(f.intraday_amt); f['vol_good']=1-rank(f.vol); f['dd_good']=rank(f.drawdown)
variants={'1-5d':('r5',.30),'5-20d':('r20',.15),'20-60d':('r60',.05)}; out=[]
def ev(fid,val,pctv,thr,source,available,adjust='qfq',kind='MODEL_RESULT'):
 return {'feature_id':fid,'value':round(float(val),6),'cross_section_percentile':round(float(pctv),4),'threshold':thr,'source':source,'source_url':url,'available_time':available,'adjust':adjust,'lineage':f'{fid}|ticker|window|as_of','claim_type':kind}
for h,(rk,iw) in variants.items():
 trend=(rank(f[rk])+rank(f.ma20_dev)+rank(f.r20))/3
 volume=(rank(f.amt_strength)+rank(f.turnover))/2
 risk=(f.vol_good+f.dd_good+f.liq_pct)/3
 intr=(rank(f.intraday_ret)+rank(f.intraday_amt))/2
 score=(100*(.4*trend+.25*volume+.25*risk+iw*intr)/(0.9+iw)).clip(5,95)
 for n,(t,s) in enumerate(score.sort_values(ascending=False).items(),1):
  a=f.loc[t]; pos=[ev(rk,a[rk],rank(f[rk])[t],'>=0.60',src,hist),ev('ma20_dev',a.ma20_dev,rank(f.ma20_dev)[t],'>=0',src,hist),ev('intraday_return',a.intraday_ret,rank(f.intraday_ret)[t],'>=0','Tencent snapshot',a.available,'raw')]
  neg=[ev('realized_vol_20d',a.vol,rank(f.vol)[t],'<=pool p60',src,hist),ev('drawdown_60d',a.drawdown,rank(f.drawdown)[t],'>=-0.10',src,hist)]
  hard=[{'check':'history_250d','result':True,'evidence_value':True,'source':'collection universe','available_time':asof},{'check':'st_name_proxy','result':'PASS_PROXY_ONLY','evidence_value':False,'source':'Tencent snapshot','available_time':asof},{'check':'suspension','result':'NOT_FULLY_VERIFIED','evidence_value':None,'source':'missing exchange status','available_time':asof},{'check':'limit_t1_slippage','result':'NOT_EVALUATED','evidence_value':None,'source':'declared gap','available_time':asof}]
  out.append({'ticker':t,'name':a['name'],'horizon_variant':h,'rank':n,'uncalibrated_cross_sectional_rank_score':round(float(s),2),'rule_coverage_confidence':30,'confidence_semantics':'data/rule coverage only; not probability','positive_evidence':pos,'counter_evidence':neg,'hard_filter_evidence':hard,'risks':['行业/主题证券映射缺失，不能声明行业分散','公告、解禁、减持、监管、财务和经验证资金数据缺失','盘中数据不完整且可能在收盘前反转'],'invalidation_conditions':[{'feature':'intraday_return','condition':'falls below 0'},{'feature':'ma20_dev','condition':'next complete close below MA20'}],'data_as_of':asof,'daily_features_through':hist})
sets={h:{x['ticker'] for x in out if x['horizon_variant']==h} for h in variants}; overlap={f'{a}|{b}':len(sets[a]&sets[b]) for i,a in enumerate(sets) for b in list(sets)[i+1:]}
snap={'snapshot_id':'current-20260805-1314-research-v1','status':'RESEARCH_ONLY','report_as_of':asof,'universe_selection_as_of':'2026-08-05T13:17:25.732145+08:00','daily_features_through':hist,'current_snapshot_used_for_universe':True,'current_snapshot_used_for_features':True,'model_type':'horizon_variants_not_independent_models','score_semantics':'uncalibrated_cross_sectional_rank_score','confidence_semantics':'rule coverage confidence, not calibrated probability','universe':'120-stock intraday high-liquidity research pool; not all A-shares','industry_neutral_claim':False,'overlap':overlap,'candidates':out,'missing':['stable security-industry/theme mapping','complete announcements/unlocks/reductions/regulatory/financials','verified real-time northbound/institutional flows','full exchange tradability and slippage checks'],'disclaimer':'盘中高流动性研究池的未校准量价排序实验；仅供研究，不构成投资建议，不承诺或保证收益。','append_only':True}
canon=json.dumps(snap,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode(); snap['canonical_sha256']=hashlib.sha256(canon).hexdigest().upper(); (O/'working_unfiltered.json').write_text(json.dumps(snap,ensure_ascii=False,indent=2),encoding='utf-8')
def E(fid,v,p,op,th,ss,su,av,et,td,adj):
 ok={'>':v>th,'<':v<th}[op]; assert ok
 return {'feature_id':fid,'actual_value':round(float(v),6),'cross_section_percentile':round(float(p),4),'operator':op,'threshold':round(float(th),6),'assertion_result':bool(ok),'source':ss,'source_url':su,'event_time':et,'trade_data_through':td,'available_time':av,'ingest_time':av,'adjust':adj,'lineage':{'input':'ohlcv_qfq.parquet' if adj=='qfq' else 'intraday_features_research_pool.parquet','ticker':fid,'window':fid,'input_hash_required':True}}
clean=[]
for x in out:
 a=f.loc[x['ticker']]; rk=variants[x['horizon_variant']][0]; P=[]; N=[]
 checks=[(P,rk,a[rk],rank(f[rk])[x['ticker']],'>',0,src,url,hist,hist,hist,'qfq'),(P,'ma20_dev',a.ma20_dev,rank(f.ma20_dev)[x['ticker']],'>',0,src,url,hist,hist,hist,'qfq'),(P,'intraday_return',a.intraday_ret,rank(f.intraday_ret)[x['ticker']],'>',0,'Tencent snapshot','https://gu.qq.com/',a.available,a.available,hist,'raw'),(P,'intraday_amount_progress',a.intraday_amt,rank(f.intraday_amt)[x['ticker']],'>',1,'Tencent snapshot','https://gu.qq.com/',a.available,a.available,hist,'raw'),(N,'realized_vol_20d',a.vol,rank(f.vol)[x['ticker']],'>',f.vol.quantile(.6),src,url,hist,hist,hist,'qfq'),(N,'drawdown_60d',a.drawdown,rank(f.drawdown)[x['ticker']],'<',-.10,src,url,hist,hist,hist,'qfq'),(N,'turnover_5d',a.turnover,rank(f.turnover)[x['ticker']],'>',f.turnover.quantile(.85),src,url,hist,hist,hist,'raw'),(N,'intraday_negative',a.intraday_ret,rank(f.intraday_ret)[x['ticker']],'<',0,'Tencent snapshot','https://gu.qq.com/',a.available,a.available,hist,'raw'),(N,'below_ma20',a.ma20_dev,rank(f.ma20_dev)[x['ticker']],'<',0,src,url,hist,hist,hist,'qfq')]
 for dest,fid,v,p,op,th,ss,su,av,et,td,adj in checks:
  if (op=='>' and v>th) or (op=='<' and v<th): dest.append(E(fid,v,p,op,th,ss,su,av,et,td,adj))
 x['positive_evidence']=P; x['counter_evidence']=N; x['limitations']=['缺失行业/公告/资金仅降低覆盖置信度，不作为数值反证']; x['tradability_gate']='NOT_PASSED_RESEARCH_WATCH_ONLY'
 if pd.notna(a.intraday_ret) and pd.notna(a.intraday_amt) and len(P)>=2 and len(N)>=2: clean.append(x)
out=[]
for h in variants:
 z=sorted([x for x in clean if x['horizon_variant']==h],key=lambda y:y['uncalibrated_cross_sectional_rank_score'],reverse=True)[:20]
 for i,x in enumerate(z,1): x['rank']=i
 out+=z
sets={h:{x['ticker'] for x in out if x['horizon_variant']==h} for h in variants}; overlap={f'{a}|{b}':len(sets[a]&sets[b]) for i,a in enumerate(sets) for b in list(sets)[i+1:]}
hashes={'ohlcv_qfq.parquet':'DEE06A2E02307C349C101A4CF488FFF1D4563C3109565E13647D795A0C471789','ohlcv_raw.parquet':'70FC5FB681BAF26011ADEC813E1EDDA811A9D0F2D05A875D20AA3E5580D86A03','intraday_features_research_pool.parquet':'39B30E7279D4FF47CB74EE59F80AA8F6AA37573E14DC2C503E2BED4485F4358A','universe.parquet':'476ED0CC7B475FAD7314A0A9B7CD6F9834DC8017A2ED82DFCD058D5B478EDBEF'}
hist_av=str(q.available_time.iloc[0]); hist_ing=str(q.ingest_time.iloc[0])
for x in out:
 for e in x['positive_evidence']+x['counter_evidence']:
  win={'r5':5,'r20':20,'r60':60,'ma20_dev':20,'realized_vol_20d':20,'drawdown_60d':60,'turnover_5d':5}.get(e['feature_id'],0); tg=q[q.ticker==x['ticker']]
  phys={'r5':'close','r20':'close','r60':'close','ma20_dev':'close','realized_vol_20d':'close','drawdown_60d':'close','turnover_5d':'turnover_rate_pct','intraday_return':'intraday_return_vs_0804_close_pct','intraday_negative':'intraday_return_vs_0804_close_pct','intraday_amount_progress':'intraday_turnover_vs_20d_avg','below_ma20':'close'}[e['feature_id']]; inp='ohlcv_qfq.parquet' if e['feature_id']=='turnover_5d' else e['lineage']['input']; e['lineage']['input']=inp; start=str(tg.trade_date.iloc[-win-1].date()) if e['feature_id'] in ('r5','r20','r60') else (str(tg.trade_date.iloc[-win].date()) if win else e['event_time'])
  e['lineage']['ticker']=x['ticker']; e['lineage']['column']=phys; e['lineage']['window_start']=start; e['lineage']['window_end']='2026-08-04' if win else e['event_time']; e['lineage']['formula_version']='intraday-baseline-v4'; e['lineage']['input_sha256']=hashes[inp]; e['lineage'].pop('input_hash_required',None)
  if e['source']!='Tencent snapshot': e['source_available_time']=hist_av; e['available_time']=hist_av; e['ingest_time']=hist_ing
 for h in x['hard_filter_evidence']:
  fn='ohlcv_qfq.parquet' if h['check']=='history_250d' else ('universe.parquet' if h['check']=='st_name_proxy' else None); h.update({'source_url':'https://gu.qq.com/' if h['check']=='st_name_proxy' else ('https://quote.eastmoney.com/' if fn else None),'rule_version':'research-gate-v6','input_file':fn,'input_sha256':hashes[fn] if fn else None,'checked_at':asof,'status':h['result']});
  if h['check']=='history_250d': h.update({'ticker':x['ticker'],'physical_column':'trade_date','record_count':int(len(q[q.ticker==x['ticker']].tail(260))),'window_end':'2026-08-04'})
for x in out:
 for e in x['positive_evidence']+x['counter_evidence']:
  assert e['lineage']['ticker']==x['ticker'] and len(e['lineage']['input_sha256'])==64 and e['ingest_time']>=e['available_time'] and e['ingest_time']>=e['trade_data_through']
cnt={h:len(sets[h]) for h in sets}; v2={**snap,'snapshot_id':'current-20260805-1314-research-v6','supersedes_snapshot_id':'current-20260805-1314-research-v5','status':'MAIN_BOARD_RESEARCH_WATCH_ONLY_TRADABILITY_GATE_NOT_PASSED','universe':'filtered main-board research pool','universe_rule':'exclude 300/301/688/689 and ST/*ST/delisting-risk names before percentile calculation','filtered_universe_count':len(f),'horizon_counts':{h:{'requested':20,'eligible':cnt[h],'shortfall':20-cnt[h]} for h in cnt},'overlap':overlap,'candidates':out}; v2.pop('canonical_sha256',None)
cc=json.dumps(v2,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode(); v2['canonical_sha256']=hashlib.sha256(cc).hexdigest().upper(); (O/'research_snapshot_v6.json').write_text(json.dumps(v2,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps({'rows':len(out),'universe':len(f),'per_horizon':cnt,'hash':v2['canonical_sha256']}))
