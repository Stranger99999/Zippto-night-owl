# Experiment Readout — Free Night Delivery A/B Test

**Treatment (`free_delivery`):** ₹0 delivery fee on night orders (`00:00–03:59 IST`), ₹15 day fee.  
**Control (`control`):** ₹25 delivery fee on night orders (`00:00–03:59 IST`), ₹15 day fee.  
**Population:** **All 42,000 assigned customers** from `experiment_assignment.csv` (assigned `2026-09-28`), **including zero-order users** in every per-user denominator.  
**Evaluation window:** Weeks 9–16 (`2026-09-28` to `2026-11-22 IST`, 56 nights).  
**Primary net revenue formula:** `0.22 × (GMV − discount − refund) + delivery_fee` (fixed store cost of ₹2,300/store-night allocated evenly across each store-night's delivered orders where labeled *incl. store cost*).

---

## 1. Executive Summary

- **Order volume lifted significantly over the 8-week pool:** Free delivery increased night orders per assigned user from **0.6501** to **0.7467** (**+14.85%**, 95% CI `[+0.0670, +0.1262]`, Welch p < 0.0001, Mann-Whitney p 0.0160).
- **Driven almost entirely by higher repeat frequency, NOT new buyers:** Night conversion barely moved (**21.18%** → **21.53%**, **+0.35 pp**, +1.67% rel., p = 0.3773 — not statistically significant), while orders per converting user jumped from **3.070** to **3.469** (**+12.97%**, p < 0.0001).
- **Margin collapsed on both a per-order AND per-user basis:** Waiving ₹25/order across *all* treatment orders (not just incremental ones) cut **variable CM per night order by ₹24.70** (₹59.13 → ₹34.43, p < 0.0001). Even **per assigned user**, **variable night CM fell by ₹12.73/user** (₹38.44 → ₹25.71, p < 0.0001), destroying **₹268,664.30** in variable contribution margin across the 21,098 treatment users vs scaled control.
- **Strong novelty decay detected:** Weekly order lift started at **+36.57% in W9**, faded to **-0.03% in W16** (p = 0.9940), with a significant downward trend of **-4.26 pp/week** (R² = 0.814, p = 0.0022).

---

## 2. Randomization & Pre-Launch Balance Checks (Weeks 1–8)

### Sample Ratio Mismatch (SRM)
- `free_delivery`: **21,098** users (50.23%)
- `control`: **20,902** users (49.77%)
- Chi-square goodness-of-fit vs 50/50: `χ² = 0.9147`, **`p = 0.3389`** → **Pass — no SRM evidence (p ≥ 0.01).**

### Pre-Launch Balance (2026-08-03 to 2026-09-27 IST; Day Orders Only)

| Metric | `free_delivery` | `control` | Diff | 95% CI | p-value |
| --- | ---: | ---: | ---: | ---: | ---: |
| Customers ordering pre-launch (%) | 86.82% | 85.77% | +1.05 pp | [+0.39, +1.71] pp | 0.0017 |
| Pre-launch orders / user | 3.4076 | 3.4141 | -0.0065 | [-0.0648, +0.0517] | 0.8257 |
| Pre-launch GMV / user (₹) | 1,961.78 | 1,972.91 | -11.13 | [-46.19, +23.93] | 0.5337 |
| Pre-launch AOV (₹/order) | 575.71 | 577.87 | -2.16 | [-5.01, +0.69] | 0.1381 |
| Pre-launch variable CM / user (₹) | 323.37 | 325.97 | -2.60 | [-8.57, +3.37] | 0.3934 |
| Tenure before launch (days) | 253.62 | 256.57 | -2.95 | [-5.16, -0.74] | 0.0088 |

### City Distribution Balance (`χ² = 2.4062`, `p = 0.4925`)

| City | `free_delivery` | `control` | Treatment Share |
| --- | ---: | ---: | ---: |
| Bengaluru | 7,255 | 7,119 | 50.47% |
| Mumbai | 6,387 | 6,254 | 50.53% |
| Gurugram | 3,729 | 3,798 | 49.54% |
| Hyderabad | 3,727 | 3,731 | 49.97% |

Pre-launch **volume, GMV, AOV, variable CM, and city mix** all pass cleanly (p > 0.05). However, small statistically significant imbalances exist in **pre-launch active % (+1.05 pp, p = 0.0017), tenure (-2.95 days, p = 0.0088)** — likely minor sampling noise or mild assignment skew at N = 42,000, so consider DiD/CUPED covariate adjustment in any future test.

---

## 3. Core Post-Launch Results (Weeks 9–16, Zero-Order Users Included)

| Metric | Unit | `free_delivery` | `control` | Diff | % Lift | 95% CI (Diff) | p-value |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Night conversion** (≥1 order) | % users | 21.53% | 21.18% | +0.35 pp | +1.67% | [-0.43, +1.14] pp | 0.3773 |
| **Night orders / assigned user** | / user | 0.7467 | 0.6501 | +0.0966 | +14.85% | [+0.0670, +0.1262] | < 0.0001 *(MWU 0.0160)* |
| Night orders / converting user | / buyer | 3.4685 | 3.0703 | +0.3982 | +12.97% | [+0.3291, +0.4674] | < 0.0001 |
| **Night GMV / assigned user** | ₹/user | 355.09 | 308.51 | +46.57 | +15.10% | [+32.03, +61.11] | < 0.0001 |
| **Night AOV** (GMV) | ₹/order | 475.54 | 474.54 | +0.99 | +0.21% | [-4.19, +6.18] | 0.7072 |
| **Night CM / order (variable)** | ₹/order | 34.43 | 59.13 | -24.70 | -41.77% | [-25.86, -23.54] | < 0.0001 |
| **Night CM / order (incl. store cost)** | ₹/order | -35.74 | -11.17 | -24.57 | — | [-25.88, -23.26] | < 0.0001 |
| **Night CM / assigned user (variable)** | ₹/user | 25.71 | 38.44 | -12.73 | -33.13% | [-14.35, -11.12] | < 0.0001 |
| **Night CM / assigned user (incl. store cost)** | ₹/user | -26.69 | -7.26 | -19.43 | — | [-20.81, -18.05] | < 0.0001 |

### Operational & Day-Spillover Checks

| Check Metric | `free_delivery` | `control` | Diff | 95% CI | p-value |
| --- | ---: | ---: | ---: | ---: | ---: |
| Day orders / user (post-launch) | 3.4539 | 3.4213 | +0.0326 | [-0.0260, +0.0912] | 0.2752 |
| Day variable CM / user (post-launch, ₹) | 328.66 | 323.68 | +4.98 | [-0.99, +10.95] | 0.1019 |
| Total (Day + Night) orders / user | 4.2006 | 4.0714 | +0.1292 | [+0.0635, +0.1949] | 0.0001 |
| Total (Day + Night) CM / user (incl. store cost, ₹) | 301.97 | 316.41 | -14.45 | [-20.58, -8.31] | < 0.0001 |
| Night on-time % | 80.36% | 80.26% | +0.10 pp | [-0.81, +1.02] pp | 0.8225 |
| Night refunded orders (%) | 4.68% | 4.56% | +0.13 pp | [-0.35, +0.61] pp | 0.5988 |

*(Night refunded GMV as % of GMV: `free_delivery` 2.70% vs `control` 2.73%.)*

---

## 4. Novelty Check by Week (Weeks 9–16)

| Week | Treat Orders | Ctrl Orders | Treat Conv % | Ctrl Conv % | Treat Ord/User | Ctrl Ord/User | % Lift | 95% CI (Ord/User Diff) | p-value |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| W9 | 2,287 | 1,659 | 8.57% | 6.61% | 0.1084 | 0.0794 | +36.57% | [+0.0222, +0.0358] | < 0.0001 |
| W10 | 2,117 | 1,649 | 8.14% | 6.75% | 0.1003 | 0.0789 | +27.19% | [+0.0149, +0.0280] | < 0.0001 |
| W11 | 2,012 | 1,779 | 7.67% | 7.09% | 0.0954 | 0.0851 | +12.05% | [+0.0037, +0.0169] | 0.0023 |
| W12 | 1,908 | 1,652 | 7.48% | 6.75% | 0.0904 | 0.0790 | +14.42% | [+0.0051, +0.0177] | 0.0004 |
| W13 | 1,863 | 1,675 | 7.31% | 6.78% | 0.0883 | 0.0801 | +10.19% | [+0.0019, +0.0145] | 0.0112 |
| W14 | 1,934 | 1,703 | 7.54% | 6.89% | 0.0917 | 0.0815 | +12.51% | [+0.0038, +0.0166] | 0.0017 |
| W15 | 1,856 | 1,711 | 7.19% | 6.77% | 0.0880 | 0.0819 | +7.47% | [-0.0003, +0.0125] | 0.0620 |
| W16 | 1,777 | 1,761 | 6.92% | 7.17% | 0.0842 | 0.0843 | -0.03% | [-0.0063, +0.0063] | 0.9940 |

- **Linear trend in weekly % lift (W9 → W16):** slope = **-4.258 pp/week** (`R² = 0.814`, `p = 0.0022`).
- **Interpretation:** Statistically significant trend in weekly lift — inspect early vs late weeks before extrapolating.

---

## 5. Heterogeneous Effects by City

| City | Treat Users | Ctrl Users | Conv % (T vs C) | Ord/User (T vs C) | % Lift | p-value | Var CM/User Diff (p) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Bengaluru | 7,255 | 7,119 | 21.34% vs 21.65% | 0.7359 vs 0.6646 | +10.74% | 0.0057 | ₹-12.94 (< 0.0001) |
| Mumbai | 6,387 | 6,254 | 22.20% vs 21.07% | 0.7681 vs 0.6503 | +18.12% | < 0.0001 | ₹-12.55 (< 0.0001) |
| Gurugram | 3,729 | 3,798 | 21.53% vs 20.54% | 0.7654 vs 0.6280 | +21.88% | 0.0001 | ₹-10.58 (< 0.0001) |
| Hyderabad | 3,727 | 3,731 | 20.74% vs 21.09% | 0.7124 vs 0.6449 | +10.47% | 0.0558 | ₹-14.85 (< 0.0001) |

---

## 6. How Could This Result Be Wrong?

1. **Shared fixed store-cost allocation mixes groups:** Because `free_delivery` and `control` users order from the same 16 night-enabled stores, spreading ₹2,300/store-night *per order* mechanically makes treatment look slightly *better* on `CM incl. store cost` (extra treatment orders dilute the shared fixed cost). **Always judge the fee-waiver decision on variable CM first** (where fixed costs are identical in both arms) — and notice variable CM per user still **worsened** by ₹12.73/user!
2. **SUTVA / rider-capacity interference:** Extra night orders from `free_delivery` share the same rider pool with `control` users. If treatment orders ever delayed control deliveries, control demand could be slightly suppressed (exaggerating lift). Conversely, higher store density in a full rollout might lower fixed cost/order without raising rider cost.
3. **Only two price points tested (₹0 vs ₹25):** The test proves ₹0 destroys margin relative to ₹25, *not* that ₹25 is optimal. A modest fee (₹15–₹20), minimum order value (e.g., free delivery only above ₹600–₹700 GMV), or targeted promo could capture demand without subsidizing small baskets.
4. **8-week horizon misses long-term habit/retention:** If free delivery acquires customers who later stay profitable during daytime (note day orders/user: +0.0326, p = 0.2752), 8 weeks might miss multi-quarter LTV. Right now, there is no statistically significant daytime lift.
5. **Refund cost assumption:** Primary CM deducts `0.22 × refund`. If refunded night groceries are non-recoverable spoilage (`1.0 × refund`), marginal variable CM on the extra treatment orders drops further, making free delivery even worse.
6. **Binary randomization vs city/household clustering:** Assignment is by `customer_id`; multiple users in the same household could share accounts or notice different fees, introducing mild spillover.
7. **Multiple comparisons:** Secondary metrics (city slices, weekly slices) were tested without Bonferroni correction; focus decisions on the pre-specified primary outcomes (night orders/user, conversion, and variable CM/user).
