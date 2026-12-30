import os, time
from datetime import datetime
import pandas as pd
import plotly.express as px
import streamlit as st

import auth
from safety import classify_visit, message_is_safe, EMERGENCY_LINE

st.set_page_config(page_title="CareBridge ED", page_icon="🩺", layout="wide")

SESSION_TIMEOUT = 30 * 60
OUTREACH_FILE = "data/outreach_log.csv"
STATUSES = ["Not contacted", "Contacted", "Appointment booked", "Declined", "Unreachable"]
TEAL, NAVY = "#0F766E", "#0F172A"
COLORS = ["#0F766E", "#14B8A6", "#F59E0B", "#6366F1", "#EF4444"]

st.markdown("""
<style>
.block-container {padding-top: 1.2rem; max-width: 1300px;}
.hero {background: linear-gradient(120deg,#0F766E,#115E59 55%,#0F172A); color:white;
       padding:22px 28px; border-radius:16px; margin-bottom:14px;}
.hero h1 {margin:0; font-size:1.9rem; color:white;}
.hero p {margin:4px 0 0 0; opacity:.9;}
.emerg {background:#FEF2F2; border-left:6px solid #DC2626; color:#7F1D1D;
        padding:10px 16px; border-radius:8px; margin-bottom:16px; font-weight:600;}
[data-testid="stMetric"] {background:white; border:1px solid #E2E8F0; border-radius:14px;
        padding:14px 18px; box-shadow:0 1px 3px rgba(15,23,42,.06);}
.card {background:white; border:1px solid #E2E8F0; border-radius:14px; padding:16px 20px; margin-bottom:12px;}
.msgbox {background:#F0FDFA; border:1px dashed #14B8A6; border-radius:10px; padding:12px 16px;}
.pill {display:inline-block; padding:2px 10px; border-radius:99px; font-size:.8rem; font-weight:600;}
.ok {background:#DCFCE7; color:#166534;} .bad {background:#FEE2E2; color:#991B1B;}
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------------ session / login
def logout(reason=""):
    u = st.session_state.get("user")
    if u:
        auth.log_event(u["username"], "logout", reason)
    for k in ("user", "last_active"):
        st.session_state.pop(k, None)


def login_view():
    _, mid, _ = st.columns([1, 1.2, 1])
    with mid:
        st.markdown('<div class="hero"><h1>🩺 CareBridge ED</h1>'
                    '<p>Safety-first navigation for potentially avoidable ED use</p></div>',
                    unsafe_allow_html=True)
        if not auth.load_users():
            st.error("No accounts yet. In the terminal run:  python create_users.py")
            return
        if st.session_state.pop("timed_out", False):
            st.warning("You were logged out after 30 minutes of inactivity.")
        with st.form("login"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            go = st.form_submit_button("Sign in")
        if go:
            user, msg = auth.authenticate(username, password)
            if user:
                st.session_state.user = user
                st.session_state.last_active = time.time()
                auth.log_event(user["username"], "login_success")
                st.rerun()
            else:
                auth.log_event(username.strip().lower() or "?", "login_failed")
                st.error(msg)
        st.caption("Authorised staff only. Activity is logged.")


if "user" in st.session_state:
    if time.time() - st.session_state.get("last_active", 0) > SESSION_TIMEOUT:
        logout("timeout")
        st.session_state.timed_out = True
    else:
        st.session_state.last_active = time.time()

if "user" not in st.session_state:
    login_view()
    st.stop()

user = st.session_state.user
role = user["role"]
can_edit = role in ("admin", "care_manager")


# ------------------------------------------------------------------ data
@st.cache_data
def load_data():
    wl = pd.read_csv("data/care_manager_worklist.csv")
    members = pd.read_csv("data/members.csv")
    claims = pd.read_csv("data/claims.csv", parse_dates=["date"], dtype={"dx": str})
    return wl, members, claims


def load_outreach():
    if os.path.exists(OUTREACH_FILE):
        df = pd.read_csv(OUTREACH_FILE)
        return df.sort_values("timestamp").groupby("member_id").tail(1)
    return pd.DataFrame(columns=["member_id", "status", "note", "by", "timestamp"])


try:
    worklist, members, claims = load_data()
except FileNotFoundError:
    st.error("Data not found. Run:  python generate_data.py  then  python navigator.py")
    st.stop()

ed = claims[claims.setting == "ED"].copy()
ed["class"] = ed.dx.map(classify_visit)
out = load_outreach()
wl = (worklist.merge(members[["member_id", "age", "sex", "disability"]], on="member_id", how="left")
              .merge(out[["member_id", "status"]], on="member_id", how="left"))
wl["status"] = wl["status"].fillna("Not contacted")
wl["disability"] = wl["disability"].map({0: "No", 1: "Yes"})


def safety_audit():
    flagged = set(worklist.member_id)
    bad = ed[(ed["class"] == "RED_FLAG") & ed.member_id.isin(flagged)].member_id.nunique()
    vetoed = ed[ed["class"] == "RED_FLAG"].member_id.nunique()
    unsafe_msgs = int((~worklist.member_message.map(message_is_safe)).sum())
    return bad, vetoed, unsafe_msgs


bad, vetoed, unsafe_msgs = safety_audit()


def header(title, sub):
    st.markdown(f'<div class="hero"><h1>{title}</h1><p>{sub}</p></div>', unsafe_allow_html=True)
    st.markdown(f'<div class="emerg">🚨 {EMERGENCY_LINE} This tool never blocks or discourages '
                f'emergency care.</div>', unsafe_allow_html=True)


# ------------------------------------------------------------------ sidebar
pages = ["📊 Overview", "📋 Worklist", "🛡️ Safety & Fairness", "ℹ️ About"]
if role == "admin":
    pages += ["🧾 Audit Log", "👥 User Management"]
with st.sidebar:
    st.markdown("### 🩺 CareBridge ED")
    st.caption(f"Signed in as **{user['name']}**  \nRole: `{role}`")
    page = st.radio("Navigate", pages, label_visibility="collapsed")
    st.divider()
    if st.button("Sign out"):
        logout()
        st.rerun()
    st.caption("Synthetic data. Demo only.")


# ------------------------------------------------------------------ pages
if page == "📊 Overview":
    header("Overview", "Patterns of potentially avoidable ED use and suggested next steps")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Members with ED visits", f"{ed.member_id.nunique():,}")
    c2.metric("On care-manager worklist", f"{len(wl):,}")
    c3.metric("Est. savings if redirected", f"${wl.est_savings_if_redirected.sum():,.0f}",
              help="Illustrative only (synthetic data).")
    c4.metric("Outreach done", f"{int((wl.status != 'Not contacted').sum()):,}")

    st.markdown(f'Safety check: <span class="pill {"ok" if bad == 0 else "bad"}">'
                f'{"PASS" if bad == 0 else "FAIL"}: {bad} flagged members with a red-flag visit</span>',
                unsafe_allow_html=True)
    st.write("")
    a, b = st.columns(2)
    with a:
        rec = wl.recommendation.value_counts().reset_index()
        rec.columns = ["Recommendation", "Members"]
        fig = px.pie(rec, names="Recommendation", values="Members", hole=.55,
                     color_discrete_sequence=COLORS, title="Recommended next step")
        st.plotly_chart(fig)
    with b:
        gap = wl.access_gap.value_counts().reset_index()
        gap.columns = ["Access gap", "Members"]
        fig = px.bar(gap, x="Members", y="Access gap", orientation="h", title="Why the pattern happens",
                     color_discrete_sequence=[TEAL])
        fig.update_layout(yaxis={"categoryorder": "total ascending"})
        st.plotly_chart(fig)
    cty = wl.groupby(["county", "recommendation"]).size().reset_index(name="Members")
    fig = px.bar(cty, x="county", y="Members", color="recommendation", title="Worklist by county",
                 color_discrete_sequence=COLORS)
    st.plotly_chart(fig)

elif page == "📋 Worklist":
    header("Care-manager worklist", "Every row needs human review before any outreach")
    f1, f2, f3, f4 = st.columns(4)
    county = f1.multiselect("County", sorted(wl.county.unique()))
    recs = f2.multiselect("Recommendation", sorted(wl.recommendation.unique()))
    gaps = f3.multiselect("Access gap", sorted(wl.access_gap.unique()))
    stat = f4.multiselect("Outreach status", STATUSES)
    view = wl.copy()
    if county: view = view[view.county.isin(county)]
    if recs: view = view[view.recommendation.isin(recs)]
    if gaps: view = view[view.access_gap.isin(gaps)]
    if stat: view = view[view.status.isin(stat)]
    search = st.text_input("Search member ID")
    if search.strip().isdigit():
        view = view[view.member_id == int(search)]

    st.caption(f"{len(view)} members shown")
    cols = ["member_id", "priority", "county", "access_gap", "recommendation", "status",
            "est_savings_if_redirected"]
    st.dataframe(view[cols], hide_index=True, column_config={
        "priority": st.column_config.ProgressColumn("Priority", min_value=0,
                                                    max_value=int(max(wl.priority.max(), 1))),
        "est_savings_if_redirected": st.column_config.NumberColumn("Est. savings", format="$%.0f")})
    if st.download_button("⬇️ Download filtered list (CSV)", view[cols].to_csv(index=False),
                          "worklist.csv", "text/csv"):
        auth.log_event(user["username"], "download_worklist", f"{len(view)} rows")

    st.divider()
    st.subheader("Member detail")
    if view.empty:
        st.info("No members match the filters.")
    else:
        mid = st.selectbox("Choose a member", view.member_id.tolist())
        m = wl[wl.member_id == mid].iloc[0]
        if st.session_state.get("last_viewed") != mid:
            auth.log_event(user["username"], "view_member", str(mid))
            st.session_state.last_viewed = mid
        l, r = st.columns([1.2, 1])
        with l:
            st.markdown(f'<div class="card"><b>Member {mid}</b> · {m.age} yrs · {m.sex} · '
                        f'{m.county} county · disability: {m.disability}<br><br>'
                        f'<b>Access gap:</b> {m.access_gap}<br>'
                        f'<b>Recommended step:</b> {m.recommendation}<br>'
                        f'<b>Why flagged:</b> {m.reasons}</div>', unsafe_allow_html=True)
            st.markdown("**Suggested member message (review before sending)**")
            st.markdown(f'<div class="msgbox">{m.member_message}</div>', unsafe_allow_html=True)
        with r:
            st.markdown("**Outreach**")
            if can_edit:
                with st.form("outreach"):
                    status = st.selectbox("Status", STATUSES, index=STATUSES.index(m.status))
                    note = st.text_area("Note (no clinical details)", height=90)
                    if st.form_submit_button("Save outreach"):
                        row = pd.DataFrame([{"member_id": mid, "status": status, "note": note,
                                             "by": user["username"],
                                             "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}])
                        os.makedirs("data", exist_ok=True)
                        row.to_csv(OUTREACH_FILE, mode="a", index=False,
                                   header=not os.path.exists(OUTREACH_FILE))
                        auth.log_event(user["username"], "save_outreach", f"{mid}: {status}")
                        st.success("Saved.")
                        st.rerun()
            else:
                st.info("Viewer role: read-only.")
        hist = ed[ed.member_id == mid][["date", "dx", "class", "hour", "cost"]].sort_values("date")
        st.markdown("**ED visit history**")
        st.dataframe(hist, hide_index=True)

elif page == "🛡️ Safety & Fairness":
    header("Safety & Fairness", "Live audits recomputed from the data every time")
    c1, c2, c3 = st.columns(3)
    c1.metric("Flagged members with a red-flag visit", bad, help="Must always be 0")
    c2.metric("Members vetoed (red-flag history)", f"{vetoed:,}",
              help="Never steered. Left alone by design.")
    c3.metric("Messages missing the emergency line", unsafe_msgs, help="Must always be 0")
    if bad == 0 and unsafe_msgs == 0:
        st.success("All safety gates passed.")
    else:
        st.error("A safety gate failed. Do not use this worklist until it is fixed.")

    st.subheader("Flag rate by group")
    st.caption("Large gaps (over 1.5x) may reflect access barriers, not behaviour. Review before acting.")
    m = members.merge(wl[["member_id"]].assign(flagged=True), on="member_id", how="left")
    m["flagged"] = m.flagged.fillna(False).astype(bool)
    m["age_band"] = pd.cut(m.age, [64, 74, 84, 120], labels=["65-74", "75-84", "85+"])
    m["disability"] = m.disability.map({0: "No", 1: "Yes"})
    tabs = st.tabs(["Age", "County", "Disability", "Sex"])
    for tab, col in zip(tabs, ["age_band", "county", "disability", "sex"]):
        with tab:
            rate = (m.groupby(col, observed=True).flagged.mean() * 100).round(1).reset_index()
            rate.columns = [col, "Flag rate %"]
            fig = px.bar(rate, x=col, y="Flag rate %", text="Flag rate %", color_discrete_sequence=[TEAL])
            st.plotly_chart(fig)
            if rate["Flag rate %"].min() > 0 and rate["Flag rate %"].max() / rate["Flag rate %"].min() > 1.5:
                st.warning("Gap above 1.5x. Needs review.")

elif page == "ℹ️ About":
    header("About CareBridge ED", "What it does, and what it will never do")
    st.markdown("""
**What it does**: reads past claims, finds repeat low-acuity ED patterns, works out the access gap
behind them, and suggests primary care, urgent care, telehealth or care management.

**What it never does**
- Never discourages or blocks emergency care. The ED is always an option.
- Never feeds claim denial, copays or prior authorisation.
- Never flags a member with any red-flag visit. When unsure, it does nothing.
- Never contacts anyone automatically. A care manager reviews every case.

**Limitations**
- Data is synthetic and Medicare-style (older adults only).
- Claims have no vitals or triage notes, so "avoidable" is an estimate made in hindsight.
- Thresholds and ICD-9 lists need clinical review before any real use.
""")

elif page == "🧾 Audit Log" and role == "admin":
    header("Audit log", "Who did what, and when")
    if os.path.exists(auth.AUDIT_FILE):
        log = pd.read_csv(auth.AUDIT_FILE).sort_values("timestamp", ascending=False)
        st.dataframe(log, hide_index=True)
    else:
        st.info("No events yet.")

elif page == "👥 User Management" and role == "admin":
    header("User management", "Create accounts and review who has access")
    users = auth.load_users()
    st.dataframe(pd.DataFrame([{"username": k, "name": v["name"], "role": v["role"]}
                               for k, v in users.items()]), hide_index=True)
    with st.form("newuser"):
        st.subheader("Add user")
        a, b = st.columns(2)
        nu, nn = a.text_input("Username"), b.text_input("Full name")
        nr = a.selectbox("Role", auth.ROLES, index=1)
        npw = b.text_input("Temporary password (min 8)", type="password")
        if st.form_submit_button("Create user"):
            try:
                auth.add_user(nu, npw, nr, nn)
                auth.log_event(user["username"], "create_user", f"{nu} ({nr})")
                st.success(f"Created {nu}.")
                st.rerun()
            except ValueError as e:
                st.error(str(e))
