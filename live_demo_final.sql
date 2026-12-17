-- 0. WARM-UP (run before class)
--    Expect: 524950 | 10293354 | 27927722.58
SELECT COUNT(*) AS rows, SUM(units) AS units, SUM(sales_dollars) AS dollars
FROM supermarket.weekly_promotion;


-- =====================================================================
-- PART 1: THE DATA WE HAVE (quick tour, about 1 minute)
-- =====================================================================

-- A. WHAT'S IN THE DATABASE: one fact table and three dimensions (slide 8)
--    Expect: Sales (weekly_sale) 524950 | Products 58 | Stores 77 | Weeks 156
SELECT 'Sales (weekly_sale)' AS table_name, COUNT(*) AS rows FROM supermarket.weekly_sale
UNION ALL SELECT 'Products', COUNT(*) FROM supermarket.product
UNION ALL SELECT 'Stores', COUNT(*) FROM supermarket.store
UNION ALL SELECT 'Weeks', COUNT(*) FROM supermarket.calendar_week;


-- B. WHAT ONE ROW LOOKS LIKE: one product, in one store, in one week
--    Expect: 5 rows from the first week (2009-01-14, store 367).
--    The FIRST row is the pretzel we change in the demo: 13 units, $18.07.
SELECT week_end_date, store_id, product_name, product_group, promotion_format,
       units, visits AS baskets, sales_dollars, shelf_price
FROM supermarket.weekly_promotion
ORDER BY week_end_date, store_id, upc
LIMIT 5;


-- C. THE FOUR CATEGORIES
--    Expect: Boxed cereal 15 products, $15.0M | Frozen pizza 12, $6.5M
--            Pretzels 15, $4.7M | Mouthwash 13, $1.7M   (55 products in total)
SELECT product_group AS category,
       COUNT(DISTINCT upc) AS products,
       SUM(units) AS units,
       SUM(sales_dollars) AS dollars
FROM supermarket.weekly_promotion
GROUP BY product_group
ORDER BY dollars DESC;


-- D. HOW OFTEN EACH PROMOTION FORMAT HAPPENS
--    Expect: No recorded promotion 71.5% of weeks, 15.1 units | Price reduction only 13.5%, 17.8
--            Display only 6.6%, 34.0 | Display + circular 4.5%, 62.6 | Circular only 4.0%, 34.3
SELECT promotion_format,
       COUNT(*) AS weeks,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct_of_weeks,
       ROUND(AVG(units), 1) AS avg_units_per_week
FROM supermarket.weekly_promotion
GROUP BY promotion_format
ORDER BY weeks DESC;


-- =====================================================================
-- PART 2: THE LIVE DEMO
-- =====================================================================

-- 1. THE ROW WE WILL CHANGE
--    A pretzel at store 367, week ending Jan 14 2009, on a price reduction.
--    Expect: Price reduction only | 13 units | 13 visits | $18.07 | $1.39
SELECT week_end_date, store_id, upc, product_name, promotion_format,
       units, visits, sales_dollars, shelf_price
FROM supermarket.weekly_promotion
WHERE (store_id, upc, week_end_date) = (367, '1111009477', DATE '2009-01-14');


-- 2. BEFORE: the comparison view behind our results, with the lift
--    Two promoted weeks vs. nine normal weeks of the same product and store.
--    Expect: 2 | 37 | 51.43 | 9 | 26.889 | +37.6%
SELECT promoted_weeks, promoted_units, promoted_dollars, baseline_weeks,
       ROUND(baseline_units_equivalent, 3) AS baseline_units,
       TO_CHAR(100 * (promoted_units / baseline_units_equivalent - 1), 'FMSG990.0') || '%' AS unit_lift
FROM supermarket.promotion_comparison
WHERE store_id = 367 AND upc = '1111009477' AND quarter_start = DATE '2009-01-01'
  AND promotion_format = 'Price reduction only';


-- 3. PREDICT, THEN CHANGE
--    Add 10 units at $1.39. Prediction: units 37 -> 47, dollars +$13.90 -> $65.33,
--    lift +37.6% -> +74.8%, baseline unchanged.
--    Expect ONE row returned: 23 units, $31.97.
BEGIN;

UPDATE supermarket.weekly_sale
SET units = units + 10, sales_dollars = sales_dollars + 10 * shelf_price
WHERE (store_id, upc, week_end_date) = (367, '1111009477', DATE '2009-01-14')
  AND units = 13 AND sales_dollars = 18.07 AND shelf_price = 1.39
RETURNING week_end_date, store_id, upc, units, sales_dollars;


-- 4. AFTER: rerun block 2
--    Expect: 2 | 47 | 65.33 | 9 | 26.889 | +74.8%
--    Only what we predicted moved.


-- 5. THE KEYS SAY NO (slide 8)
--    Three bad changes. Look at the MESSAGES tab: three lines, each "rejected".
DO $keys$
BEGIN
    BEGIN
        INSERT INTO supermarket.weekly_sale
        SELECT * FROM supermarket.weekly_sale
        WHERE (store_id, upc, week_end_date) = (367, '1111009477', DATE '2009-01-14');
        RAISE NOTICE 'UNEXPECTED: duplicate accepted';
    EXCEPTION WHEN unique_violation THEN
        RAISE NOTICE '1. Same sale twice: rejected by the primary key';
    END;
    BEGIN
        INSERT INTO supermarket.weekly_sale VALUES
            (DATE '2009-01-14', 99999, '1111009477', 1, 1, 1, 1.00, 1.00, 1.00, false, false, false);
        RAISE NOTICE 'UNEXPECTED: unknown store accepted';
    EXCEPTION WHEN foreign_key_violation THEN
        RAISE NOTICE '2. Sale for a store that does not exist: rejected by the foreign key';
    END;
    BEGIN
        UPDATE supermarket.weekly_sale SET units = -5
        WHERE (store_id, upc, week_end_date) = (367, '1111009477', DATE '2009-01-14');
        RAISE NOTICE 'UNEXPECTED: negative units accepted';
    EXCEPTION WHEN check_violation THEN
        RAISE NOTICE '3. Negative units: rejected by the CHECK constraint';
    END;
END
$keys$;


-- 6. UNDO
ROLLBACK;


-- 7. PROVE IT'S RESTORED: rerun block 2
--    Expect: 2 | 37 | 51.43 | 9 | 26.889 | +37.6%  (back to the start)
