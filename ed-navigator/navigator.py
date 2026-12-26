import pandas as pd
from safety import classify_visit, message_is_safe, EMERGENCY_LINE

# ---------- thresholds (conservative on purpose) ----------
MIN_LOW_ACUITY = 3        # low-acuity ED visits in 12 months
MIN_LOW_ACUITY_NO_PCP = 2
MIN_ACSC = 3
HEAVY_USER_ED = 6

claims = pd.read_csv("data/claims.csv", parse_dates=["date"])
members = pd.read_csv("data/members.csv")
providers = pd.read_csv("data/providers.csv").set_index("county")

# ---------- 1. ED visits + classification (safety veto inside classify_visit) ----------
ed = claims[claims.setting == "ED"].copy()
ed["cls"] = ed.dx.map(classify_visit)
ed["offhours"] = (ed.hour < 8) | (ed.hour >= 20) | (ed.date.dt.day_of_week >= 5)

pcp_counts = claims[claims.setting == "PCP"].groupby("member_id").size()
avg_clinic_cost = claims[claims.setting == "PCP"].cost.mean()

MESSAGES = {
    "PRIMARY_CARE": "We noticed you may not have a regular doctor. We can help you find "
                    "a nearby primary care office and book a visit. ",
    "TELEHEALTH": "For minor issues like colds or rashes, a quick video or phone visit "
                  "with a doctor is available any time. We can help you set it up. ",
    "URGENT_CARE": "For minor problems after hours, a nearby urgent care clinic is open "
                   "late. We can share locations. ",
    "CARE_MANAGEMENT": "A nurse care manager would like to help you manage your health "
                       "and answer questions. There is no cost to you. ",
}

def recommend(gap, n_ed, county):
    p = providers.loc[county]
    if gap == "UNMANAGED_CHRONIC" or n_ed >= HEAVY_USER_ED:
        return "CARE_MANAGEMENT"
    if gap == "NO_MEDICAL_HOME":
        return "PRIMARY_CARE" if p.pcp_accepting > 0 else "CARE_MANAGEMENT"
    if gap == "NO_AFTER_HOURS_OPTION":
        if p.telehealth_ready_pct >= 0.6:
            return "TELEHEALTH"
        return "URGENT_CARE" if p.urgent_care_open_late > 0 else "CARE_MANAGEMENT"
    return "CARE_MANAGEMENT"

# ---------- 2. member-level patterns ----------
out = []
for mid, g in ed.groupby("member_id"):
    n_ed = len(g)
    n_red = (g.cls == "RED_FLAG").sum()
    low = g[g.cls == "LOW_ACUITY"].sort_values("date")
    n_low, n_acsc = len(low), (g.cls == "ACSC").sum()
    pcp = int(pcp_counts.get(mid, 0))
    off_share = low.offhours.mean() if n_low else 0
    repeat = int((low.date.diff().dt.days <= 30).sum()) if n_low else 0

    # Rule: ANY red-flag visit => do not steer this member. Abstain.
    if n_red > 0:
        continue

    triggered = (n_low >= MIN_LOW_ACUITY or
                 (n_low >= MIN_LOW_ACUITY_NO_PCP and pcp == 0) or
                 n_acsc >= MIN_ACSC)
    if not triggered:
        continue

    # ---------- 3. access-gap diagnosis ----------
    if n_acsc >= 2:
        gap = "UNMANAGED_CHRONIC"
    elif pcp == 0:
        gap = "NO_MEDICAL_HOME"
    elif off_share >= 0.5:
        gap = "NO_AFTER_HOURS_OPTION"
    else:
        gap = "GENERAL"

    county = members.loc[members.member_id == mid, "county"].iloc[0]
    rec = recommend(gap, n_ed, county)
    reasons = (f"{n_low} low-acuity ED visits, {n_acsc} chronic-condition ED visits, "
               f"{pcp} primary care visits, {off_share:.0%} off-hours, "
               f"{repeat} repeat visits within 30 days")
    msg = MESSAGES[rec] + EMERGENCY_LINE
    assert message_is_safe(msg)

    eligible = g[g.cls == "LOW_ACUITY"]
    est_saving = max(0, eligible.cost.sum() - len(eligible) * avg_clinic_cost)
    out.append(dict(member_id=mid, county=county, access_gap=gap, recommendation=rec,
                    priority=n_low + n_acsc + repeat, reasons=reasons,
                    est_savings_if_redirected=round(est_saving, 2),
                    member_message=msg, human_review_required=True))

worklist = (pd.DataFrame(out).sort_values("priority", ascending=False)
            if out else pd.DataFrame())
worklist.to_csv("data/care_manager_worklist.csv", index=False)

# ---------- 4. summary ----------
print(f"\nMembers with ED visits : {ed.member_id.nunique()}")
print(f"Members flagged        : {len(worklist)}")
print("\nRecommendations:\n", worklist.recommendation.value_counts().to_string())
print("\nAccess gaps:\n", worklist.access_gap.value_counts().to_string())
print(f"\nEstimated savings (illustrative, synthetic): ${worklist.est_savings_if_redirected.sum():,.0f}")

# ---------- 5. SAFETY AUDIT (hard gate) ----------
flagged_ids = set(worklist.member_id)
bad = ed[(ed.cls == "RED_FLAG") & ed.member_id.isin(flagged_ids)].member_id.unique()
print(f"\nSAFETY: flagged members who had a red-flag ED visit = {len(bad)} (must be 0)")
assert len(bad) == 0, "SAFETY GATE FAILED"

# ---------- 6. FAIRNESS AUDIT ----------
m = members.copy()
m["flagged"] = m.member_id.isin(flagged_ids)
m["age_band"] = pd.cut(m.age, [64, 74, 84, 100], labels=["65-74", "75-84", "85+"])
print("\nFLAG RATE BY GROUP (look for big gaps):")
for col in ["age_band", "county", "disability", "sex"]:
    rate = m.groupby(col, observed=True).flagged.mean()
    print(f"\n{col}:\n{(rate*100).round(1).to_string()}")
    if rate.min() > 0 and rate.max() / rate.min() > 1.5:
        print(f"  WARNING: {col} gap >1.5x. Review whether access barriers, not behaviour, drive this.")