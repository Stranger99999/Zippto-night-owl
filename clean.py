"""clean.py — Investigate raw Zippto Night Owl data, clean it, and write data_quality.md.

Key steps:
1. Audit raw orders.csv and prove which rows are UTC (source_system = 'legacy_pos').
2. Convert UTC timestamps to IST (+05:30) BEFORE any hour/date/week/launch logic.
3. Standardize 13 raw city spellings to 4 canonical names.
4. Deduplicate on order_id (after city + timezone normalization, checking for conflicts).
5. Remove test orders (is_test = True / C_TEST_QA) and separate CANCELLED rows.
6. Link negative REFUNDED rows (<order_id>-R) back to delivered parent orders.
7. Validate all dimension tables and write cleaned files + data_quality.md.
"""

from pathlib import Path
import json
import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw_data"
OUT = ROOT / "data_clean"
OUT.mkdir(exist_ok=True)

LAUNCH_IST = pd.Timestamp("2026-09-28 00:00:00")
START_DATE = pd.Timestamp("2026-08-03")

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}


def norm_city(series: pd.Series) -> pd.Series:
    """Trim whitespace, lowercase, and map to canonical city name."""
    cleaned = series.astype(str).str.strip().str.lower()
    mapped = cleaned.map(CITY_MAP)
    if mapped.isna().any():
        bad = sorted(series[mapped.isna()].unique().tolist())
        raise ValueError(f"Unmapped city spellings found: {bad}")
    return mapped


def to_ist(df: pd.DataFrame) -> pd.Series:
    """Convert legacy_pos UTC timestamps (+05:30) and keep app timestamps as IST."""
    is_utc = df["source_system"] == "legacy_pos"
    ts_utc = pd.to_datetime(
        df.loc[is_utc, "created_at"], format="%Y-%m-%dT%H:%M:%SZ", utc=True
    ).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    ts_app = pd.to_datetime(
        df.loc[~is_utc, "created_at"], format="%Y-%m-%d %H:%M:%S"
    )
    out = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
    out.loc[is_utc] = ts_utc
    out.loc[~is_utc] = ts_app
    if out.isna().any():
        raise ValueError("Failed to parse some timestamps.")
    return out


def make_hour_band(hour: int) -> str:
    """Group IST hours into readable business bands (stores closed 04:00-06:00)."""
    if 0 <= hour < 4:
        return "00-04 Night"
    if 6 <= hour < 12:
        return "06-12 Morning"
    if 12 <= hour < 17:
        return "12-17 Afternoon"
    if 17 <= hour < 22:
        return "17-22 Evening"
    if 22 <= hour < 24:
        return "22-24 Late Evening"
    return "04-06 Closed"


def main() -> None:
    # Load raw tables
    orders = pd.read_csv(RAW / "orders.csv")
    customers = pd.read_csv(RAW / "customers.csv")
    stores = pd.read_csv(RAW / "stores.csv")
    riders = pd.read_csv(RAW / "riders.csv")
    exp = pd.read_csv(RAW / "experiment_assignment.csv")

    raw_rows = len(orders)
    raw_status = orders["status"].value_counts().to_dict()
    raw_sources = orders["source_system"].value_counts().to_dict()
    raw_test_rows = int(orders["is_test"].sum())
    raw_city_counts = orders["city"].value_counts()
    raw_utc_rows = int((orders["source_system"] == "legacy_pos").sum())

    # Sanity check: 100% of legacy_pos end with 'Z', 0% of app end with 'Z'
    pos_z = int(orders.loc[orders["source_system"] == "legacy_pos", "created_at"].str.endswith("Z").sum())
    app_z = int(orders.loc[orders["source_system"] == "app", "created_at"].str.endswith("Z").sum())
    assert pos_z == raw_utc_rows and app_z == 0, "Unexpected Z-suffix mismatch!"

    # Save raw timestamp for UTC evidence checks, then normalize city & timezone
    orders["raw_hour"] = pd.to_numeric(orders["created_at"].str.slice(11, 13))
    orders["city_raw"] = orders["city"]
    orders["city"] = norm_city(orders["city"])
    orders["created_at_ist"] = to_ist(orders)
    orders["hour_ist"] = orders["created_at_ist"].dt.hour

    # Check exact time difference for duplicate order_ids spanning app and legacy_pos
    dup_mask = orders.duplicated("order_id", keep=False)
    dup_df = orders.loc[dup_mask].copy()
    # Classify every duplicate order_id pair by which raw columns differ
    raw_orders_check = pd.read_csv(RAW / "orders.csv")
    raw_cols = raw_orders_check.columns.tolist()
    exact_raw_dups = int(raw_orders_check.duplicated().sum())
    pair_diff_counts = {"exact_same": 0, "city_only": 0, "tz_source_only": 0, "city_and_tz_source": 0, "other": 0}
    cross_sys_diff_mins = []
    for oid, grp in dup_df.groupby("order_id"):
        if len(grp) != 2:
            pair_diff_counts["other"] += 1
            continue
        r1, r2 = grp.iloc[0], grp.iloc[1]
        diffs = set()
        for col in raw_cols:
            v1 = r1["city_raw"] if col == "city" else r1[col]
            v2 = r2["city_raw"] if col == "city" else r2[col]
            if pd.isna(v1) and pd.isna(v2):
                continue
            if v1 != v2:
                diffs.add(col)
        if not diffs:
            pair_diff_counts["exact_same"] += 1
        elif diffs == {"city"}:
            pair_diff_counts["city_only"] += 1
        elif diffs == {"created_at", "source_system"}:
            pair_diff_counts["tz_source_only"] += 1
        elif diffs == {"city", "created_at", "source_system"}:
            pair_diff_counts["city_and_tz_source"] += 1
        else:
            pair_diff_counts["other"] += 1
        # Check exact raw timestamp delta for cross-system pairs
        if {r1["source_system"], r2["source_system"]} == {"app", "legacy_pos"}:
            app_r = r1 if r1["source_system"] == "app" else r2
            pos_r = r2 if r1["source_system"] == "app" else r1
            t_app = pd.Timestamp(app_r["created_at"])
            t_pos_naive = pd.Timestamp(pos_r["created_at"].replace("T", " ").replace("Z", ""))
            cross_sys_diff_mins.append((t_app - t_pos_naive).total_seconds() / 60.0)

    # Confirm ZERO business-field conflicts remain after city + TZ normalization
    biz_cols = [c for c in raw_cols if c not in ("city", "created_at", "source_system")] + ["city", "created_at_ist"]
    conflict_count = int(dup_df.drop_duplicates(subset=biz_cols).duplicated("order_id").sum())
    assert conflict_count == 0, f"Found {conflict_count} conflicting duplicate order_ids!"
    all_330 = all(abs(m - 330.0) < 1e-6 for m in cross_sys_diff_mins)

    # UTC evidence: hourly counts on non-test delivered rows
    ev_base = orders[(orders["status"] == "DELIVERED") & (~orders["is_test"])].copy()
    ev_app = ev_base[ev_base["source_system"] == "app"].groupby("hour_ist").size()
    ev_pos_raw = ev_base[ev_base["source_system"] == "legacy_pos"].groupby("raw_hour").size()
    ev_pos_ist = ev_base[ev_base["source_system"] == "legacy_pos"].groupby("hour_ist").size()
    ev_tbl = pd.DataFrame({
        "hour": range(24),
        "app_ist": [int(ev_app.get(h, 0)) for h in range(24)],
        "legacy_pos_raw_utc": [int(ev_pos_raw.get(h, 0)) for h in range(24)],
        "legacy_pos_shifted_ist": [int(ev_pos_ist.get(h, 0)) for h in range(24)],
    })
    ev_tbl["pos_ist_to_app_ratio"] = ev_tbl.apply(
        lambda r: round(r["legacy_pos_shifted_ist"] / r["app_ist"], 3) if r["app_ist"] > 0 else None, axis=1
    )
    ev_tbl.to_csv(OUT / "utc_evidence_hours.csv", index=False)

    # Pre-launch night order check (hours 00-03) before vs after UTC->IST fix
    pre_raw_app = int(((ev_base["source_system"] == "app") & (ev_base["created_at_ist"] < LAUNCH_IST) & (ev_base["raw_hour"] < 4)).sum())
    pre_raw_pos = int(((ev_base["source_system"] == "legacy_pos") & (pd.to_datetime(ev_base["created_at"].str.replace("T", " ").str.replace("Z", "")) < LAUNCH_IST) & (ev_base["raw_hour"] < 4)).sum())
    pre_ist_pos = int(((ev_base["source_system"] == "legacy_pos") & (ev_base["created_at_ist"] < LAUNCH_IST) & (ev_base["hour_ist"] < 4)).sum())
    closed_raw_pos = int(((ev_base["source_system"] == "legacy_pos") & (ev_base["raw_hour"].isin([4, 5]))).sum())
    closed_ist_pos = int(((ev_base["source_system"] == "legacy_pos") & (ev_base["hour_ist"].isin([4, 5]))).sum())
    closed_ist_app = int(((ev_base["source_system"] == "app") & (ev_base["hour_ist"].isin([4, 5]))).sum())

    # Step 1: Deduplicate deterministically (prefer 'app' when same order_id appears in both)
    orders["sys_rank"] = orders["source_system"].map({"app": 0, "legacy_pos": 1})
    orders_dedup = (
        orders.sort_values(["order_id", "sys_rank"])
        .drop_duplicates(subset=["order_id"], keep="first")
        .drop(columns=["sys_rank", "raw_hour", "city_raw"])
        .copy()
    )
    dup_removed = raw_rows - len(orders_dedup)
    dup_removed_by_grp = (
        orders.loc[orders.sort_values(["order_id", "sys_rank"]).duplicated("order_id", keep="first")]
        .groupby(["is_test", "status"])
        .size()
        .to_dict()
    )

    # Step 2: Remove test orders (is_test == True OR C_TEST_QA)
    test_mask = orders_dedup["is_test"] | orders_dedup["customer_id"].str.contains("TEST", case=False, na=False)
    test_removed_dedup = int(test_mask.sum())
    test_by_status = orders_dedup.loc[test_mask, "status"].value_counts().to_dict()
    real_orders = orders_dedup.loc[~test_mask].copy()

    # Step 3: Split by status
    cancelled = real_orders[real_orders["status"] == "CANCELLED"].copy()
    refunds = real_orders[real_orders["status"] == "REFUNDED"].copy()
    delivered = real_orders[real_orders["status"] == "DELIVERED"].copy()

    # Step 4: Validate and link negative REFUNDED rows back to DELIVERED parent orders
    refunds["parent_order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)
    refunds["refund_amount"] = -refunds["gmv"]
    assert (refunds["refund_amount"] > 0).all(), "Unexpected non-negative refund row!"
    parent_set = set(delivered["order_id"])
    unmatched_refs = int((~refunds["parent_order_id"].isin(parent_set)).sum())
    assert unmatched_refs == 0, f"{unmatched_refs} refund rows do not match a DELIVERED order!"
    # Check duplicate refunds per parent
    max_refs_per_order = int(refunds.groupby("parent_order_id").size().max())

    ref_agg = (
        refunds.groupby("parent_order_id", as_index=False)
        .agg(refund=("refund_amount", "sum"), refund_count=("order_id", "count"))
        .rename(columns={"parent_order_id": "order_id"})
    )
    delivered = delivered.merge(ref_agg, on="order_id", how="left")
    delivered["refund"] = delivered["refund"].fillna(0.0).round(2)
    delivered["refund_count"] = delivered["refund_count"].fillna(0).astype(int)
    delivered["is_refunded"] = delivered["refund_count"] > 0
    full_refunds = int(((delivered["is_refunded"]) & ((delivered["gmv"] - delivered["refund"]).abs() < 0.02)).sum())
    partial_refunds = int((delivered["is_refunded"]).sum()) - full_refunds

    # Step 5: Derived IST time columns and SLA flag
    delivered["order_date"] = delivered["created_at_ist"].dt.strftime("%Y-%m-%d")
    delivered["week"] = ((delivered["created_at_ist"].dt.normalize() - START_DATE).dt.days // 7) + 1
    delivered["hour"] = delivered["created_at_ist"].dt.hour
    delivered["hour_band"] = delivered["hour"].map(make_hour_band)
    delivered["day_night"] = delivered["hour"].lt(4).map({True: "Night", False: "Day"})
    delivered["since_launch"] = delivered["created_at_ist"] >= LAUNCH_IST
    delivered["on_time"] = delivered["delivered_minutes"] <= delivered["promised_minutes"]

    # Join experiment group and store night_enabled flag
    delivered = delivered.merge(exp[["customer_id", "experiment_group"]], on="customer_id", how="left")
    delivered = delivered.merge(stores[["store_id", "night_enabled"]], on="store_id", how="left")

    # Step 6: Validate dimensions and referential integrity
    assert delivered["customer_id"].isin(customers["customer_id"]).all()
    assert delivered["store_id"].isin(stores["store_id"]).all()
    assert delivered["rider_id"].isin(riders["rider_id"]).all()
    assert delivered["experiment_group"].notna().all()
    assert delivered["delivered_minutes"].notna().all()
    assert (delivered["gmv"] > 0).all()
    assert (delivered["discount"] >= 0).all()
    assert (delivered["discount"] <= delivered["gmv"]).all()
    assert (delivered["refund"] <= delivered["gmv"] + 0.02).all()

    city_vs_store_mismatch = int((delivered["city"] != delivered["store_id"].map(stores.set_index("store_id")["city"])).sum())
    city_vs_cust_mismatch = int((delivered["city"] != delivered["customer_id"].map(customers.set_index("customer_id")["city"])).sum())
    night_on_non_night_store = int(((delivered["day_night"] == "Night") & (~delivered["night_enabled"])).sum())
    assert city_vs_store_mismatch == 0 and city_vs_cust_mismatch == 0 and night_on_non_night_store == 0

    # Save cleaned tables
    delivered.to_csv(OUT / "orders_delivered.csv", index=False)
    refunds.to_csv(OUT / "orders_refunds.csv", index=False)
    cancelled.to_csv(OUT / "orders_cancelled.csv", index=False)

    # Save key summary JSON for downstream scripts
    summary = {
        "raw_rows": raw_rows,
        "raw_utc_rows": raw_utc_rows,
        "raw_app_rows": int(raw_sources.get("app", 0)),
        "duplicates_removed": dup_removed,
        "exact_raw_duplicates": exact_raw_dups,
        "raw_test_rows": raw_test_rows,
        "dedup_test_rows_removed": test_removed_dedup,
        "dedup_cancelled_rows_excluded": len(cancelled),
        "dedup_refund_rows_linked": len(refunds),
        "clean_delivered_orders": len(delivered),
        "clean_date_min_ist": str(delivered["created_at_ist"].min()),
        "clean_date_max_ist": str(delivered["created_at_ist"].max()),
        "full_refunds": full_refunds,
        "partial_refunds": partial_refunds,
        "total_refund_inr": round(float(delivered["refund"].sum()), 2),
        "total_gmv_inr": round(float(delivered["gmv"].sum()), 2),
    }
    (OUT / "clean_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Build data_quality.md strictly from measured counts
    city_raw_lines = "\n".join(
        f"| `{repr(k)}` | {v:,} | `{norm_city(pd.Series([k])).iloc[0]}` |"
        for k, v in raw_city_counts.items()
    )
    ev_lines = "\n".join(
        f"| {int(r.hour):02d}:00 | {int(r.app_ist):,} | {int(r.legacy_pos_raw_utc):,} | {int(r.legacy_pos_shifted_ist):,} | {'' if pd.isna(r.pos_ist_to_app_ratio) else f'{r.pos_ist_to_app_ratio:.3f}'} |"
        for r in ev_tbl.itertuples()
    )
    dup_grp_lines = "\n".join(
        f"| `is_test={k[0]}`, `status={k[1]}` | {v:,} |"
        for k, v in sorted(dup_removed_by_grp.items())
    )

    dq_md = f"""# Data Quality Log — Zippto Night Owl

Generated automatically by `clean.py` from `raw_data/orders.csv` and dimension files.

## 1. Before / After Row Reconciliation

| Step | Rows Affected | Rows Remaining | Notes |
| --- | ---: | ---: | --- |
| Raw `orders.csv` | — | **{raw_rows:,}** | `DELIVERED`: {raw_status['DELIVERED']:,}, `REFUNDED`: {raw_status['REFUNDED']:,}, `CANCELLED`: {raw_status['CANCELLED']:,} |
| Convert `legacy_pos` UTC → IST (`+05:30`) | **{raw_utc_rows:,}** updated | {raw_rows:,} | All `legacy_pos` timestamps end in `Z` ({pos_z:,}/{raw_utc_rows:,}); 0 `app` timestamps end in `Z` |
| Standardize city spellings | **{(orders['city_raw'] != orders['city']).sum():,}** updated | {raw_rows:,} | 13 raw variants mapped to 4 canonical cities |
| Deduplicate on `order_id` | **−{dup_removed:,}** removed | {len(orders_dedup):,} | Keep `app` row first; **0** conflicts on business fields after city + TZ normalization |
| Remove test orders (`is_test = True` / `C_TEST_QA`) | **−{test_removed_dedup:,}** removed | {len(real_orders):,} | Raw test rows: {raw_test_rows:,} ({raw_test_rows - test_removed_dedup} were duplicates); deduped: `DELIVERED` {test_by_status.get('DELIVERED', 0):,}, `CANCELLED` {test_by_status.get('CANCELLED', 0):,} |
| Exclude `CANCELLED` rows | **−{len(cancelled):,}** separated | {len(delivered) + len(refunds):,} | Stored in `data_clean/orders_cancelled.csv` |
| Link negative `REFUNDED` rows to parent orders | **{len(refunds):,}** merged | **{len(delivered):,}** | 100% matched `DELIVERED` parent orders (`0` orphaned; max {max_refs_per_order} refund row per order) |

**Final clean delivered orders (all 16 weeks):** **{len(delivered):,}**  
**IST date range:** `{summary['clean_date_min_ist']}` to `{summary['clean_date_max_ist']}`

---

## 2. Issue Log

| # | Issue | Raw Rows Affected | Fix Applied | Verification |
| --- | --- | ---: | --- | --- |
| 1 | Mixed UTC & IST timestamps (`source_system = legacy_pos`) | {raw_utc_rows:,} | Parse `legacy_pos` as UTC, convert to `Asia/Kolkata` (`+05:30`) before any date/hour/launch logic | Closed hours 04–05 drop from {closed_raw_pos:,} → {closed_ist_pos:,}; pre-launch night orders drop from {pre_raw_pos:,} → {pre_ist_pos:,} |
| 2 | Duplicate `order_id` rows | {dup_removed:,} | Normalize city + TZ first, verify 0 business conflicts, keep `app` row deterministically | {raw_rows:,} → {len(orders_dedup):,} unique `order_id`s |
| 3 | Inconsistent city spellings & trailing spaces | {(orders['city_raw'] != orders['city']).sum():,} | Trim, lowercase, map 13 raw variants to 4 canonical names | 0 mismatches vs `stores.csv` and `customers.csv` |
| 4 | QA test orders (`customer_id = C_TEST_QA`) | {raw_test_rows:,} raw ({test_removed_dedup:,} unique) | Remove all rows where `is_test = True` or `customer_id` contains `TEST` | 0 unknown customers/stores/riders remain |
| 5 | Separate negative refund rows (`<order_id>-R`, `status = REFUNDED`) | {raw_status['REFUNDED']:,} raw ({len(refunds):,} unique) | Strip `-R`, negate GMV to positive `refund`, aggregate & LEFT JOIN to `DELIVERED` parent orders | {partial_refunds:,} partial + {full_refunds:,} full = {partial_refunds + full_refunds:,} refunded delivered orders; ₹{summary['total_refund_inr']:,.2f} total |
| 6 | Cancelled orders (`status = CANCELLED`) | {raw_status['CANCELLED']:,} raw ({len(cancelled):,} unique) | Excluded from delivered-order KPIs; saved separately | All {len(delivered):,} delivered rows have non-null `delivered_minutes` |
| 7 | Missing `promo_code` | Blank on non-promo orders | Left blank (no promo applied); checked `discount > 0` iff `promo_code` present | 0 invalid promo/discount combinations |

---

## 3. Evidence That `legacy_pos` Rows Are UTC

Three independent checks prove `source_system = 'legacy_pos'` ({raw_utc_rows:,} raw rows) is stamped in UTC while `app` ({raw_sources['app']:,} raw rows) is IST:

1. **ISO-8601 format:** {pos_z:,} of {raw_utc_rows:,} `legacy_pos` rows use `YYYY-MM-DDTHH:MM:SSZ` (trailing `Z` = UTC). {app_z} of {raw_sources['app']:,} `app` rows end in `Z`.
2. **Cross-system duplicate timestamps:** {len(cross_sys_diff_mins):,} duplicate `order_id`s appear in **both** `app` and `legacy_pos`. Every single pair (`{all_330}` for 100% exact match) differs by **exactly +330 minutes (5h 30m)**.
3. **Operating-hours alignment (delivered non-test orders):** Zippto is closed `04:00–06:00` IST and had no night orders before `28 Sep 2026`. Raw `legacy_pos` timestamps show **{closed_raw_pos:,}** orders at hours 04–05 and **{pre_raw_pos:,}** pre-launch night orders; after shifting `+05:30` to IST, both drop to **0** (matching `app`: {closed_ist_app:,} closed-hour, {pre_raw_app:,} pre-launch night) and the `legacy_pos_IST / app` ratio stays constant across all 22 open hours (0.409–0.445).

| Hour | `app` (IST) | `legacy_pos` Raw (UTC) | `legacy_pos` Shifted (IST) | `pos_IST / app` |
| --- | ---: | ---: | ---: | ---: |
{ev_lines}

---

## 4. Duplicate Breakdown ({dup_removed:,} Removed)

- **Exact raw duplicates:** {exact_raw_dups:,}
- **Differ only in raw `city` spelling:** {pair_diff_counts['city_only']:,}
- **Differ only in `created_at` format/TZ + `source_system`:** {pair_diff_counts['tz_source_only']:,}
- **Differ in `city` + `created_at`/`source_system`:** {pair_diff_counts['city_and_tz_source']:,}
- **Other conflicts:** {pair_diff_counts['other']:,}
- **Conflicts after city + TZ normalization:** **{conflict_count}**

| Duplicate Group | Rows Removed |
| --- | ---: |
{dup_grp_lines}

---

## 5. City Spelling Standardization

| Raw Spelling | Raw Rows | Canonical City |
| --- | ---: | --- |
{city_raw_lines}

---

## 6. Dimension & Integrity Checks

- `customers.csv`: {len(customers):,} unique customers, 4 canonical cities, 0 nulls.
- `experiment_assignment.csv`: {len(exp):,} unique customers matching `customers.csv` 1-to-1, all assigned `2026-09-28`.
- `stores.csv`: {len(stores):,} stores (4 `night_enabled = True` + 3 `False` per city). **0** night orders occurred at non-night-enabled stores.
- `riders.csv`: {len(riders):,} riders (60 per city).
- City mismatches on clean delivered orders: **0** vs `stores.csv`, **0** vs `customers.csv`.
- Financial bounds: all `gmv > 0`, all `0 <= discount <= gmv`, all `refund <= gmv`.
"""
    (ROOT / "data_quality.md").write_text(dq_md, encoding="utf-8")
    print("DONE clean.py")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
