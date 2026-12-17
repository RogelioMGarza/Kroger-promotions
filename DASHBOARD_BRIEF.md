# Dashboard brief: Kroger promotions (dunnhumby “Breakfast at the Frat”)

## What to build
A small **Streamlit** dashboard (Python) that reads **live** from our local PostgreSQL database and shows the results of our class project. It is a stretch goal next to our SQL queries, so keep it simple, clean and reliable. No machine learning, no extra data.

Audience: a supermarket category manager deciding which promotions to **repeat**, **pilot** or **hold**.

## Stack and setup
- Python 3, `streamlit`, `psycopg[binary]` (psycopg 3), `pandas`, `plotly`. Put them in `requirements.txt`.
- Connection settings from environment variables or a `.env` file: `PGHOST` (default `localhost`), `PGPORT` (default `5432`), `PGDATABASE`, `PGUSER`, `PGPASSWORD`. Never hard-code the password. Include a `.env.example` and add `.env` to `.gitignore`.
- **Read-only.** The dashboard never writes to the database. Open the connection with `autocommit=True` and only run SELECTs.
- Load the SQL from `dashboard_queries.sql`: each query starts with a line `-- name: <panel_id>`. Split the file on those lines and run each by name. Do not rewrite the SQL; the numbers must match our slides.
- Cache results with `st.cache_data(ttl=30)` and add a **“Refresh data”** button in the sidebar that clears the cache, so a change in the database shows up on the next refresh.
- If the connection fails, show a friendly error that lists which settings were used (not the password).
- A `README.md` with: install, set `.env`, `streamlit run app.py`.

## The database (already built; restore `supermarket_promotions.backup` in pgAdmin if needed)
Schema `supermarket`:
- `weekly_sale`: the fact table. One row = one product (UPC), one store, one week. 524,950 rows.
- `product` (58), `store` (77), `calendar_week` (156): the dimensions.
- `weekly_promotion` (view): every sales row joined to product, store and calendar, with `promotion_format`, `discount_depth`, `discount_band`, `product_group` (category).
- `promotion_comparison` (view): each promoted product–store–quarter next to its **baseline**: the average of the same product’s unpromoted weeks in the same store and quarter (at least 2 such weeks), scaled to the number of promoted weeks (`baseline_*_equivalent`).
- `dq_issue`: the data steward’s issue log.

Promotion formats: `No recorded promotion`, `Price reduction only`, `Display only`, `Circular only`, `Display + circular`.

## Layout (one page, top to bottom; or tabs with the same order)
1. **Header**: “Kroger promotions: what to repeat, and what to test”. Subtitle: “Matched comparisons: same product, same store, same quarter.”
2. **KPI cards** (`kpi_totals`): sales rows, units, sales dollars (formatted $27.93M), products, stores, weeks.
3. **The data** (two charts side by side): sales dollars by category (`category_totals`, bar), and share of weeks per promotion format (`format_mix`, bar, with avg units per week in the hover).
4. **Why matching matters** (`q0_simple_vs_matched`): grouped horizontal bars, simple % (grey) vs matched % (colour) per format. Caption: “A simple average overstates display-only by 51 points.”
5. **Q1: Which formats lift units?** (`q1_format_by_category`): grouped bar chart, x = category, one bar per format, y = units lift %. Toggle units/dollars. Below it, a small table from `q1_format_all_categories`. Highlight **Display + circular** in yellow (#F2C14E) everywhere; other formats in muted blues/greys.
6. **Q2: Do deeper discounts pay off?** (`q2_discount_bands_matched`): a category selector (default **Pretzels**) and a format selector (default all four). For the chosen category, show units lift % and dollars lift % by discount band (ordered by `band_order`, hide that column). Mark rows where `coverage = 'Sparse'`. Make negative dollar lift visibly red with the word “loss” in the label (never colour alone).
7. **Q3: More baskets or bigger baskets?** (`q3_baskets_vs_depth`): category selector (rows with category NULL = “All categories”, the default). Two bars per format: “more baskets %” (blue) and “more units per basket %” (yellow).
8. **Data quality** (`quality_issue_log`): the issue log as a table, status as a coloured pill with its text.
9. **Live demo cell** (`demo_cell`): one row of metric cards for store 367, UPC 1111009477 (private-label mini twist pretzels), 2009 Q1, price reduction only: promoted units, baseline units, units lift %, promoted dollars, baseline dollars, extra dollars. Caption: “Changes to this row in the database show here after Refresh (committed changes only).”

Footer on every page: “Source: dunnhumby, Breakfast at the Frat. Matched differences, not proven causes. Sales dollars are revenue, not profit.”

## Rules
- Percentages with one decimal and a sign (+37.6%). Dollars with $ and thousands separators.
- Every chart has a title that states the finding, axis labels, and hover with matched weeks.
- Colours must not carry meaning alone: also label the bar or cell.
- No numbers typed into the code: everything comes from the queries.

## Acceptance check (must match exactly)
- KPI: 524,950 rows · 10,293,354 units · $27,927,722.58 · 55 products · 77 stores · 156 weeks.
- Q0 Display only: simple +124.8%, matched +73.8%.
- Q1 Display + circular units lift: cereal +352.4%, frozen pizza +283.1%, mouthwash +253.3%, pretzels +160.4%; all categories dollars +205.8%.
- Q2 Pretzels, Price reduction only, 20% or more: units +12.1%, dollars −8.4% (a loss).
- Q3 All categories, Display + circular: more baskets +278.1%, more units per basket +11.4%.
- Demo cell: 2 weeks · 37 units · baseline 26.889 · +37.6% · $51.43 · $39.29 · +$12.14.
Full expected output of every query: `expected_results.txt`.

## Note on the live demo
pgAdmin changes inside `BEGIN … ROLLBACK` are invisible to the dashboard (different connection, never committed). To show the dashboard updating, run `demo_commit_and_reset.sql` part 1 in pgAdmin (a committed +10 units), press Refresh (47 units, +74.8%), then run part 2 to put the original values back and Refresh again.
