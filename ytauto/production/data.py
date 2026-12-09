"""Data layer: numbers in charts come from code (calculators) or official APIs, not from memory.

A scene can carry a `data` block that is resolved here before rendering, e.g.
  {"calc": "fv_series", "monthly": 200, "rate": 0.07, "start_age": 25, "end_age": 65, "name": "Start at 25"}
  {"fred": "CPIAUCSL", "start": "2000-01-01", "transform": "yoy", "freq": "a", "name": "Inflation"}
  {"worldbank": "NY.GDP.PCAP.CD", "country": "US", "start": 1990, "end": 2024}
Resolved values replace/extend the scene's `series`, `bars` or `value`.
"""
from __future__ import annotations

import math
from typing import Any

import requests

from .. import config, db

# ---------------- calculators ----------------


def fv_monthly(monthly: float, annual_rate: float, years: float) -> float:
    """Future value of a monthly contribution, compounded monthly (end-of-month deposits)."""
    r = (1 + annual_rate) ** (1 / 12) - 1
    n = int(round(years * 12))
    if r == 0:
        return monthly * n
    return monthly * ((1 + r) ** n - 1) / r


def fv_series(monthly: float, rate: float, start_age: int, end_age: int, from_age: int | None = None,
              initial: float = 0.0, stop_age: int | None = None) -> list[list[float]]:
    """Balance by age. Contributions from start_age until stop_age (exclusive), growth until end_age."""
    from_age = start_age if from_age is None else from_age
    out = []
    for age in range(from_age, end_age + 1):
        if age < start_age:
            out.append([age, 0.0])
            continue
        if stop_age is not None and age > stop_age:
            base = fv_monthly(monthly, rate, stop_age - start_age) + initial * (1 + rate) ** (stop_age - start_age)
            bal = base * (1 + rate) ** (age - stop_age)
        else:
            yrs = age - start_age
            bal = fv_monthly(monthly, rate, yrs) + initial * (1 + rate) ** yrs
        out.append([age, round(bal, 2)])
    return out


def monthly_needed(target: float, annual_rate: float, years: float) -> float:
    r = (1 + annual_rate) ** (1 / 12) - 1
    n = int(round(years * 12))
    return target * r / ((1 + r) ** n - 1) if r else target / n


def loan_payment(principal: float, annual_rate: float, years: float) -> float:
    r = annual_rate / 12
    n = int(round(years * 12))
    return principal * r / (1 - (1 + r) ** -n) if r else principal / n


def amortization(principal: float, annual_rate: float, years: float) -> dict:
    pmt = loan_payment(principal, annual_rate, years)
    total = pmt * years * 12
    return {"payment": pmt, "total_paid": total, "total_interest": total - principal}


def real_value(amount: float, inflation: float, years: float) -> float:
    return amount / (1 + inflation) ** years


def rule_of_72(rate_pct: float) -> float:
    return 72 / rate_pct


def fee_drag(monthly: float, rate: float, fee: float, years: int) -> dict:
    a = fv_monthly(monthly, rate, years)
    b = fv_monthly(monthly, rate - fee, years)
    return {"no_fee": a, "with_fee": b, "lost": a - b, "lost_pct": (a - b) / a * 100}


CALCS = {
    "fv_series": lambda p: fv_series(p["monthly"], p["rate"], p["start_age"], p["end_age"],
                                     p.get("from_age"), p.get("initial", 0.0), p.get("stop_age")),
    "fv": lambda p: fv_monthly(p["monthly"], p["rate"], p["years"]),
    "monthly_needed": lambda p: monthly_needed(p["target"], p["rate"], p["years"]),
    "loan_payment": lambda p: loan_payment(p["principal"], p["rate"], p["years"]),
    "real_value": lambda p: real_value(p["amount"], p["inflation"], p["years"]),
    "rule_of_72": lambda p: rule_of_72(p["rate_pct"]),
}

# ---------------- official data APIs ----------------


def fred(series_id: str, start: str = "1990-01-01", freq: str | None = None, transform: str | None = None):
    key = config.secret("FRED_API_KEY")
    if not key:
        raise RuntimeError("FRED_API_KEY missing")
    params = {"series_id": series_id, "api_key": key, "file_type": "json", "observation_start": start}
    if freq:
        params["frequency"] = freq
    if transform == "yoy":
        params["units"] = "pc1"
    r = requests.get("https://api.stlouisfed.org/fred/series/observations", params=params, timeout=60)
    r.raise_for_status()
    pts = []
    for o in r.json()["observations"]:
        if o["value"] in (".", ""):
            continue
        y = int(o["date"][:4]) + (int(o["date"][5:7]) - 1) / 12
        pts.append([round(y, 3), float(o["value"])])
    return pts


def worldbank(indicator: str, country: str = "US", start: int = 1990, end: int = 2025):
    url = f"https://api.worldbank.org/v2/country/{country}/indicator/{indicator}"
    r = requests.get(url, params={"format": "json", "date": f"{start}:{end}", "per_page": 500}, timeout=60)
    r.raise_for_status()
    js = r.json()
    rows = js[1] if len(js) > 1 and js[1] else []
    return sorted([[int(x["date"]), float(x["value"])] for x in rows if x["value"] is not None])


def resolve(scene: dict, video_id: str | None = None) -> dict:
    """Fill a scene's numbers from its `data` block(s). Returns the scene (mutated)."""
    blocks = scene.get("data")
    if not blocks:
        return scene
    if isinstance(blocks, dict):
        blocks = [blocks]
    series = []
    for b in blocks:
        try:
            if "calc" in b:
                val: Any = CALCS[b["calc"]](b)
            elif "fred" in b:
                val = fred(b["fred"], b.get("start", "1990-01-01"), b.get("freq"), b.get("transform"))
                _license(video_id, "data", f"FRED {b['fred']}", "https://fred.stlouisfed.org/series/" + b["fred"])
            elif "worldbank" in b:
                val = worldbank(b["worldbank"], b.get("country", "US"), b.get("start", 1990), b.get("end", 2025))
                _license(video_id, "data", f"World Bank {b['worldbank']}", "https://data.worldbank.org/indicator/" + b["worldbank"], "CC BY 4.0")
            else:
                continue
        except Exception as e:
            db.log("warn", "data", f"data block failed ({b}): {e}")
            continue
        if isinstance(val, list):
            series.append({"name": b.get("name", ""), "points": val, **({"color_hex": b["color_hex"]} if "color_hex" in b else {})})
        elif isinstance(val, (int, float)) and not math.isnan(val):
            if scene.get("type") == "big_number":
                scene["value"] = round(float(val), 2)
            elif scene.get("type") == "bar_compare":
                scene.setdefault("bars", []).append({"label": b.get("name", ""), "value": round(float(val), 2)})
    if series:
        scene["series"] = series
    return scene


def _license(video_id, kind, asset, url, lic="Public domain / terms of source"):
    try:
        db.ex("INSERT INTO licenses(video_id,asset_type,asset,source,license,url,ts) VALUES(?,?,?,?,?,?,?)",
              (video_id, kind, asset, asset.split()[0], lic, url, db.now()))
    except Exception:
        pass
