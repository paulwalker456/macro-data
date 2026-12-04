#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fetch_macro.py — 抓取宏观板块数据并输出 macro.json

数据源（均为公开免登录接口）：
  1. 中债国债收益率曲线(到期) 10Y/30Y 日度序列   queryYz（一次调用拿全部历史，par=day）
  2. 750日移动平均国债即期曲线（上年末 vs 最新） bxjDownload（xlsx 明细）
  3. 上证指数/沪深300/中证500 本年日线收盘       东方财富 push2his

零第三方依赖（仅用标准库），Python 3.9+。
用法：python fetch_macro.py [输出路径，默认 macro.json]
"""

import datetime as dt
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import zipfile
import html as htmllib

CB_BASE = "https://yield.chinabond.com.cn/cbweb-mn"
CURVE_ID = "2c9081e50a2f9606010a3068cae70001"  # 中债国债收益率曲线(到期)
EM_KLINE = "https://push2his.eastmoney.com/api/qt/stock/kline/get"

HEADERS_CB = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "X-Requested-With": "XMLHttpRequest",
}
HEADERS_EM = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Referer": "https://quote.eastmoney.com/",
}

CST = dt.timezone(dt.timedelta(hours=8))
TODAY = dt.datetime.now(CST).date()


def http_get(url, headers, retries=3, timeout=30, binary=False, post=False):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, data=b"" if post else None, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            return data if binary else data.decode("utf-8", errors="ignore")
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"请求失败 {url}: {last}")


# ---------------------------------------------------------------- 1. 10Y/30Y 月末值
def fetch_yield_monthly(months=25):
    """queryYz 一次调用返回 10Y/30Y 日度序列（par=day，约 25 个月窗口）。"""
    start = (TODAY - dt.timedelta(days=int(months * 31 + 40))).isoformat()
    url = (
        f"{CB_BASE}/yc/queryYz?bjlx=no"
        f"&&dcq=10%2C10y%3B30%2C30y%3B"
        f"&&startTime={start}&&endTime={TODAY.isoformat()}"
        f"&&qxlx=0&&yqqxN=N&&yqqxK=K&&par=day"
        f"&&ycDefIds={CURVE_ID}&&locale=zh_CN"
    )
    raw = http_get(url, HEADERS_CB, post=True)
    data = json.loads(raw)
    if not isinstance(data, list) or len(data) < 2:
        raise RuntimeError("queryYz 返回为空")

    def series(name_key):
        for s in data:
            if name_key in s.get("ycDefName", ""):
                return [
                    (
                        dt.datetime.fromtimestamp(t / 1000, CST).date().isoformat(),
                        round(float(v), 4),
                    )
                    for t, v in s["seriesData"]
                ]
        raise RuntimeError(f"queryYz 缺少序列 {name_key}")

    s10 = series("(10y)")
    s30 = series("(30y)")
    # 两个序列日期一致（同一接口同一粒度）
    dates = [d for d, _ in s10]
    y10 = [v for _, v in s10]
    y30 = [v for _, v in s30]
    spread = [round(b - a, 4) for a, b in zip(y10, y30)]
    return {
        "curve": "中债国债收益率曲线(到期)",
        "note": "日度",
        "dates": dates,
        "y10": y10,
        "y30": y30,
        "spread": spread,
    }


# ---------------------------------------------------------------- 2. 750 日移动平均曲线
def _parse_750_xlsx(buf):
    """bxjDownload 的 xlsx：行 = [曲线名称, 标准期限(年), 平均值(%)]，取整数年 1..50。"""
    z = zipfile.ZipFile(io.BytesIO(buf))
    sheet = z.read("xl/worksheets/sheet1.xml").decode("utf-8", errors="ignore")
    rows = re.findall(r"<row[^>]*>(.*?)</row>", sheet, re.S)
    out = {}
    for r in rows:
        cells = []
        for c in re.findall(r"<c[^>]*>(.*?)</c>", r, re.S):
            m = re.search(r"<t[^>]*>(.*?)</t>|<v>([^<]*)</v>", c, re.S)
            cells.append(htmllib.unescape(m.group(1) or m.group(2)) if m else "")
        if len(cells) >= 3:
            try:
                tenor = float(cells[1])
                val = float(cells[2])
            except ValueError:
                continue
            if tenor == int(tenor) and 1 <= tenor <= 50:
                out[int(tenor)] = round(val, 4)
    return out


def fetch_750_on(date_str):
    url = f"{CB_BASE}/yc/bxjDownload?gzr={date_str}&csz=750&locale=zh_CN"
    buf = http_get(url, HEADERS_CB, binary=True, post=True)
    if not buf[:2] == b"PK":
        return None
    curve = _parse_750_xlsx(buf)
    return curve if len(curve) >= 45 else None


def _step_back(date_obj, max_days=12):
    """从 date_obj 往前找最近一个有 750 数据的工作日。"""
    for i in range(max_days):
        d = date_obj - dt.timedelta(days=i)
        if d.weekday() >= 5:
            continue
        curve = fetch_750_on(d.isoformat())
        if curve:
            return d.isoformat(), curve
        time.sleep(0.3)
    raise RuntimeError(f"750 曲线：{date_obj} 前 {max_days} 天内无数据")


def fetch_ma750():
    """上年末 vs 最新，各 1..50 年整数期限。"""
    latest_date, latest = _step_back(TODAY)
    prev_year_end = dt.date(TODAY.year - 1, 12, 31)
    base_date, base = _step_back(prev_year_end)
    tenors = list(range(1, 51))
    return {
        "tenors": tenors,
        "base_date": base_date,
        "base": [base[t] for t in tenors],
        "latest_date": latest_date,
        "latest": [latest[t] for t in tenors],
    }


# ---------------------------------------------------------------- 3. 股指日线
def http_curl(url, headers, retries=3, timeout=30):
    """东财 WAF 拦截 Python TLS 指纹，改用系统 curl（本机与 GitHub Runner 均自带）。"""
    last = None
    for i in range(retries):
        try:
            cmd = ["curl", "-s", "-m", str(timeout)]
            for k, v in headers.items():
                cmd += ["-H", f"{k}: {v}"]
            cmd.append(url)
            out = subprocess.run(cmd, capture_output=True, timeout=timeout + 10)
            text = out.stdout.decode("utf-8", errors="ignore")
            if out.returncode == 0 and text:
                return text
            last = f"rc={out.returncode} len={len(text)}"
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"curl 请求失败 {url}: {last}")


def fetch_index(secid, name):
    beg = f"{TODAY.year}0101"
    url = (
        f"{EM_KLINE}?secid={secid}&fields1=f1,f2,f3&fields2=f51,f53"
        f"&klt=101&fqt=0&beg={beg}&end=20500101"
    )
    raw = http_curl(url, HEADERS_EM)
    data = json.loads(raw).get("data") or {}
    klines = data.get("klines") or []
    dates, closes = [], []
    for line in klines:
        d, c = line.split(",")[:2]
        dates.append(d)
        closes.append(round(float(c), 2))
    # 盘中（15:15 前）运行时丢弃当日 bar：东财日 K 的当日"收盘"是盘中动态价，收盘后才落定
    now = dt.datetime.now(CST)
    if now.time() < dt.time(15, 15) and dates and dates[-1] == now.date().isoformat():
        dates.pop()
        closes.pop()
    if not dates:
        raise RuntimeError(f"指数 {name} 无数据")
    return {"name": name, "dates": dates, "close": closes}


# ---------------------------------------------------------------- main
def main():
    out_path = sys.argv[1] if len(sys.argv) > 1 else "macro.json"
    # 已有 macro.json 作为兜底：任一板块失败时保留旧数据，避免看板空窗
    prev = {}
    if os.path.exists(out_path):
        try:
            with open(out_path, encoding="utf-8") as f:
                prev = json.load(f)
        except Exception:  # noqa: BLE001
            prev = {}

    failures = []

    print(f"[1/3] 中债 10Y/30Y 日度收益率 ...")
    try:
        y = fetch_yield_monthly()
        print(f"      {len(y['dates'])} 个点，最新 {y['dates'][-1]}: 10Y={y['y10'][-1]}% 30Y={y['y30'][-1]}%")
    except Exception as e:  # noqa: BLE001
        y = prev.get("yield")
        failures.append(f"yield: {e}")
        print(f"      !! 失败，沿用旧数据：{e}")

    print(f"[2/3] 750 日移动平均即期曲线（上年末 vs 最新） ...")
    try:
        m = fetch_ma750()
        print(f"      基期 {m['base_date']} 10Y={m['base'][9]}% ｜ 最新 {m['latest_date']} 10Y={m['latest'][9]}%")
    except Exception as e:  # noqa: BLE001
        m = prev.get("ma750")
        failures.append(f"ma750: {e}")
        print(f"      !! 失败，沿用旧数据：{e}")

    print(f"[3/3] 股指日线（{TODAY.year} 年初至今） ...")
    idx = {}
    for secid, key, name in [
        ("1.000001", "sh000001", "上证指数"),
        ("1.000300", "sh000300", "沪深300"),
        ("1.000905", "sh000905", "中证500"),
    ]:
        try:
            idx[key] = fetch_index(secid, name)
            print(f"      {name}: {len(idx[key]['dates'])} 个交易日，最新 {idx[key]['dates'][-1]} 收 {idx[key]['close'][-1]}")
        except Exception as e:  # noqa: BLE001
            old = (prev.get("indices") or {}).get(key)
            if old:
                idx[key] = old
            failures.append(f"{key}: {e}")
            print(f"      !! {name} 失败，沿用旧数据：{e}")
        time.sleep(0.3)

    if y is None and m is None and not idx:
        raise SystemExit("全部数据源失败且无历史数据可兜底，保留原文件不动")

    doc = {
        "meta": {
            "updated": dt.datetime.now(CST).isoformat(timespec="seconds"),
            "sources": "yield.chinabond.com.cn / push2his.eastmoney.com",
        },
        "yield": y,
        "ma750": m,
        "indices": idx,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    print(f"已写出 {out_path}")
    if failures:
        print(f"警告：{len(failures)} 个板块本次沿用旧数据（详见上）")
    # 不以非零码退出：部分失败属正常波动，commit 由工作流判断文件是否变化


if __name__ == "__main__":
    main()
