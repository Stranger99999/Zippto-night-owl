# Tableau Check Totals (`tableau_orders.csv`)

Use these exact totals in Tableau Public after connecting `tableau_orders.csv` (file size: **35.37 MB**; **316,981 rows**; **0** empty store-night rows added).

| Scope | Metric | Expected Value |
| --- | --- | ---: |
| All 16 Weeks | `SUM(order_count)` | **316,981** |
| All 16 Weeks | `SUM(gmv)` | **₹179,631,206.20** |
| All 16 Weeks | `SUM(refund)` | **₹3,374,553.45** |
| Since Launch (`since_launch = True`) | `SUM(order_count)` | **173,726** |
| Since Launch | Night `SUM(order_count)` | **29,343** |
| Since Launch | Day `SUM(order_count)` | **144,383** |
| Since Launch | `SUM(gmv)` | **₹97,003,805.44** |
| Since Launch | `SUM(net_revenue)` | **₹22,989,634.50** |
| Since Launch | `SUM(costs)` | **₹10,005,046.17** |
| Since Launch | `SUM(contribution_margin)` | **₹12,984,588.33** |
| Since Launch — Night | `SUM(contribution_margin)` | **₹-714,893.22** (₹-24.36/order) |
| Since Launch — Day | `SUM(contribution_margin)` | **₹13,699,481.55** (₹94.88/order) |

**Tip for Tableau:** Always use `SUM([contribution_margin]) / SUM([order_count])` (not `AVG([contribution_margin])`) so any empty store-night rows (`order_count = 0`) are weighted accurately.
