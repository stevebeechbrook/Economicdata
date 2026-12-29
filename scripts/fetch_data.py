"""Fetch UK and euro area indicators and write site/data/indicators.json.

Uses only the Python standard library. If a source fails, the last good data
for that series is kept and the problem is recorded in the output file.

  python scripts/fetch_data.py           fetch everything
  python scripts/fetch_data.py --check   exit with an error if the last fetch had problems
"""
import csv
import io
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "site" / "data" / "indicators.json"
START = "2000-01-01"
HEADERS = {
    # The Bank of England rejects requests that have no browser-style user agent.
    "User-Agent": "Mozilla/5.0 (compatible; uk-euro-economy/1.0)",
    "Accept": "*/*",
}
MONTHS = {m: i for i, m in enumerate(
    "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(), 1)}


def get(url, tries=3):
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8-sig")
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(3 * (attempt + 1))


def period_to_date(p):
    """'2024 JAN', '2024 Q1', '2024-01', '2024-Q1', '2024-01-31' -> ISO date."""
    p = p.strip().upper().replace(" ", "-")
    parts = p.split("-")
    if len(parts) == 3:
        return date.fromisoformat(p).isoformat()
    year, sub = int(parts[0]), parts[1]
    if sub.startswith("Q"):
        month = 3 * int(sub[1]) - 2
    else:
        month = MONTHS.get(sub) or int(sub)
    return date(year, month, 1).isoformat()


# ---------- parsers: raw text -> [[iso date, value], ...] ----------

def parse_ons(text, freq):
    rows = json.loads(text).get(freq) or []
    return [[period_to_date(r["date"]), float(r["value"])]
            for r in rows if r.get("value") not in (None, "")]


def parse_boe(text):
    if not text.lstrip().upper().startswith("DATE"):
        raise ValueError("Bank of England returned a web page instead of CSV")
    out = []
    for row in list(csv.reader(io.StringIO(text)))[1:]:
        if len(row) < 2:
            continue
        try:
            value = float(row[1])
        except ValueError:
            continue
        out.append([datetime.strptime(row[0].strip(), "%d %b %Y").date().isoformat(), value])
    return out


def parse_ecb(text):
    out = []
    for row in csv.DictReader(io.StringIO(text)):
        try:
            value = float(row["OBS_VALUE"])
        except (TypeError, ValueError):
            continue
        if math.isfinite(value):
            out.append([period_to_date(row["TIME_PERIOD"]), value])
    return out


def parse_eurostat(text):
    d = json.loads(text)
    for name, size in zip(d["id"], d["size"]):
        if name != "time" and size != 1:
            raise ValueError(f"Eurostat query is ambiguous: {name} has {size} values")
    values = d["value"]
    if isinstance(values, list):
        values = {str(i): v for i, v in enumerate(values)}
    index = d["dimension"]["time"]["category"]["index"]
    return [[period_to_date(p), float(values[str(i)])]
            for p, i in index.items() if values.get(str(i)) is not None]


# ---------- sources ----------

def ons(uri, freq):
    """Try the API first, then the same series on the ONS website."""
    def fetch():
        urls = ["https://api.beta.ons.gov.uk/v1/data?uri=" + uri,
                "https://www.ons.gov.uk" + uri + "/data"]
        error = None
        for url in urls:
            try:
                points = parse_ons(get(url), freq)
                if points:
                    return points
                error = ValueError("ONS returned no observations")
            except Exception as e:
                error = e
        raise error
    return fetch


def boe(code):
    def fetch():
        return parse_boe(get(
            "https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp"
            f"?csv.x=yes&Datefrom=01/Jan/2000&Dateto=now&SeriesCodes={code}"
            "&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N"))
    return fetch


def ecb(flow, key):
    def fetch():
        return parse_ecb(get(
            f"https://data-api.ecb.europa.eu/service/data/{flow}/{key}"
            f"?format=csvdata&startPeriod={START}"))
    return fetch


def eurostat(dataset, yoy=False, **filters):
    def fetch():
        q = urllib.parse.urlencode({"format": "JSON", "lang": "EN", **filters})
        points = parse_eurostat(get(
            "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
            f"{dataset}?{q}"))
        return annual_change(points) if yoy else points
    return fetch


def annual_change(points):
    """Monthly index -> percentage change on the same month a year earlier."""
    lookup = dict(points)
    out = []
    for d, v in points:
        before = lookup.get(f"{int(d[:4]) - 1}{d[4:]}")
        if before:
            out.append([d, round((v / before - 1) * 100, 1)])
    return out


# ---------- thinning, so the page stays small ----------

def weekly(points):
    """Last observation of each week."""
    weeks = {}
    for d, v in points:
        weeks[date.fromisoformat(d).isocalendar()[:2]] = [d, v]
    return list(weeks.values())


def changes(points):
    """Only the dates a rate changed, plus the latest date."""
    out = [p for i, p in enumerate(points) if i == 0 or p[1] != points[i - 1][1]]
    if out and out[-1][0] != points[-1][0]:
        out.append(points[-1])
    return out


# ---------- what to show ----------
# "fetch" is a list of options tried in order.
# "max_age" is how many days old the newest figure can be before it is flagged.

INDICATORS = [
    {
        "id": "inflation", "title": "Inflation", "unit": "%", "decimals": 1,
        "period": "month", "max_age": 120, "limits": (-10, 40),
        "description": "Consumer prices compared with a year earlier",
        "note": "UK figures are CPI and euro area figures are HICP. The methods are closely related, so the two are broadly comparable.",
        "series": [
            {"id": "uk", "label": "UK", "source": "Office for National Statistics",
             "source_url": "https://www.ons.gov.uk/economy/inflationandpriceindices/timeseries/d7g7/mm23",
             "fetch": [ons("/economy/inflationandpriceindices/timeseries/d7g7/mm23", "months")]},
            {"id": "ea", "label": "Euro area", "source": "Eurostat",
             "source_url": "https://ec.europa.eu/eurostat/databrowser/view/prc_hicp_minr/default/table",
             "fetch": [
                 eurostat("prc_hicp_minr", freq="M", unit="RCH_A", coicop18="TOTAL", geo="EA"),
                 eurostat("prc_hicp_minr", yoy=True, freq="M", unit="I25", coicop18="TOTAL", geo="EA"),
             ]},
        ],
    },
    {
        "id": "gdp", "title": "GDP growth", "unit": "%", "decimals": 1,
        "period": "quarter", "max_age": 300, "limits": (-40, 40),
        "description": "Size of the economy compared with the previous quarter, after inflation",
        "note": "Both are seasonally adjusted. Early estimates are often revised, and the two are released on different dates.",
        "series": [
            {"id": "uk", "label": "UK", "source": "Office for National Statistics",
             "source_url": "https://www.ons.gov.uk/economy/grossdomesticproductgdp/timeseries/ihyq/pn2",
             "fetch": [ons("/economy/grossdomesticproductgdp/timeseries/ihyq/pn2", "quarters"),
                       ons("/economy/grossdomesticproductgdp/timeseries/ihyq/qna", "quarters")]},
            {"id": "ea", "label": "Euro area", "source": "Eurostat",
             "source_url": "https://ec.europa.eu/eurostat/databrowser/view/namq_10_gdp/default/table",
             "fetch": [eurostat("namq_10_gdp", freq="Q", unit="CLV_PCH_PRE", s_adj="SCA",
                                na_item="B1GQ", geo=g) for g in ("EA21", "EA20", "EA")]},
        ],
    },
    {
        "id": "unemployment", "title": "Unemployment", "unit": "%", "decimals": 1,
        "period": "month", "max_age": 200, "limits": (0, 40),
        "description": "Share of the workforce without a job and looking for one",
        "note": "UK figures are three-month averages for ages 16 and over, dated by the middle month. Euro area figures are monthly for ages 15 to 74.",
        "series": [
            {"id": "uk", "label": "UK", "source": "Office for National Statistics",
             "source_url": "https://www.ons.gov.uk/employmentandlabourmarket/peoplenotinwork/unemployment/timeseries/mgsx/lms",
             "fetch": [ons("/employmentandlabourmarket/peoplenotinwork/unemployment/timeseries/mgsx/lms", "months")]},
            {"id": "ea", "label": "Euro area", "source": "Eurostat",
             "source_url": "https://ec.europa.eu/eurostat/databrowser/view/une_rt_m/default/table",
             "fetch": [eurostat("une_rt_m", freq="M", s_adj="SA", age="TOTAL",
                                unit="PC_ACT", sex="T", geo=g) for g in ("EA21", "EA20", "EA")]},
        ],
    },
    {
        "id": "policy-rate", "title": "Central bank rates", "unit": "%", "decimals": 2,
        "period": "day", "max_age": 30, "limits": (-5, 30), "step": True, "thin": changes,
        "description": "The main interest rate set by each central bank",
        "note": "Bank Rate for the UK and the ECB deposit facility rate for the euro area. The deposit rate is the one the ECB uses to steer its policy.",
        "series": [
            {"id": "uk", "label": "UK", "source": "Bank of England",
             "source_url": "https://www.bankofengland.co.uk/boeapps/database/Bank-Rate.asp",
             "fetch": [boe("IUDBEDR")]},
            {"id": "ea", "label": "Euro area", "source": "European Central Bank",
             "source_url": "https://data.ecb.europa.eu/data/datasets/FM/FM.D.U2.EUR.4F.KR.DFR.LEV",
             "fetch": [ecb("FM", "D.U2.EUR.4F.KR.DFR.LEV")]},
        ],
    },
    {
        "id": "bond-yield", "title": "10-year government bond yields", "unit": "%", "decimals": 2,
        "period": "day", "max_age": 30, "limits": (-5, 30), "thin": weekly,
        "description": "What investors earn for lending to governments for ten years",
        "note": "UK figures are the nominal par yield on gilts. Euro area figures are the spot yield on AAA-rated government bonds, so they exclude countries with higher borrowing costs.",
        "series": [
            {"id": "uk", "label": "UK", "source": "Bank of England",
             "source_url": "https://www.bankofengland.co.uk/statistics/yield-curves",
             "fetch": [boe("IUDMNPY")]},
            {"id": "ea", "label": "Euro area", "source": "European Central Bank",
             "source_url": "https://data.ecb.europa.eu/data/datasets/YC/YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y",
             "fetch": [ecb("YC", "B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y")]},
        ],
    },
    {
        "id": "eurgbp", "title": "Euro to pound", "unit": "£", "decimals": 3,
        "period": "day", "max_age": 21, "limits": (0.3, 2), "thin": weekly,
        "description": "How many pounds one euro buys",
        "note": "ECB reference rate, published on working days. It is for information and is not a rate you can trade at.",
        "series": [
            {"id": "fx", "label": "One euro in pounds", "source": "European Central Bank",
             "source_url": "https://data.ecb.europa.eu/data/datasets/EXR/EXR.D.GBP.EUR.SP00.A",
             "fetch": [ecb("EXR", "D.GBP.EUR.SP00.A")]},
        ],
    },
]


def clean(points, limits):
    points = sorted(p for p in points if p[0] >= START)
    if len(points) < 20:
        raise ValueError(f"only {len(points)} observations returned")
    low, high = limits
    bad = [p for p in points if not low <= p[1] <= high]
    if bad:
        raise ValueError(f"implausible value {bad[0][1]} on {bad[0][0]}")
    return points


def load_series(series, ind, today):
    """Return (points, problem). Prefers the first option with up-to-date figures."""
    best, error = None, None
    cutoff = (today - timedelta(days=ind["max_age"])).isoformat()
    for fetch in series["fetch"]:
        try:
            points = clean(fetch(), ind["limits"])
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
            continue
        if points[-1][0] >= cutoff:
            return points, None
        if best is None or points[-1][0] > best[-1][0]:
            best = points
    if best:
        return best, f"newest figure is dated {best[-1][0]}, which is older than expected"
    return None, error


def previous_series():
    if not OUT.exists():
        return {}
    data = json.loads(OUT.read_text("utf-8"))
    return {(i["id"], s["id"]): s for i in data["indicators"] for s in i["series"]}


def main():
    now = datetime.now(timezone.utc)
    old, result, problems, fetched = previous_series(), [], [], 0
    for ind in INDICATORS:
        out_series = []
        for s in ind["series"]:
            name = f"{ind['title']} / {s['label']}"
            points, problem = load_series(s, ind, now.date())
            before = old.get((ind["id"], s["id"]), {})
            if points:
                fetched += 1
                points = ind.get("thin", lambda p: p)(points)
                checked = now.isoformat(timespec="seconds")
            else:
                points, checked = before.get("points", []), before.get("fetched")
            if problem:
                problems.append(f"{name}: {problem}")
            print(("PROBLEM " if problem else "ok      ") + name,
                  problem or f"{len(points)} points, latest {points[-1]}")
            out_series.append({k: s[k] for k in ("id", "label", "source", "source_url")}
                              | {"fetched": checked, "points": points})
        result.append({k: ind[k] for k in ("id", "title", "unit", "decimals", "period",
                                           "description", "note")}
                      | {"step": ind.get("step", False), "series": out_series})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "updated": now.isoformat(timespec="seconds") if fetched else None,
        "problems": problems, "indicators": result,
    }, ensure_ascii=False, separators=(",", ":")), "utf-8")


def check():
    problems = json.loads(OUT.read_text("utf-8"))["problems"]
    for p in problems:
        print(f"::error::{p}")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    check() if "--check" in sys.argv else main()
