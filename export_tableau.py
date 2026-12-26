"""export_tableau.py — Export tableau_orders.csv and verify expected totals for Tableau Public.

Output schema (17 exact columns):
  date, week, city, store, hour, hour_band, day_night, experiment_group,
  customer_id, order_count, gmv, refund, net_revenue, costs,
  contribution_margin, on_time, since_launch

Includes 1 row per delivered order PLUS 1 row per empty store-night
(order_count = 0, carrying Rs 2,300 night store cost).
"""

from pathlib import Path
import json
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw_data"
CLEAN = ROOT / "data_clean"


def main() -> None:
    o = pd.read_csv(CLEAN / "orders_delivered.csv")
    rc = pd.read_csv(RAW / "cost_rider_by_hour.csv")
    stores = pd.read_csv(RAW / "stores.csv")
    cost_sheet = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))
    econ = json.loads((CLEAN / "econ_summary.json").read_text(encoding="utf-8"))

    gm_rate = cost_sheet["gross_margin_on_goods"]
    pkg_rate = cost_sheet["packaging_cost_per_order"]
    nsc_rate = cost_sheet["night_store_cost_per_store_per_night_inr"]

    o = o.merge(rc, on="hour", how="left")

    # Build full post-launch store-night spine (16 night-enabled stores x 56 nights = 896)
    ne_stores = stores.loc[stores["night_enabled"] == True, ["store_id", "city"]]
    post_dates = pd.date_range("2026-09-28", "2026-11-22", freq="D")
    spine = (
        ne_stores.assign(key=1)
        .merge(pd.DataFrame({"order_date": post_dates.strftime("%Y-%m-%d"), "dt": post_dates, "key": 1}), on="key")
        .drop(columns="key")
    )
    night_counts = (
        o[(o["since_launch"] == True) & (o["day_night"] == "Night")]
        .groupby(["store_id", "order_date"])
        .size()
        .rename("orders_in_sn")
        .reset_index()
    )
    spine = spine.merge(night_counts, on=["store_id", "order_date"], how="left")
    spine["orders_in_sn"] = spine["orders_in_sn"].fillna(0).astype(int)

    # Merge orders_in_sn back to delivered orders to spread Rs 2,300 evenly per store-night
    o = o.merge(spine[["store_id", "order_date", "orders_in_sn"]], on=["store_id", "order_date"], how="left")
    is_post_night = (o["since_launch"] == True) & (o["day_night"] == "Night")
    store_cost_alloc = np.where(is_post_night, nsc_rate / o["orders_in_sn"], 0.0)

    net_rev = gm_rate * (o["gmv"] - o["discount"] - o["refund"]) + o["delivery_fee"]
    costs = o["rider_cost_per_order"] + pkg_rate + store_cost_alloc
    cm = net_rev - costs

    tab_orders = pd.DataFrame({
        "date": o["order_date"],
        "week": o["week"].astype(int),
        "city": o["city"],
        "store": o["store_id"],
        "hour": o["hour"].astype(int),
        "hour_band": o["hour_band"],
        "day_night": o["day_night"],
        "experiment_group": o["experiment_group"],
        "customer_id": o["customer_id"],
        "order_count": 1,
        "gmv": o["gmv"].round(2),
        "refund": o["refund"].round(2),
        "net_revenue": net_rev.round(4),
        "costs": costs.round(4),
        "contribution_margin": cm.round(4),
        "on_time": o["on_time"].astype(bool),
        "since_launch": o["since_launch"].astype(bool),
    })

    # Empty store-night rows (order_count = 0, carrying Rs 2,300 fixed store cost)
    empty_sn = spine[spine["orders_in_sn"] == 0].copy()
    if len(empty_sn) > 0:
        empty_rows = pd.DataFrame({
            "date": empty_sn["order_date"],
            "week": ((empty_sn["dt"] - pd.Timestamp("2026-08-03")).dt.days // 7) + 1,
            "city": empty_sn["city"],
            "store": empty_sn["store_id"],
            "hour": 0,
            "hour_band": "00-04 Night",
            "day_night": "Night",
            "experiment_group": "STORE_FIXED_COST",
            "customer_id": "",
            "order_count": 0,
            "gmv": 0.0,
            "refund": 0.0,
            "net_revenue": 0.0,
            "costs": nsc_rate,
            "contribution_margin": -nsc_rate,
            "on_time": pd.NA,
            "since_launch": True,
        })
        tab = pd.concat([tab_orders, empty_rows], ignore_index=True)
    else:
        tab = tab_orders

    out_path = ROOT / "tableau_orders.csv"
    tab.to_csv(out_path, index=False)

    # Reconciliation checks vs DuckDB/pandas econ_summary
    post = tab[tab["since_launch"] == True]
    post_n = post[post["day_night"] == "Night"]
    post_d = post[post["day_night"] == "Day"]

    checks = {
        "file_size_mb": round(out_path.stat().st_size / (1024 * 1024), 2),
        "total_rows": int(len(tab)),
        "empty_store_night_rows": int(len(empty_sn)),
        "all_16w_orders": int(tab["order_count"].sum()),
        "all_16w_gmv": round(float(tab["gmv"].sum()), 2),
        "all_16w_refund": round(float(tab["refund"].sum()), 2),
        "post_orders": int(post["order_count"].sum()),
        "post_night_orders": int(post_n["order_count"].sum()),
        "post_day_orders": int(post_d["order_count"].sum()),
        "post_gmv": round(float(post["gmv"].sum()), 2),
        "post_net_revenue": round(float(post["net_revenue"].sum()), 2),
        "post_costs": round(float(post["costs"].sum()), 2),
        "post_cm": round(float(post["contribution_margin"].sum()), 2),
        "post_night_cm": round(float(post_n["contribution_margin"].sum()), 2),
        "post_day_cm": round(float(post_d["contribution_margin"].sum()), 2),
        "post_night_cm_per_order": round(float(post_n["contribution_margin"].sum() / post_n["order_count"].sum()), 2),
        "post_day_cm_per_order": round(float(post_d["contribution_margin"].sum() / post_d["order_count"].sum()), 2),
    }

    assert abs(checks["post_gmv"] - econ["post_gmv"]) < 0.05
    assert abs(checks["post_net_revenue"] - econ["post_net_revenue"]) < 0.5
    assert abs(checks["post_cm"] - econ["post_total_cm"]) < 0.5

    (CLEAN / "tableau_checks.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")

    md = f"""# Tableau Check Totals (`tableau_orders.csv`)

Use these exact totals in Tableau Public after connecting `tableau_orders.csv` (file size: **{checks['file_size_mb']} MB**; **{checks['total_rows']:,} rows**; **{checks['empty_store_night_rows']}** empty store-night rows added).

| Scope | Metric | Expected Value |
| --- | --- | ---: |
| All 16 Weeks | `SUM(order_count)` | **{checks['all_16w_orders']:,}** |
| All 16 Weeks | `SUM(gmv)` | **₹{checks['all_16w_gmv']:,.2f}** |
| All 16 Weeks | `SUM(refund)` | **₹{checks['all_16w_refund']:,.2f}** |
| Since Launch (`since_launch = True`) | `SUM(order_count)` | **{checks['post_orders']:,}** |
| Since Launch | Night `SUM(order_count)` | **{checks['post_night_orders']:,}** |
| Since Launch | Day `SUM(order_count)` | **{checks['post_day_orders']:,}** |
| Since Launch | `SUM(gmv)` | **₹{checks['post_gmv']:,.2f}** |
| Since Launch | `SUM(net_revenue)` | **₹{checks['post_net_revenue']:,.2f}** |
| Since Launch | `SUM(costs)` | **₹{checks['post_costs']:,.2f}** |
| Since Launch | `SUM(contribution_margin)` | **₹{checks['post_cm']:,.2f}** |
| Since Launch — Night | `SUM(contribution_margin)` | **₹{checks['post_night_cm']:,.2f}** (₹{checks['post_night_cm_per_order']:,.2f}/order) |
| Since Launch — Day | `SUM(contribution_margin)` | **₹{checks['post_day_cm']:,.2f}** (₹{checks['post_day_cm_per_order']:,.2f}/order) |

**Tip for Tableau:** Always use `SUM([contribution_margin]) / SUM([order_count])` (not `AVG([contribution_margin])`) so any empty store-night rows (`order_count = 0`) are weighted accurately.
"""
    (ROOT / "tableau_checks.md").write_text(md, encoding="utf-8")
    print("DONE export_tableau.py")
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
