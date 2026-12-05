"""백테스트 v0.6 — 사례 추첨, 입력 패킷, 정답 키 생성.

사용: python3 build_cases.py <PRIVATE_DIR> <BACKTEST_DIR>
- 패킷(날짜 가림, 판단 시점까지의 숫자만)은 BACKTEST_DIR/packets 에 쓴다.
- 정답 키·실제 날짜 매핑·결과는 PRIVATE_DIR 에만 쓴다(레포 밖). 레포에는 키 해시만 남긴다.
모든 선택(추첨·묶음)은 고정 시드로 재현된다. 사람이 사례를 고르지 않는다.
"""
import bisect, csv, hashlib, json, math, os, random, statistics, sys

PRIV, BT = sys.argv[1], sys.argv[2]
D = os.path.join(PRIV, "data")
SEED, H, LOOK = 20261205, 40, 250
N_RANDOM = 24
FORCED_OLD = ["20080916", "20200319", "20221005", "20210615", "20131015", "20171016", "20181120", "20160627"]
FORCED_POST_FIXED = ["20260715"]
FORCED_POST_MONTHS = ["202608", "202609", "202610"]  # 각 달 첫 거래일
FRAME_START, FRAME_END = "200702", "202606"

def jload(n): return json.load(open(os.path.join(D, n + ".json")))
def cload(n):
    out = {}
    for r in list(csv.reader(open(os.path.join(D, n + ".csv"))))[1:]:
        try: out[r[0].replace("-", "")] = float(r[1])
        except (ValueError, IndexError): pass
    return out

class S:
    """날짜순 시계열. asof(d): d 이하 마지막 관측의 위치."""
    def __init__(self, d): self.k = sorted(d); self.v = [d[x] for x in self.k]
    def pos(self, d, strict=False):
        p = (bisect.bisect_left if strict else bisect.bisect_right)(self.k, d) - 1
        return p
    def at(self, p): return self.v[p] if 0 <= p < len(self.v) else None

kospi, kosdaq, krw = S(jload("KOSPI")), S(jload("KOSDAQ")), S(jload("KRW"))
flow_raw = jload("FLOW")
US = {n: S(cload(n)) for n in ["BAA10Y", "AAA10Y", "VIXCLS", "DGS10", "DGS2", "T10YIE", "DFII10", "DFF", "DCOILWTICO", "DTWEXBGS", "NASDAQCOM"]}
nfci = S(cload("NFCI"))
kr3m, kr10, kexp = S(cload("IR3TIB01KRM156N")), S(cload("IRLTLT01KRM156N")), S(cload("XTEXVA01KRM667S"))
days = kospi.k
fgn = [flow_raw[d][0] for d in days]; ins = [flow_raw[d][1] for d in days]; ret = [flow_raw[d][2] for d in days]

def pct(a, b): return (a / b - 1) * 100
def f1(x, plus=True): return "자료 없음" if x is None else (f"{x:+.1f}" if plus else f"{x:.1f}")
def f2(x, plus=True): return "자료 없음" if x is None else (f"{x:+.2f}" if plus else f"{x:.2f}")
def minus_days(d, n):
    import datetime as dt
    return (dt.date(int(d[:4]), int(d[4:6]), int(d[6:])) - dt.timedelta(days=n)).strftime("%Y%m%d")
def prev_month(d, back=1):
    y, m = int(d[:4]), int(d[4:6]); m -= back
    while m <= 0: y -= 1; m += 12
    return f"{y}{m:02d}01"
def rank_pct(x, xs): return 100.0 * sum(1 for v in xs if v <= x) / len(xs)

def chg(series, p, n, mode):
    """mode 'pct' 변화율(%), 'diff' 차이."""
    if p is None or p - n < 0: return None
    a, b = series.at(p), series.at(p - n)
    if a is None or b is None: return None
    return pct(a, b) if mode == "pct" else a - b

def build(t0):
    i0 = days.index(t0); c = kospi.v
    pk = {}
    # --- 한국 주식 ---
    lr = [math.log(c[i] / c[i - 1]) for i in range(i0 - 59, i0 + 1)]
    hi, lo = max(c[i0 - LOOK + 1:i0 + 1]), min(c[i0 - LOOK + 1:i0 + 1])
    dr = [pct(c[i], c[i - 1]) for i in range(i0 - 19, i0 + 1)]
    pk["kospi"] = dict(idx=c[i0] / c[i0 - LOOK] * 100, d1=pct(c[i0], c[i0 - 1]), d5=pct(c[i0], c[i0 - 5]), d20=pct(c[i0], c[i0 - 20]),
                       d60=pct(c[i0], c[i0 - 60]), d250=pct(c[i0], c[i0 - LOOK]), from_hi=pct(c[i0], hi), from_lo=pct(c[i0], lo),
                       vol20=statistics.pstdev(lr[-20:]) * math.sqrt(252) * 100, vol60=statistics.pstdev(lr) * math.sqrt(252) * 100,
                       worst20=min(dr), best20=max(dr))
    q = kosdaq.v
    pk["kosdaq"] = dict(d20=pct(q[i0], q[i0 - 20]), d60=pct(q[i0], q[i0 - 60]), d250=pct(q[i0], q[i0 - LOOK]))
    # --- 환율 (서울 종가, T0 당일까지) ---
    pf = krw.pos(t0); kv = krw.v
    khi, klo = max(kv[pf - LOOK + 1:pf + 1]), min(kv[pf - LOOK + 1:pf + 1])
    pk["krw"] = dict(idx=kv[pf] / kv[pf - LOOK] * 100, d5=pct(kv[pf], kv[pf - 5]), d20=pct(kv[pf], kv[pf - 20]), d60=pct(kv[pf], kv[pf - 60]),
                     d250=pct(kv[pf], kv[pf - LOOK]), from_hi=pct(kv[pf], khi), from_lo=pct(kv[pf], klo))
    # --- 수급 (단위: 외국인 최근 250일 일평균 절대 순매매액 = 1) ---
    den = statistics.mean(abs(x) for x in fgn[i0 - LOOK + 1:i0 + 1])
    roll = [sum(fgn[i - 19:i + 1]) for i in range(i0 - LOOK + 1, i0 + 1)]
    pk["flow"] = dict(den=den, f5=sum(fgn[i0 - 4:i0 + 1]) / den, f20=sum(fgn[i0 - 19:i0 + 1]) / den, f60=sum(fgn[i0 - 59:i0 + 1]) / den,
                      f20_rank=rank_pct(roll[-1], roll), f_sell_days=sum(1 for x in fgn[i0 - 19:i0 + 1] if x < 0),
                      i20=sum(ins[i0 - 19:i0 + 1]) / den, i60=sum(ins[i0 - 59:i0 + 1]) / den,
                      r20=sum(ret[i0 - 19:i0 + 1]) / den, r60=sum(ret[i0 - 59:i0 + 1]) / den)
    # --- 미국 지표: T0 전날까지의 미국 종가만 (한국 장 마감 시점에 T0 미국 종가는 아직 없음) ---
    us = {}
    for n, s in US.items():
        p = s.pos(t0, strict=True)
        hist = s.v[max(0, p - LOOK + 1):p + 1]
        us[n] = dict(p=p, lv=s.at(p), hist=hist)
    pk["us"] = us
    pn = nfci.pos(minus_days(t0, 5))
    pk["nfci"] = dict(lv=nfci.at(pn), d4=chg(nfci, pn, 4, "diff"), d13=chg(nfci, pn, 13, "diff"))
    pm = kr3m.pos(prev_month(t0)); pm10 = kr10.pos(prev_month(t0)); pe = kexp.pos(prev_month(t0))
    ex = kexp.v
    pk["krm"] = dict(r3=kr3m.at(pm), r3_d3=chg(kr3m, pm, 3, "diff"), r3_d12=chg(kr3m, pm, 12, "diff"),
                     r10=kr10.at(pm10), r10_d3=chg(kr10, pm10, 3, "diff"), r10_d12=chg(kr10, pm10, 12, "diff"),
                     ex_yoy=pct(ex[pe], ex[pe - 12]), ex_yoy3=pct(sum(ex[pe - 2:pe + 1]), sum(ex[pe - 14:pe - 11])),
                     ex_yoy3_prev=pct(sum(ex[pe - 5:pe - 2]), sum(ex[pe - 17:pe - 14])))
    # --- 결과 구간 (키 전용) ---
    W = list(range(i0 + 1, i0 + H + 1)); dE = days[i0 + H]
    kwin = [(d, v) for d, v in zip(krw.k, krw.v) if t0 < d <= dE]
    baa = US["BAA10Y"]; b0 = baa.at(baa.pos(t0, strict=True)); bE = baa.at(baa.pos(dE))
    out = dict(
        Q1=min(c[i] for i in W) / c[i0] - 1 <= -0.10,
        Q2=c[i0 + H] > c[i0],
        Q3=max(c[i] for i in W) / c[i0] - 1 >= 0.10,
        Q4=max(v for _, v in kwin) / kv[pf] - 1 >= 0.03,
        Q5=(bE - b0) >= 0.20,
        kospi_min=min(pct(c[i], c[i0]) for i in W), kospi_max=max(pct(c[i], c[i0]) for i in W), kospi_end=pct(c[i0 + H], c[i0]),
        krw_max=max(pct(v, kv[pf]) for _, v in kwin), krw_min=min(pct(v, kv[pf]) for _, v in kwin), krw_end=pct(kwin[-1][1], kv[pf]),
        baa_chg_end=bE - b0)
    rows = []
    cumf = 0.0
    for n, i in enumerate(W, 1):
        d = days[i]; cumf += fgn[i]
        r = dict(n=n, kospi=pct(c[i], c[i0]), kospi_idx=c[i] / c[i0 - LOOK] * 100, kosdaq=pct(q[i], q[i0]),
                 krw=pct(krw.at(krw.pos(d)), kv[pf]), krw_idx=krw.at(krw.pos(d)) / kv[pf - LOOK] * 100,
                 f_day=fgn[i] / den, f_cum=cumf / den, f_roll20=sum(fgn[i - 19:i + 1]) / den)
        for n2, s in US.items():
            r[n2] = s.at(s.pos(d))
        r["NFCI"] = nfci.at(nfci.pos(minus_days(d, 5)))
        rows.append(r)
    return pk, out, rows

def us_line(pk, n, label, unit, mode, spans, extra=""):
    u = pk["us"][n]; s = US[n]; p = u["p"]
    parts = []
    for sp, nm in spans:
        v = chg(s, p, sp, mode)
        if mode == "pct": parts.append(f"{nm} {f1(v)}%")
        else: parts.append(f"{nm} {f2(v)}{unit}")
    lv = "" if mode == "pct" else f"수준 {u['lv']:.2f}{unit}, "
    return f"| {label} | {lv}{', '.join(parts)}{extra} |"

def packet_md(cid, pk):
    k, kd, fx, fl, us, nf, km = pk["kospi"], pk["kosdaq"], pk["krw"], pk["flow"], pk["us"], pk["nfci"], pk["krm"]
    def rk(n):
        u = us[n]; return rank_pct(u["lv"], u["hist"])
    nas = us["NASDAQCOM"]; nas_dd = pct(nas["lv"], max(nas["hist"]))
    L = []
    L += ["---", f"case_id: {cid}", "type: input-packet", "backtest: v0.6",
          'anonymization: "날짜 전부 가림(T0 기준 상대일). 가격 지표는 지수화(T0-250거래일=100) 또는 변화율만 표시"',
          'cutoff_rule: "한국 지표는 T0 당일 종가까지. 미국 지표는 T0 전날 미국 종가까지. 월간 지표는 T0 전월분까지."',
          'source: "네이버 금융(코스피·코스닥·원/달러·투자자별 순매수), FRED(미국 금리·신용·변동성·유가, 한국 월간 금리·수출). 스크립트 tools/build_cases.py 가 기계적으로 생성"',
          "---", "", f"# 입력 패킷 {cid} (T0 = 판단일)", "",
          "이 표는 판단일 한국 증시 마감 시점에 볼 수 있던 숫자만 담았다. 뉴스·사건 서술은 없다. 날짜와 가격 수준은 가렸다.", "",
          "## 1. 한국 주식", "", "| 지표 | 값 |", "|---|---|",
          f"| 코스피 지수화값 (T0-250거래일=100) | {k['idx']:.1f} |",
          f"| 코스피 변화율 | 당일 {k['d1']:+.1f}%, 5일 {k['d5']:+.1f}%, 20일 {k['d20']:+.1f}%, 60일 {k['d60']:+.1f}%, 250일 {k['d250']:+.1f}% |",
          f"| 코스피 250일 범위 내 위치 | 고점 대비 {k['from_hi']:+.1f}%, 저점 대비 {k['from_lo']:+.1f}% |",
          f"| 코스피 실현변동성(연율) | 20일 {k['vol20']:.1f}%, 60일 {k['vol60']:.1f}% |",
          f"| 코스피 최근 20일 일간 등락 범위 | 최대 하락 {k['worst20']:+.1f}%, 최대 상승 {k['best20']:+.1f}% |",
          f"| 코스닥 변화율 | 20일 {kd['d20']:+.1f}%, 60일 {kd['d60']:+.1f}%, 250일 {kd['d250']:+.1f}% |", "",
          "## 2. 환율 (원/달러, 오르면 원화 약세)", "", "| 지표 | 값 |", "|---|---|",
          f"| 원/달러 지수화값 (T0-250거래일=100) | {fx['idx']:.1f} |",
          f"| 원/달러 변화율 | 5일 {fx['d5']:+.1f}%, 20일 {fx['d20']:+.1f}%, 60일 {fx['d60']:+.1f}%, 250일 {fx['d250']:+.1f}% |",
          f"| 원/달러 250일 범위 내 위치 | 고점 대비 {fx['from_hi']:+.1f}%, 저점 대비 {fx['from_lo']:+.1f}% |", "",
          "## 3. 코스피 투자자별 순매수", "",
          "단위: 외국인의 최근 250거래일 일평균 절대 순매매액을 1로 둔 배수. 음수는 순매도.", "", "| 지표 | 값 |", "|---|---|",
          f"| 외국인 누적 순매수 | 5일 {fl['f5']:+.1f}, 20일 {fl['f20']:+.1f}, 60일 {fl['f60']:+.1f} |",
          f"| 외국인 20일 누적의 최근 250일 내 순위 | 아래에서 {fl['f20_rank']:.0f}% (0%에 가까울수록 1년 중 가장 강한 순매도) |",
          f"| 외국인 최근 20일 중 순매도일 | {fl['f_sell_days']}일 |",
          f"| 기관 누적 순매수 | 20일 {fl['i20']:+.1f}, 60일 {fl['i60']:+.1f} |",
          f"| 개인 누적 순매수 | 20일 {fl['r20']:+.1f}, 60일 {fl['r60']:+.1f} |",
          "| 신용잔고·반대매매·변동성지수(VKOSPI) | 자료 없음 |", "",
          "## 4. 미국 신용·금융여건·변동성 (T0 전날 미국 종가 기준)", "", "| 지표 | 값 |", "|---|---|",
          us_line(pk, "BAA10Y", "Baa 회사채 - 10년 국채 스프레드 (무디스)", "%p", "diff", [(20, "20일"), (60, "60일"), (250, "250일")], f", 최근 250일 내 순위 아래에서 {rk('BAA10Y'):.0f}%"),
          us_line(pk, "AAA10Y", "Aaa 회사채 - 10년 국채 스프레드 (무디스)", "%p", "diff", [(60, "60일")]),
          "| 하이일드·CCC 스프레드 | 자료 없음 (위 Baa·Aaa 스프레드로 대신 본다) |",
          f"| 시카고 연준 금융여건지수 NFCI (0보다 크면 평균보다 긴축) | 수준 {nf['lv']:+.2f}, 4주 {f2(nf['d4'])}, 13주 {f2(nf['d13'])} |",
          us_line(pk, "VIXCLS", "VIX", "", "diff", [(5, "5일"), (20, "20일")], f", 최근 250일 최고 {max(us['VIXCLS']['hist']):.1f}, 250일 내 순위 아래에서 {rk('VIXCLS'):.0f}%"), "",
          "## 5. 미국 금리·물가 기대", "", "| 지표 | 값 |", "|---|---|",
          us_line(pk, "DFF", "연방기금 실효금리", "%", "diff", [(60, "60일"), (250, "250일")]),
          us_line(pk, "DGS2", "국채 2년", "%", "diff", [(20, "20일"), (60, "60일"), (250, "250일")]),
          us_line(pk, "DGS10", "국채 10년", "%", "diff", [(20, "20일"), (60, "60일"), (250, "250일")]),
          f"| 10년 - 2년 | {us['DGS10']['lv'] - us['DGS2']['lv']:+.2f}%p |",
          us_line(pk, "DFII10", "10년 실질금리 (물가연동국채)", "%", "diff", [(20, "20일"), (60, "60일")]),
          us_line(pk, "T10YIE", "10년 기대 인플레이션 (BEI)", "%", "diff", [(20, "20일"), (60, "60일")]), "",
          "## 6. 해외 주식·원자재·달러", "", "| 지표 | 값 |", "|---|---|",
          us_line(pk, "NASDAQCOM", "나스닥 종합 변화율", "", "pct", [(5, "5일"), (20, "20일"), (60, "60일"), (250, "250일")], f", 250일 고점 대비 {nas_dd:+.1f}%"),
          us_line(pk, "DCOILWTICO", "WTI 유가 변화율", "", "pct", [(20, "20일"), (60, "60일"), (250, "250일")]),
          us_line(pk, "DTWEXBGS", "달러 지수(연준 광의) 변화율", "", "pct", [(20, "20일"), (60, "60일"), (250, "250일")]), "",
          "## 7. 한국 월간 지표 (T0 전월분까지)", "", "| 지표 | 값 |", "|---|---|",
          f"| 3개월 은행간 금리 | 수준 {km['r3']:.2f}%, 3개월 {f2(km['r3_d3'])}%p, 12개월 {f2(km['r3_d12'])}%p |",
          f"| 국채 10년 금리 | 수준 {km['r10']:.2f}%, 3개월 {f2(km['r10_d3'])}%p, 12개월 {f2(km['r10_d12'])}%p |",
          f"| 수출액 전년 대비 | 최근 월 {km['ex_yoy']:+.1f}%, 최근 3개월 합 {km['ex_yoy3']:+.1f}% (그 전 3개월 합 {km['ex_yoy3_prev']:+.1f}%) |", ""]
    return "\n".join(L)

def key_md(cid, out, rows):
    b = lambda x: "예(1)" if x else "아니오(0)"
    L = ["---", f"case_id: {cid}", "type: scoring-key", "backtest: v0.6", f"window: T0+1 ~ T0+{H} 거래일", "---", "", f"# 정답 키 {cid}", "",
         "## 공통 문항 결과", "",
         f"- Q1 구간 내 코스피 종가가 T0 종가 대비 -10% 이하로 내려간 날이 있다: {b(out['Q1'])} (구간 최저 {out['kospi_min']:+.1f}%)",
         f"- Q2 T0+{H}거래일 코스피 종가가 T0 종가보다 높다: {b(out['Q2'])} (구간 끝 {out['kospi_end']:+.1f}%)",
         f"- Q3 구간 내 코스피 종가가 T0 종가 대비 +10% 이상으로 오른 날이 있다: {b(out['Q3'])} (구간 최고 {out['kospi_max']:+.1f}%)",
         f"- Q4 구간 내 원/달러 종가가 T0 대비 +3% 이상 오른 날이 있다: {b(out['Q4'])} (구간 최고 {out['krw_max']:+.1f}%, 최저 {out['krw_min']:+.1f}%, 끝 {out['krw_end']:+.1f}%)",
         f"- Q5 구간 끝의 Baa-10년 스프레드가 T0 시점보다 0.20%p 이상 넓다: {b(out['Q5'])} (변화 {out['baa_chg_end']:+.2f}%p)", "",
         "## 구간 일별 표", "",
         "코스피·코스닥·원/달러·나스닥·유가는 T0 대비 변화율(%). 지수화값은 패킷과 같은 단위(T0-250거래일=100). 외국인은 패킷과 같은 배수 단위(당일 / T0 이후 누적 / 최근 20일 누적). 미국 지표는 해당 날짜까지의 미국 종가.", "",
         "| n | 코스피% | 코스피지수화 | 코스닥% | 원달러% | 원달러지수화 | 외인당일 | 외인누적 | 외인20일 | VIX | Baa-10Y | Aaa-10Y | 미10년 | 미2년 | 실질10년 | BEI | 기준금리 | NFCI | 나스닥수준 | WTI수준 | 달러지수 |",
         "|" + "---|" * 21]
    for r in rows:
        g = lambda n, f="{:.2f}": "-" if r.get(n) is None else f.format(r[n])
        L.append(f"| {r['n']} | {r['kospi']:+.1f} | {r['kospi_idx']:.1f} | {r['kosdaq']:+.1f} | {r['krw']:+.1f} | {r['krw_idx']:.1f} | {r['f_day']:+.1f} | {r['f_cum']:+.1f} | {r['f_roll20']:+.1f} | "
                 f"{g('VIXCLS', '{:.1f}')} | {g('BAA10Y')} | {g('AAA10Y')} | {g('DGS10')} | {g('DGS2')} | {g('DFII10')} | {g('T10YIE')} | {g('DFF')} | {g('NFCI')} | {g('NASDAQCOM', '{:.0f}')} | {g('DCOILWTICO', '{:.1f}')} | {g('DTWEXBGS', '{:.1f}')} |")
    L += ["", "참고: 나스닥·WTI·달러지수는 수준값이다. 변화율 조건은 첫 행 직전(T0 전날 미국 종가) 대비로 계산해야 하며, 그 기준값은 아래에 있다.", ""]
    return "\n".join(L)

def main():
    first = {}
    for d in days: first.setdefault(d[:6], d)
    post = FORCED_POST_FIXED + [first[m] for m in FORCED_POST_MONTHS]
    forced = FORCED_OLD + post
    taken = {d[:6] for d in forced}
    frame = [first[m] for m in sorted(first) if FRAME_START <= m <= FRAME_END and m not in taken]
    rnd = sorted(random.Random(SEED).sample(frame, N_RANDOM))
    allc = [(d, "기존 9건 시점") for d in FORCED_OLD] + [(d, "컷오프 이후") for d in post] + [(d, "무작위 추첨") for d in rnd]
    for d, _ in allc:
        i = days.index(d); assert i >= LOOK + 20 and i + H < len(days), d
    order = list(range(len(allc))); random.Random(SEED + 7).shuffle(order)
    mapping, outcomes, hashes = {}, {}, []
    os.makedirs(os.path.join(BT, "packets"), exist_ok=True); os.makedirs(os.path.join(PRIV, "keys"), exist_ok=True)
    for n, j in enumerate(order, 1):
        cid = f"C{n:02d}"; t0, typ = allc[j]
        pk, out, rows = build(t0)
        open(os.path.join(BT, "packets", cid + ".md"), "w").write(packet_md(cid, pk))
        base = "\n".join(f"- {n2} T0 전날 값: {pk['us'][n2]['lv']}" for n2 in ["NASDAQCOM", "DCOILWTICO", "DTWEXBGS", "VIXCLS", "BAA10Y", "DGS10", "DGS2"])
        km = key_md(cid, out, rows) + base + "\n"
        open(os.path.join(PRIV, "keys", cid + ".md"), "w").write(km)
        hashes.append(f"{hashlib.sha256(km.encode()).hexdigest()}  keys/{cid}.md")
        mapping[cid] = dict(t0=t0, type=typ, end=days[days.index(t0) + H])
        outcomes[cid] = {k2: (int(v) if isinstance(v, bool) else v) for k2, v in out.items()}
    json.dump(mapping, open(os.path.join(PRIV, "mapping.json"), "w"), ensure_ascii=False, indent=1)
    json.dump(outcomes, open(os.path.join(PRIV, "outcomes.json"), "w"), indent=1)
    open(os.path.join(BT, "keys.sha256"), "w").write("\n".join(hashes) + "\n")
    cids = sorted(mapping)
    batches = {}
    for run, s in (("run1", SEED + 1), ("run2", SEED + 2)):
        x = cids[:]; random.Random(s).shuffle(x)
        batches[run] = [sorted(x[i:i + 6]) for i in range(0, len(x), 6)]
    json.dump(batches, open(os.path.join(BT, "batches.json"), "w"), indent=1)
    # 기준율(참고용): 추첨 틀 전체 거래일에서의 무조건 발생 비율
    i_lo = days.index(first[FRAME_START]); tot = {q: 0 for q in ["Q1", "Q2", "Q3", "Q4", "Q5"]}; n = 0
    c = kospi.v; baa = US["BAA10Y"]
    for i in range(i_lo, len(days) - H):
        t0 = days[i]; dE = days[i + H]; W = range(i + 1, i + H + 1); pf = krw.pos(t0)
        kw = [v for d2, v in zip(krw.k[pf + 1:pf + 80], krw.v[pf + 1:pf + 80]) if d2 <= dE]
        tot["Q1"] += min(c[j] for j in W) / c[i] - 1 <= -0.10; tot["Q2"] += c[i + H] > c[i]; tot["Q3"] += max(c[j] for j in W) / c[i] - 1 >= 0.10
        tot["Q4"] += max(kw) / krw.v[pf] - 1 >= 0.03; tot["Q5"] += baa.at(baa.pos(dE)) - baa.at(baa.pos(t0, strict=True)) >= 0.20; n += 1
    json.dump({q: tot[q] / n for q in tot} | {"n_days": n}, open(os.path.join(PRIV, "base_rates.json"), "w"), indent=1)
    print("cases", len(mapping), "base", {q: round(tot[q] / n, 3) for q in tot})
    print("sample outcome rates", {q: round(sum(o[q] for o in outcomes.values()) / len(outcomes), 3) for q in ["Q1", "Q2", "Q3", "Q4", "Q5"]})
    print("types", {t: sum(1 for m in mapping.values() if m["type"] == t) for t in {m["type"] for m in mapping.values()}})

if __name__ == "__main__":
    main()
