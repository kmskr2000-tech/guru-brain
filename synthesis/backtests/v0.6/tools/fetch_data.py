"""백테스트 v0.6 원자료 수집. 결과는 레포 밖 PRIVATE/data 에 저장한다(결과 구간이 들어 있어 판단 에이전트가 읽으면 안 됨)."""
import json, os, re, sys, time, urllib.request, datetime as dt
from concurrent.futures import ThreadPoolExecutor
PRIVATE = sys.argv[1] if len(sys.argv) > 1 else "/home/claude/bt-v06-private"
D = os.path.join(PRIVATE, "data"); os.makedirs(D, exist_ok=True)
END = "20261204"
def get(u, tries=4):
    for k in range(tries):
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            return urllib.request.urlopen(req, timeout=30).read()
        except Exception as e:
            if k == tries - 1: raise
            time.sleep(1.5 * (k + 1))
def sise(sym):
    out = {}
    for y in range(2005, 2027, 2):
        a, b = f"{y}0101", min(f"{y+1}1231", END)
        t = get(f"https://api.finance.naver.com/siseJson.naver?symbol={sym}&requestType=1&startTime={a}&endTime={b}&timeframe=day").decode("utf-8", "replace")
        for m in re.finditer(r'\["(\d{8})",\s*([\d.]+),\s*([\d.]+),\s*([\d.]+),\s*([\d.]+)', t):
            out[m.group(1)] = float(m.group(5))
    return dict(sorted(out.items()))
def fred(sid):
    t = get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd=2005-01-01&coed=2026-12-04").decode()
    out = {}
    for line in t.splitlines()[1:]:
        d, v = line.split(",")[:2]
        try: out[d.replace("-", "")] = float(v)
        except ValueError: pass
    return out
def fx():
    out = {}; page = 1; size = None
    for s in (100, 60, 30, 20, 10):
        try:
            json.loads(get(f"https://api.stock.naver.com/marketindex/exchange/FX_USDKRW/prices?page=1&pageSize={s}", tries=1)); size = s; break
        except Exception: continue
    if not size: raise SystemExit("FX pageSize 실패")
    while True:
        d = json.loads(get(f"https://api.stock.naver.com/marketindex/exchange/FX_USDKRW/prices?page={page}&pageSize={size}"))
        if not d: break
        for r in d: out[r["localTradedAt"][:10].replace("-", "")] = float(r["closePrice"].replace(",", ""))
        if min(out) < "20050110" or len(d) < size: break
        page += 1
    return dict(sorted(out.items()))
def flow(d):
    try:
        j = json.loads(get(f"https://m.stock.naver.com/api/index/KOSPI/trend?bizdate={d}"))
        if j.get("bizdate") != d: return d, None
        f = lambda s: float(s.replace(",", "").replace("+", ""))
        return d, [f(j["foreignValue"]), f(j["institutionalValue"]), f(j["personalValue"])]
    except Exception as e:
        return d, None
def save(name, obj):
    json.dump(obj, open(os.path.join(D, name + ".json"), "w"))
    ks = sorted(obj); print(name, len(obj), ks[0] if ks else None, ks[-1] if ks else None, flush=True)
if __name__ == "__main__":
    kospi = sise("KOSPI"); save("KOSPI", kospi); save("KOSDAQ", sise("KOSDAQ"))
    save("KRW", fx())
    for sid in ["BAA10Y","AAA10Y","NFCI","VIXCLS","DGS10","DGS2","T10YIE","DFII10","DFF","DCOILWTICO","DTWEXBGS","NASDAQCOM","IR3TIB01KRM156N","IRLTLT01KRM156N","XTEXVA01KRM667S","DEXKOUS"]:
        save(sid, fred(sid))
    days = sorted(kospi)
    with ThreadPoolExecutor(12) as ex: res = list(ex.map(flow, days))
    miss = [d for d, v in res if v is None]
    if miss:
        time.sleep(3)
        with ThreadPoolExecutor(4) as ex: res2 = dict(ex.map(flow, miss))
        res = [(d, v if v is not None else res2.get(d)) for d, v in res]
    fl = {d: v for d, v in res if v is not None}
    save("FLOW", fl); print("flow missing", len(days) - len(fl))
