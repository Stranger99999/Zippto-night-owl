-- Zippto Night Owl — DuckDB SQL Queries (12 business questions + unit economics)
-- Run via run_sql.py, which registers CSV views:
--   orders_delivered, orders_raw, stores, experiment_assignment, rider_cost
-- All timestamps in orders_delivered are already IST.
-- Night = hours 00:00–03:59 IST (hour < 4). Launch = 2026-09-28 00:00 IST.
-- Primary net_revenue = 0.22 * (gmv - discount - refund) + delivery_fee.
-- (Sensitivity vs literal cost_sheet.json and full refund write-off is computed below.)

-- Q1. How many delivered orders are there after cleaning (all 16 weeks)?
-- [Q1]
SELECT COUNT(*) AS delivered_orders_all_16_weeks
FROM orders_delivered;

-- Q2. Net GMV (GMV minus refunds) by city since launch, ranked.
-- [Q2]
SELECT
    city,
    COUNT(*) AS orders_since_launch,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund), 2) AS total_refunds,
    ROUND(SUM(gmv - refund), 2) AS net_gmv,
    RANK() OVER (ORDER BY SUM(gmv - refund) DESC) AS city_rank
FROM orders_delivered
WHERE since_launch = TRUE
GROUP BY city
ORDER BY net_gmv DESC;

-- Q3. What share of orders since launch are night orders (%)?
-- [Q3]
SELECT
    SUM(CASE WHEN day_night = 'Night' THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders,
    ROUND(100.0 * SUM(CASE WHEN day_night = 'Night' THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_share_pct
FROM orders_delivered
WHERE since_launch = TRUE;

-- Q4. Average order value (GMV) of night and day orders since launch.
-- [Q4]
SELECT
    day_night,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_order_value_gmv,
    ROUND(AVG(gmv - refund), 2) AS avg_net_gmv_after_refund
FROM orders_delivered
WHERE since_launch = TRUE
GROUP BY day_night
ORDER BY day_night DESC;

-- Q5. On-time % (delivered_minutes <= promised_minutes) since launch.
-- [Q5]
SELECT
    day_night,
    COUNT(*) AS orders,
    SUM(CASE WHEN on_time THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM orders_delivered
WHERE since_launch = TRUE
GROUP BY day_night
ORDER BY day_night DESC;

-- Q6. Contribution margin per order for night and day since launch
-- (includes full 16 x 56 = 896 store-night spine so zero-order store-nights carry Rs 2,300).
-- [Q6]
WITH post_dates AS (
    SELECT CAST(d AS DATE) AS night_date
    FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) AS t(d)
),
store_night_spine AS (
    SELECT s.store_id, s.city, d.night_date, 2300.0 AS night_store_cost
    FROM stores s
    CROSS JOIN post_dates d
    WHERE s.night_enabled = TRUE
),
night_orders_per_sn AS (
    SELECT store_id, CAST(order_date AS DATE) AS night_date, COUNT(*) AS orders_in_sn
    FROM orders_delivered
    WHERE since_launch = TRUE AND day_night = 'Night'
    GROUP BY store_id, CAST(order_date AS DATE)
),
store_night_costs AS (
    SELECT
        sp.store_id,
        sp.city,
        sp.night_date,
        COALESCE(n.orders_in_sn, 0) AS orders_in_sn,
        sp.night_store_cost,
        CASE WHEN COALESCE(n.orders_in_sn, 0) = 0 THEN 1 ELSE 0 END AS is_empty_sn
    FROM store_night_spine sp
    LEFT JOIN night_orders_per_sn n
      ON sp.store_id = n.store_id AND sp.night_date = n.night_date
),
order_econ AS (
    SELECT
        o.day_night,
        o.gmv,
        o.discount,
        o.refund,
        o.delivery_fee,
        rc.rider_cost_per_order AS rider_cost,
        7.0 AS packaging_cost,
        0.22 * (o.gmv - o.discount - o.refund) + o.delivery_fee AS net_rev_primary,
        0.22 * (o.gmv - o.discount) + o.delivery_fee AS net_rev_no_refund,
        0.22 * (o.gmv - o.discount) + o.delivery_fee - o.refund AS net_rev_full_refund
    FROM orders_delivered o
    JOIN rider_cost rc ON o.hour = rc.hour
    WHERE o.since_launch = TRUE
),
fixed_costs AS (
    SELECT
        'Night' AS day_night,
        SUM(night_store_cost) AS night_store_cost,
        COUNT(*) AS store_nights,
        SUM(is_empty_sn) AS empty_store_nights
    FROM store_night_costs
    UNION ALL
    SELECT 'Day', 0.0, 0, 0
)
SELECT
    e.day_night,
    COUNT(*) AS orders,
    f.store_nights,
    f.empty_store_nights,
    ROUND(SUM(e.gmv), 2) AS total_gmv,
    ROUND(SUM(e.net_rev_primary), 2) AS total_net_rev_primary,
    ROUND(SUM(e.rider_cost), 2) AS total_rider_cost,
    ROUND(SUM(e.packaging_cost), 2) AS total_packaging_cost,
    ROUND(f.night_store_cost, 2) AS total_night_store_cost,
    ROUND((SUM(e.net_rev_primary) - SUM(e.rider_cost) - SUM(e.packaging_cost) - f.night_store_cost) / COUNT(*), 2) AS cm_per_order_primary,
    ROUND((SUM(e.net_rev_no_refund) - SUM(e.rider_cost) - SUM(e.packaging_cost) - f.night_store_cost) / COUNT(*), 2) AS cm_per_order_no_refund_literal,
    ROUND((SUM(e.net_rev_full_refund) - SUM(e.rider_cost) - SUM(e.packaging_cost) - f.night_store_cost) / COUNT(*), 2) AS cm_per_order_full_writeoff
FROM order_econ e
JOIN fixed_costs f ON e.day_night = f.day_night
GROUP BY e.day_night, f.night_store_cost, f.store_nights, f.empty_store_nights
ORDER BY e.day_night DESC;

-- Q7. Which city has the most negative contribution margin per night order?
-- [Q7]
WITH post_dates AS (
    SELECT CAST(d AS DATE) AS night_date
    FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) AS t(d)
),
city_fixed AS (
    SELECT
        s.city,
        COUNT(*) AS store_nights,
        COUNT(*) * 2300.0 AS night_store_cost
    FROM stores s
    CROSS JOIN post_dates d
    WHERE s.night_enabled = TRUE
    GROUP BY s.city
),
city_orders AS (
    SELECT
        o.city,
        COUNT(*) AS night_orders,
        SUM(o.gmv) AS gmv,
        SUM(o.discount) AS discount,
        SUM(o.refund) AS refund,
        SUM(o.delivery_fee) AS delivery_fee,
        SUM(rc.rider_cost_per_order) AS rider_cost,
        COUNT(*) * 7.0 AS packaging_cost
    FROM orders_delivered o
    JOIN rider_cost rc ON o.hour = rc.hour
    WHERE o.since_launch = TRUE AND o.day_night = 'Night'
    GROUP BY o.city
)
SELECT
    cf.city,
    COALESCE(co.night_orders, 0) AS night_orders,
    cf.store_nights,
    ROUND(cf.night_store_cost / NULLIF(co.night_orders, 0), 2) AS store_cost_per_order,
    ROUND((0.22 * (co.gmv - co.discount - co.refund) + co.delivery_fee - co.rider_cost - co.packaging_cost - cf.night_store_cost) / NULLIF(co.night_orders, 0), 2) AS cm_per_order_primary,
    ROUND((0.22 * (co.gmv - co.discount) + co.delivery_fee - co.rider_cost - co.packaging_cost - cf.night_store_cost) / NULLIF(co.night_orders, 0), 2) AS cm_per_order_no_refund,
    ROUND((0.22 * (co.gmv - co.discount) + co.delivery_fee - co.refund - co.rider_cost - co.packaging_cost - cf.night_store_cost) / NULLIF(co.night_orders, 0), 2) AS cm_per_order_full_writeoff
FROM city_fixed cf
LEFT JOIN city_orders co ON cf.city = co.city
ORDER BY cm_per_order_primary ASC;

-- Q8. Night repeat rate: % of night customers (since launch) with 2+ night orders.
-- [Q8]
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS n_night_orders
    FROM orders_delivered
    WHERE since_launch = TRUE AND day_night = 'Night'
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN n_night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
    ROUND(100.0 * SUM(CASE WHEN n_night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;

-- Q9. Refund rate (refunded GMV as % of GMV) for night and day since launch.
-- [Q9]
SELECT
    day_night,
    COUNT(*) AS orders,
    SUM(CASE WHEN refund > 0 THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(refund) / SUM(gmv), 2) AS refund_rate_pct,
    ROUND(100.0 * SUM(CASE WHEN refund > 0 THEN 1 ELSE 0 END) / COUNT(*), 2) AS refunded_order_pct
FROM orders_delivered
WHERE since_launch = TRUE
GROUP BY day_night
ORDER BY day_night DESC;

-- Q10. How many duplicate order rows were removed?
-- [Q10]
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM orders_raw;

-- Q11. How many raw rows have timestamps stamped in UTC?
-- [Q11]
SELECT
    source_system,
    COUNT(*) AS raw_rows
FROM orders_raw
GROUP BY source_system
ORDER BY raw_rows DESC;

-- Q12. Experiment: night orders per assigned user since launch and % lift.
-- [Q12]
WITH user_night AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COALESCE(n.night_orders, 0) AS night_orders
    FROM experiment_assignment e
    LEFT JOIN (
        SELECT customer_id, COUNT(*) AS night_orders
        FROM orders_delivered
        WHERE since_launch = TRUE AND day_night = 'Night'
        GROUP BY customer_id
    ) n ON e.customer_id = n.customer_id
),
grp AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(night_orders) AS total_night_orders,
        AVG(night_orders) AS night_orders_per_user
    FROM user_night
    GROUP BY experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    total_night_orders,
    ROUND(night_orders_per_user, 4) AS night_orders_per_user,
    ROUND(100.0 * (night_orders_per_user / (SELECT night_orders_per_user FROM grp WHERE experiment_group = 'control') - 1.0), 2) AS pct_lift_vs_control
FROM grp
ORDER BY experiment_group DESC;

-- UNIT ECONOMICS A. By hour band since launch (night store cost on 00-04 Night).
-- [UE_HOUR_BAND]
WITH post_dates AS (
    SELECT CAST(d AS DATE) AS night_date
    FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) AS t(d)
),
night_fixed AS (
    SELECT COUNT(*) * 2300.0 AS nsc FROM stores CROSS JOIN post_dates WHERE night_enabled = TRUE
),
oe AS (
    SELECT
        o.hour_band,
        o.gmv,
        o.discount,
        o.refund,
        o.delivery_fee,
        rc.rider_cost_per_order AS rider_cost,
        7.0 AS packaging_cost,
        0.22 * (o.gmv - o.discount - o.refund) + o.delivery_fee AS net_rev
    FROM orders_delivered o
    JOIN rider_cost rc ON o.hour = rc.hour
    WHERE o.since_launch = TRUE
)
SELECT
    oe.hour_band,
    COUNT(*) AS orders,
    ROUND(SUM(oe.gmv), 2) AS gmv,
    ROUND(SUM(oe.discount), 2) AS discounts,
    ROUND(SUM(oe.refund), 2) AS refunds,
    ROUND(SUM(oe.delivery_fee), 2) AS delivery_fees,
    ROUND(SUM(oe.net_rev), 2) AS net_revenue,
    ROUND(SUM(oe.rider_cost), 2) AS rider_cost,
    ROUND(SUM(oe.packaging_cost), 2) AS packaging_cost,
    ROUND(CASE WHEN oe.hour_band = '00-04 Night' THEN (SELECT nsc FROM night_fixed) ELSE 0.0 END, 2) AS night_store_cost,
    ROUND(SUM(oe.net_rev) - SUM(oe.rider_cost) - SUM(oe.packaging_cost) - CASE WHEN oe.hour_band = '00-04 Night' THEN (SELECT nsc FROM night_fixed) ELSE 0.0 END, 2) AS total_cm,
    ROUND((SUM(oe.net_rev) - SUM(oe.rider_cost) - SUM(oe.packaging_cost) - CASE WHEN oe.hour_band = '00-04 Night' THEN (SELECT nsc FROM night_fixed) ELSE 0.0 END) / COUNT(*), 2) AS cm_per_order
FROM oe
GROUP BY oe.hour_band
ORDER BY oe.hour_band;

-- UNIT ECONOMICS B. By city and day_night since launch.
-- [UE_CITY_DN]
WITH post_dates AS (
    SELECT CAST(d AS DATE) AS night_date
    FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) AS t(d)
),
city_fixed AS (
    SELECT city, 'Night' AS day_night, COUNT(*) * 2300.0 AS night_store_cost
    FROM stores CROSS JOIN post_dates
    WHERE night_enabled = TRUE
    GROUP BY city
),
oe AS (
    SELECT
        o.city,
        o.day_night,
        o.gmv,
        o.discount,
        o.refund,
        o.delivery_fee,
        rc.rider_cost_per_order AS rider_cost,
        7.0 AS packaging_cost,
        0.22 * (o.gmv - o.discount - o.refund) + o.delivery_fee AS net_rev
    FROM orders_delivered o
    JOIN rider_cost rc ON o.hour = rc.hour
    WHERE o.since_launch = TRUE
)
SELECT
    oe.city,
    oe.day_night,
    COUNT(*) AS orders,
    ROUND(SUM(oe.gmv), 2) AS gmv,
    ROUND(SUM(oe.refund), 2) AS refunds,
    ROUND(SUM(oe.net_rev), 2) AS net_revenue,
    ROUND(SUM(oe.rider_cost), 2) AS rider_cost,
    ROUND(SUM(oe.packaging_cost), 2) AS packaging_cost,
    ROUND(COALESCE(cf.night_store_cost, 0.0), 2) AS night_store_cost,
    ROUND(SUM(oe.net_rev) - SUM(oe.rider_cost) - SUM(oe.packaging_cost) - COALESCE(cf.night_store_cost, 0.0), 2) AS total_cm,
    ROUND((SUM(oe.net_rev) - SUM(oe.rider_cost) - SUM(oe.packaging_cost) - COALESCE(cf.night_store_cost, 0.0)) / COUNT(*), 2) AS cm_per_order
FROM oe
LEFT JOIN city_fixed cf ON oe.city = cf.city AND oe.day_night = cf.day_night
GROUP BY oe.city, oe.day_night, cf.night_store_cost
ORDER BY oe.day_night DESC, total_cm ASC;
