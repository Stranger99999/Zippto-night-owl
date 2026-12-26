# Zippto Night Owl — Analysis Plan

**Contest:** India AI Open, Round 2 — Data Analyst (Build)  
**Submission Deadline:** 26 Dec 2026, 11:59 PM IST  
**Project Folder:** `zippto-night-owl/` (new Git repository; `raw_data/` and large intermediate files excluded from Git)

---

## 1. Key Definitions (from `questions.md` & `cost_sheet.json`)

- **Night:** Orders placed between `00:00` and `04:00` **IST** (`hour IN (0, 1, 2, 3)`). All other open hours (`06:00–23:59` IST) are **day**. (Stores are closed `04:00–06:00` IST.)
- **Launch timestamp:** `28 September 2026, 00:00:00 IST` (start of Week 9). Total dataset spans 16 weeks: `2026-08-03` to `2026-11-22` (Weeks 1–8 pre-launch, Weeks 9–16 post-launch = 56 nights).
- **Cleaned orders scope:** Deduplicated on `order_id`, test orders (`is_test = True`, `customer_id = 'C_TEST_QA'`) removed, city spellings standardized to 4 canonical names (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`), `legacy_pos` UTC timestamps converted to IST (`+05:30`) **before** any hour/date/week/launch logic, and `DELIVERED` orders only for business KPIs.
- **Refunds:** Separate rows with `status = 'REFUNDED'`, `order_id` formatted `<parent_id>-R`, negative `gmv`. Linked back to parent `DELIVERED` orders as positive `refund` amount.
- **Night store cost:** ₹2,300 per night-enabled store per night (16 night-enabled stores × 56 nights = 896 store-nights = ₹20,60,800 total), spread across each store-night's delivered orders. We build the full 896-row store-night spine so zero-order store-nights are included by design (and verify whether any have 0 orders).
- **Other costs:** Packaging = ₹7.00/order; Rider cost = hour-band table (`cost_rider_by_hour.csv`: ₹58 for hours 00–03, ₹42 for hours 04–05 & 22–23, ₹34 for hours 06–21).

---

## 2. Recorded Assumptions (checked from the files)

1. **UTC vs IST rule:** All 102,224 raw rows with `source_system = 'legacy_pos'` have ISO-8601 `Z` timestamps and are UTC. All 238,025 raw rows with `source_system = 'app'` are IST. Both empirical hour-distribution alignment and 1,547 cross-system duplicate `order_id` pairs confirm an exact `+05:30` shift.
2. **Duplicate tie-break rule:** After city normalization and UTC→IST conversion, all 3,702 duplicate `order_id` pairs agree on every business field (2,155 identical, 1,547 differing only in `source_system`). Tie-break keeps `app` row deterministically first, then first appearance.
3. **Refund treatment in net revenue / contribution margin (sensitivity shown):**
   - `cost_sheet.json` notes: `Net revenue = 22% of (GMV - discount) + delivery fee`.
   - User brief requests: `net revenue after discounts and refunds`.
   - **Primary formula used consistently across unit economics & `tableau_orders.csv`:**  
     `net_revenue = 0.22 * (gmv - discount - refund) + delivery_fee`
   - **Also reported as sensitivity in `answers.md`, `report.md`, and `report.pdf`:**
     - Literal `cost_sheet.json` (no refund deduction): `0.22 * (gmv - discount) + delivery_fee`
     - Full write-off (spoilage/non-recoverable refund): `0.22 * (gmv - discount) + delivery_fee - refund`
   - All key conclusions (night is negative, Hyderabad most negative, city ranking identical) hold across all three formulas.
4. **Weeks numbering:** Weeks run Monday–Sunday in IST starting `2026-08-03` (Week 1 = Aug 3–9, ..., Week 8 = Sep 21–27, Week 9 = Sep 28–Oct 4 [launch], ..., Week 16 = Nov 16–22).
5. **Experiment scope & balance:** `experiment_assignment.csv` has all 42,000 customers assigned on `2026-09-28`. All zero-order assigned users are retained in the denominator for conversion, orders/user, and margin/user. Tests use Welch's t-test / two-proportion z-test with 95% confidence intervals (plus Mann-Whitney U robustness check for skewed order counts/margins).
6. **Zero-order store-nights:** Pipeline always LEFT JOINs delivered night orders onto the full 16 × 56 = 896 store-night spine. In this dataset, all 896 store-nights have ≥1 delivered order (`zero_order_store_nights = 0`), which we verify explicitly in SQL and Python.

---

## 3. Stages & Deliverables

1. **Stage 1 — Data Audit & Plan (done / current):** Extract archive into gitignored `raw_data/`, inspect every file, write `plan.md` and plain-language data summary.
2. **Stage 2 — Cleaning (`clean.py` → `data_quality.md`):** Investigate + fix timezones, duplicates, city spellings, test orders, refund linking; save cleaned tables to `data_clean/` (gitignored if large) and log exact before/after counts.
3. **Stage 3 — SQL & Unit Economics (`queries.sql` → `answers.md`):** Run all 12 business questions in DuckDB on cleaned data, plus full unit economics by hour band and city including the store-night spine. Verify totals independently in Python (pandas).
4. **Stage 4 — Experiment Readout (`experiment.py` → `experiment.md`):** Randomization/balance checks (group size SRM, pre-launch order/GMV/city balance), conversion, frequency, AOV, per-order & per-user margin with 95% CIs and p-values, weekly novelty check, and threats to validity.
5. **Stage 5 — Tableau Export (`export_tableau.py` → `tableau_orders.csv`):** Build Tableau-ready dataset (1 row per delivered order + 1 row per empty store-night if any) with all 17 required columns and exact reconciliation totals.
6. **Stage 6 — Final Report & Charts (`make_charts.py`, `report.md`, `report.pdf`, `README.md`):** Generate crisp figures, full report with 1-page CFO memo, 12-answer table, experiment readout, AI judgment grounded strictly in real session checks, placeholder for Tableau Public link, print-ready PDF, and 3-line README.
7. **Stage 7 — Git & GitHub Push Guide:** Initialize repo (or install Git if missing), ensure raw data is never committed, make clean stage commits, and give step-by-step instructions to push to a public GitHub repo.

---

## 4. Simple Summary of the Raw Data

- **9 files:** `orders.csv` (340,249 raw rows, 16 weeks from 3 Aug to 22 Nov 2026), `customers.csv` (42,000), `experiment_assignment.csv` (42,000), `stores.csv` (28 across 4 cities; 4 night-enabled and 3 day-only per city), `riders.csv` (240; 60 per city), `cost_sheet.json`, `cost_rider_by_hour.csv`, `questions.md`, and `README.md`.
- **Known mess found in `orders.csv`:**
  - **102,224 raw UTC rows** (`source_system = legacy_pos`, ISO timestamps ending in `Z`).
  - **3,702 duplicate `order_id` rows** (1,133 exact; 1,022 city spelling only; 775 timestamp/system only; 772 both).
  - **917 raw test rows** (`is_test = True`, all `customer_id = C_TEST_QA`; 900 unique after dedup).
  - **13 city spellings** for 4 real cities (e.g., `BLR`, `Bangalore`, `bengaluru `, `Bombay`, `mumbai`, `Gurgaon`, `gurugram`, `Hyd`, `hyderabad `).
  - **10,128 raw refund rows** (10,005 unique, all negative `gmv`, linked `<order_id>-R` to `DELIVERED` parent orders; mostly partial refunds).
  - **8,793 raw cancelled rows** (excluded from delivered-order KPIs after dedup).
- **Dimensions are clean:** Every non-test order maps cleanly to a valid customer, store, and rider with zero city mismatches between orders, stores, and customers.
- **Experiment split:** 21,098 `free_delivery` vs 20,902 `control` assigned on `2026-09-28`; `free_delivery` got ₹0 night delivery fee while `control` paid ₹25 (day fee was ₹15 for both groups).
