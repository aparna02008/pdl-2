import numpy as np, pandas as pd, os

rng = np.random.default_rng(42)
N = 2000
COUNTIES = ["Alpha", "Bravo", "Charlie", "Delta", "Echo"]
os.makedirs("data", exist_ok=True)

members = pd.DataFrame({
    "member_id": range(1, N + 1),
    "age": rng.integers(65, 95, N),
    "sex": rng.choice(["F", "M"], N),
    "county": rng.choice(COUNTIES, N, p=[.3, .25, .2, .15, .1]),
    "disability": rng.choice([0, 1], N, p=[.8, .2]),
})

LOW = ["462", "4659", "5990", "6929", "7242", "8450", "V681", "372"]
ACSC = ["49390", "25000", "4280", "49600", "4019", "6820"]
RED = ["78650", "431", "0389", "81000", "78605", "9650", "V6284"]
OTHER = ["78900", "5789", "7295"]

rows = []
cid = 0
def add(m, setting, dx, day, hour, cost, admitted=0):
    global cid
    cid += 1
    rows.append(dict(claim_id=cid, member_id=m, setting=setting, dx=dx,
                     date=pd.Timestamp("2025-01-01") + pd.Timedelta(days=int(day)),
                     hour=int(hour), cost=float(cost), admitted=admitted))

for m in members.member_id:
    county = members.loc[m - 1, "county"]
    pcp_visits = rng.poisson(0.6 if county == "Echo" else 3)
    for _ in range(pcp_visits):
        add(m, "PCP", rng.choice(ACSC + LOW), rng.integers(0, 365), 10, rng.normal(140, 30))
    profile = rng.choice(["none", "occasional", "low_freq", "chronic", "emerg"],
                         p=[.50, .25, .12, .08, .05])
    if profile == "occasional":
        for _ in range(rng.integers(1, 3)):
            add(m, "ED", rng.choice(LOW + RED + OTHER), rng.integers(0, 365),
                rng.integers(0, 24), rng.normal(1500, 300))
    elif profile == "low_freq":
        for _ in range(rng.integers(3, 8)):
            add(m, "ED", rng.choice(LOW), rng.integers(0, 365),
                rng.choice([21, 22, 23, 1, 2, 14, 15]), rng.normal(1300, 250))
    elif profile == "chronic":
        for _ in range(rng.integers(3, 7)):
            add(m, "ED", rng.choice(ACSC), rng.integers(0, 365),
                rng.integers(0, 24), rng.normal(2200, 400), admitted=rng.choice([0, 1]))
    elif profile == "emerg":
        for _ in range(rng.integers(2, 8)):
            add(m, "ED", rng.choice(RED), rng.integers(0, 365),
                rng.integers(0, 24), rng.normal(4500, 900), admitted=1)

claims = pd.DataFrame(rows)
claims["cost"] = claims["cost"].clip(lower=50).round(2)

providers = pd.DataFrame({
    "county": COUNTIES,
    "pcp_accepting": [12, 9, 6, 4, 0],
    "urgent_care_open_late": [3, 2, 1, 1, 1],
    "telehealth_ready_pct": [0.85, 0.8, 0.7, 0.6, 0.35],
})

members.to_csv("data/members.csv", index=False)
claims.to_csv("data/claims.csv", index=False)
providers.to_csv("data/providers.csv", index=False)
print(f"Wrote {len(members)} members, {len(claims)} claims")
