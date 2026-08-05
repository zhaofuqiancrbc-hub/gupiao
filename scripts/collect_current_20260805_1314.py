from __future__ import annotations

import json
import shutil
from datetime import datetime, time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

import akshare as ak
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "current_2026-08-05_1314" / "collection"
BASE = ROOT / "runs" / "first_scoring" / "collection"
SH = ZoneInfo("Asia/Shanghai")


def dump(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def numeric(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    for c in cols:
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    start = datetime.now(SH)
    ingest = start.isoformat()
    errors = []

    spot = ak.stock_zh_a_spot_tx()
    spot = numeric(spot, ["zxj", "turnover", "volume", "zdf", "zd", "zf", "hsl", "zsz", "ltsz", "zljlr", "zllr", "zllc"])
    spot["ticker"] = spot["code"].str[-6:]
    spot["exchange"] = spot["code"].str[:2].map({"sh": "SSE", "sz": "SZSE", "bj": "BSE"})
    spot["turnover_cny"] = spot["turnover"] * 10000.0
    spot["as_of_time"] = ingest
    spot["ingest_time"] = ingest
    spot["session_state"] = "INTRADAY_PARTIAL"
    spot["source"] = "AKShare stock_zh_a_spot_tx / Tencent public quote endpoint"
    spot["source_url"] = "https://gu.qq.com/"
    spot.to_parquet(OUT / "market_snapshot.parquet", index=False)

    idx = ak.stock_zh_index_spot_sina()
    idx["as_of_time"] = ingest
    idx["ingest_time"] = ingest
    idx["session_state"] = "INTRADAY_PARTIAL"
    idx["source"] = "AKShare stock_zh_index_spot_sina / Sina public quote endpoint"
    idx["source_url"] = "https://finance.sina.com.cn/stock/"
    idx.to_parquet(OUT / "index_snapshot.parquet", index=False)

    industry = ak.stock_board_industry_name_em()
    concept = ak.stock_board_concept_name_em()
    for frame, kind in [(industry, "INDUSTRY_VENDOR_CLASSIFICATION"), (concept, "CONCEPT_VENDOR_CLASSIFICATION")]:
        frame["as_of_time"] = ingest
        frame["ingest_time"] = ingest
        frame["session_state"] = "INTRADAY_PARTIAL"
        frame["classification_kind"] = kind
        frame["source"] = "AKShare Eastmoney board snapshot"
        frame["source_url"] = "https://quote.eastmoney.com/center/boardlist.html"
    industry.to_parquet(OUT / "industry_strength.parquet", index=False)
    concept.to_parquet(OUT / "concept_strength.parquet", index=False)

    for name, func in [("limit_up_pool", ak.stock_zt_pool_em), ("limit_down_pool", ak.stock_zt_pool_dtgc_em), ("suspension", ak.stock_tfp_em)]:
        try:
            frame = func(date="20260805")
            frame["as_of_time"] = ingest
            frame["ingest_time"] = ingest
            frame["session_state"] = "INTRADAY_PARTIAL"
            frame["source"] = f"AKShare {func.__name__} / Eastmoney vendor pool"
            frame["source_url"] = "https://quote.eastmoney.com/"
            frame.to_parquet(OUT / f"{name}.parquet", index=False)
        except Exception as exc:
            errors.append({"dataset": name, "error": f"{type(exc).__name__}: {exc}"})

    tradable = spot[(spot["zxj"] > 0) & (spot["turnover_cny"] > 0)].copy()
    breadth = {
        "advancers": int((tradable["zdf"] > 0).sum()),
        "decliners": int((tradable["zdf"] < 0).sum()),
        "unchanged": int((tradable["zdf"] == 0).sum()),
        "up_ge_5pct": int((tradable["zdf"] >= 5).sum()),
        "down_le_minus5pct": int((tradable["zdf"] <= -5).sum()),
        "up_ge_9_8pct_proxy": int((tradable["zdf"] >= 9.8).sum()),
        "down_le_minus9_8pct_proxy": int((tradable["zdf"] <= -9.8).sum()),
        "total_stock_turnover_cny": float(tradable["turnover_cny"].sum()),
        "tradable_rows": len(tradable),
        "as_of_time": complete.isoformat(),
        "collection_window_start": ingest,
        "status": "INTRADAY_PARTIAL",
        "note": "9.8% thresholds are breadth proxies, not official limit-up/down counts; board-specific price limits differ."
    }
    dump(OUT / "market_breadth.json", breadth)

    movers = tradable.sort_values("zdf", ascending=False)
    movers.head(100).to_parquet(OUT / "top_gainers.parquet", index=False)
    movers.tail(100).sort_values("zdf").to_parquet(OUT / "top_decliners.parquet", index=False)
    tradable.sort_values("turnover_cny", ascending=False).head(200).to_parquet(OUT / "top_turnover.parquet", index=False)

    # Reuse the already frozen full-day history whose manifest proves an 8/4 cutoff.
    for filename in ["ohlcv_raw.parquet", "ohlcv_qfq.parquet", "universe.parquet"]:
        shutil.copy2(BASE / filename, OUT / filename)
    hist = pd.read_parquet(OUT / "ohlcv_raw.parquet")
    uni = pd.read_parquet(OUT / "universe.parquet")
    last = hist.sort_values("trade_date").groupby("ticker").tail(1)[["ticker", "close", "turnover_cny", "trade_date"]]
    avg20 = hist.sort_values("trade_date").groupby("ticker").tail(20).groupby("ticker")["turnover_cny"].mean().rename("avg_turnover_20d_cny")
    features = uni[["ticker", "name"]].merge(last, on="ticker", how="left").merge(avg20, on="ticker", how="left")
    features = features.merge(spot[["ticker", "zxj", "zdf", "turnover_cny", "hsl", "zljlr"]], on="ticker", how="left", suffixes=("_prev", "_intraday"))
    features["intraday_return_vs_0804_close_pct"] = (features["zxj"] / features["close"] - 1) * 100
    features["intraday_turnover_vs_20d_avg"] = features["turnover_cny_intraday"] / features["avg_turnover_20d_cny"]
    features["as_of_time"] = ingest
    features["history_cutoff"] = "2026-08-04"
    features["session_state"] = "INTRADAY_PARTIAL"
    features["vendor_main_force_proxy_note"] = "zljlr is a vendor-defined main-fund-flow proxy, not verified institutional trading."
    features.to_parquet(OUT / "intraday_features_research_pool.parquet", index=False)

    key_codes = ["sh000001", "sz399001", "sz399006", "sh000688", "sh000300"]
    key_idx = idx[idx["代码"].isin(key_codes)].copy()
    key_idx.to_json(OUT / "key_indices.json", orient="records", force_ascii=False, indent=2)

    missing = [
        {"dataset": "official_exchange_announcement_increment", "status": "MISSING", "reason": "No complete official announcement feed snapshot was obtained before the frozen as-of time; later search results are prohibited."},
        {"dataset": "official_news_increment", "status": "MISSING", "reason": "Web search did not return a reliably timestamped material market-moving official item before the as-of time."},
        {"dataset": "true_institutional_funds", "status": "NOT_OBSERVABLE", "reason": "Vendor main-fund-flow fields are order-size proxies and are not identified institutional transactions."},
        {"dataset": "northbound_intraday", "status": "MISSING", "reason": "No verified real-time northbound aggregate collected."},
        {"dataset": "full_market_ohlcv", "status": "PARTIAL", "reason": "Full-day OHLCV covers the frozen 120-stock research pool; current snapshot covers the broad market."},
    ]
    dump(OUT / "missingness.json", {"items": missing, "interface_errors": errors})

    complete = datetime.now(SH)
    manifest = {
        "run_id": "current_2026-08-05_1314",
        "report_type": "12:58午后策略报告补生成",
        "as_of_time": ingest,
        "completed_at": complete.isoformat(),
        "timezone": "Asia/Shanghai",
        "information_cutoff": complete.isoformat(),
        "session_state": "INTRADAY_PARTIAL",
        "latest_complete_daily_date": "2026-08-04",
        "market_snapshot_rows": len(spot),
        "index_snapshot_rows": len(idx),
        "industry_rows": len(industry),
        "concept_rows": len(concept),
        "research_pool_intraday_feature_rows": len(features),
        "breadth": breadth,
        "sources": [
            "Tencent public stock quote via AKShare",
            "Sina public index quote via AKShare",
            "Eastmoney board/limit/suspension vendor endpoints via AKShare",
            "Frozen Eastmoney historical OHLCV collected previously with 2026-08-04 cutoff"
        ],
        "quality_status": "COMPLETE_WITH_DECLARED_GAPS",
        "prohibitions": ["No information after as_of_time", "No account/position/password access", "No trading", "Vendor main-fund proxy is not true institutional flow"],
        "investment_disclaimer": "Research data only; not investment advice; no return promise."
    }
    dump(OUT / "manifest.json", manifest)

    inds = industry.sort_values("涨跌幅", ascending=False)
    cons = concept.sort_values("涨跌幅", ascending=False)
    idx_lines = "\n".join(f"- {r['名称']}：{r['最新价']:.2f}，{r['涨跌幅']:+.2f}%，成交额 {r['成交额']/1e8:.2f} 亿元" for _, r in key_idx.iterrows())
    ind_up = "、".join(f"{r['板块名称']}({r['涨跌幅']:+.2f}%)" for _, r in inds.head(8).iterrows())
    ind_dn = "、".join(f"{r['板块名称']}({r['涨跌幅']:+.2f}%)" for _, r in inds.tail(8).sort_values("涨跌幅").iterrows())
    con_up = "、".join(f"{r['板块名称']}({r['涨跌幅']:+.2f}%)" for _, r in cons.head(8).iterrows())
    report = f"""# 2026-08-05 午后A股策略数据报告（补生成）

## 截止声明

本报告信息截止时间为 **{complete.isoformat()}**，采集窗口起点为 **{ingest}**。只使用采集结束时点及此前已取得的信息；各数据行的 `as_of_time` 记录批次启动时点，8月5日数据均为盘中不完整快照，完整日线只截止2026-08-04。

## 市场事实

{idx_lines}

全市场有效报价 {breadth['tradable_rows']:,} 只，上涨 {breadth['advancers']:,}、下跌 {breadth['decliners']:,}、平盘 {breadth['unchanged']:,}；上涨不少于5%的股票 {breadth['up_ge_5pct']:,} 只，下跌不超过-5%的股票 {breadth['down_le_minus5pct']:,} 只。股票盘中成交额合计约 {breadth['total_stock_turnover_cny']/1e8:,.2f} 亿元。该成交额为腾讯个股快照汇总，与交易所最终收盘口径可能不同。

## 行业与概念（行情商分类）

行业涨幅靠前：{ind_up}。

行业跌幅靠前：{ind_dn}。

概念涨幅靠前：{con_up}。

上述行业/概念为东方财富供应商分类及盘中快照，不等同于交易所官方行业分类。

## 量价与资金代理

`intraday_features_research_pool.parquet` 对冻结研究池逐股提供8月4日收盘、20日平均成交额、8月5日盘中涨幅及盘中成交额比例。`zljlr` 仅保留为行情商定义的“主力净流入”代理；它基于订单大小等供应商规则，**不代表可识别的机构真实买卖**，不得作为机构资金事实。

## 初步策略映射（推断，不是事实）

市场宽度与核心指数若同步为正，说明午后风险偏好较强；但盘中成交尚未结束，强势行业集中度和冲高回落风险需以收盘验证。行业/概念涨幅只能用于当时强弱描述，不构成持续性判断或证券推荐。

## 风险与缺失

本次未取得截止时点前完整、可复现的交易所公告增量和官方新闻增量；未取得可验证的实时北向资金；完整历史OHLCV限于既有120只研究池。所有缺口见 `missingness.json`。本报告不构成投资建议，不承诺收益。
"""
    (OUT / "report.md").write_text(report, encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
