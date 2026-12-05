"""블라인드 채점용 사본 생성. 조건명을 지우고 사례마다 무작위 글자를 붙인다. 대응표는 레포 밖에 둔다.
사용: python3 make_blind.py <PRIVATE_DIR> <BACKTEST_DIR>"""
import json, os, random, re, sys
PRIV, BT = sys.argv[1], sys.argv[2]
CONDS = ["v04", "candA", "candB"]; rng = random.Random(20261205 + 99); mapping = {}
for run in ("run1", "run2"):
    cases = sorted(f[:-3] for f in os.listdir(os.path.join(BT, "judgments", run, "v04")) if f.endswith(".md"))
    out = os.path.join(BT, "scoring", "blind", run); os.makedirs(out, exist_ok=True)
    for cid in cases:
        letters = ["A", "B", "C"]; rng.shuffle(letters)
        for cond, L in zip(CONDS, letters):
            t = open(os.path.join(BT, "judgments", run, cond, cid + ".md"), encoding="utf-8").read()
            t = re.sub(r"^---\n.*?\n---\n", "", t, count=1, flags=re.S)               # frontmatter 제거
            t = re.sub(r"## 채점용 확률 문항.*", "", t, flags=re.S).rstrip() + "\n"   # 기계 채점 칸 제거
            for c in CONDS: t = t.replace(c, "(조건명 가림)")
            open(os.path.join(out, f"{cid}_{L}.md"), "w", encoding="utf-8").write(f"# {cid} — 답 {L}\n\n" + re.sub(r"^# .*\n", "", t, count=1))
            mapping[f"{run}/{cid}_{L}"] = cond
json.dump(mapping, open(os.path.join(PRIV, "blind_mapping.json"), "w"), indent=1)
print("blind copies", len(mapping))
