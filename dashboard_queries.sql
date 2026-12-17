-- dashboard_queries.sql
-- One query per dashboard panel. Every query is read-only and reads the team's
-- PostgreSQL model (schema "supermarket"). All were tested on the full dataset;
-- the expected results are in DASHBOARD_BRIEF.md.
-- Each query starts with a line "-- name: <panel_id>" so code can split the file.


-- name: kpi_totals
-- Headline cards. Expect 524950 rows | 10293354 units | 27927722.58 dollars | 55 products | 77 stores | 156 weeks
SELECT COUNT(*)                    AS sales_rows,
       SUM(units)                  AS units,
       SUM(sales_dollars)          AS dollars,
       COUNT(DISTINCT upc)         AS products_with_sales,
       COUNT(DISTINCT store_id)    AS stores,
       COUNT(DISTINCT week_end_date) AS weeks
FROM supermarket.weekly_promotion;


-- name: category_totals
-- Sales by category (bar or donut). 4 rows.
SELECT product_group AS category,
       COUNT(DISTINCT upc) AS products,
       SUM(units)          AS units,
       SUM(sales_dollars)  AS dollars
FROM supermarket.weekly_promotion
GROUP BY product_group
ORDER BY dollars DESC;


-- name: format_mix
-- How often each promotion format happens (raw, not matched). 5 rows.
SELECT promotion_format,
       COUNT(*) AS weeks,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct_of_weeks,
       ROUND(AVG(units), 1) AS avg_units_per_week
FROM supermarket.weekly_promotion
GROUP BY promotion_format
ORDER BY weeks DESC;


-- name: q0_simple_vs_matched
-- Slide "A simple average overstates displays". Grouped bars: simple vs matched, 4 formats.
WITH no_promo AS (
    SELECT AVG(units) AS avg_units FROM supermarket.weekly_promotion
    WHERE promotion_format = 'No recorded promotion'),
simple AS (
    SELECT promotion_format, AVG(units) AS avg_units
    FROM supermarket.weekly_promotion GROUP BY 1),
matched AS (
    SELECT promotion_format, SUM(promoted_weeks) AS matched_weeks,
           SUM(promoted_units) / NULLIF(SUM(baseline_units_equivalent), 0) - 1 AS diff
    FROM supermarket.promotion_comparison GROUP BY 1)
SELECT s.promotion_format,
       ROUND(100 * (s.avg_units / n.avg_units - 1), 1) AS simple_pct,
       ROUND(100 * m.diff, 1)                          AS matched_pct,
       m.matched_weeks
FROM simple s CROSS JOIN no_promo n JOIN matched m USING (promotion_format)
ORDER BY matched_pct;


-- name: q1_format_by_category
-- Q1. Unit and dollar lift vs. own baseline, by category and format. 16 rows.
SELECT product_group AS category, promotion_format,
       SUM(promoted_weeks) AS matched_weeks,
       COUNT(DISTINCT (store_id, upc)) AS product_store_pairs,
       ROUND(100 * (SUM(promoted_units)   / SUM(baseline_units_equivalent)   - 1), 1) AS units_lift_pct,
       ROUND(100 * (SUM(promoted_dollars) / SUM(baseline_dollars_equivalent) - 1), 1) AS dollars_lift_pct
FROM supermarket.promotion_comparison
GROUP BY 1, 2
ORDER BY 1, units_lift_pct;


-- name: q1_format_all_categories
-- Q1 headline row: all categories together. 4 rows.
SELECT promotion_format,
       SUM(promoted_weeks) AS matched_weeks,
       ROUND(100 * (SUM(promoted_units)   / SUM(baseline_units_equivalent)   - 1), 1) AS units_lift_pct,
       ROUND(100 * (SUM(promoted_dollars) / SUM(baseline_dollars_equivalent) - 1), 1) AS dollars_lift_pct
FROM supermarket.promotion_comparison
GROUP BY 1
ORDER BY units_lift_pct;


-- name: q2_discount_bands_matched
-- Q2. Discount bands, each week compared with its own baseline (same UPC, store, quarter,
-- at least two unpromoted weeks). Filter to one category in the dashboard (default Pretzels).
WITH baseline AS (
    SELECT store_id, upc, quarter_start,
           AVG(units) AS baseline_units, AVG(sales_dollars) AS baseline_dollars
    FROM supermarket.weekly_promotion
    WHERE promotion_format = 'No recorded promotion'
    GROUP BY 1, 2, 3
    HAVING COUNT(*) >= 2)
SELECT p.product_group AS category, p.promotion_format, p.discount_band,
       MIN(p.discount_depth) AS band_order,
       COUNT(*) AS matched_weeks,
       COUNT(DISTINCT (p.store_id, p.upc)) AS product_store_pairs,
       ROUND(100 * (SUM(p.units) / SUM(b.baseline_units) - 1), 1)             AS units_lift_pct,
       ROUND(100 * (SUM(p.sales_dollars) / SUM(b.baseline_dollars) - 1), 1)  AS dollars_lift_pct,
       CASE WHEN COUNT(*) < 20 OR COUNT(DISTINCT (p.store_id, p.upc)) < 5
            THEN 'Sparse' ELSE 'OK' END AS coverage
FROM supermarket.weekly_promotion p
JOIN baseline b USING (store_id, upc, quarter_start)
WHERE p.promotion_format <> 'No recorded promotion'
  AND p.discount_depth >= 0
GROUP BY 1, 2, 3
ORDER BY 1, 2, band_order;


-- name: q3_baskets_vs_depth
-- Q3. Extra units come from more baskets or more units per basket? By category and format.
SELECT product_group AS category, promotion_format,
       SUM(promoted_weeks) AS matched_weeks,
       ROUND(100 * (SUM(promoted_visits) / SUM(baseline_visits_equivalent) - 1), 1) AS more_baskets_pct,
       ROUND(100 * ((SUM(promoted_units)::numeric / SUM(promoted_visits))
                  / (SUM(baseline_units_equivalent) / SUM(baseline_visits_equivalent)) - 1), 1)
           AS more_units_per_basket_pct
FROM supermarket.promotion_comparison
GROUP BY ROLLUP (product_group), promotion_format
ORDER BY product_group NULLS FIRST, promotion_format;
-- Rows with category NULL are "All categories".


-- name: quality_issue_log
-- The Data Steward's issue log (table). 8 rows.
SELECT issue_id, quality_dimension, entity, entity_key, issue,
       rows_affected, handling, owner, status
FROM supermarket.dq_issue
ORDER BY issue_id;


-- name: demo_cell
-- Live-demo panel: store 367, UPC 1111009477, 2009 Q1, price reduction only.
-- Before the demo change: 2 | 37 | 26.889 | +37.6 | 51.43 | 39.29 | 12.14
-- After adding 10 units (uncommitted, so only visible in the same session): 47 | +74.8 | 65.33
SELECT promoted_weeks, promoted_units,
       ROUND(baseline_units_equivalent, 3)   AS baseline_units,
       ROUND(100 * (promoted_units / baseline_units_equivalent - 1), 1) AS units_lift_pct,
       promoted_dollars,
       ROUND(baseline_dollars_equivalent, 2) AS baseline_dollars,
       ROUND(promoted_dollars - baseline_dollars_equivalent, 2) AS extra_dollars
FROM supermarket.promotion_comparison
WHERE store_id = 367 AND upc = '1111009477' AND quarter_start = DATE '2009-01-01'
  AND promotion_format = 'Price reduction only';
