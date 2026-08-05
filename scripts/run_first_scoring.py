import json, hashlib, math, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'.deps'))
import numpy as np, pandas as pd

ROOT=Path(__file__).parents[1]; src=ROOT/'runs/first_scoring/collection'; out=ROOT/'runs/first_scoring/analysis'; out.mkdir(parents=True,exist_ok=True)
q=pd.read_parquet(src/'ohlcv_qfq.parquet'); r=pd.read_parquet(src/'ohlcv_raw.parquet'); u=pd.read_parquet(src/'universe.parquet')
q['trade_date']=pd.to_datetime(q.trade_date); r['trade_date']=pd.to_datetime(r.trade_date)
q=q[q.trade_date<=pd.Timestamp('2026-08-04')].sort_values(['ticker','trade_date']); r=r[r.trade_date<=pd.Timestamp('2026-08-04')].sort_values(['ticker','trade_date'])
assert q.trade_date.max()==pd.Timestamp('2026-08-04') and q.duplicated(['ticker','trade_date']).sum()==0
names=dict(zip(u.ticker.astype(str).str.zfill(6),u.name)); ex=dict(zip(u.ticker.astype(str).str.zfill(6),u.exchange))
rows=[]
for t,g in q.groupby('ticker'):
 g=g.tail(260).copy(); rr=r[r.ticker==t].tail(260); c=g.close.astype(float); hi=g.high.astype(float); lo=g.low.astype(float); amt=rr.turnover_cny.astype(float); tr=g.turnover_rate_pct.astype(float)
 if len(g)<250: continue
 ret=lambda n: float(c.iloc[-1]/c.iloc[-1-n]-1)
 peak=c.cummax(); dd=float((c/peak-1).tail(60).min()); rv=float(c.pct_change().tail(20).std()*math.sqrt(252)); atr=float(((hi-lo)/c.shift()).tail(14).mean())
 rows.append(dict(ticker=str(t).zfill(6),r1=ret(1),r5=ret(5),r10=ret(10),r20=ret(20),r60=ret(60),ma5=float(c.tail(5).mean()),ma20=float(c.tail(20).mean()),ma60=float(c.tail(60).mean()),close=float(c.iloc[-1]),amt_strength=float(amt.tail(5).mean()/amt.tail(20).mean()),turnover=float(tr.tail(5).mean()),dd60=dd,rv20=rv,atr14=atr,avg_amt20=float(amt.tail(20).mean())))
f=pd.DataFrame(rows).set_index('ticker')
def pct(s,high=True):
 x=s.rank(pct=True,method='average'); return x if high else 1-x
f['liq_pct']=pct(f.avg_amt20); f['turn_pct']=pct(f.turnover); f['vol_pct']=pct(f.rv20); f['crowd_penalty']=np.where((f.turn_pct>.85)&(f.r5>0.12),15,0)
hdefs={'1-5d':['r1','r5','r10'],'5-20d':['r5','r10','r20'],'20-60d':['r10','r20','r60']}; candidates=[]; bearish=[]
for h,cols in hdefs.items():
 trend=(pct(f[cols[0]])+pct(f[cols[1]])+pct(f[cols[2]])+pct((f.close/f.ma20-1))+pct((f.ma20/f.ma60-1)))/5*30
 volume=(pct(f.amt_strength)+pct(f.turnover)+pct(f.r5*f.amt_strength))/3*25
 risk=(pct(f.rv20,False)+pct(f.dd60)+pct(f.atr14,False)+f.liq_pct)/4*20-f.crowd_penalty
 score=((trend+volume+risk)/75*100).clip(5,95)
 conf=(55-25-10*f.crowd_penalty.gt(0)-5*(f.turn_pct>.85)).clip(15,55)
 order=score.sort_values(ascending=False)
 for rank,(t,s) in enumerate(order.items(),1):
  positives=[]; counters=[]
  if f.loc[t,cols[1]]>0: positives.append(f"{cols[1]}收益为正，截面分位支持趋势")
  if f.loc[t,'amt_strength']>1: positives.append("近5日成交额高于20日均值，量能较强")
  if f.loc[t,'close']>f.loc[t,'ma20']: positives.append("收盘价位于20日均线上方")
  if f.loc[t,'rv20']>f.rv20.median(): counters.append("20日实现波动高于研究池中位数")
  if f.loc[t,'dd60']<-0.1: counters.append("近60日历史回撤超过10%")
  if f.loc[t,'turn_pct']>.85: counters.append("换手处于研究池高分位，存在拥挤风险")
  counters += ["行业映射缺失，无法控制行业集中与行业相对强弱","资金和事件数据缺失，评分未包含这些维度"]
  item={'ticker':t,'name':names.get(t),'exchange':ex.get(t),'horizon':h,'direction_score':round(float(s),2),'confidence':int(conf.loc[t]),'benchmark':'120只高流动性研究池截面','rank':rank,'positive_evidence':positives[:4],'counter_evidence':counters[:4],'risks':['高流动性预筛可能造成科技/高换手集中偏差','公开接口口径与复权因子需授权数据复核'],'invalidation_conditions':['收盘跌破20日均线且成交额强度低于1','方向分跌破50或硬过滤状态改变'],'data_cutoff':'2026-08-04T15:00:00+08:00','claim_type':'MODEL_RESULT','missing_dimensions':['industry_market','funds_events']}
  if rank<=20: candidates.append(item)
  if 40<=s<50: bearish.append(item)
snap={'snapshot_id':'first-scoring-research-v1','status':'RESEARCH_ONLY','cutoff':'2026-08-04T15:00:00+08:00','current_snapshot_used':False,'universe_count':len(f),'method':{'weights_observed':{'trend_pattern':30,'price_volume':25,'risk_quality':20},'missing_weights':{'industry_market':15,'funds_events':10},'renormalization':'observed 75 points rescaled to 100','score_neutral':50,'confidence_penalty':25},'candidate_count':len(candidates),'shortfall':len(candidates)<60,'candidates':candidates,'bearish_watch_40_49':bearish,'disclaimer':'Research only; not investment advice and no return is promised.','append_only':True}
raw=json.dumps(snap,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode(); snap['canonical_sha256']=hashlib.sha256(raw).hexdigest().upper()
(out/'research_snapshot.json').write_text(json.dumps(snap,ensure_ascii=False,indent=2),encoding='utf-8')
pd.DataFrame(candidates).to_json(out/'candidates.jsonl',orient='records',lines=True,force_ascii=False)
print(json.dumps({'universe':len(f),'candidates':len(candidates),'bearish_watch':len(bearish),'sha256':snap['canonical_sha256']}))
