-- Zippto Night Owl: The 12 Business Questions (SQLite dialect)
-- Database: data/processed/zippto.db
-- Definitions:
--   Night        = orders placed 00:00 to 04:00 IST (hour_ist IN (0,1,2,3)); everything else is day.
--   Since launch = orders placed on or after 2026-09-28 00:00:00 IST (week 9 onward).
--   Cleaned data = orders_clean (unique, non-test, DELIVERED orders; canonical cities; IST timestamps;
--                  refunds linked from refunds_clean by stripping '-R' to match parent order_id).
--   Costs        = cost_sheet.json (22% gross margin on GMV-discount, Rs 7 packaging/order,
--                  Rs 2,300/store-night across all 16 night-enabled stores) + cost_rider_by_hour.csv.

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS cleaned_delivered_orders
FROM orders_clean;

-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked.
SELECT
    RANK() OVER (ORDER BY SUM(o.gmv - COALESCE(r.refund_amount, 0)) DESC) AS city_rank,
    o.city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(o.gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(COALESCE(r.refund_amount, 0)), 2) AS refunded_gmv_inr,
    ROUND(SUM(o.gmv - COALESCE(r.refund_amount, 0)), 2) AS net_gmv_inr
FROM orders_clean o
LEFT JOIN refunds_clean r ON o.order_id = r.base_order_id
WHERE o.since_launch = 1
GROUP BY o.city
ORDER BY net_gmv_inr DESC;

-- Q3: Share of orders since launch that are night orders (%).
SELECT
    SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_share_pct
FROM orders_clean
WHERE since_launch = 1;

-- Q4: Average order value (GMV) of night orders and of day orders since launch.
SELECT
    day_type,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_gmv_inr,
    ROUND(AVG(net_gmv), 2) AS aov_net_gmv_inr
FROM orders_clean
WHERE since_launch = 1
GROUP BY day_type
ORDER BY day_type DESC;

-- Q5: On-time % (delivered within promised minutes) for night and day orders since launch.
SELECT
    day_type,
    COUNT(*) AS orders,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_min,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min
FROM orders_clean
WHERE since_launch = 1
GROUP BY day_type
ORDER BY day_type DESC;

-- Q6: Contribution margin per order for night and day orders since launch
-- (net revenue after discounts, minus rider cost, packaging and night store cost,
--  including store-nights with no orders).
WITH sn_cost AS (
    SELECT SUM(night_store_cost) AS total_night_store_cost
    FROM store_nights
),
agg AS (
    SELECT
        o.day_type,
        COUNT(*) AS orders,
        SUM(0.22 * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        SUM(o.rider_cost) AS rider_cost,
        SUM(o.packaging_cost) AS packaging_cost
    FROM orders_clean o
    WHERE o.since_launch = 1
    GROUP BY o.day_type
)
SELECT
    a.day_type,
    a.orders,
    ROUND(a.net_revenue / a.orders, 2) AS net_rev_per_order,
    ROUND(a.rider_cost / a.orders, 2) AS rider_cost_per_order,
    ROUND(a.packaging_cost / a.orders, 2) AS packaging_per_order,
    ROUND(CASE WHEN a.day_type = 'night' THEN s.total_night_store_cost / a.orders ELSE 0.0 END, 2) AS night_store_cost_per_order,
    ROUND((a.net_revenue - a.rider_cost - a.packaging_cost
           - CASE WHEN a.day_type = 'night' THEN s.total_night_store_cost ELSE 0.0 END) / a.orders, 2) AS contribution_margin_per_order
FROM agg a
CROSS JOIN sn_cost s
ORDER BY a.day_type DESC;

-- Q7: Which city has the most negative contribution margin per night order?
WITH city_sn AS (
    SELECT city, SUM(night_store_cost) AS city_store_cost
    FROM store_nights
    GROUP BY city
),
city_night AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(0.22 * (gmv - discount) + delivery_fee) AS net_revenue,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost
    FROM orders_clean
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY city
)
SELECT
    n.city,
    n.night_orders,
    ROUND(n.net_revenue / n.night_orders, 2) AS net_rev_per_order,
    ROUND((n.rider_cost + n.packaging_cost) / n.night_orders, 2) AS var_cost_per_order,
    ROUND(s.city_store_cost / n.night_orders, 2) AS store_cost_per_order,
    ROUND((n.net_revenue - n.rider_cost - n.packaging_cost - s.city_store_cost) / n.night_orders, 2) AS cm_per_night_order,
    ROUND(n.net_revenue - n.rider_cost - n.packaging_cost - s.city_store_cost, 2) AS total_night_cm_inr
FROM city_night n
JOIN city_sn s ON n.city = s.city
ORDER BY cm_per_night_order ASC;

-- Q8: Night repeat rate (of customers with >=1 night order since launch, % who placed 2+).
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders_clean
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
SELECT
    o.day_type,
    COUNT(*) AS orders,
    SUM(CASE WHEN COALESCE(r.refund_amount, 0) > 0 THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(o.gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(COALESCE(r.refund_amount, 0)), 2) AS refunded_gmv_inr,
    ROUND(100.0 * SUM(COALESCE(r.refund_amount, 0)) / SUM(o.gmv), 2) AS refund_rate_gmv_pct,
    ROUND(100.0 * SUM(CASE WHEN COALESCE(r.refund_amount, 0) > 0 THEN 1.0 ELSE 0.0 END) / COUNT(*), 2) AS refund_rate_orders_pct
FROM orders_clean o
LEFT JOIN refunds_clean r ON o.order_id = r.base_order_id
WHERE o.since_launch = 1
GROUP BY o.day_type
ORDER BY o.day_type DESC;

-- Q10: How many duplicate order rows did you remove?
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM orders_raw;

-- Q11: How many raw rows have timestamps stamped in UTC?
SELECT
    SUM(CASE WHEN created_at LIKE '%Z' THEN 1 ELSE 0 END) AS raw_rows_utc_by_z_suffix,
    SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) AS raw_rows_legacy_pos,
    COUNT(*) AS total_raw_rows
FROM orders_raw;

-- Q12: Experiment — night orders per assigned user in free_delivery vs control since launch, and % lift.
WITH grp_users AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM experiment_assignment
    GROUP BY experiment_group
),
cust_night AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders_clean
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY customer_id
),
grp_orders AS (
    SELECT
        e.experiment_group,
        COALESCE(SUM(cn.night_orders), 0) AS night_orders
    FROM experiment_assignment e
    LEFT JOIN cust_night cn ON e.customer_id = cn.customer_id
    GROUP BY e.experiment_group
),
summary AS (
    SELECT
        u.experiment_group,
        u.assigned_users,
        o.night_orders,
        1.0 * o.night_orders / u.assigned_users AS night_orders_per_user
    FROM grp_users u
    JOIN grp_orders o ON u.experiment_group = o.experiment_group
)
SELECT
    s.experiment_group,
    s.assigned_users,
    s.night_orders,
    ROUND(s.night_orders_per_user, 4) AS night_orders_per_user,
    ROUND(100.0 * (s.night_orders_per_user / c.night_orders_per_user - 1.0), 2) AS lift_vs_control_pct
FROM summary s
CROSS JOIN (SELECT night_orders_per_user FROM summary WHERE experiment_group = 'control') c
ORDER BY s.experiment_group DESC;
