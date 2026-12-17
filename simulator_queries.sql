-- simulator_queries.sql
-- Read-only inputs for the "Plan a promotion" what-if panel. Kept apart from
-- dashboard_queries.sql so that file stays exactly as the team wrote it.
-- Same "-- name: <panel_id>" convention.


-- name: sim_baseline
-- A normal week for every product in every store: averages over its weeks with no recorded
-- promotion (at least two such weeks, as in the team's baseline rule).
SELECT product_group AS category, upc, product_name, store_id,
       COUNT(*)            AS normal_weeks,
       AVG(units)          AS units_per_week,
       AVG(sales_dollars)  AS dollars_per_week,
       AVG(visits)         AS baskets_per_week
FROM supermarket.weekly_promotion
WHERE promotion_format = 'No recorded promotion'
GROUP BY product_group, upc, product_name, store_id
HAVING COUNT(*) >= 2
ORDER BY product_group, product_name, store_id;


-- name: sim_product_history
-- What this product actually did under each format before (matched, all stores and quarters).
SELECT upc, promotion_format,
       SUM(promoted_weeks) AS matched_weeks,
       ROUND(100 * (SUM(promoted_units)   / NULLIF(SUM(baseline_units_equivalent), 0)   - 1), 1) AS units_lift_pct,
       ROUND(100 * (SUM(promoted_dollars) / NULLIF(SUM(baseline_dollars_equivalent), 0) - 1), 1) AS dollars_lift_pct
FROM supermarket.promotion_comparison
GROUP BY upc, promotion_format
ORDER BY upc, promotion_format;
