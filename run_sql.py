"""run_sql.py — Execute queries.sql in DuckDB, cross-check totals in pandas, write answers.md."""

from pathlib import Path
import json
import re
import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw_data"
CLEAN = ROOT / "data_clean"


def df_to_md(df: pd.DataFrame) -> str:
    """Format a DataFrame cleanly as a GitHub-flavored markdown table."""
    cols = list(df.columns)
    header = "| " + " | ".join(cols) + " |"
    sep = "| " + " | ".join(["---"] * len(cols)) + " |"
    rows = []
    for _, row in df.iterrows():
        vals = []
        for v in row:
            if isinstance(v, float):
                vals.append(f"{v:,.4f}" if abs(v) < 10 and "pct" not in str(v) and abs(v - round(v, 2)) > 1e-6 else f"{v:,.2f}")
            elif isinstance(v, int):
                vals.append(f"{v:,}")
            else:
                vals.append(str(v))
        rows.append("| " + " | ".join(vals) + " |")
    return "\n".join([header, sep] + rows)


def parse_queries(sql_text: str) -> dict[str, str]:
    """Split queries.sql by -- [TAG] markers."""
    pattern = re.compile(r"-- \[([A-Z0-9_]+)\]\s*\n(.*?)(?=(?:-- [^\n]*\n)*-- \[|\Z)", re.S)
    return {m.group(1): m.group(2).strip().rstrip(";") for m in pattern.finditer(sql_text)}


def main() -> None:
    sql_text = (ROOT / "queries.sql").read_text(encoding="utf-8")
    queries = parse_queries(sql_text)

    con = duckdb.connect()
    con.execute(f"CREATE VIEW orders_delivered AS SELECT * FROM read_csv_auto('{CLEAN / 'orders_delivered.csv'}')")
    con.execute(f"CREATE VIEW orders_raw AS SELECT * FROM read_csv_auto('{RAW / 'orders.csv'}')")
    con.execute(f"CREATE VIEW stores AS SELECT * FROM read_csv_auto('{RAW / 'stores.csv'}')")
    con.execute(f"CREATE VIEW experiment_assignment AS SELECT * FROM read_csv_auto('{RAW / 'experiment_assignment.csv'}')")
    con.execute(f"CREATE VIEW rider_cost AS SELECT * FROM read_csv_auto('{RAW / 'cost_rider_by_hour.csv'}')")

    results = {}
    for tag, q in queries.items():
        results[tag] = con.execute(q).df()
        print(f"--- {tag} ---")
        print(results[tag].to_string(index=False))

    # --- Second independent verification in pandas ---
    o = pd.read_csv(CLEAN / "orders_delivered.csv")
    rc = pd.read_csv(RAW / "cost_rider_by_hour.csv")
    stores = pd.read_csv(RAW / "stores.csv")
    cost_sheet = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))

    post = o[o["since_launch"] == True].merge(rc, on="hour", how="left")
    gm_rate = cost_sheet["gross_margin_on_goods"]
    pkg_rate = cost_sheet["packaging_cost_per_order"]
    nsc_rate = cost_sheet["night_store_cost_per_store_per_night_inr"]

    post["net_rev"] = gm_rate * (post["gmv"] - post["discount"] - post["refund"]) + post["delivery_fee"]
    post["var_cost"] = post["rider_cost_per_order"] + pkg_rate

    # Build store-night spine in pandas
    ne_stores = stores.loc[stores["night_enabled"] == True, ["store_id", "city"]]
    dates = pd.date_range("2026-09-28", "2026-11-22", freq="D").strftime("%Y-%m-%d")
    spine = ne_stores.assign(key=1).merge(pd.DataFrame({"order_date": dates, "key": 1}), on="key").drop(columns="key")
    night_counts = post[post["day_night"] == "Night"].groupby(["store_id", "order_date"]).size().rename("n").reset_index()
    spine = spine.merge(night_counts, on=["store_id", "order_date"], how="left")
    spine["n"] = spine["n"].fillna(0).astype(int)
    empty_sn = int((spine["n"] == 0).sum())
    total_nsc = len(spine) * nsc_rate

    pd_gmv = round(float(post["gmv"].sum()), 2)
    pd_net_rev = round(float(post["net_rev"].sum()), 2)
    pd_var_cost = round(float(post["var_cost"].sum()), 2)
    pd_total_cm = round(pd_net_rev - pd_var_cost - total_nsc, 2)

    ue_hb = results["UE_HOUR_BAND"]
    sql_gmv = round(float(ue_hb["gmv"].sum()), 2)
    sql_net_rev = round(float(ue_hb["net_revenue"].sum()), 2)
    sql_var_cost = round(float((ue_hb["rider_cost"] + ue_hb["packaging_cost"]).sum()), 2)
    sql_nsc = round(float(ue_hb["night_store_cost"].sum()), 2)
    sql_total_cm = round(float(ue_hb["total_cm"].sum()), 2)

    # Check reconciliation within Rs 0.05 (rounding across rows)
    diffs = {
        "gmv_diff": round(sql_gmv - pd_gmv, 4),
        "net_rev_diff": round(sql_net_rev - pd_net_rev, 4),
        "var_cost_diff": round(sql_var_cost - pd_var_cost, 4),
        "nsc_diff": round(sql_nsc - total_nsc, 4),
        "cm_diff": round(sql_total_cm - pd_total_cm, 4),
    }
    print("\n=== CROSS-CHECK: DUCKDB vs PANDAS ===")
    print(json.dumps(diffs, indent=2))
    assert all(abs(v) < 0.05 for v in diffs.values()), f"Reconciliation mismatch: {diffs}"

    # Extract concise values for 12-answer summary table
    q1 = int(results["Q1"].iloc[0, 0])
    q2_df = results["Q2"]
    q2_str = "; ".join(f"{r.city_rank}. {r.city}: ₹{r.net_gmv:,.2f}" for r in q2_df.itertuples())
    q3 = float(results["Q3"]["night_share_pct"].iloc[0])
    q4_n = float(results["Q4"].query("day_night == 'Night'")["avg_order_value_gmv"].iloc[0])
    q4_d = float(results["Q4"].query("day_night == 'Day'")["avg_order_value_gmv"].iloc[0])
    q5_n = float(results["Q5"].query("day_night == 'Night'")["on_time_pct"].iloc[0])
    q5_d = float(results["Q5"].query("day_night == 'Day'")["on_time_pct"].iloc[0])
    q6_df = results["Q6"].set_index("day_night")
    q7_df = results["Q7"]
    q7_worst = q7_df.iloc[0]
    q8 = float(results["Q8"]["night_repeat_rate_pct"].iloc[0])
    q9_df = results["Q9"].set_index("day_night")
    q10 = int(results["Q10"]["duplicate_rows_removed"].iloc[0])
    q11 = int(results["Q11"].query("source_system == 'legacy_pos'")["raw_rows"].iloc[0])
    q12_df = results["Q12"].set_index("experiment_group")
    q12_t = float(q12_df.loc["free_delivery", "night_orders_per_user"])
    q12_c = float(q12_df.loc["control", "night_orders_per_user"])
    q12_lift = float(q12_df.loc["free_delivery", "pct_lift_vs_control"])

    # Save JSON summary for report.md / tableau checks
    econ_summary = {
        "post_orders": int(len(post)),
        "night_orders": int((post["day_night"] == "Night").sum()),
        "day_orders": int((post["day_night"] == "Day").sum()),
        "store_nights": int(len(spine)),
        "empty_store_nights": empty_sn,
        "post_gmv": pd_gmv,
        "post_net_revenue": pd_net_rev,
        "post_rider_cost": round(float(post["rider_cost_per_order"].sum()), 2),
        "post_packaging_cost": round(float(len(post) * pkg_rate), 2),
        "post_night_store_cost": round(total_nsc, 2),
        "post_total_cm": pd_total_cm,
        "reconciliation_diffs": diffs,
    }
    (CLEAN / "econ_summary.json").write_text(json.dumps(econ_summary, indent=2), encoding="utf-8")

    # Build answers.md
    md = f"""# Zippto Night Owl — 12 Business Questions & Unit Economics

All metrics are computed on **cleaned `DELIVERED` orders** with timestamps converted to **IST** (`legacy_pos` UTC → IST `+05:30`), duplicates removed, test orders removed, and city names standardized.  
- **Night:** `00:00–03:59 IST` | **Day:** `06:00–23:59 IST` (closed `04:00–06:00 IST`)
- **Since launch:** `2026-09-28 00:00:00 IST` through `2026-11-22 23:59:59 IST` (Weeks 9–16; **56 nights**, **16 night-enabled stores**, **896 store-nights**, **{empty_sn} empty store-nights**)
- **Primary net revenue formula:** `0.22 × (GMV − discount − refund) + delivery_fee` (matches prompt wording *after discounts and refunds*). Sensitivity for literal `cost_sheet.json` (no refund deduction) and full-write-off (`1.0 × refund`) is shown in Q6 and Q7.

---

## Summary Table (12 Questions)

| # | Question | Answer | SQL Query Tag |
| --- | --- | --- | --- |
| 1 | Delivered orders after cleaning (all 16 weeks) | **{q1:,}** | `Q1` |
| 2 | Net GMV (GMV − refunds) by city since launch (ranked) | {q2_str} | `Q2` |
| 3 | Night share of orders since launch (%) | **{q3:.2f}%** ({int(results['Q3']['night_orders'].iloc[0]):,} / {int(results['Q3']['total_orders'].iloc[0]):,}) | `Q3` |
| 4 | Average order value (GMV) since launch | Night **₹{q4_n:,.2f}** · Day **₹{q4_d:,.2f}** | `Q4` |
| 5 | On-time % since launch (`delivered ≤ promised`) | Night **{q5_n:.2f}%** · Day **{q5_d:.2f}%** | `Q5` |
| 6 | Contribution margin / order since launch (primary) | Night **₹{q6_df.loc['Night', 'cm_per_order_primary']:,.2f}** · Day **₹{q6_df.loc['Day', 'cm_per_order_primary']:,.2f}** *(see 3-way sensitivity below)* | `Q6` |
| 7 | City with most negative CM / night order | **{q7_worst.city}** (**₹{q7_worst.cm_per_order_primary:,.2f}**/order primary) | `Q7` |
| 8 | Night repeat rate (≥2 night orders since launch) | **{q8:.2f}%** ({int(results['Q8']['repeat_customers'].iloc[0]):,} / {int(results['Q8']['night_customers'].iloc[0]):,}) | `Q8` |
| 9 | Refund rate (refunded GMV % of GMV) since launch | Night **{q9_df.loc['Night', 'refund_rate_pct']:.2f}%** · Day **{q9_df.loc['Day', 'refund_rate_pct']:.2f}%** | `Q9` |
| 10 | Duplicate order rows removed | **{q10:,}** | `Q10` |
| 11 | Raw rows stamped in UTC (`legacy_pos`) | **{q11:,}** | `Q11` |
| 12 | Night orders / assigned user (`free_delivery` vs `control`) | **{q12_t:.4f}** vs **{q12_c:.4f}** (**+{q12_lift:.2f}% lift**) | `Q12` |

---

## Detailed Outputs & SQL References

See [`queries.sql`](queries.sql) for every exact query (tagged `-- [Q1]` through `-- [UE_CITY_DN]`).

### Q1. Delivered orders after cleaning (all 16 weeks)
{df_to_md(results['Q1'])}

### Q2. Net GMV by city since launch (ranked)
{df_to_md(results['Q2'])}

### Q3. Night share of orders since launch
{df_to_md(results['Q3'])}

### Q4. Average order value (GMV) since launch
{df_to_md(results['Q4'])}

### Q5. On-time % since launch
{df_to_md(results['Q5'])}

### Q6. Contribution margin per order & refund-treatment sensitivity
{df_to_md(results['Q6'])}

> **Refund treatment note:** `cost_sheet.json` writes `0.22 * (GMV - discount) + delivery fee` (`no_refund_literal`), while the brief requests *net revenue after discounts and refunds* (`primary = 0.22 * (GMV - discount - refund) + delivery fee`). If refunded groceries are non-recoverable spoilage (`full_writeoff`), night CM worsens to **₹{q6_df.loc['Night', 'cm_per_order_full_writeoff']:,.2f}/order**. Night is strongly negative under **all three** assumptions.

### Q7. Night contribution margin per order by city
{df_to_md(results['Q7'])}

### Q8. Night repeat rate since launch
{df_to_md(results['Q8'])}

### Q9. Refund rate since launch
{df_to_md(results['Q9'])}

### Q10. Duplicate order rows removed
{df_to_md(results['Q10'])}

### Q11. Raw UTC timestamp rows
{df_to_md(results['Q11'])}

### Q12. Experiment: night orders per assigned user
{df_to_md(results['Q12'])}

---

## Unit Economics (Since Launch, 896 Store-Nights Included)

### By Hour Band (IST)
{df_to_md(results['UE_HOUR_BAND'])}

### By City and Day / Night
{df_to_md(results['UE_CITY_DN'])}

---

## Second-Way Verification (DuckDB vs Independent Pandas Calculation)

| Metric (Since Launch Total) | DuckDB SQL | Pandas | Difference |
| --- | ---: | ---: | ---: |
| Gross GMV (₹) | {sql_gmv:,.2f} | {pd_gmv:,.2f} | {diffs['gmv_diff']:+.4f} |
| Net Revenue — Primary (₹) | {sql_net_rev:,.2f} | {pd_net_rev:,.2f} | {diffs['net_rev_diff']:+.4f} |
| Rider + Packaging Costs (₹) | {sql_var_cost:,.2f} | {pd_var_cost:,.2f} | {diffs['var_cost_diff']:+.4f} |
| Night Store Cost (896 × ₹2,300) (₹) | {sql_nsc:,.2f} | {total_nsc:,.2f} | {diffs['nsc_diff']:+.4f} |
| Total Contribution Margin (₹) | {sql_total_cm:,.2f} | {pd_total_cm:,.2f} | {diffs['cm_diff']:+.4f} |

Zero-order store-nights verified on the full `16 × 56 = 896` spine: **{empty_sn}** (the spine still carries ₹2,300/store-night by design if any store-night were empty).
"""
    (ROOT / "answers.md").write_text(md, encoding="utf-8")
    print("\nWROTE answers.md successfully.")


if __name__ == "__main__":
    main()
