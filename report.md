# Zippto Night Owl — Final Analyst Report

**Dashboard (Tableau Public):** `[INSERT TABLEAU PUBLIC DASHBOARD LINK HERE]`  
**Author:** Data Analyst Submission — India AI Open, Round 2  
**Date:** 26 December 2026  
**Data window:** 3 Aug – 22 Nov 2026 IST (16 weeks; launch = 28 Sep 2026 00:00 IST)

---

## 1. Executive CFO Memo (1-Page Summary)

**TO:** Chief Financial Officer, Zippto  
**FROM:** Analytics Team  
**DATE:** 26 December 2026  
**SUBJECT:** Night Owl Strategy & Free-Delivery Experiment — Decision Memo

### Decision
**End free night delivery immediately (`₹0` → `₹25`), keep Night Owl live at `₹25` in Bengaluru (and conditionally Mumbai), and pause night operations in Gurugram and Hyderabad until each hub can consolidate to ~39+ orders/store-night.**

### Three Pieces of Evidence

1. **Night delivery lost ₹7.15 lakh over 8 weeks — concentrated in two under-dense cities:**  
   Across 29,343 delivered night orders (896 store-nights), primary contribution margin was **−₹24.36/order** (**−₹7,14,893** total), vs **+₹94.88/order** during the day. **Hyderabad (−₹54.67/order, −₹2.77L)** and **Gurugram (−₹53.49/order, −₹2.80L)** drive **78%** of total night losses because they average only **22.6** and **23.4** orders/store-night — well below the **38.5–39.3** break-even required even at a full ₹25 fee (fixed store cost = ₹2,300/store-night). Scaling the ₹25 `control` arm alone to 100% of users puts **Bengaluru at +₹4.88/order (+₹46,640 profitable)**, **Mumbai near breakeven at −₹3.71/order (−₹30,530)**, and **Gurugram/Hyderabad deeply underwater (−₹50.94 / −₹46.02 per order, −₹4.62L combined)**.

2. **Free night delivery (₹0) destroyed margin and its order lift evaporated by Week 16:**  
   Across all 42,000 assigned users, waiving the ₹25 fee lifted pooled night orders/user by **+14.85%** (0.6501 → 0.7467, p < 0.0001), **but** cut **variable CM per order by ₹24.70** (₹59.13 → ₹34.43) and **variable CM per assigned user by ₹12.73 (−33.1%, p < 0.0001)** — **−₹2.69 lakh** of lost variable margin in treatment alone. Worse, the volume lift was pure **novelty**: it fell steadily at **−4.26 pp/week (p = 0.0022)**, dropping from **+36.57% in W9** to **−0.03% in W16 (p = 0.9940)**. Conversion barely moved (**21.53% vs 21.18%, p = 0.3773**); free delivery mainly subsidized repeat orders from existing buyers.

3. **Conclusion holds under every refund accounting assumption:**  
   Night CM is strongly negative under all three refund formulas: **−₹21.52/order** (literal `cost_sheet.json`, no refund deduction), **−₹24.36/order** (primary: `0.22 × refund`), and **−₹34.44/order** (worst-case `1.0 × refund` grocery spoilage). City ranking is identical in all three cases (Hyderabad worst, Bengaluru best), and night orders also show higher refund rates (**2.72% vs 1.81%**) and lower AOV (**₹475 vs ₹575**) than day orders.

### Key Risks & Mitigations
- **Brand/churn risk from removing free delivery & pausing two cities:** Sunset free delivery with advance notice; in Gurugram/Hyderabad, consider consolidating from 4 → 2 night hubs (doubling density toward ~42 orders/store-night) before exiting completely.
- **Unexplored price points & basket thresholds:** Only ₹0 and ₹25 were tested. Pilot a **₹600–₹700 minimum order value** for discounted delivery in Bengaluru/Mumbai instead of blanket waivers, and keep monitoring daytime retention (currently flat: +0.0326 day orders/user, p = 0.2752).
- **Refund spoilage & shared-store-cost distortion:** Confirm true recovery rate on night refunds (if 100% write-off, Bengaluru's break-even rises from **38.5 → 46.6 orders/store-night** at ₹25 fee). Monitor on-time SLA (already strong at **80.3%** night vs **66.6%** day) and shared rider pool utilization.

---

## 2. Data Quality & Cleaning Summary

Cleaned pipeline: [`clean.py`](clean.py) → full log in [`data_quality.md`](data_quality.md).

- **Reconciliation:** `340,249` raw rows − `3,702` duplicate `order_id`s − `900` unique QA test orders (`C_TEST_QA`) − `8,661` unique `CANCELLED` rows − `10,005` unique negative `REFUNDED` rows (linked back to parent orders) = **`316,981` clean delivered orders** (`2026-08-03 06:00:31` to `2026-11-22 23:59:33 IST`).
- **UTC proof (`102,224` raw `legacy_pos` rows):** 100% end in `Z` (vs 0% of `app` rows); all 1,547 cross-system duplicate `order_id`s differ by **exactly +330 minutes (5h 30m)**; shifting `+05:30` eliminates all **8,795** impossible closed-hour (04:00–06:00) orders and all **3,483** pre-launch night orders, matching `app`'s exact hourly shape (ratio `0.409–0.445`).
- **Duplicates (`3,702` removed):** 1,133 exact raw duplicates, 1,022 differing only in city spelling, 775 in timestamp/source format, and 772 in both — **0 business-field conflicts** remain after normalization.
- **City spelling standardization:** 102,359 raw rows updated across 13 variants (e.g., `BLR`, `Bangalore`, `bengaluru `, `Bombay`, `Gurgaon`, `Hyd`) → 4 canonical cities with **0** mismatches vs `stores.csv` and `customers.csv`.
- **Refund linking:** 100% of 10,005 unique negative `<order_id>-R` rows matched a `DELIVERED` parent order (9,939 partial, 66 full; ₹33,74,553.45 total).

![UTC to IST Proof](charts/utc_proof.png)

---

## 3. Unit Economics (Since Launch: 28 Sep – 22 Nov 2026 IST)

**Primary formula:** `net_revenue = 0.22 × (gmv − discount − refund) + delivery_fee`.  
**Costs:** Hour-band rider fee (`₹58` night, `₹42` late evening, `₹34` day) + `₹7` packaging/order + `₹2,300` fixed night store cost × **896 store-nights** (16 night-enabled stores × 56 nights = `₹20,60,800`; **0 empty store-nights** verified on full spine).

### By Hour Band (IST)

| Hour Band | Orders | GMV (₹) | Net Rev (₹) | Rider + Pkg (₹) | Night Store Cost (₹) | Total CM (₹) | CM / Order (₹) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 00–04 Night | 29,343 | 13,940,154.26 | 3,253,201.95 | 1,907,295.00 | 2,060,800.00 | **−714,893.05** | **−24.36** |
| 06–12 Morning | 30,545 | 17,517,924.07 | 4,161,621.88 | 1,252,345.00 | 0.00 | 2,909,276.88 | +95.25 |
| 12–17 Afternoon | 39,435 | 22,847,519.08 | 5,425,510.75 | 1,616,835.00 | 0.00 | 3,808,675.75 | +96.58 |
| 17–22 Evening | 59,747 | 34,263,985.71 | 8,146,053.92 | 2,449,627.00 | 0.00 | 5,696,426.92 | +95.34 |
| 22–24 Late Evening | 14,656 | 8,434,222.32 | 2,003,246.00 | 718,144.00 | 0.00 | 1,285,102.00 | +87.68 |

### Night Economics & Break-Even by City (224 Store-Nights Each)

| City | Night Orders | Orders / Store-Night | Store Cost / Ord (₹) | CM / Ord Primary (₹) | Total Night CM (₹) | Break-Even Ord/SN (@ ₹25 Fee) | Scaled Control-Only CM (8 wks, ₹) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Bengaluru | 10,070 | 45.0 | 51.16 | −4.69 | −47,252.86 | 38.5 | **+46,640.40** (+₹4.88/ord) |
| Mumbai | 8,973 | 40.1 | 57.42 | −12.34 | −110,717.87 | 39.2 | −30,530.25 (−₹3.71/ord) |
| Gurugram | 5,239 | 23.4 | 98.34 | −53.49 | −280,221.90 | 39.3 | −240,784.30 (−₹50.94/ord) |
| Hyderabad | 5,061 | 22.6 | 101.80 | −54.67 | −276,700.42 | 38.2 | −221,347.21 (−₹46.02/ord) |

![Unit Economics](charts/unit_economics.png)

### Refund-Treatment Sensitivity & Second-Way Verification

![Refund Sensitivity](charts/refund_sensitivity.png)

- **Cross-check (DuckDB SQL vs independent pandas):** GMV (`₹97,003,805.44`), net revenue (`₹22,989,634.50`), rider + packaging (`₹7,944,246.00`), night store cost (`₹2,060,800.00`), and total contribution margin (`₹12,984,588.50`) all match with **₹0.0000 difference**.
- **Tableau export check (`tableau_orders.csv`, 35.37 MB, 316,981 rows):** Summed row-by-row rounded post-launch CM = `₹12,984,588.33` (₹0.17 rounding across 316,981 rows). Full check totals in [`tableau_checks.md`](tableau_checks.md).

---

## 4. The 12 Business Questions (DuckDB SQL Summary)

Exact queries are in [`queries.sql`](queries.sql) and full tables in [`answers.md`](answers.md).

| # | Question | Answer |
| --- | --- | --- |
| 1 | Delivered orders after cleaning (all 16 weeks) | **316,981** |
| 2 | Net GMV (GMV − refunds) by city since launch (ranked) | 1. Bengaluru ₹32,123,771.74 · 2. Mumbai ₹29,164,027.49 · 3. Gurugram ₹17,017,372.66 · 4. Hyderabad ₹16,815,852.52 |
| 3 | Night share of orders since launch (%) | **16.89%** (29,343 / 173,726) |
| 4 | Average order value (GMV) since launch | Night **₹475.08** · Day **₹575.30** |
| 5 | On-time % since launch (`delivered ≤ promised`) | Night **80.31%** · Day **66.58%** |
| 6 | Contribution margin / order since launch (primary) | Night **₹−24.36** · Day **+₹94.88** *(no-refund: −₹21.52 / +₹97.17; full write-off: −₹34.44 / +₹86.76)* |
| 7 | City with most negative CM / night order | **Hyderabad** (**−₹54.67**/order primary) |
| 8 | Night repeat rate (≥2 night orders since launch) | **85.72%** (7,687 / 8,968) |
| 9 | Refund rate (refunded GMV % of GMV) since launch | Night **2.72%** · Day **1.81%** |
| 10 | Duplicate order rows removed | **3,702** |
| 11 | Raw rows stamped in UTC (`legacy_pos`) | **102,224** |
| 12 | Night orders / assigned user (`free_delivery` vs `control`) | **0.7467** vs **0.6501** (**+14.85% lift**) |

---

## 5. Free Night Delivery Experiment Readout

Full readout with city slices & operational checks: [`experiment.md`](experiment.md).

- **Randomization / SRM:** `free_delivery` **21,098** vs `control` **20,902** (`χ² = 0.9147`, `p = 0.3389` — **Pass**).
- **Pre-launch balance (W1–W8):** Volume (`p = 0.8257`), GMV (`p = 0.5337`), AOV (`p = 0.1381`), variable CM (`p = 0.3934`), and city mix (`p = 0.4925`) all balanced cleanly. Small statistically significant imbalances appeared in **pre-launch active %** (`86.82% vs 85.77%`, `p = 0.0017`) and **tenure** (`−2.95 days`, `p = 0.0088`).
- **Core results (all 42,000 assigned users incl. zero-order users):**

| Metric | `free_delivery` (₹0) | `control` (₹25) | Diff | % Lift | 95% CI | p-value |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Night conversion (%) | 21.53% | 21.18% | +0.35 pp | +1.67% | [−0.43, +1.14] pp | 0.3773 |
| Night orders / user | 0.7467 | 0.6501 | +0.0966 | +14.85% | [+0.0670, +0.1262] | < 0.0001 |
| Night orders / converter | 3.4685 | 3.0703 | +0.3982 | +12.97% | [+0.3291, +0.4674] | < 0.0001 |
| Night AOV (₹) | 475.54 | 474.54 | +0.99 | +0.21% | [−4.19, +6.18] | 0.7072 |
| Night var CM / order (₹) | 34.43 | 59.13 | −24.70 | −41.77% | [−25.86, −23.54] | < 0.0001 |
| Night total CM / order (₹) | −35.74 | −11.17 | −24.57 | — | [−25.88, −23.26] | < 0.0001 |
| Night var CM / user (₹) | 25.71 | 38.44 | −12.73 | −33.13% | [−14.35, −11.12] | < 0.0001 |
| Night total CM / user (₹) | −26.69 | −7.26 | −19.43 | — | [−20.81, −18.05] | < 0.0001 |

- **Novelty decay (W9 → W16):** Weekly lift plunged from **+36.57% (W9)** → **+27.19% (W10)** → **+12.05% (W11)** → **+14.42% (W12)** → **+10.19% (W13)** → **+12.51% (W14)** → **+7.47% (W15)** → **−0.03% (W16, p = 0.9940)**. Linear slope = **−4.258 pp/week** (`R² = 0.814`, `p = 0.0022`).
- **Key limitations:** Shared fixed store cost mixes treatment/control inside the same 16 stores (always evaluate fee waivers on variable CM first), rider-pool SUTVA interference, only two fee points tested (₹0 vs ₹25), 8-week horizon, and minor baseline active-%/tenure skew.

![Experiment Effects](charts/experiment_effects.png)

---

## 6. AI Judgment — Real Checks & Mistakes Caught This Session

Every item below reflects an **actual check or bug** encountered and fixed during this analysis session:

1. **Hardcoded experiment narrative reversed the real finding:** The first draft of `experiment.py` had hardcoded summary sentences claiming *"No novelty decay detected"*, *"Driven mainly by conversion"*, and *"All pre-launch balance tests pass cleanly"*. Inspecting the generated `experiment.md` numbers exposed all three claims as **wrong**: weekly lift collapsed at **−4.26 pp/week (p = 0.0022)** to **−0.03% in W16**, conversion was **not significant (+0.35 pp, p = 0.3773)**, and two pre-launch checks had `p < 0.01` imbalances (active % +1.05 pp, tenure −2.95 days). I rewrote `experiment.py` to generate directional wording dynamically from computed statistics.
2. **Duplicate detection beyond exact rows:** Stopping at exact-row duplicates would have removed only **1,133** rows instead of **3,702**. Checking `unique order_id` revealed **2,569** additional duplicate pairs differing in city spelling and/or UTC vs IST timestamp format — and cross-checking business fields after normalization verified **0** conflicts.
3. **`C_TEST_QA` caught during exploration:** An early stdlib audit assumed every `orders.customer_id` existed in `customers.csv` and threw `KeyError: 'C_TEST_QA'`, confirming 917 raw test rows (900 unique, 17 duplicates) all belonged to `C_TEST_QA` with zero non-test unknown IDs.
4. **Refund-treatment ambiguity surfaced explicitly:** `cost_sheet.json` omitted refunds from net revenue while the prompt asked for *net revenue after discounts and refunds*. Rather than silently picking one formula, all three treatments (`no refund`, `0.22 × refund`, `1.0 × refund`) were computed and charted, proving the CFO decision is unchanged across all three.
5. **Visual chart inspection caught formatting bug:** Opening all four PNGs revealed `"+-0%"` on Week 16 of `experiment_effects.png` (caused by `f"+{val:.0f}%"` on `-0.03`). Fixed to handle near-zero values cleanly and re-verified the rendered image.
6. **Second-way verification:** Reconciled DuckDB SQL against independent pandas code to **₹0.0000 difference** across GMV, net revenue, variable costs, fixed store costs, and contribution margin — and verified `tableau_orders.csv` rounding discrepancy (`₹0.17` across 316,981 rows).
