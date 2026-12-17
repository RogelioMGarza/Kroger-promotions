-- demo_commit_and_reset.sql
-- For showing the DASHBOARD update. Unlike the pgAdmin demo, this change is saved
-- (no BEGIN/ROLLBACK), because the dashboard uses its own connection and only sees
-- saved data. ALWAYS run part 2 afterwards.

-- PART 1. Add 10 units to the demo row and save it. Expect ONE row: 23 units, $31.97.
--         Then press "Refresh data" in the dashboard: 47 units, +74.8%, $65.33.
UPDATE supermarket.weekly_sale
SET units = units + 10, sales_dollars = sales_dollars + 10 * shelf_price
WHERE (store_id, upc, week_end_date) = (367, '1111009477', DATE '2009-01-14')
  AND units = 13 AND sales_dollars = 18.07
RETURNING week_end_date, store_id, upc, units, sales_dollars;


-- PART 2. Put the original values back. Expect ONE row: 13 units, $18.07.
--         Refresh the dashboard: 37 units, +37.6%, $51.43.
UPDATE supermarket.weekly_sale
SET units = 13, sales_dollars = 18.07
WHERE (store_id, upc, week_end_date) = (367, '1111009477', DATE '2009-01-14')
RETURNING week_end_date, store_id, upc, units, sales_dollars;


-- CHECK. Expect 524950 | 10293354 | 27927722.58
SELECT COUNT(*) AS rows, SUM(units) AS units, SUM(sales_dollars) AS dollars
FROM supermarket.weekly_sale;
