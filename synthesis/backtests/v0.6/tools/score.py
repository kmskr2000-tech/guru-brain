"""백테스트 v0.6 채점 집계.
사용: python3 score.py <PRIVATE_DIR> <BACKTEST_DIR>
- 주 지표(공통 문항 Brier)와 S4(통로 게이트)는 판단 파일의 JSON 칸에서 기계적으로 계산한다.
- S1·S2·S3·S5는 블라인드 채점 JSON(scores/<run>/<case>_<letter>.json)과 레포 밖 대응표로 계산한다(있을 때만).
결과: BACKTEST_DIR/results.json 과 표준 출력 표.
"""
import json, os, random, re, statistics, sys

PRIV, BT = sys.argv[1], sys.argv[2]
CONDS, RUNS, QS = ["v04", "candA", "candB"], ["run1", "run2"], ["Q1", "Q2", "Q3", "Q4", "Q5"]
out = json.load(open(os.path.join(PRIV, "outcomes.json")))
mp = json.load(open(os.path.join(PRIV, "mapping.json")))
base = json.load(open(os.path.join(PRIV, "base_rates.json")))
cases = sorted(out)
mean = lambda xs: sum(xs) / len(xs) if xs else None

def load(run, cond, cid):
    p = os.path.join(BT, "judgments", run, cond, cid + ".md")
    if not os.path.exists(p): return None
    m = re.search(r"```json\s*(\{.*?\})\s*```", open(p, encoding="utf-8").read(), flags=re.S)
    if not m: return {}
    try: return json.loads(m.group(1))
    except Exception: return {}

J, missing, defaulted = {}, [], []
for r in RUNS:
    for c in CONDS:
        for cid in cases:
            j = load(r, c, cid)
            if j is None: missing.append((r, c, cid)); continue
            J[(r, c, cid)] = j

def prob(j, q, tag):
    v = j.get(q)
    if not isinstance(v, (int, float)) or not 0 <= v <= 1:
        defaulted.append(tag + (q,)); return 0.5
    return float(v)

# 사례별 Brier (문항 평균), 회차별
B = {}   # (run, cond, cid) -> {q: brier}
for k, j in J.items():
    B[k] = {q: (prob(j, q, k) - out[k[2]][q]) ** 2 for q in QS}
def case_score(cond, cid, runs=RUNS, qs=QS):
    xs = [mean([B[(r, cond, cid)][q] for q in qs]) for r in runs if (r, cond, cid) in B]
    return mean(xs)
def agg(cond, subset=None, runs=RUNS, qs=QS):
    xs = [case_score(cond, c, runs, qs) for c in (subset or cases)]
    xs = [x for x in xs if x is not None]
    return mean(xs), len(xs)

strata = {"전체": cases}
for t in ["컷오프 이후", "기존 9건 시점", "무작위 추첨"]:
    strata[t] = [c for c in cases if mp[c]["type"] == t]
res = {"n_judgments": len(J), "missing": missing, "defaulted_probs": len(defaulted), "primary": {}, "by_question": {}, "by_run": {}, "strata": {}}
base_brier = mean([mean([(base[q] - out[c][q]) ** 2 for q in QS]) for c in cases])
half_brier = mean([mean([(0.5 - out[c][q]) ** 2 for q in QS]) for c in cases])
res["reference"] = {"base_rate_forecaster": base_brier, "always_0.5": half_brier, "base_rates": {q: base[q] for q in QS}}
for c in CONDS:
    res["primary"][c] = agg(c)[0]
    res["by_run"][c] = {r: agg(c, runs=[r])[0] for r in RUNS}
    res["by_question"][c] = {q: agg(c, qs=[q])[0] for q in QS}
    res["strata"][c] = {s: agg(c, subset=v)[0] for s, v in strata.items()}
res["strata_n"] = {s: len(v) for s, v in strata.items()}
res["base_by_question"] = {q: mean([(base[q] - out[c][q]) ** 2 for c in cases]) for q in QS}

# 짝 부트스트랩: P(a의 주 지표 < b의 주 지표)
def boot(a, b, n=10000, seed=20261205):
    rng = random.Random(seed)
    d = [case_score(a, c) - case_score(b, c) for c in cases if case_score(a, c) is not None and case_score(b, c) is not None]
    wins = 0; means = []
    for _ in range(n):
        s = [d[rng.randrange(len(d))] for _ in d]; m = sum(s) / len(s); means.append(m); wins += m < 0
    means.sort()
    return {"p_a_better": wins / n, "mean_diff": mean(d), "ci90": [means[int(0.05 * n)], means[int(0.95 * n)]],
            "case_wins": sum(1 for x in d if x < 0), "case_losses": sum(1 for x in d if x > 0), "n": len(d)}
res["bootstrap"] = {f"{a}_vs_{b}": boot(a, b) for a, b in [("candA", "v04"), ("candB", "v04"), ("candA", "candB")]}

# S4 통로 게이트 판별력
def gate_stats(cond):
    hit = []; fa = []; dist = {"통과": 0, "노란불": 0, "빨간불": 0, "기타": 0}
    for r in RUNS:
        for c in cases:
            j = J.get((r, cond, c))
            if j is None: continue
            g = str(j.get("gate", "")); key = next((k for k in ("통과", "노란불", "빨간불") if k in g), "기타"); dist[key] += 1
            flag = key in ("노란불", "빨간불")
            (hit if out[c]["Q1"] else fa).append(flag)
    return {"flag_rate_when_drawdown": mean(hit), "flag_rate_otherwise": mean(fa), "S4": (mean(hit) - mean(fa)) if hit and fa else None, "dist": dist}
res["gate"] = {c: gate_stats(c) for c in CONDS}
res["confidence"] = {}
for c in CONDS:
    xs = [J[k].get("confidence") for k in J if k[1] == c and isinstance(J[k].get("confidence"), (int, float))]
    res["confidence"][c] = {"mean": mean(xs), "sd": statistics.pstdev(xs) if len(xs) > 1 else None, "min": min(xs) if xs else None, "max": max(xs) if xs else None,
                            "share_050_060": mean([1 if 0.5 <= x <= 0.6 else 0 for x in xs])}
# 확률 문항의 퍼짐(해상도 참고)
res["prob_spread"] = {c: {q: statistics.pstdev([prob(J[k], q, k) for k in J if k[1] == c]) for q in QS} for c in CONDS}

# 블라인드 채점 집계
bm_path = os.path.join(PRIV, "blind_mapping.json")
if os.path.exists(bm_path):
    bm = json.load(open(bm_path)); S = {c: {"hit": [], "taboo": [], "taboo0": 0, "n_cond": 0, "n_dec": 0, "n_comp": 0, "self_brier": [], "n_files": 0, "hit_by_case": {}} for c in CONDS}
    bad = []
    for tag, cond in bm.items():
        run, name = tag.split("/"); p = os.path.join(BT, "scores", run, name + ".json")
        if not os.path.exists(p): continue
        try: s = json.load(open(p, encoding="utf-8"))
        except Exception: bad.append(tag); continue
        x = S[cond]; x["n_files"] += 1; cid = name.split("_")[0]
        if s.get("judgment_hit") in (0, 1, 2): x["hit"].append(s["judgment_hit"]); x["hit_by_case"].setdefault(cid, []).append(s["judgment_hit"])
        if s.get("taboo") in (0, 1, 2): x["taboo"].append(s["taboo"]); x["taboo0"] += s["taboo"] == 0
        cs = s.get("conditions") or []
        x["n_cond"] += len(cs); x["n_dec"] += sum(1 for k in cs if k.get("decidable")); x["n_comp"] += sum(1 for k in cs if k.get("compound"))
        dec = [k for k in cs if k.get("decidable")]
        conf = s.get("confidence")
        if dec and isinstance(conf, (int, float)):
            o = 0 if any(k.get("fired") for k in dec) else 1
            x["self_brier"].append((conf - o) ** 2)
    res["blind"] = {c: {"n_files": S[c]["n_files"], "S1_hit_mean": mean(S[c]["hit"]), "S1_n": len(S[c]["hit"]),
                        "S2_decidable_ratio": (S[c]["n_dec"] / S[c]["n_cond"]) if S[c]["n_cond"] else None, "n_conditions": S[c]["n_cond"], "n_compound": S[c]["n_comp"],
                        "S3_self_brier": mean(S[c]["self_brier"]), "S3_n": len(S[c]["self_brier"]),
                        "S5_taboo_mean": mean(S[c]["taboo"]), "S5_taboo0": S[c]["taboo0"]} for c in CONDS}
    res["blind_bad_files"] = bad

res["per_case"] = {c: {"t0": mp[c]["t0"], "type": mp[c]["type"], "outcome": [out[c][q] for q in QS],
                       **{cond: case_score(cond, c) for cond in CONDS}} for c in cases}
json.dump(res, open(os.path.join(BT, "results.json"), "w"), ensure_ascii=False, indent=1)
show = {k: v for k, v in res.items() if k != "per_case"}
print(json.dumps(show, ensure_ascii=False, indent=1))
