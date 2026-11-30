#!/usr/bin/env python3
"""Pull Spain-vs-world indicators from primary sources and write data.json.
Usage: python refresh.py            (refresh + log)
Needs only the Python 3.9+ standard library. Exits non-zero if any series fails,
so a failed run never overwrites a good data.json or updates 'refreshed_at'."""
import csv, io, json, sys, time, urllib.request, urllib.parse
from datetime import datetime, timezone

START = 2005
UA = {"User-Agent": "spain-dashboard/1.0"}

def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read().decode("utf-8")
        except Exception as e:
            if i == tries - 1: raise
            time.sleep(2 * (i + 1))

def ecb(flow, key):
    url = f"https://data-api.ecb.europa.eu/service/data/{flow}/{key}?format=csvdata&startPeriod={START}-01"
    rows = csv.DictReader(io.StringIO(get(url)))
    return [(r["TIME_PERIOD"], float(r["OBS_VALUE"])) for r in rows if r["OBS_VALUE"]], url

def fred(sid):
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={START}-01-01"
    rows = list(csv.reader(io.StringIO(get(url))))[1:]
    out = []
    for d, v in rows:
        if v in (".", ""): continue
        y, m = d[:4], int(d[5:7])
        out.append((d[:7] if sid != "GDPC1" else f"{y}-Q{(m-1)//3+1}", float(v)))
    return out, url

def yoy(s, lag):
    return [(s[i][0], round((s[i][1] / s[i - lag][1] - 1) * 100, 2)) for i in range(lag, len(s))]

def eurostat(ds, geo, **p):
    q = {"format": "JSON", "geo": geo, "sinceTimePeriod": f"{START}-01" if "q" not in ds else f"{START}-Q1", **p}
    url = f"https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{ds}?" + urllib.parse.urlencode(q)
    j = json.loads(get(url))
    idx = j["dimension"]["time"]["category"]["index"]
    out = [(t, j["value"][str(i)]) for t, i in sorted(idx.items(), key=lambda x: x[1]) if str(i) in j["value"]]
    return out, url

def wb(code, iso):
    url = f"https://api.worldbank.org/v2/country/{iso}/indicator/{code}?format=json&per_page=200&date={START}:{datetime.now().year}"
    data = json.loads(get(url))[1]
    return sorted((d["date"], d["value"]) for d in data if d["value"] is not None), url

def build():
    S, log = [], []
    def add(id, title, units, freq, source, how, series, urls, group, kind="line"):
        S.append(dict(id=id, title=title, units=units, frequency=freq, source=source, transform=how,
                      series={k: [[a, round(b, 4)] for a, b in v] for k, v in series.items()},
                      urls=urls, group=group, kind=kind,
                      latest={k: v[-1][0] for k, v in series.items() if v}))
    eur, u1 = ecb("EXR", "M.USD.EUR.SP00.A")
    add("fx", "Euro exchange rate vs US dollar", "US dollars per 1 euro (USD/EUR; base currency = EUR). Higher = stronger euro.",
        "Monthly average", "European Central Bank, Statistical Data Warehouse (EXR)",
        "Level as published; optional rebase to 100 at the start of the selected window (done in the browser).",
        {"EUR/USD": eur}, [u1], "markets")
    es, u2 = ecb("IRS", "M.ES.L.L40.CI.0.EUR.N.Z"); de, u3 = ecb("IRS", "M.DE.L.L40.CI.0.EUR.N.Z")
    us, u4 = fred("GS10")
    add("yield", "10-year government bond yields", "Percent per year", "Monthly average",
        "ECB (Spain, Germany; Maastricht-criterion yields); Board of Governors of the Federal Reserve via FRED (US, GS10)",
        "None.", {"Spain": es, "Germany": de, "United States": us}, [u2, u3, u4], "markets")
    hes, u5 = eurostat("prc_hicp_manr", "ES", coicop="CP00", unit="RCH_A")
    hde, u6 = eurostat("prc_hicp_manr", "DE", coicop="CP00", unit="RCH_A")
    hea, u7 = eurostat("prc_hicp_manr", "EA", coicop="CP00", unit="RCH_A")
    cpi, u8 = fred("CPIAUCSL")
    add("cpi", "Consumer price inflation", "Percent change on same month a year earlier", "Monthly",
        "Eurostat HICP (prc_hicp_manr); US BLS CPI-U (CPIAUCSL) via FRED",
        "US: 12-month growth computed from the seasonally adjusted index. EU series are published as annual rates. HICP and CPI-U are similar but not identical concepts.",
        {"Spain": hes, "Germany": hde, "Euro area": hea, "United States": yoy(cpi, 12)}, [u5, u6, u7, u8], "prices")
    kw = dict(s_adj="SA", age="TOTAL", unit="PC_ACT", sex="T")
    ues, u9 = eurostat("une_rt_m", "ES", **kw); ude, u10 = eurostat("une_rt_m", "DE", **kw)
    uea, u11 = eurostat("une_rt_m", "EA20", **kw); uus, u12 = fred("UNRATE")
    add("unemp", "Unemployment rate", "Percent of labour force, seasonally adjusted", "Monthly",
        "Eurostat (une_rt_m); US BLS (UNRATE) via FRED", "None.",
        {"Spain": ues, "Germany": ude, "Euro area": uea, "United States": uus}, [u9, u10, u11, u12], "prices")
    gk = dict(unit="CLV_PCH_SM", s_adj="SCA", na_item="B1GQ")
    ges, u13 = eurostat("namq_10_gdp", "ES", **gk); gde, u14 = eurostat("namq_10_gdp", "DE", **gk)
    gea, u15 = eurostat("namq_10_gdp", "EA20", **gk); gus, u16 = fred("GDPC1")
    add("gdp", "Real GDP growth", "Percent change on same quarter a year earlier, chained volumes", "Quarterly",
        "Eurostat (namq_10_gdp); US BEA (GDPC1) via FRED",
        "US: 4-quarter growth computed from the real GDP level. Quarters are labelled by calendar quarter.",
        {"Spain": ges, "Germany": gde, "Euro area": gea, "United States": yoy(gus, 4)}, [u13, u14, u15, u16], "growth")
    ca = {}; urls = []
    for name, iso in [("Spain", "ESP"), ("Germany", "DEU"), ("United States", "USA")]:
        ca[name], u = wb("BN.CAB.XOKA.GD.ZS", iso); urls.append(u)
    add("ca", "Current account balance", "Percent of GDP (positive = surplus)", "Annual",
        "World Bank WDI (BN.CAB.XOKA.GD.ZS), compiled from IMF Balance of Payments",
        "None. Annual data lag by about a year.", ca, urls, "growth")
    return S

def main():
    try:
        S = build()
    except Exception as e:
        print(f"[{datetime.now(timezone.utc).isoformat()}] REFRESH FAILED: {e!r}", file=sys.stderr); sys.exit(1)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open("data.json", "w") as f:
        json.dump(dict(refreshed_at=now, indicators=S), f)
    print(f"[{now}] REFRESH OK, {len(S)} indicators")
    for s in S:
        for k, v in s["series"].items():
            print(f"  {s['id']:6} {k:14} latest {v[-1][0]:8} = {v[-1][1]}")
        print(f"         verify at: {s['urls'][0]}")

if __name__ == "__main__":
    main()
