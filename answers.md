# Zippto Night Owl — 12 Business Questions & Unit Economics

All metrics are computed on **cleaned `DELIVERED` orders** with timestamps converted to **IST** (`legacy_pos` UTC → IST `+05:30`), duplicates removed, test orders removed, and city names standardized.  
- **Night:** `00:00–03:59 IST` | **Day:** `06:00–23:59 IST` (closed `04:00–06:00 IST`)
- **Since launch:** `2026-09-28 00:00:00 IST` through `2026-11-22 23:59:59 IST` (Weeks 9–16; **56 nights**, **16 night-enabled stores**, **896 store-nights**, **0 empty store-nights**)
- **Primary net revenue formula:** `0.22 × (GMV − discount − refund) + delivery_fee` (matches prompt wording *after discounts and refunds*). Sensitivity for literal `cost_sheet.json` (no refund deduction) and full-write-off (`1.0 × refund`) is shown in Q6 and Q7.

---

## Summary Table (12 Questions)

| # | Question | Answer | SQL Query Tag |
| --- | --- | --- | --- |
| 1 | Delivered orders after cleaning (all 16 weeks) | **316,981** | `Q1` |
| 2 | Net GMV (GMV − refunds) by city since launch (ranked) | 1. Bengaluru: ₹32,123,771.74; 2. Mumbai: ₹29,164,027.49; 3. Gurugram: ₹17,017,372.66; 4. Hyderabad: ₹16,815,852.52 | `Q2` |
| 3 | Night share of orders since launch (%) | **16.89%** (29,343 / 173,726) | `Q3` |
| 4 | Average order value (GMV) since launch | Night **₹475.08** · Day **₹575.30** | `Q4` |
| 5 | On-time % since launch (`delivered ≤ promised`) | Night **80.31%** · Day **66.58%** | `Q5` |
| 6 | Contribution margin / order since launch (primary) | Night **₹-24.36** · Day **₹94.88** *(see 3-way sensitivity below)* | `Q6` |
| 7 | City with most negative CM / night order | **Hyderabad** (**₹-54.67**/order primary) | `Q7` |
| 8 | Night repeat rate (≥2 night orders since launch) | **85.72%** (7,687 / 8,968) | `Q8` |
| 9 | Refund rate (refunded GMV % of GMV) since launch | Night **2.72%** · Day **1.81%** | `Q9` |
| 10 | Duplicate order rows removed | **3,702** | `Q10` |
| 11 | Raw rows stamped in UTC (`legacy_pos`) | **102,224** | `Q11` |
| 12 | Night orders / assigned user (`free_delivery` vs `control`) | **0.7467** vs **0.6501** (**+14.85% lift**) | `Q12` |

---

## Detailed Outputs & SQL References

See [`queries.sql`](queries.sql) for every exact query (tagged `-- [Q1]` through `-- [UE_CITY_DN]`).

### Q1. Delivered orders after cleaning (all 16 weeks)
| delivered_orders_all_16_weeks |
| --- |
| 316,981 |

### Q2. Net GMV by city since launch (ranked)
| city | orders_since_launch | gross_gmv | total_refunds | net_gmv | city_rank |
| --- | --- | --- | --- | --- | --- |
| Bengaluru | 58,749 | 32,768,928.70 | 645,156.96 | 32,123,771.74 | 1 |
| Mumbai | 53,326 | 29,750,190.00 | 586,162.51 | 29,164,027.49 | 2 |
| Gurugram | 31,009 | 17,351,666.92 | 334,294.26 | 17,017,372.66 | 3 |
| Hyderabad | 30,642 | 17,133,019.82 | 317,167.30 | 16,815,852.52 | 4 |

### Q3. Night share of orders since launch
| night_orders | total_orders | night_share_pct |
| --- | --- | --- |
| 29,343.00 | 173,726.00 | 16.89 |

### Q4. Average order value (GMV) since launch
| day_night | orders | avg_order_value_gmv | avg_net_gmv_after_refund |
| --- | --- | --- | --- |
| Night | 29,343 | 475.08 | 462.16 |
| Day | 144,383 | 575.30 | 564.89 |

### Q5. On-time % since launch
| day_night | orders | on_time_orders | on_time_pct |
| --- | --- | --- | --- |
| Night | 29,343 | 23,566.00 | 80.31 |
| Day | 144,383 | 96,136.00 | 66.58 |

### Q6. Contribution margin per order & refund-treatment sensitivity
| day_night | orders | store_nights | empty_store_nights | total_gmv | total_net_rev_primary | total_rider_cost | total_packaging_cost | total_night_store_cost | cm_per_order_primary | cm_per_order_no_refund_literal | cm_per_order_full_writeoff |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Night | 29,343 | 896 | 0.00 | 13,940,154.26 | 3,253,201.95 | 1,701,894.00 | 205,401.00 | 2,060,800.00 | -24.36 | -21.52 | -34.44 |
| Day | 144,383 | 0 | 0.00 | 83,063,651.18 | 19,736,432.55 | 5,026,270.00 | 1,010,681.00 | 0.00 | 94.88 | 97.17 | 86.76 |

> **Refund treatment note:** `cost_sheet.json` writes `0.22 * (GMV - discount) + delivery fee` (`no_refund_literal`), while the brief requests *net revenue after discounts and refunds* (`primary = 0.22 * (GMV - discount - refund) + delivery fee`). If refunded groceries are non-recoverable spoilage (`full_writeoff`), night CM worsens to **₹-34.44/order**. Night is strongly negative under **all three** assumptions.

### Q7. Night contribution margin per order by city
| city | night_orders | store_nights | store_cost_per_order | cm_per_order_primary | cm_per_order_no_refund | cm_per_order_full_writeoff |
| --- | --- | --- | --- | --- | --- | --- |
| Hyderabad | 5,061 | 224 | 101.80 | -54.67 | -52.14 | -63.64 |
| Gurugram | 5,239 | 224 | 98.34 | -53.49 | -50.65 | -63.53 |
| Mumbai | 8,973 | 224 | 57.42 | -12.34 | -9.41 | -22.73 |
| Bengaluru | 10,070 | 224 | 51.16 | -4.69 | -1.77 | -15.06 |

### Q8. Night repeat rate since launch
| night_customers | repeat_customers | night_repeat_rate_pct |
| --- | --- | --- |
| 8,968.00 | 7,687.00 | 85.72 |

### Q9. Refund rate since launch
| day_night | orders | refunded_orders | gross_gmv | refunded_gmv | refund_rate_pct | refunded_order_pct |
| --- | --- | --- | --- | --- | --- | --- |
| Night | 29,343 | 1,357.00 | 13,940,154.26 | 378,998.28 | 2.72 | 4.62 |
| Day | 144,383 | 4,320.00 | 83,063,651.18 | 1,503,782.75 | 1.81 | 2.99 |

### Q10. Duplicate order rows removed
| raw_rows | unique_order_ids | duplicate_rows_removed |
| --- | --- | --- |
| 340,249 | 336,547 | 3,702 |

### Q11. Raw UTC timestamp rows
| source_system | raw_rows |
| --- | --- |
| app | 238,025 |
| legacy_pos | 102,224 |

### Q12. Experiment: night orders per assigned user
| experiment_group | assigned_users | total_night_orders | night_orders_per_user | pct_lift_vs_control |
| --- | --- | --- | --- | --- |
| free_delivery | 21,098 | 15,754.00 | 0.7467 | 14.85 |
| control | 20,902 | 13,589.00 | 0.6501 | 0.00 |

---

## Unit Economics (Since Launch, 896 Store-Nights Included)

### By Hour Band (IST)
| hour_band | orders | gmv | discounts | refunds | delivery_fees | net_revenue | rider_cost | packaging_cost | night_store_cost | total_cm | cm_per_order |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 00-04 Night | 29,343 | 13,940,154.26 | 318,078.94 | 378,998.28 | 339,725.00 | 3,253,201.95 | 1,701,894.00 | 205,401.00 | 2,060,800.00 | -714,893.05 | -24.36 |
| 06-12 Morning | 30,545 | 17,517,924.07 | 355,272.61 | 328,802.01 | 458,175.00 | 4,161,621.88 | 1,038,530.00 | 213,815.00 | 0.00 | 2,909,276.88 | 95.25 |
| 12-17 Afternoon | 39,435 | 22,847,519.08 | 462,543.81 | 412,312.75 | 591,525.00 | 5,425,510.75 | 1,340,790.00 | 276,045.00 | 0.00 | 3,808,675.75 | 96.58 |
| 17-22 Evening | 59,747 | 34,263,985.71 | 703,234.03 | 606,892.93 | 896,205.00 | 8,146,053.92 | 2,031,398.00 | 418,229.00 | 0.00 | 5,696,426.92 | 95.34 |
| 22-24 Late Evening | 14,656 | 8,434,222.32 | 172,056.37 | 155,775.06 | 219,840.00 | 2,003,246.00 | 615,552.00 | 102,592.00 | 0.00 | 1,285,102.00 | 87.68 |

### By City and Day / Night
| city | day_night | orders | gmv | refunds | net_revenue | rider_cost | packaging_cost | night_store_cost | total_cm | cm_per_order |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Gurugram | Night | 5,239 | 2,469,618.56 | 67,463.41 | 575,513.10 | 303,862.00 | 36,673.00 | 515,200.00 | -280,221.90 | -53.49 |
| Hyderabad | Night | 5,061 | 2,420,228.80 | 58,201.10 | 567,464.58 | 293,538.00 | 35,427.00 | 515,200.00 | -276,700.42 | -54.67 |
| Mumbai | Night | 8,973 | 4,243,680.65 | 119,528.61 | 987,727.13 | 520,434.00 | 62,811.00 | 515,200.00 | -110,717.87 | -12.34 |
| Bengaluru | Night | 10,070 | 4,806,626.25 | 133,805.16 | 1,122,497.14 | 584,060.00 | 70,490.00 | 515,200.00 | -47,252.86 | -4.69 |
| Hyderabad | Day | 25,581 | 14,712,791.02 | 258,966.20 | 3,497,145.44 | 890,202.00 | 179,067.00 | 0.00 | 2,427,876.44 | 94.91 |
| Gurugram | Day | 25,770 | 14,882,048.36 | 266,830.85 | 3,534,557.34 | 897,068.00 | 180,390.00 | 0.00 | 2,457,099.34 | 95.35 |
| Mumbai | Day | 44,353 | 25,506,509.35 | 466,633.90 | 6,060,636.81 | 1,544,258.00 | 310,471.00 | 0.00 | 4,205,907.81 | 94.83 |
| Bengaluru | Day | 48,679 | 27,962,302.45 | 511,351.80 | 6,644,092.97 | 1,694,742.00 | 340,753.00 | 0.00 | 4,608,597.97 | 94.67 |

---

## Second-Way Verification (DuckDB vs Independent Pandas Calculation)

| Metric (Since Launch Total) | DuckDB SQL | Pandas | Difference |
| --- | ---: | ---: | ---: |
| Gross GMV (₹) | 97,003,805.44 | 97,003,805.44 | +0.0000 |
| Net Revenue — Primary (₹) | 22,989,634.50 | 22,989,634.50 | +0.0000 |
| Rider + Packaging Costs (₹) | 7,944,246.00 | 7,944,246.00 | +0.0000 |
| Night Store Cost (896 × ₹2,300) (₹) | 2,060,800.00 | 2,060,800.00 | +0.0000 |
| Total Contribution Margin (₹) | 12,984,588.50 | 12,984,588.50 | +0.0000 |

Zero-order store-nights verified on the full `16 × 56 = 896` spine: **0** (the spine still carries ₹2,300/store-night by design if any store-night were empty).
