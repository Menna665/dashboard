"""
Talent & Job Market Dashboard (Streamlit)
Run:  pip install -r requirements.txt  &&  streamlit run app.py

Design rules (from the team notes):
  * Every table is used at its own grain - no ad-hoc joins.
  * Repeated totals (total_role_jobs, cohort_total_talent, total_candidates, total_jobs)
    are taken ONCE per group, never summed over detail rows.
  * Real and Synthetic cohorts are never combined.
  * NULL != 0 : NULL gap -> "N/A", missing role skills -> "Skill data unavailable".
  * No salary KPIs / charts.
"""
import re
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

DATA = Path(r"E:\depi\Project\Final")   
NOT_SPECIFIED = "Not specified"

st.set_page_config(page_title="Talent & Job Market Dashboard", page_icon="📊", layout="wide")


# ----------------------------------------------------------------------------- data
@st.cache_data
def find_csv(name):
    path = DATA / f"{name}.csv"
    if not path.exists():
        raise FileNotFoundError(f"Missing CSV file: {path}")
    return path
def load():
    d = {n: pd.read_csv(find_csv(n)) for n in [
        "gold_market_demand", "gold_role_skills", "gold_talent_by_cohort",
        "gold_skill_gap_real", "gold_skill_gap_synthetic", "gold_data_quality"]}
    # text NULLs -> "Not specified" (e.g. sample_biggest_challenges)
    t = d["gold_talent_by_cohort"]
    for c in t.select_dtypes(exclude="number").columns:
        t[c] = t[c].fillna(NOT_SPECIFIED).replace("", NOT_SPECIFIED)
    for k in ("gold_skill_gap_real", "gold_skill_gap_synthetic"):
        g = d[k]
        for c in ("has_job_data", "measured"):
            g[c] = g[c].astype(str).str.lower().eq("true")
    return d


D = load()
market, rskills, talent = D["gold_market_demand"], D["gold_role_skills"], D["gold_talent_by_cohort"]
dq = D["gold_data_quality"]
ALL_ROLES = sorted(market["target_role"].unique())
SKILL_ROLES = sorted(rskills["target_role"].unique())


def scope(text):
    st.caption(f"ℹ️ **Data scope:** {text}")


def fmt(n):
    return f"{int(n):,}"


# ----------------------------------------------------------------------------- navigation
page = st.sidebar.radio("Page", [
    "1. Job Market Overview", "2. Most In-Demand Skills", "3. Skills by Job Role",
    "4. Talent & Skill Gap", "5. Data Quality"])
st.sidebar.markdown("---")
st.sidebar.caption("Figures reflect the available data only. Salaries are out of scope.")

# ============================================================================= 1. OVERVIEW
if page.startswith("1"):
    st.title("Job Market Overview")
    scope("`gold_market_demand` - job postings aggregated by role / source / country / location. "
          "Total jobs = SUM(jobs_count). Markets: Egypt, Arab region (non-Egypt), Global (AI Jobs). "
          "Sources differ in coverage, so cross-market comparisons are indicative only.")

    c1, c2, c3 = st.columns(3)
    mk = c1.multiselect("Market", sorted(market["market"].unique()), default=sorted(market["market"].unique()))
    rl = c2.multiselect("Role", ALL_ROLES, default=ALL_ROLES)
    sr = c3.multiselect("Source", sorted(market["source"].unique()), default=sorted(market["source"].unique()))
    f = market[market["market"].isin(mk) & market["target_role"].isin(rl) & market["source"].isin(sr)]

    if f.empty:
        st.warning("No data for the selected filters.")
        st.stop()

    k = st.columns(4)
    k[0].metric("Total jobs", fmt(f["jobs_count"].sum()))
    k[1].metric("Roles covered", f["target_role"].nunique())
    k[2].metric("Countries", f["country"].nunique())
    k[3].metric("Locations", f["location"].nunique())

    a, b = st.columns(2)
    by_market = f.groupby("market", as_index=False)["jobs_count"].sum()
    a.plotly_chart(px.bar(by_market, x="market", y="jobs_count", text_auto=True,
                          title="Jobs by market", labels={"jobs_count": "Jobs", "market": ""}),
                   width="stretch")
    by_src = f.groupby("source", as_index=False)["jobs_count"].sum()
    b.plotly_chart(px.pie(by_src, names="source", values="jobs_count", hole=.45, title="Jobs by source"),
                   width="stretch")

    by_role = f.groupby("target_role", as_index=False)["jobs_count"].sum().sort_values("jobs_count")
    st.plotly_chart(px.bar(by_role, x="jobs_count", y="target_role", orientation="h", text_auto=True,
                           title="Jobs by role", labels={"jobs_count": "Jobs", "target_role": ""}),
                    width="stretch")

    by_ctry = f.groupby("country", as_index=False)["jobs_count"].sum().sort_values("jobs_count", ascending=False).head(15)
    st.plotly_chart(px.bar(by_ctry, x="country", y="jobs_count", text_auto=True,
                           title="Top countries by jobs", labels={"jobs_count": "Jobs", "country": ""}),
                    width="stretch")

# ============================================================================= 2. SKILLS
elif page.startswith("2"):
    st.title("Most In-Demand Skills")
    scope(f"`gold_role_skills` - skill data exists for only **{len(SKILL_ROLES)} of {len(ALL_ROLES)} roles**. "
          "`jobs_with_skill` counts jobs mentioning the skill **inside these roles only**; "
          "it is NOT the skill's total demand across the whole market.")
    st.warning(f"Roles with skill data: {', '.join(SKILL_ROLES)}. "
               f"The other {len(ALL_ROLES) - len(SKILL_ROLES)} roles have no skill data.")

    roles = st.multiselect("Role (with skill data)", SKILL_ROLES, default=SKILL_ROLES)
    top_n = st.slider("Top N skills", 5, 30, 15)
    f = rskills[rskills["target_role"].isin(roles)]
    if f.empty:
        st.warning("Select at least one role.")
        st.stop()

    agg = (f.groupby("skill").agg(jobs_with_skill=("jobs_with_skill", "sum"),
                                  roles_present=("target_role", "nunique")).reset_index()
           .sort_values("jobs_with_skill", ascending=False))
    # total_role_jobs is repeated per skill row -> take once per role
    total_jobs_scope = f.drop_duplicates("target_role")["total_role_jobs"].sum()
    k = st.columns(3)
    k[0].metric("Jobs in selected roles", fmt(total_jobs_scope))
    k[1].metric("Distinct skills", fmt(agg["skill"].nunique()))
    k[2].metric("Roles selected", len(roles))

    top = agg.head(top_n).sort_values("jobs_with_skill")
    st.plotly_chart(px.bar(top, x="jobs_with_skill", y="skill", orientation="h", text_auto=True,
                           hover_data=["roles_present"],
                           title=f"Top {top_n} skills (jobs mentioning the skill, within selected roles only)",
                           labels={"jobs_with_skill": "Jobs with skill", "skill": ""}),
                    width="stretch")
    st.dataframe(agg.rename(columns={"jobs_with_skill": "Jobs with skill (selected roles only)",
                                     "roles_present": "Roles where skill appears"}),
                 width="stretch", hide_index=True)

# ============================================================================= 3. SKILLS BY ROLE
elif page.startswith("3"):
    st.title("Skills by Job Role")
    scope(f"`gold_role_skills` (skills) with `gold_market_demand` (role list). Skill data covers "
          f"{len(SKILL_ROLES)} of {len(ALL_ROLES)} roles. Missing data is not the same as 'no skills'.")

    role = st.selectbox("Role", ALL_ROLES)
    if role not in SKILL_ROLES:
        st.info("**Skill data unavailable** for this role. "
                "This reflects missing data, not an absence of required skills.")
    else:
        f = rskills[rskills["target_role"] == role].sort_values("market_demand_pct", ascending=False)
        total = f["total_role_jobs"].iloc[0]  # repeated column -> take once
        k = st.columns(2)
        k[0].metric("Jobs in role (skill dataset)", fmt(total))
        k[1].metric("Skills listed", len(f))
        top_n = st.slider("Top N skills", 5, min(40, len(f)) if len(f) > 5 else 5, min(15, len(f)))
        top = f.head(top_n).sort_values("market_demand_pct")
        st.plotly_chart(px.bar(top, x="market_demand_pct", y="skill", orientation="h", text_auto=".1f",
                               title=f"{role}: % of the role's jobs mentioning each skill",
                               labels={"market_demand_pct": "% of role jobs", "skill": ""}),
                        width="stretch")
        st.dataframe(f[["skill", "jobs_with_skill", "market_demand_pct"]], width="stretch", hide_index=True)

    st.subheader("Role coverage")
    cov = pd.DataFrame({"Role": ALL_ROLES})
    cov["Skill data"] = cov["Role"].map(lambda r: "Available" if r in SKILL_ROLES else "Skill data unavailable")
    st.dataframe(cov, width="stretch", hide_index=True)

# ============================================================================= 4. TALENT & GAP
elif page.startswith("4"):
    st.title("Talent & Skill Gap")
    cohort = st.radio("Cohort (never combined)", ["Real Survey", "Synthetic Data"], horizontal=True)
    is_real = cohort == "Real Survey"
    ctype = "real" if is_real else "synthetic"
    gap = D["gold_skill_gap_real" if is_real else "gold_skill_gap_synthetic"].copy()
    tal = talent[talent["cohort_type"] == ctype]

    if is_real:
        st.success("Showing **Real Survey** data only.")
    else:
        st.warning("Showing **Synthetic Data** only - simulated, not real respondents. Do not read as real-world results.")
    scope(f"`gold_talent_by_cohort` + `gold_skill_gap_{ctype}`. Gap = market_demand_pct - talent_supply_pct "
          "(positive = demand higher than supply). Gap is NULL when it cannot be computed; shown as N/A, never 0.")

    # ---- talent
    total_talent = tal["cohort_total_talent"].iloc[0]          # repeated column -> once
    w = (tal["avg_readiness"] * tal["talent_count"]).sum() / tal["talent_count"].sum()
    k = st.columns(4)
    k[0].metric("Total talent", fmt(total_talent))
    k[1].metric("Roles covered", tal["target_role"].nunique())
    k[2].metric("Governorates", tal["governorate"].nunique())
    k[3].metric("Avg readiness (weighted)", f"{w:.2f}")

    a, b = st.columns(2)
    by_role = tal.groupby("target_role", as_index=False)["talent_count"].sum().sort_values("talent_count")
    a.plotly_chart(px.bar(by_role, x="talent_count", y="target_role", orientation="h", text_auto=True,
                          title="Talent by target role", labels={"talent_count": "Talent", "target_role": ""}),
                   width="stretch")
    lvl = tal.groupby("skill_level", as_index=False)["talent_count"].sum()
    b.plotly_chart(px.pie(lvl, names="skill_level", values="talent_count", hole=.45, title="Skill level"),
                   width="stretch")
    gov = tal.groupby("governorate", as_index=False)["talent_count"].sum().sort_values("talent_count", ascending=False)
    st.plotly_chart(px.bar(gov, x="governorate", y="talent_count", text_auto=True, title="Talent by governorate",
                           labels={"talent_count": "Talent", "governorate": ""}), width="stretch")

    with st.expander("Learning methods & biggest challenges (sample text)"):
        st.dataframe(tal[["target_role", "governorate", "skill_level", "talent_count",
                          "sample_learning_methods", "sample_biggest_challenges"]],
                     width="stretch", hide_index=True)

    # ---- gap
    st.subheader("Skill gap")
    roles = sorted(gap["target_role"].unique())
    c1, c2 = st.columns(2)
    sel_roles = c1.multiselect("Role", roles, default=roles)
    statuses = sorted(gap["gap_status_label"].unique())
    sel_status = c2.multiselect("Gap status", statuses, default=statuses)
    g = gap[gap["target_role"].isin(sel_roles) & gap["gap_status_label"].isin(sel_status)]

    k = st.columns(4)
    k[0].metric("Skill rows", len(g))
    k[1].metric("Demand > supply", int((g["gap_status_label"] == "demand higher than supply").sum()))
    k[2].metric("Gap computed", int(g["skill_gap_pct"].notna().sum()))
    k[3].metric("Gap N/A", int(g["skill_gap_pct"].isna().sum()))

    valid = g.dropna(subset=["skill_gap_pct"]).copy()
    if valid.empty:
        st.info("No rows with a computable gap for this selection.")
    else:
        valid["label"] = valid["target_role"] + " - " + valid["skill"]
        valid = valid.sort_values("skill_gap_pct").tail(25)
        st.plotly_chart(px.bar(valid, x="skill_gap_pct", y="label", orientation="h", color="gap_status_label",
                               title="Skill gap (pp) - only rows where gap is computable",
                               labels={"skill_gap_pct": "Gap (market % - talent %)", "label": "",
                                       "gap_status_label": "Status"}), width="stretch")

    st.markdown("**Status meaning**")
    st.markdown(
        "- *demand higher than supply*: positive gap - market asks for it more than the cohort has it.\n"
        "- *supply equal to or higher than demand*: gap <= 0.\n"
        "- *skill held by students but not demanded in this role*: no job data for the role/skill, so the gap is N/A.\n"
        "- *not_measured (not in the form)*: skill wasn't asked in the survey, so supply is unknown (not zero).")

    show = g[["target_role", "skill", "total_candidates", "total_jobs", "market_demand_pct",
              "talent_supply_pct", "skill_gap_pct", "avg_readiness", "gap_status_label"]].copy()
    st.dataframe(show, width="stretch", hide_index=True,
                 column_config={"skill_gap_pct": st.column_config.NumberColumn("skill_gap_pct", format="%.2f"),
                                "market_demand_pct": st.column_config.NumberColumn(format="%.2f"),
                                "talent_supply_pct": st.column_config.NumberColumn(format="%.2f")})
    st.caption("Empty skill_gap_pct cells = N/A (not computable), not zero.")

# ============================================================================= 5. DATA QUALITY
else:
    st.title("Data Quality")
    scope("All results are based on the available data only. Row counts below are computed from the loaded files "
          "and compared with `gold_data_quality`.")

    loaded = {"gold_market_demand": market, "gold_role_skills": rskills, "gold_talent_by_cohort": talent,
              "gold_skill_gap_real": D["gold_skill_gap_real"], "gold_skill_gap_synthetic": D["gold_skill_gap_synthetic"]}
    rows = []
    for name, df in loaded.items():
        reported = dq.loc[dq["dataset_name"] == name, "row_count"]
        roles_n = df["target_role"].nunique()
        rows.append({"Dataset": name, "Rows (loaded)": len(df),
                     "Rows (reported)": int(reported.iloc[0]) if len(reported) else None,
                     "Roles covered": roles_n, "Roles in market data": len(ALL_ROLES),
                     "Missing values (cells)": int(df.isna().sum().sum()) + int((df.astype(str) == NOT_SPECIFIED).sum().sum())})
    tbl = pd.DataFrame(rows)
    tbl["Row count matches"] = tbl["Rows (loaded)"] == tbl["Rows (reported)"]
    st.dataframe(tbl, width="stretch", hide_index=True)

    note = dq.loc[dq["dataset_name"] == "gold_talent_by_cohort", "notes"].astype(str).iloc[0]
    valid = re.search(r"(\d+) valid responses", note)
    excl = re.search(r"(\d+) excluded", note)
    k = st.columns(4)
    k[0].metric("Valid responses (before exclusions)", valid.group(1) if valid else "n/a")
    k[1].metric("Excluded responses", excl.group(1) if excl else "n/a")
    k[2].metric("Real talent", fmt(talent[talent.cohort_type == "real"]["cohort_total_talent"].iloc[0]))
    k[3].metric("Synthetic talent", fmt(talent[talent.cohort_type == "synthetic"]["cohort_total_talent"].iloc[0]))
    st.caption("Exclusions: responses with unclear/empty role; 'Other' excluded from the cohort view.")

    st.subheader("Missing data")
    gr, gs = D["gold_skill_gap_real"], D["gold_skill_gap_synthetic"]
    miss = pd.DataFrame([
        {"Item": "Roles with skill data", "Value": f"{len(SKILL_ROLES)} of {len(ALL_ROLES)}"},
        {"Item": "Roles without skill data", "Value": ", ".join(sorted(set(ALL_ROLES) - set(SKILL_ROLES)))},
        {"Item": "Real gap rows with N/A gap", "Value": f"{int(gr.skill_gap_pct.isna().sum())} of {len(gr)}"},
        {"Item": "Synthetic gap rows with N/A gap", "Value": f"{int(gs.skill_gap_pct.isna().sum())} of {len(gs)}"},
        {"Item": "Real rows not measured in form", "Value": int((~gr.measured).sum())},
        {"Item": "Synthetic rows not measured in form", "Value": int((~gs.measured).sum())},
        {"Item": "Text NULLs shown as 'Not specified' (talent)",
         "Value": int((talent["sample_biggest_challenges"] == NOT_SPECIFIED).sum())},
    ])
    miss["Value"] = miss["Value"].astype(str)
    st.dataframe(miss, width="stretch", hide_index=True)

    # sanity check: the DQ note vs the real data
    note_rs = dq.loc[dq["dataset_name"] == "gold_role_skills", "notes"].astype(str).iloc[0]
    m = re.search(r"covers (\d+) of (\d+) roles", note_rs)
    if m and int(m.group(1)) != len(SKILL_ROLES):
        st.error(f"Mismatch: `gold_data_quality` says role_skills covers {m.group(1)} of {m.group(2)} roles, "
                 f"but the file actually contains {len(SKILL_ROLES)}. The dashboard uses the computed value.")

    st.subheader("Source: gold_data_quality")
    st.dataframe(dq, width="stretch", hide_index=True)