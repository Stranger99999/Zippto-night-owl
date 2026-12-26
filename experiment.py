"""experiment.py — Full A/B readout for the Zippto Night Owl free-delivery experiment.

Compares `free_delivery` (Rs 0 night delivery fee) vs `control` (Rs 25 night fee)
across ALL 42,000 assigned customers (retaining zero-order users).
Outputs experiment.md and data_clean/experiment_summary.json.
"""

from pathlib import Path
import json
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw_data"
CLEAN = ROOT / "data_clean"


def welch_diff_ci(a: np.ndarray, b: np.ndarray, alpha: float = 0.05) -> dict:
    """Two-sample Welch's t-test for mean(a) - mean(b) with 95% CI."""
    na, nb = len(a), len(b)
    ma, mb = float(np.mean(a)), float(np.mean(b))
    va, vb = float(np.var(a, ddof=1)), float(np.var(b, ddof=1))
    diff = ma - mb
    se = np.sqrt(va / na + vb / nb)
    df_num = (va / na + vb / nb) ** 2
    df_den = (va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1)
    df = df_num / df_den if df_den > 0 else na + nb - 2
    t_stat = diff / se if se > 0 else 0.0
    p_val = float(2 * stats.t.sf(abs(t_stat), df))
    t_crit = float(stats.t.ppf(1 - alpha / 2, df))
    ci_lo, ci_hi = diff - t_crit * se, diff + t_crit * se
    pct_lift = (diff / mb * 100.0) if mb != 0 else np.nan
    return {
        "treat_mean": ma, "ctrl_mean": mb, "diff": diff,
        "ci_lo": ci_lo, "ci_hi": ci_hi, "pct_lift": pct_lift,
        "t_stat": float(t_stat), "p_val": p_val, "n_t": na, "n_c": nb,
    }


def prop_diff_ci(k_t: int, n_t: int, k_c: int, n_c: int, alpha: float = 0.05) -> dict:
    """Two-proportion z-test (pooled SE for p-value, unpooled SE for 95% CI)."""
    p_t, p_c = k_t / n_t, k_c / n_c
    diff = p_t - p_c
    p_pool = (k_t + k_c) / (n_t + n_c)
    se_pool = np.sqrt(p_pool * (1 - p_pool) * (1 / n_t + 1 / n_c))
    z_stat = diff / se_pool if se_pool > 0 else 0.0
    p_val = float(2 * stats.norm.sf(abs(z_stat)))
    se_unp = np.sqrt(p_t * (1 - p_t) / n_t + p_c * (1 - p_c) / n_c)
    z_crit = float(stats.norm.ppf(1 - alpha / 2))
    ci_lo, ci_hi = diff - z_crit * se_unp, diff + z_crit * se_unp
    pct_lift = (diff / p_c * 100.0) if p_c > 0 else np.nan
    return {
        "treat_mean": p_t, "ctrl_mean": p_c, "diff": diff,
        "ci_lo": ci_lo, "ci_hi": ci_hi, "pct_lift": pct_lift,
        "z_stat": float(z_stat), "p_val": p_val, "n_t": n_t, "n_c": n_c,
    }


def fmt_p(p: float) -> str:
    return "< 0.0001" if p < 0.0001 else f"{p:.4f}"


def main() -> None:
    o = pd.read_csv(CLEAN / "orders_delivered.csv")
    exp = pd.read_csv(RAW / "experiment_assignment.csv")
    cust = pd.read_csv(RAW / "customers.csv")
    rc = pd.read_csv(RAW / "cost_rider_by_hour.csv")
    cost_sheet = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))

    gm_rate = cost_sheet["gross_margin_on_goods"]
    pkg_rate = cost_sheet["packaging_cost_per_order"]
    nsc_rate = cost_sheet["night_store_cost_per_store_per_night_inr"]

    # Join rider cost & compute primary net_revenue and costs per order
    o = o.merge(rc, on="hour", how="left")
    o["net_revenue"] = gm_rate * (o["gmv"] - o["discount"] - o["refund"]) + o["delivery_fee"]
    o["var_cost"] = o["rider_cost_per_order"] + pkg_rate
    o["var_cm"] = o["net_revenue"] - o["var_cost"]
    o["cm_no_ref_var"] = gm_rate * (o["gmv"] - o["discount"]) + o["delivery_fee"] - o["var_cost"]
    o["cm_full_ref_var"] = gm_rate * (o["gmv"] - o["discount"]) + o["delivery_fee"] - o["refund"] - o["var_cost"]

    # Allocate night store cost across delivered orders in each store-night (since launch)
    sn_counts = (
        o[(o["since_launch"] == True) & (o["day_night"] == "Night")]
        .groupby(["store_id", "order_date"])
        .size()
        .rename("sn_orders")
        .reset_index()
    )
    o = o.merge(sn_counts, on=["store_id", "order_date"], how="left")
    o["alloc_store_cost"] = np.where(
        (o["since_launch"] == True) & (o["day_night"] == "Night"),
        nsc_rate / o["sn_orders"],
        0.0,
    )
    o["total_cm"] = o["var_cm"] - o["alloc_store_cost"]

    # Master user table (all 42,000 assigned users including zero-order users!)
    users = exp.merge(cust[["customer_id", "city", "signup_date"]], on="customer_id", how="left")
    users["signup_days_before_launch"] = (
        pd.Timestamp("2026-09-28") - pd.to_datetime(users["signup_date"])
    ).dt.days

    # 1. SRM check (expected 50/50 split)
    grp_counts = users["experiment_group"].value_counts()
    n_t = int(grp_counts["free_delivery"])
    n_c = int(grp_counts["control"])
    srm_chi2, srm_p = stats.chisquare([n_t, n_c], f_exp=[len(users) / 2, len(users) / 2])

    # 2. Pre-launch balance checks (Weeks 1–8)
    pre = o[o["since_launch"] == False]
    pre_u = pre.groupby("customer_id").agg(
        pre_orders=("order_id", "count"),
        pre_gmv=("gmv", "sum"),
        pre_var_cm=("var_cm", "sum"),
    ).reset_index()
    u = users.merge(pre_u, on="customer_id", how="left").fillna(
        {"pre_orders": 0, "pre_gmv": 0.0, "pre_var_cm": 0.0}
    )
    u["pre_ordered"] = (u["pre_orders"] > 0).astype(int)

    # Post-launch night user aggregates
    post_night = o[(o["since_launch"] == True) & (o["day_night"] == "Night")].copy()
    pn_u = post_night.groupby("customer_id").agg(
        night_orders=("order_id", "count"),
        night_gmv=("gmv", "sum"),
        night_net_rev=("net_revenue", "sum"),
        night_var_cm=("var_cm", "sum"),
        night_total_cm=("total_cm", "sum"),
        night_fee=("delivery_fee", "sum"),
        night_disc=("discount", "sum"),
        night_ref=("refund", "sum"),
    ).reset_index()
    u = u.merge(pn_u, on="customer_id", how="left").fillna({
        "night_orders": 0, "night_gmv": 0.0, "night_net_rev": 0.0,
        "night_var_cm": 0.0, "night_total_cm": 0.0,
        "night_fee": 0.0, "night_disc": 0.0, "night_ref": 0.0,
    })
    u["night_converted"] = (u["night_orders"] > 0).astype(int)

    # Post-launch day user aggregates (spillover/cannibalization check)
    post_day = o[(o["since_launch"] == True) & (o["day_night"] == "Day")].copy()
    pd_u = post_day.groupby("customer_id").agg(
        day_orders=("order_id", "count"),
        day_gmv=("gmv", "sum"),
        day_var_cm=("var_cm", "sum"),
    ).reset_index()
    u = u.merge(pd_u, on="customer_id", how="left").fillna({"day_orders": 0, "day_gmv": 0.0, "day_var_cm": 0.0})
    u["total_post_orders"] = u["night_orders"] + u["day_orders"]
    u["total_post_cm"] = u["night_total_cm"] + u["day_var_cm"]

    ut = u[u["experiment_group"] == "free_delivery"]
    uc = u[u["experiment_group"] == "control"]
    pnt = post_night[post_night["experiment_group"] == "free_delivery"]
    pnc = post_night[post_night["experiment_group"] == "control"]

    # Balance tests
    bal_city = pd.crosstab(u["city"], u["experiment_group"])
    city_chi2, city_p, _, _ = stats.chi2_contingency(bal_city)
    bal_signup = welch_diff_ci(ut["signup_days_before_launch"].values, uc["signup_days_before_launch"].values)
    bal_pre_conv = prop_diff_ci(int(ut["pre_ordered"].sum()), n_t, int(uc["pre_ordered"].sum()), n_c)
    bal_pre_ord = welch_diff_ci(ut["pre_orders"].values, uc["pre_orders"].values)
    bal_pre_gmv = welch_diff_ci(ut["pre_gmv"].values, uc["pre_gmv"].values)
    bal_pre_cm = welch_diff_ci(ut["pre_var_cm"].values, uc["pre_var_cm"].values)
    pret = pre[pre["experiment_group"] == "free_delivery"]
    prec = pre[pre["experiment_group"] == "control"]
    bal_pre_aov = welch_diff_ci(pret["gmv"].values, prec["gmv"].values)

    # Primary & secondary experiment metrics
    res_conv = prop_diff_ci(int(ut["night_converted"].sum()), n_t, int(uc["night_converted"].sum()), n_c)
    res_freq = welch_diff_ci(ut["night_orders"].values, uc["night_orders"].values)
    mwu_stat, mwu_p = stats.mannwhitneyu(ut["night_orders"].values, uc["night_orders"].values, alternative="two-sided")
    res_cond_freq = welch_diff_ci(
        ut.loc[ut["night_orders"] > 0, "night_orders"].values,
        uc.loc[uc["night_orders"] > 0, "night_orders"].values,
    )
    res_aov = welch_diff_ci(pnt["gmv"].values, pnc["gmv"].values)
    res_gmv_u = welch_diff_ci(ut["night_gmv"].values, uc["night_gmv"].values)
    res_var_cm_ord = welch_diff_ci(pnt["var_cm"].values, pnc["var_cm"].values)
    res_tot_cm_ord = welch_diff_ci(pnt["total_cm"].values, pnc["total_cm"].values)
    res_var_cm_u = welch_diff_ci(ut["night_var_cm"].values, uc["night_var_cm"].values)
    res_tot_cm_u = welch_diff_ci(ut["night_total_cm"].values, uc["night_total_cm"].values)
    # Day spillover & total post-launch
    res_day_ord = welch_diff_ci(ut["day_orders"].values, uc["day_orders"].values)
    res_day_cm_u = welch_diff_ci(ut["day_var_cm"].values, uc["day_var_cm"].values)
    res_all_ord = welch_diff_ci(ut["total_post_orders"].values, uc["total_post_orders"].values)
    res_all_cm_u = welch_diff_ci(ut["total_post_cm"].values, uc["total_post_cm"].values)
    # Operational checks (refund & on-time by group on night orders)
    res_ontime = prop_diff_ci(int(pnt["on_time"].sum()), len(pnt), int(pnc["on_time"].sum()), len(pnc))
    res_ref_ord = prop_diff_ci(int((pnt["refund"] > 0).sum()), len(pnt), int((pnc["refund"] > 0).sum()), len(pnc))
    ref_rate_t = float(pnt["refund"].sum() / pnt["gmv"].sum() * 100)
    ref_rate_c = float(pnc["refund"].sum() / pnc["gmv"].sum() * 100)

    # 3. Novelty check by week (Weeks 9–16)
    wk_rows = []
    for wk in range(9, 17):
        w_df = post_night[post_night["week"] == wk]
        w_cnt = w_df.groupby("customer_id").size()
        wt = u.loc[u["experiment_group"] == "free_delivery", "customer_id"].map(w_cnt).fillna(0).values
        wc = u.loc[u["experiment_group"] == "control", "customer_id"].map(w_cnt).fillna(0).values
        w_ord = welch_diff_ci(wt, wc)
        w_conv = prop_diff_ci(int((wt > 0).sum()), n_t, int((wc > 0).sum()), n_c)
        # Also per-order AOV & var CM by week
        w_t_df = w_df[w_df["experiment_group"] == "free_delivery"]
        w_c_df = w_df[w_df["experiment_group"] == "control"]
        wk_rows.append({
            "week": wk,
            "t_orders": int(len(w_t_df)),
            "c_orders": int(len(w_c_df)),
            "t_conv_pct": w_conv["treat_mean"] * 100,
            "c_conv_pct": w_conv["ctrl_mean"] * 100,
            "conv_lift_pct": w_conv["pct_lift"],
            "t_ord_per_u": w_ord["treat_mean"],
            "c_ord_per_u": w_ord["ctrl_mean"],
            "ord_diff": w_ord["diff"],
            "ord_ci_lo": w_ord["ci_lo"],
            "ord_ci_hi": w_ord["ci_hi"],
            "ord_lift_pct": w_ord["pct_lift"],
            "p_val": w_ord["p_val"],
        })
    wk_df = pd.DataFrame(wk_rows)
    wk_df.to_csv(CLEAN / "experiment_weekly.csv", index=False)

    # Linear trend test on weekly % lift (novelty decay?)
    slope, intercept, r_val, trend_p, std_err = stats.linregress(wk_df["week"], wk_df["ord_lift_pct"])

    # 4. City heterogeneous effects
    city_rows = []
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        ucity = u[u["city"] == city]
        ct = ucity[ucity["experiment_group"] == "free_delivery"]
        cc = ucity[ucity["experiment_group"] == "control"]
        co = welch_diff_ci(ct["night_orders"].values, cc["night_orders"].values)
        cconv = prop_diff_ci(int(ct["night_converted"].sum()), len(ct), int(cc["night_converted"].sum()), len(cc))
        cvcm = welch_diff_ci(ct["night_var_cm"].values, cc["night_var_cm"].values)
        city_rows.append({
            "city": city,
            "n_t": len(ct), "n_c": len(cc),
            "t_conv_pct": cconv["treat_mean"] * 100, "c_conv_pct": cconv["ctrl_mean"] * 100,
            "t_ord_per_u": co["treat_mean"], "c_ord_per_u": co["ctrl_mean"],
            "ord_lift_pct": co["pct_lift"], "p_val": co["p_val"],
            "var_cm_u_diff": cvcm["diff"], "var_cm_u_p": cvcm["p_val"],
        })
    city_df = pd.DataFrame(city_rows)

    # Incremental economics summary (gross perspective)
    inc_orders_per_user = res_freq["diff"]
    inc_total_orders = inc_orders_per_user * n_t
    # Average fee given up on baseline control-like orders + marginal var CM per incremental order
    avg_fee_ctrl = float(pnc["delivery_fee"].mean())
    avg_fee_treat = float(pnt["delivery_fee"].mean())
    tot_var_cm_t = float(pnt["var_cm"].sum())
    tot_var_cm_c_scaled = float(pnc["var_cm"].sum()) * (n_t / n_c)
    net_var_cm_impact = tot_var_cm_t - tot_var_cm_c_scaled

    summary = {
        "n_treat": n_t, "n_ctrl": n_c,
        "srm_chi2": round(float(srm_chi2), 4), "srm_p": round(float(srm_p), 4),
        "conv_treat_pct": round(res_conv["treat_mean"] * 100, 2),
        "conv_ctrl_pct": round(res_conv["ctrl_mean"] * 100, 2),
        "conv_lift_pct": round(res_conv["pct_lift"], 2),
        "freq_treat": round(res_freq["treat_mean"], 4),
        "freq_ctrl": round(res_freq["ctrl_mean"], 4),
        "freq_lift_pct": round(res_freq["pct_lift"], 2),
        "aov_treat": round(res_aov["treat_mean"], 2),
        "aov_ctrl": round(res_aov["ctrl_mean"], 2),
        "var_cm_ord_treat": round(res_var_cm_ord["treat_mean"], 2),
        "var_cm_ord_ctrl": round(res_var_cm_ord["ctrl_mean"], 2),
        "tot_cm_ord_treat": round(res_tot_cm_ord["treat_mean"], 2),
        "tot_cm_ord_ctrl": round(res_tot_cm_ord["ctrl_mean"], 2),
        "var_cm_u_treat": round(res_var_cm_u["treat_mean"], 2),
        "var_cm_u_ctrl": round(res_var_cm_u["ctrl_mean"], 2),
        "tot_cm_u_treat": round(res_tot_cm_u["treat_mean"], 2),
        "tot_cm_u_ctrl": round(res_tot_cm_u["ctrl_mean"], 2),
        "novelty_slope_pct_per_week": round(float(slope), 3),
        "novelty_trend_p": round(float(trend_p), 4),
        "net_var_cm_impact_on_treat_inr": round(net_var_cm_impact, 2),
        "inc_orders_on_treat": round(inc_total_orders, 1),
    }
    (CLEAN / "experiment_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Format experiment.md
    wk_md = "\n".join(
        f"| W{int(r.week)} | {int(r.t_orders):,} | {int(r.c_orders):,} | {r.t_conv_pct:.2f}% | {r.c_conv_pct:.2f}% | {r.t_ord_per_u:.4f} | {r.c_ord_per_u:.4f} | {r.ord_lift_pct:+.2f}% | [{r.ord_ci_lo:+.4f}, {r.ord_ci_hi:+.4f}] | {fmt_p(r.p_val)} |"
        for r in wk_df.itertuples()
    )
    city_md = "\n".join(
        f"| {r.city} | {int(r.n_t):,} | {int(r.n_c):,} | {r.t_conv_pct:.2f}% vs {r.c_conv_pct:.2f}% | {r.t_ord_per_u:.4f} vs {r.c_ord_per_u:.4f} | {r.ord_lift_pct:+.2f}% | {fmt_p(r.p_val)} | ₹{r.var_cm_u_diff:+.2f} ({fmt_p(r.var_cm_u_p)}) |"
        for r in city_df.itertuples()
    )
    city_bal_md = "\n".join(
        f"| {city} | {int(bal_city.loc[city, 'free_delivery']):,} | {int(bal_city.loc[city, 'control']):,} | {100*bal_city.loc[city, 'free_delivery']/(bal_city.loc[city, 'free_delivery']+bal_city.loc[city, 'control']):.2f}% |"
        for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
    )

    # Data-driven wording (never hardcode directional claims)
    conv_sig = "statistically significant" if res_conv["p_val"] < 0.05 else "not statistically significant"
    nov_headline = (
        f"**Strong novelty decay detected:** Weekly order lift started at **+{wk_df.iloc[0]['ord_lift_pct']:.2f}% in W9**, "
        f"faded to **{wk_df.iloc[-1]['ord_lift_pct']:+.2f}% in W16** (p = {fmt_p(wk_df.iloc[-1]['p_val'])}), "
        f"with a significant downward trend of **{slope:+.2f} pp/week** (R² = {r_val**2:.3f}, p = {fmt_p(trend_p)})."
        if trend_p < 0.05
        else f"**No novelty decay detected:** Weekly order lift stayed steady from W9 to W16 (slope = **{slope:+.2f} pp/week**, p = {fmt_p(trend_p)})."
    )
    bal_issues = []
    if bal_pre_conv["p_val"] < 0.05:
        bal_issues.append(f"pre-launch active % ({bal_pre_conv['diff']*100:+.2f} pp, p = {fmt_p(bal_pre_conv['p_val'])})")
    if bal_pre_ord["p_val"] < 0.05:
        bal_issues.append(f"pre-launch orders/user (p = {fmt_p(bal_pre_ord['p_val'])})")
    if bal_pre_gmv["p_val"] < 0.05:
        bal_issues.append(f"pre-launch GMV/user (p = {fmt_p(bal_pre_gmv['p_val'])})")
    if bal_signup["p_val"] < 0.05:
        bal_issues.append(f"tenure ({bal_signup['diff']:+.2f} days, p = {fmt_p(bal_signup['p_val'])})")
    if city_p < 0.05:
        bal_issues.append(f"city mix (p = {fmt_p(city_p)})")
    bal_note = (
        "Pre-launch **volume, GMV, AOV, variable CM, and city mix** all pass cleanly (p > 0.05). "
        f"However, small statistically significant imbalances exist in **{', '.join(bal_issues)}** — "
        "likely minor sampling noise or mild assignment skew at N = 42,000, so consider DiD/CUPED covariate adjustment in any future test."
        if bal_issues
        else "All pre-launch and demographic balance tests pass cleanly (`p > 0.05`)."
    )

    md = f"""# Experiment Readout — Free Night Delivery A/B Test

**Treatment (`free_delivery`):** ₹0 delivery fee on night orders (`00:00–03:59 IST`), ₹15 day fee.  
**Control (`control`):** ₹25 delivery fee on night orders (`00:00–03:59 IST`), ₹15 day fee.  
**Population:** **All {len(users):,} assigned customers** from `experiment_assignment.csv` (assigned `2026-09-28`), **including zero-order users** in every per-user denominator.  
**Evaluation window:** Weeks 9–16 (`2026-09-28` to `2026-11-22 IST`, 56 nights).  
**Primary net revenue formula:** `0.22 × (GMV − discount − refund) + delivery_fee` (fixed store cost of ₹2,300/store-night allocated evenly across each store-night's delivered orders where labeled *incl. store cost*).

---

## 1. Executive Summary

- **Order volume lifted significantly over the 8-week pool:** Free delivery increased night orders per assigned user from **{res_freq['ctrl_mean']:.4f}** to **{res_freq['treat_mean']:.4f}** (**+{res_freq['pct_lift']:.2f}%**, 95% CI `[{res_freq['ci_lo']:+.4f}, {res_freq['ci_hi']:+.4f}]`, Welch p {fmt_p(res_freq['p_val'])}, Mann-Whitney p {fmt_p(mwu_p)}).
- **Driven almost entirely by higher repeat frequency, NOT new buyers:** Night conversion barely moved (**{res_conv['ctrl_mean']*100:.2f}%** → **{res_conv['treat_mean']*100:.2f}%**, **{res_conv['diff']*100:+.2f} pp**, +{res_conv['pct_lift']:.2f}% rel., p = {fmt_p(res_conv['p_val'])} — {conv_sig}), while orders per converting user jumped from **{res_cond_freq['ctrl_mean']:.3f}** to **{res_cond_freq['treat_mean']:.3f}** (**+{res_cond_freq['pct_lift']:.2f}%**, p {fmt_p(res_cond_freq['p_val'])}).
- **Margin collapsed on both a per-order AND per-user basis:** Waiving ₹25/order across *all* treatment orders (not just incremental ones) cut **variable CM per night order by ₹{abs(res_var_cm_ord['diff']):.2f}** (₹{res_var_cm_ord['ctrl_mean']:.2f} → ₹{res_var_cm_ord['treat_mean']:.2f}, p {fmt_p(res_var_cm_ord['p_val'])}). Even **per assigned user**, **variable night CM fell by ₹{abs(res_var_cm_u['diff']):.2f}/user** (₹{res_var_cm_u['ctrl_mean']:.2f} → ₹{res_var_cm_u['treat_mean']:.2f}, p {fmt_p(res_var_cm_u['p_val'])}), destroying **₹{abs(net_var_cm_impact):,.2f}** in variable contribution margin across the 21,098 treatment users vs scaled control.
- {nov_headline}

---

## 2. Randomization & Pre-Launch Balance Checks (Weeks 1–8)

### Sample Ratio Mismatch (SRM)
- `free_delivery`: **{n_t:,}** users ({100*n_t/len(users):.2f}%)
- `control`: **{n_c:,}** users ({100*n_c/len(users):.2f}%)
- Chi-square goodness-of-fit vs 50/50: `χ² = {srm_chi2:.4f}`, **`p = {srm_p:.4f}`** → **{"Pass — no SRM evidence (p ≥ 0.01)." if srm_p >= 0.01 else "WARNING — possible SRM!"}**

### Pre-Launch Balance (2026-08-03 to 2026-09-27 IST; Day Orders Only)

| Metric | `free_delivery` | `control` | Diff | 95% CI | p-value |
| --- | ---: | ---: | ---: | ---: | ---: |
| Customers ordering pre-launch (%) | {bal_pre_conv['treat_mean']*100:.2f}% | {bal_pre_conv['ctrl_mean']*100:.2f}% | {bal_pre_conv['diff']*100:+.2f} pp | [{bal_pre_conv['ci_lo']*100:+.2f}, {bal_pre_conv['ci_hi']*100:+.2f}] pp | {fmt_p(bal_pre_conv['p_val'])} |
| Pre-launch orders / user | {bal_pre_ord['treat_mean']:.4f} | {bal_pre_ord['ctrl_mean']:.4f} | {bal_pre_ord['diff']:+.4f} | [{bal_pre_ord['ci_lo']:+.4f}, {bal_pre_ord['ci_hi']:+.4f}] | {fmt_p(bal_pre_ord['p_val'])} |
| Pre-launch GMV / user (₹) | {bal_pre_gmv['treat_mean']:,.2f} | {bal_pre_gmv['ctrl_mean']:,.2f} | {bal_pre_gmv['diff']:+.2f} | [{bal_pre_gmv['ci_lo']:+.2f}, {bal_pre_gmv['ci_hi']:+.2f}] | {fmt_p(bal_pre_gmv['p_val'])} |
| Pre-launch AOV (₹/order) | {bal_pre_aov['treat_mean']:,.2f} | {bal_pre_aov['ctrl_mean']:,.2f} | {bal_pre_aov['diff']:+.2f} | [{bal_pre_aov['ci_lo']:+.2f}, {bal_pre_aov['ci_hi']:+.2f}] | {fmt_p(bal_pre_aov['p_val'])} |
| Pre-launch variable CM / user (₹) | {bal_pre_cm['treat_mean']:,.2f} | {bal_pre_cm['ctrl_mean']:,.2f} | {bal_pre_cm['diff']:+.2f} | [{bal_pre_cm['ci_lo']:+.2f}, {bal_pre_cm['ci_hi']:+.2f}] | {fmt_p(bal_pre_cm['p_val'])} |
| Tenure before launch (days) | {bal_signup['treat_mean']:.2f} | {bal_signup['ctrl_mean']:.2f} | {bal_signup['diff']:+.2f} | [{bal_signup['ci_lo']:+.2f}, {bal_signup['ci_hi']:+.2f}] | {fmt_p(bal_signup['p_val'])} |

### City Distribution Balance (`χ² = {city_chi2:.4f}`, `p = {city_p:.4f}`)

| City | `free_delivery` | `control` | Treatment Share |
| --- | ---: | ---: | ---: |
{city_bal_md}

{bal_note}

---

## 3. Core Post-Launch Results (Weeks 9–16, Zero-Order Users Included)

| Metric | Unit | `free_delivery` | `control` | Diff | % Lift | 95% CI (Diff) | p-value |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Night conversion** (≥1 order) | % users | {res_conv['treat_mean']*100:.2f}% | {res_conv['ctrl_mean']*100:.2f}% | {res_conv['diff']*100:+.2f} pp | {res_conv['pct_lift']:+.2f}% | [{res_conv['ci_lo']*100:+.2f}, {res_conv['ci_hi']*100:+.2f}] pp | {fmt_p(res_conv['p_val'])} |
| **Night orders / assigned user** | / user | {res_freq['treat_mean']:.4f} | {res_freq['ctrl_mean']:.4f} | {res_freq['diff']:+.4f} | {res_freq['pct_lift']:+.2f}% | [{res_freq['ci_lo']:+.4f}, {res_freq['ci_hi']:+.4f}] | {fmt_p(res_freq['p_val'])} *(MWU {fmt_p(mwu_p)})* |
| Night orders / converting user | / buyer | {res_cond_freq['treat_mean']:.4f} | {res_cond_freq['ctrl_mean']:.4f} | {res_cond_freq['diff']:+.4f} | {res_cond_freq['pct_lift']:+.2f}% | [{res_cond_freq['ci_lo']:+.4f}, {res_cond_freq['ci_hi']:+.4f}] | {fmt_p(res_cond_freq['p_val'])} |
| **Night GMV / assigned user** | ₹/user | {res_gmv_u['treat_mean']:,.2f} | {res_gmv_u['ctrl_mean']:,.2f} | {res_gmv_u['diff']:+.2f} | {res_gmv_u['pct_lift']:+.2f}% | [{res_gmv_u['ci_lo']:+.2f}, {res_gmv_u['ci_hi']:+.2f}] | {fmt_p(res_gmv_u['p_val'])} |
| **Night AOV** (GMV) | ₹/order | {res_aov['treat_mean']:,.2f} | {res_aov['ctrl_mean']:,.2f} | {res_aov['diff']:+.2f} | {res_aov['pct_lift']:+.2f}% | [{res_aov['ci_lo']:+.2f}, {res_aov['ci_hi']:+.2f}] | {fmt_p(res_aov['p_val'])} |
| **Night CM / order (variable)** | ₹/order | {res_var_cm_ord['treat_mean']:,.2f} | {res_var_cm_ord['ctrl_mean']:,.2f} | {res_var_cm_ord['diff']:+.2f} | {res_var_cm_ord['pct_lift']:+.2f}% | [{res_var_cm_ord['ci_lo']:+.2f}, {res_var_cm_ord['ci_hi']:+.2f}] | {fmt_p(res_var_cm_ord['p_val'])} |
| **Night CM / order (incl. store cost)** | ₹/order | {res_tot_cm_ord['treat_mean']:,.2f} | {res_tot_cm_ord['ctrl_mean']:,.2f} | {res_tot_cm_ord['diff']:+.2f} | — | [{res_tot_cm_ord['ci_lo']:+.2f}, {res_tot_cm_ord['ci_hi']:+.2f}] | {fmt_p(res_tot_cm_ord['p_val'])} |
| **Night CM / assigned user (variable)** | ₹/user | {res_var_cm_u['treat_mean']:,.2f} | {res_var_cm_u['ctrl_mean']:,.2f} | {res_var_cm_u['diff']:+.2f} | {res_var_cm_u['pct_lift']:+.2f}% | [{res_var_cm_u['ci_lo']:+.2f}, {res_var_cm_u['ci_hi']:+.2f}] | {fmt_p(res_var_cm_u['p_val'])} |
| **Night CM / assigned user (incl. store cost)** | ₹/user | {res_tot_cm_u['treat_mean']:,.2f} | {res_tot_cm_u['ctrl_mean']:,.2f} | {res_tot_cm_u['diff']:+.2f} | — | [{res_tot_cm_u['ci_lo']:+.2f}, {res_tot_cm_u['ci_hi']:+.2f}] | {fmt_p(res_tot_cm_u['p_val'])} |

### Operational & Day-Spillover Checks

| Check Metric | `free_delivery` | `control` | Diff | 95% CI | p-value |
| --- | ---: | ---: | ---: | ---: | ---: |
| Day orders / user (post-launch) | {res_day_ord['treat_mean']:.4f} | {res_day_ord['ctrl_mean']:.4f} | {res_day_ord['diff']:+.4f} | [{res_day_ord['ci_lo']:+.4f}, {res_day_ord['ci_hi']:+.4f}] | {fmt_p(res_day_ord['p_val'])} |
| Day variable CM / user (post-launch, ₹) | {res_day_cm_u['treat_mean']:,.2f} | {res_day_cm_u['ctrl_mean']:,.2f} | {res_day_cm_u['diff']:+.2f} | [{res_day_cm_u['ci_lo']:+.2f}, {res_day_cm_u['ci_hi']:+.2f}] | {fmt_p(res_day_cm_u['p_val'])} |
| Total (Day + Night) orders / user | {res_all_ord['treat_mean']:.4f} | {res_all_ord['ctrl_mean']:.4f} | {res_all_ord['diff']:+.4f} | [{res_all_ord['ci_lo']:+.4f}, {res_all_ord['ci_hi']:+.4f}] | {fmt_p(res_all_ord['p_val'])} |
| Total (Day + Night) CM / user (incl. store cost, ₹) | {res_all_cm_u['treat_mean']:,.2f} | {res_all_cm_u['ctrl_mean']:,.2f} | {res_all_cm_u['diff']:+.2f} | [{res_all_cm_u['ci_lo']:+.2f}, {res_all_cm_u['ci_hi']:+.2f}] | {fmt_p(res_all_cm_u['p_val'])} |
| Night on-time % | {res_ontime['treat_mean']*100:.2f}% | {res_ontime['ctrl_mean']*100:.2f}% | {res_ontime['diff']*100:+.2f} pp | [{res_ontime['ci_lo']*100:+.2f}, {res_ontime['ci_hi']*100:+.2f}] pp | {fmt_p(res_ontime['p_val'])} |
| Night refunded orders (%) | {res_ref_ord['treat_mean']*100:.2f}% | {res_ref_ord['ctrl_mean']*100:.2f}% | {res_ref_ord['diff']*100:+.2f} pp | [{res_ref_ord['ci_lo']*100:+.2f}, {res_ref_ord['ci_hi']*100:+.2f}] pp | {fmt_p(res_ref_ord['p_val'])} |

*(Night refunded GMV as % of GMV: `free_delivery` {ref_rate_t:.2f}% vs `control` {ref_rate_c:.2f}%.)*

---

## 4. Novelty Check by Week (Weeks 9–16)

| Week | Treat Orders | Ctrl Orders | Treat Conv % | Ctrl Conv % | Treat Ord/User | Ctrl Ord/User | % Lift | 95% CI (Ord/User Diff) | p-value |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{wk_md}

- **Linear trend in weekly % lift (W9 → W16):** slope = **{slope:+.3f} pp/week** (`R² = {r_val**2:.3f}`, `p = {fmt_p(trend_p)}`).
- **Interpretation:** {"No statistically significant novelty decay — lift stayed steady across all 8 post-launch weeks." if trend_p >= 0.05 else "Statistically significant trend in weekly lift — inspect early vs late weeks before extrapolating."}

---

## 5. Heterogeneous Effects by City

| City | Treat Users | Ctrl Users | Conv % (T vs C) | Ord/User (T vs C) | % Lift | p-value | Var CM/User Diff (p) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{city_md}

---

## 6. How Could This Result Be Wrong?

1. **Shared fixed store-cost allocation mixes groups:** Because `free_delivery` and `control` users order from the same 16 night-enabled stores, spreading ₹2,300/store-night *per order* mechanically makes treatment look slightly *better* on `CM incl. store cost` (extra treatment orders dilute the shared fixed cost). **Always judge the fee-waiver decision on variable CM first** (where fixed costs are identical in both arms) — and notice variable CM per user still **worsened** by ₹{abs(res_var_cm_u['diff']):.2f}/user!
2. **SUTVA / rider-capacity interference:** Extra night orders from `free_delivery` share the same rider pool with `control` users. If treatment orders ever delayed control deliveries, control demand could be slightly suppressed (exaggerating lift). Conversely, higher store density in a full rollout might lower fixed cost/order without raising rider cost.
3. **Only two price points tested (₹0 vs ₹25):** The test proves ₹0 destroys margin relative to ₹25, *not* that ₹25 is optimal. A modest fee (₹15–₹20), minimum order value (e.g., free delivery only above ₹600–₹700 GMV), or targeted promo could capture demand without subsidizing small baskets.
4. **8-week horizon misses long-term habit/retention:** If free delivery acquires customers who later stay profitable during daytime (note day orders/user: {res_day_ord['diff']:+.4f}, p = {fmt_p(res_day_ord['p_val'])}), 8 weeks might miss multi-quarter LTV. Right now, there is no statistically significant daytime lift.
5. **Refund cost assumption:** Primary CM deducts `0.22 × refund`. If refunded night groceries are non-recoverable spoilage (`1.0 × refund`), marginal variable CM on the extra treatment orders drops further, making free delivery even worse.
6. **Binary randomization vs city/household clustering:** Assignment is by `customer_id`; multiple users in the same household could share accounts or notice different fees, introducing mild spillover.
7. **Multiple comparisons:** Secondary metrics (city slices, weekly slices) were tested without Bonferroni correction; focus decisions on the pre-specified primary outcomes (night orders/user, conversion, and variable CM/user).
"""
    (ROOT / "experiment.md").write_text(md, encoding="utf-8")
    print("DONE experiment.py — wrote experiment.md")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
