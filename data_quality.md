# Data Quality Log — Zippto Night Owl

Generated automatically by `clean.py` from `raw_data/orders.csv` and dimension files.

## 1. Before / After Row Reconciliation

| Step | Rows Affected | Rows Remaining | Notes |
| --- | ---: | ---: | --- |
| Raw `orders.csv` | — | **340,249** | `DELIVERED`: 321,328, `REFUNDED`: 10,128, `CANCELLED`: 8,793 |
| Convert `legacy_pos` UTC → IST (`+05:30`) | **102,224** updated | 340,249 | All `legacy_pos` timestamps end in `Z` (102,224/102,224); 0 `app` timestamps end in `Z` |
| Standardize city spellings | **102,359** updated | 340,249 | 13 raw variants mapped to 4 canonical cities |
| Deduplicate on `order_id` | **−3,702** removed | 336,547 | Keep `app` row first; **0** conflicts on business fields after city + TZ normalization |
| Remove test orders (`is_test = True` / `C_TEST_QA`) | **−900** removed | 335,647 | Raw test rows: 917 (17 were duplicates); deduped: `DELIVERED` 870, `CANCELLED` 30 |
| Exclude `CANCELLED` rows | **−8,661** separated | 326,986 | Stored in `data_clean/orders_cancelled.csv` |
| Link negative `REFUNDED` rows to parent orders | **10,005** merged | **316,981** | 100% matched `DELIVERED` parent orders (`0` orphaned; max 1 refund row per order) |

**Final clean delivered orders (all 16 weeks):** **316,981**  
**IST date range:** `2026-08-03 06:00:31` to `2026-11-22 23:59:33`

---

## 2. Issue Log

| # | Issue | Raw Rows Affected | Fix Applied | Verification |
| --- | --- | ---: | --- | --- |
| 1 | Mixed UTC & IST timestamps (`source_system = legacy_pos`) | 102,224 | Parse `legacy_pos` as UTC, convert to `Asia/Kolkata` (`+05:30`) before any date/hour/launch logic | Closed hours 04–05 drop from 8,795 → 0; pre-launch night orders drop from 3,483 → 0 |
| 2 | Duplicate `order_id` rows | 3,702 | Normalize city + TZ first, verify 0 business conflicts, keep `app` row deterministically | 340,249 → 336,547 unique `order_id`s |
| 3 | Inconsistent city spellings & trailing spaces | 102,359 | Trim, lowercase, map 13 raw variants to 4 canonical names | 0 mismatches vs `stores.csv` and `customers.csv` |
| 4 | QA test orders (`customer_id = C_TEST_QA`) | 917 raw (900 unique) | Remove all rows where `is_test = True` or `customer_id` contains `TEST` | 0 unknown customers/stores/riders remain |
| 5 | Separate negative refund rows (`<order_id>-R`, `status = REFUNDED`) | 10,128 raw (10,005 unique) | Strip `-R`, negate GMV to positive `refund`, aggregate & LEFT JOIN to `DELIVERED` parent orders | 9,939 partial + 66 full = 10,005 refunded delivered orders; ₹3,374,553.45 total |
| 6 | Cancelled orders (`status = CANCELLED`) | 8,793 raw (8,661 unique) | Excluded from delivered-order KPIs; saved separately | All 316,981 delivered rows have non-null `delivered_minutes` |
| 7 | Missing `promo_code` | Blank on non-promo orders | Left blank (no promo applied); checked `discount > 0` iff `promo_code` present | 0 invalid promo/discount combinations |

---

## 3. Evidence That `legacy_pos` Rows Are UTC

Three independent checks prove `source_system = 'legacy_pos'` (102,224 raw rows) is stamped in UTC while `app` (238,025 raw rows) is IST:

1. **ISO-8601 format:** 102,224 of 102,224 `legacy_pos` rows use `YYYY-MM-DDTHH:MM:SSZ` (trailing `Z` = UTC). 0 of 238,025 `app` rows end in `Z`.
2. **Cross-system duplicate timestamps:** 1,547 duplicate `order_id`s appear in **both** `app` and `legacy_pos`. Every single pair (`100% = True`) differs by **exactly +330 minutes (5h 30m)**.
3. **Operating-hours alignment (delivered non-test orders):** Zippto is closed `04:00–06:00` IST and had no night orders before `28 Sep 2026`. Raw `legacy_pos` timestamps show **8,795** orders at hours 04–05 and **3,483** pre-launch night orders; after shifting `+05:30` to IST, both drop to **0** (matching `app`: 0 closed-hour, 0 pre-launch night) and the `legacy_pos_IST / app` ratio stays constant across all 22 open hours (0.409–0.445).

| Hour | `app` (IST) | `legacy_pos` Raw (UTC) | `legacy_pos` Shifted (IST) | `pos_IST / app` |
| --- | ---: | ---: | ---: | ---: |
| 00:00 | 8,634 | 389 | 3,786 | 0.438 |
| 01:00 | 6,297 | 1,340 | 2,602 | 0.413 |
| 02:00 | 3,720 | 2,127 | 1,640 | 0.441 |
| 03:00 | 2,084 | 2,985 | 910 | 0.437 |
| 04:00 | 0 | 3,993 | 0 |  |
| 05:00 | 0 | 4,802 | 0 |  |
| 06:00 | 2,058 | 5,267 | 841 | 0.409 |
| 07:00 | 4,101 | 4,876 | 1,752 | 0.427 |
| 08:00 | 6,068 | 4,354 | 2,563 | 0.422 |
| 09:00 | 8,453 | 4,414 | 3,507 | 0.415 |
| 10:00 | 10,263 | 4,910 | 4,406 | 0.429 |
| 11:00 | 12,324 | 5,718 | 5,230 | 0.424 |
| 12:00 | 12,358 | 6,766 | 5,271 | 0.427 |
| 13:00 | 10,191 | 7,596 | 4,381 | 0.430 |
| 14:00 | 10,319 | 7,975 | 4,361 | 0.423 |
| 15:00 | 10,134 | 7,569 | 4,400 | 0.434 |
| 16:00 | 12,440 | 6,190 | 5,431 | 0.437 |
| 17:00 | 14,448 | 4,386 | 6,184 | 0.428 |
| 18:00 | 16,168 | 3,644 | 7,202 | 0.445 |
| 19:00 | 18,525 | 3,213 | 7,983 | 0.431 |
| 20:00 | 18,388 | 2,086 | 7,965 | 0.433 |
| 21:00 | 16,422 | 1,284 | 7,129 | 0.434 |
| 22:00 | 12,506 | 456 | 5,349 | 0.428 |
| 23:00 | 8,201 | 0 | 3,447 | 0.420 |

---

## 4. Duplicate Breakdown (3,702 Removed)

- **Exact raw duplicates:** 1,133
- **Differ only in raw `city` spelling:** 1,022
- **Differ only in `created_at` format/TZ + `source_system`:** 775
- **Differ in `city` + `created_at`/`source_system`:** 772
- **Other conflicts:** 0
- **Conflicts after city + TZ normalization:** **0**

| Duplicate Group | Rows Removed |
| --- | ---: |
| `is_test=False`, `status=CANCELLED` | 101 |
| `is_test=False`, `status=DELIVERED` | 3,461 |
| `is_test=False`, `status=REFUNDED` | 123 |
| `is_test=True`, `status=CANCELLED` | 1 |
| `is_test=True`, `status=DELIVERED` | 16 |

---

## 5. City Spelling Standardization

| Raw Spelling | Raw Rows | Canonical City |
| --- | ---: | --- |
| `'Bengaluru'` | 80,300 | `Bengaluru` |
| `'Mumbai'` | 72,839 | `Mumbai` |
| `'Gurugram'` | 42,640 | `Gurugram` |
| `'Hyderabad'` | 42,111 | `Hyderabad` |
| `'Bombay'` | 15,687 | `Mumbai` |
| `'mumbai'` | 15,577 | `Mumbai` |
| `'bengaluru '` | 11,624 | `Bengaluru` |
| `'Bangalore'` | 11,578 | `Bengaluru` |
| `'BLR'` | 11,501 | `Bengaluru` |
| `'Gurgaon'` | 9,228 | `Gurugram` |
| `'gurugram'` | 9,088 | `Gurugram` |
| `'hyderabad '` | 9,041 | `Hyderabad` |
| `'Hyd'` | 9,035 | `Hyderabad` |

---

## 6. Dimension & Integrity Checks

- `customers.csv`: 42,000 unique customers, 4 canonical cities, 0 nulls.
- `experiment_assignment.csv`: 42,000 unique customers matching `customers.csv` 1-to-1, all assigned `2026-09-28`.
- `stores.csv`: 28 stores (4 `night_enabled = True` + 3 `False` per city). **0** night orders occurred at non-night-enabled stores.
- `riders.csv`: 240 riders (60 per city).
- City mismatches on clean delivered orders: **0** vs `stores.csv`, **0** vs `customers.csv`.
- Financial bounds: all `gmv > 0`, all `0 <= discount <= gmv`, all `refund <= gmv`.
