from __future__ import annotations

import json
import math
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, time as dtime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import akshare as ak
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "first_scoring" / "collection"
SH = ZoneInfo("Asia/Shanghai")
TARGET_SIZE = 120
PREFILTER_SIZE = 170
MIN_HISTORY_ROWS = 250
HISTORY_SOURCE = "AKShare stock_zh_a_hist (Eastmoney public market-data endpoint)"
SPOT_SOURCE = "AKShare stock_zh_a_spot_tx (Tencent public quote endpoint)"


def now_shanghai() -> datetime:
    return datetime.now(SH)


def write_json(path: Path, obj: object) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def scalar(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    return value


def get_calendar(now: datetime) -> tuple[pd.DatetimeIndex, date, bool]:
    cal = ak.tool_trade_date_hist_sina()
    dates = pd.DatetimeIndex(pd.to_datetime(cal["trade_date"])).sort_values()
    today = pd.Timestamp(now.date())
    is_trading_day = today in dates
    session_complete = is_trading_day and now.timetz().replace(tzinfo=None) >= dtime(15, 5)
    eligible = dates[dates <= today]
    if is_trading_day and not session_complete:
        eligible = eligible[eligible < today]
    if eligible.empty:
        raise RuntimeError("No completed trading day found")
    return dates, eligible[-1].date(), bool(is_trading_day and not session_complete)


def clean_spot(df: pd.DataFrame, ingest: str, partial_session: bool) -> pd.DataFrame:
    x = df.copy()
    x["ticker"] = x["code"].str[-6:]
    x["exchange"] = x["code"].str[:2].map({"sh": "SSE", "sz": "SZSE", "bj": "BSE"})
    numeric = ["zxj", "turnover", "volume", "zdf", "hsl", "pe_ttm", "zsz", "ltsz"]
    for col in numeric:
        if col in x:
            x[col] = pd.to_numeric(x[col], errors="coerce")
    x["snapshot_turnover_cny"] = x["turnover"] * 10000.0
    x["is_st"] = x["name"].str.upper().str.contains("ST", na=False)
    x["delisting_risk_name"] = x["name"].str.contains("退", na=False)
    x["is_suspended_proxy"] = x["zxj"].isna() | (x["zxj"] <= 0) | x["turnover"].isna() | (x["turnover"] <= 0)
    x["price_volume_anomaly"] = (x["zxj"] <= 0) | (x["snapshot_turnover_cny"] <= 0)
    x["source"] = SPOT_SOURCE
    x["source_url"] = "https://gu.qq.com/"
    x["ingest_time"] = ingest
    x["available_time"] = ingest
    x["snapshot_session_state"] = "INTRADAY_PARTIAL" if partial_session else "POST_CLOSE_OR_NONTRADING"
    return x


def fetch_history(ticker: str, start: str, end: str, adjust: str) -> tuple[str, str, pd.DataFrame | None, str | None]:
    label = "qfq" if adjust == "qfq" else "raw"
    last_error = None
    for attempt in range(3):
        try:
            df = ak.stock_zh_a_hist(symbol=ticker, period="daily", start_date=start, end_date=end, adjust=adjust)
            if df is None or df.empty:
                return ticker, label, None, "EMPTY_RESPONSE"
            return ticker, label, df, None
        except Exception as exc:  # upstream variability is recorded, not hidden
            last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(1.5 * (attempt + 1))
    return ticker, label, None, last_error


def normalize_history(df: pd.DataFrame, ticker: str, adjust: str, ingest: str, complete_day: date) -> pd.DataFrame:
    rename = {
        "日期": "trade_date", "股票代码": "ticker", "开盘": "open", "收盘": "close",
        "最高": "high", "最低": "low", "成交量": "volume_lots", "成交额": "turnover_cny",
        "振幅": "amplitude_pct", "涨跌幅": "return_pct", "涨跌额": "change", "换手率": "turnover_rate_pct"
    }
    x = df.rename(columns=rename).copy()
    x["trade_date"] = pd.to_datetime(x["trade_date"])
    x = x[x["trade_date"].dt.date <= complete_day].copy()
    x["ticker"] = ticker
    x["adjust"] = adjust
    x["source"] = HISTORY_SOURCE
    x["source_url"] = "https://quote.eastmoney.com/"
    x["available_time"] = ingest
    x["ingest_time"] = ingest
    return x.sort_values("trade_date")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    started = now_shanghai()
    ingest = started.isoformat()
    missing = []
    errors = []

    dates, complete_day, intraday = get_calendar(started)
    spot_raw = ak.stock_zh_a_spot_tx()
    spot = clean_spot(spot_raw, ingest, intraday)
    spot.to_parquet(OUT / "current_snapshot.parquet", index=False)

    eligible = spot[
        spot["exchange"].isin(["SSE", "SZSE"])
        & ~spot["is_st"] & ~spot["delisting_risk_name"]
        & ~spot["is_suspended_proxy"] & ~spot["price_volume_anomaly"]
    ].copy()
    eligible = eligible.sort_values("snapshot_turnover_cny", ascending=False).drop_duplicates("ticker")
    pre = eligible.head(PREFILTER_SIZE).copy()

    start_day = complete_day - timedelta(days=620)
    start_s, end_s = start_day.strftime("%Y%m%d"), complete_day.strftime("%Y%m%d")
    raw_frames: dict[str, pd.DataFrame] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(fetch_history, t, start_s, end_s, ""): t for t in pre["ticker"]}
        for fut in as_completed(futures):
            ticker, _, df, err = fut.result()
            if err:
                errors.append({"ticker": ticker, "dataset": "raw_history", "error": err})
            else:
                raw_frames[ticker] = normalize_history(df, ticker, "raw", ingest, complete_day)

    metrics = []
    for ticker, frame in raw_frames.items():
        recent = frame.tail(20)
        metrics.append({
            "ticker": ticker,
            "history_rows_raw": len(frame),
            "avg_turnover_20d_cny": scalar(recent["turnover_cny"].mean()) if len(recent) else None,
            "last_trade_date": scalar(frame["trade_date"].max()) if len(frame) else None,
            "listing_date_proxy": scalar(frame["trade_date"].min()) if len(frame) else None,
            "listed_60d_proxy_pass": len(frame) >= 60,
            "history_250d_pass": len(frame) >= MIN_HISTORY_ROWS,
        })
    metric_df = pd.DataFrame(metrics)
    universe = pre.merge(metric_df, on="ticker", how="left")
    universe["exclusion_reasons"] = universe.apply(
        lambda r: [reason for flag, reason in [
            (not bool(r.get("listed_60d_proxy_pass", False)), "LISTED_LT_60_OBS_OR_HISTORY_MISSING"),
            (not bool(r.get("history_250d_pass", False)), "HISTORY_LT_250"),
        ] if flag], axis=1
    )
    universe["eligible_for_research_pool"] = universe["exclusion_reasons"].map(len).eq(0)
    universe = universe.sort_values("avg_turnover_20d_cny", ascending=False, na_position="last")
    selected = universe[universe["eligible_for_research_pool"]].head(TARGET_SIZE).copy()
    selected["research_rank_liquidity"] = range(1, len(selected) + 1)
    selected["selection_basis"] = "Top 20-session average turnover among current high-turnover SSE/SZSE prefilter; ST/delisting/suspension/anomaly/history filters applied"

    qfq_frames: dict[str, pd.DataFrame] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(fetch_history, t, start_s, end_s, "qfq"): t for t in selected["ticker"]}
        for fut in as_completed(futures):
            ticker, _, df, err = fut.result()
            if err:
                errors.append({"ticker": ticker, "dataset": "qfq_history", "error": err})
            else:
                qfq_frames[ticker] = normalize_history(df, ticker, "qfq", ingest, complete_day)

    raw_selected = pd.concat([raw_frames[t] for t in selected["ticker"] if t in raw_frames], ignore_index=True)
    qfq_selected = pd.concat([qfq_frames[t] for t in selected["ticker"] if t in qfq_frames], ignore_index=True) if qfq_frames else pd.DataFrame()
    raw_selected.to_parquet(OUT / "ohlcv_raw.parquet", index=False)
    qfq_selected.to_parquet(OUT / "ohlcv_qfq.parquet", index=False)
    universe.to_parquet(OUT / "universe_screening.parquet", index=False)
    selected.to_parquet(OUT / "universe.parquet", index=False)
    selected_records = [{k: scalar(v) for k, v in rec.items()} for rec in selected.to_dict("records")]
    write_json(OUT / "universe.json", selected_records)

    missing.extend([
        {"dataset": "industry_classification", "status": "MISSING", "reason": "No stable security-to-industry mapping was obtained in this run; pool is liquidity-diverse but industry coverage is not guaranteed."},
        {"dataset": "company_announcements", "status": "MISSING", "reason": "Complete exchange/CNINFO announcement snapshot not collected in this run."},
        {"dataset": "margin_financing", "status": "MISSING", "reason": "Official complete balance/details not collected."},
        {"dataset": "stock_connect", "status": "MISSING", "reason": "No sufficiently defined and verified northbound proxy collected."},
        {"dataset": "dragon_tiger", "status": "MISSING", "reason": "Official daily list not collected."},
        {"dataset": "etf_shares", "status": "MISSING", "reason": "No licensed complete ETF creation/redemption dataset collected."},
        {"dataset": "limit_up_down", "status": "MISSING", "reason": "Complete official daily pool not collected."},
        {"dataset": "exact_listing_dates", "status": "PARTIAL", "reason": "60-day eligibility uses available daily-history observations as proxy; exact listing-date master was not collected."},
    ])
    write_json(OUT / "missingness.json", {"items": missing, "interface_errors": errors})

    manifest = {
        "run_id": "first_scoring_collection",
        "started_at": ingest,
        "completed_at": now_shanghai().isoformat(),
        "timezone": "Asia/Shanghai",
        "is_intraday_at_start": intraday,
        "last_complete_trade_date": complete_day.isoformat(),
        "current_snapshot_separate": True,
        "akshare_version": ak.__version__,
        "spot_rows": len(spot),
        "prefilter_rows": len(pre),
        "selected_rows": len(selected),
        "raw_ohlcv_rows": len(raw_selected),
        "qfq_ohlcv_rows": len(qfq_selected),
        "raw_tickers": raw_selected["ticker"].nunique(),
        "qfq_tickers": qfq_selected["ticker"].nunique() if len(qfq_selected) else 0,
        "selection_target": TARGET_SIZE,
        "adjustment_contract": {"raw": "不复权", "qfq": "前复权"},
        "sources": [SPOT_SOURCE, HISTORY_SOURCE, "AKShare tool_trade_date_hist_sina"],
        "quality_status": "COMPLETE_WITH_DECLARED_GAPS" if len(selected) >= 100 and qfq_selected["ticker"].nunique() >= 100 else "PARTIAL_COVERAGE",
        "no_account_data_accessed": True,
        "no_trading_action": True,
        "investment_disclaimer": "Research data only; no recommendation or return promise."
    }
    write_json(OUT / "manifest.json", manifest)

    top_lines = "\n".join(
        f"- {int(r.research_rank_liquidity)}. {r['name']} ({r.ticker})，20日均成交额 {r.avg_turnover_20d_cny/1e8:.2f} 亿元"
        for _, r in selected.head(20).iterrows()
    )
    report = f"""# 首轮A股研究评分数据采集报告

## 结果

采集启动时上海时间为 `{ingest}`，处于交易日盘中，因此完整历史日线严格截止 `{complete_day.isoformat()}`；当日盘中报价单独保存于 `current_snapshot.parquet`，未混入历史特征。

现货主数据共 {len(spot):,} 行，经交易所、ST/退市风险名称、停牌代理、价格与成交异常过滤后，以当前成交活跃度预筛 {len(pre)} 只，再按截至完整交易日的20日平均成交额排序并要求至少 {MIN_HISTORY_ROWS} 条日线，最终研究池 {len(selected)} 只。

已输出不复权日线 {len(raw_selected):,} 行（{raw_selected['ticker'].nunique()}只）和前复权日线 {len(qfq_selected):,} 行（{qfq_selected['ticker'].nunique() if len(qfq_selected) else 0}只）。来源、采集时间、可获得时间与复权口径均写入数据列。

## 流动性前20（仅研究池排序，不是荐股）

{top_lines}

## 事实、代理与缺失

- 事实：历史OHLCV来自AKShare的东方财富公开行情接口；当前快照来自腾讯公开行情接口；交易日来自新浪交易日历接口。
- 代理：上市满60日使用“可取得的日线观察数≥60”代理；停牌使用当前价格/成交是否有效代理。
- 模型结果：本采集任务不产生评分、预测或荐股。
- 缺失：行业映射、完整公告、两融、沪深股通代理、龙虎榜、ETF份额、涨跌停池未在本轮取得，详见 `missingness.json`。

## 风险提示

当前快照为盘中数据，不能与收盘数据等同。公开数据接口可能发生延迟、限流或口径变化；下游应使用交易所/授权数据二次核验。本文不构成投资建议，不承诺收益。
"""
    (OUT / "report.md").write_text(report, encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "fatal_error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
