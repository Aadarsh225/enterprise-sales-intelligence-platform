# Power BI Dataset

Added on Day 22. NexaSales publishes a reporting layer for Power BI: a
read-only `bi` schema of views in PostgreSQL, a read-only database login,
a connection file, a CSV export for offline use, and the DAX measures for the
three dashboards in the requirements. Building the report pages in Power BI
Desktop is a manual step (see "Manual steps" below).

| File | Purpose |
|---|---|
| `backend/alembic/versions/…_add_bi_views.py` | Creates the `bi` schema and its views (`alembic upgrade head`) |
| `power-bi/create_bi_reader.sql` | Creates the read-only `nexasales_bi` login |
| `power-bi/nexasales.pbids` | Opens Power BI Desktop connected to `localhost:5432 / nexasales_db` |
| `power-bi/measures.dax` | The DAX measures |
| `backend/scripts/export_bi.py` | Exports the dataset to CSV when Power BI cannot reach the database |

## The bi schema

Views only: they always show current data and store nothing. They follow the
API's rules, and `backend/tests/test_bi_views.py` checks them against the API.

- Days are UTC days; `*_date_key` columns are `YYYYMMDD` integers that join to `dim_date`.
- Cancelled orders are kept and flagged with `is_cancelled`. Sales measures exclude them.
- Payments count as received when `COMPLETED`.
- No password hashes, user accounts, audit entries, or customer emails and phone numbers are exposed.

| View | Grain | Key columns |
|---|---|---|
| `dim_date` | One row per day, 1 January of the first year with activity to 31 December next year | `date_key`, `date`, year, quarter, month, `week_start` (Monday), weekday, `is_weekend` |
| `dim_customer` | Customer | `customer_id`, code, name, type, city/country (billing address first), `customer_since` |
| `dim_product` | Product | `product_id`, code, SKU, name, category ("Uncategorized"), supplier ("No supplier"), prices, `unit_margin` |
| `dim_department` | Department | `department_id`, name |
| `dim_employee` | Employee | `employee_id`, code, name, department name, job title |
| `fact_orders` | Order | `order_date_key`, customer, salesperson, amounts, `amount_paid`, `balance_due`, `payment_status`, lines, units |
| `fact_order_lines` | Order line | `order_date_key`, customer, product, salesperson, quantity, `line_total`, `estimated_cost`, `estimated_margin` |
| `fact_payments` | Payment | `transaction_date_key`, order, customer, method, status, amount |
| `fact_inventory_movements` | Ledger entry | `movement_date_key`, product, type, signed quantity (+ in, − out) |
| `fact_stock` | Product × location (current) | on hand, reserved, available, reorder level, `stock_status`, `stock_value_at_cost` |
| `fact_sales_targets` | Target | `period_date_key`, owner type, employee, department, target, achieved, `achievement_percent` |
| `customer_summary` | Customer | first/last order day, orders, `lifetime_value`, average order value, `days_since_last_order` |

Margins use each product's *current* cost price: the system does not record
the cost at the time of sale. Department targets include their employees'
orders, so filter `owner_type` before adding department and employee targets
together.

RFM segments and churn risk are computed in Python, not SQL. They are
included in the CSV export (`customer_rfm.csv`, `customer_churn.csv`) and
served by the API (`/analytics/rfm`, `/insights/churn`).

## 1. Create the read-only login (once per database)

```powershell
psql -U postgres -d nexasales_db -f power-bi/create_bi_reader.sql
psql -U postgres -d nexasales_db -c "\password nexasales_bi"
```

The second command asks for the password, so it never appears in a file or
your shell history. The `nexasales_bi` role can read the `bi` views only, and
every session is read-only. Store the password in a password manager. Never
put it in the repository or in `.env` files that are committed.

## 2. Connect Power BI Desktop

Either way works:

- **Direct (recommended).** Double-click `power-bi/nexasales.pbids`, or use *Get data > PostgreSQL database* with server `localhost:5432` and database `nexasales_db`. Sign in with the *Database* tab as `nexasales_bi`. In the Navigator, tick every table under `bi`.
- **CSV (no database access).** Run the export, then use *Get data > Text/CSV* (or *Folder*) on the output folder:

  ```powershell
  cd backend
  .\venv\Scripts\python.exe -m scripts.export_bi --out ..\bi-export
  ```

  `bi-export/` is ignored by Git. The files are a consistent snapshot; `manifest.json` lists their row counts.

In Power Query, rename the queries to drop the `bi ` prefix (`bi fact_orders` → `fact_orders`) so the measures in `measures.dax` work unchanged.

## 3. Model

Mark `dim_date` as the date table (*Table tools > Mark as date table*, column
`date`). Create these relationships: many-to-one, single direction, from the
fact to the dimension.

| From (many) | To (one) |
|---|---|
| `fact_orders[order_date_key]` | `dim_date[date_key]` |
| `fact_orders[customer_id]` | `dim_customer[customer_id]` |
| `fact_orders[salesperson_id]` | `dim_employee[employee_id]` |
| `fact_order_lines[order_date_key]` | `dim_date[date_key]` |
| `fact_order_lines[product_id]` | `dim_product[product_id]` |
| `fact_order_lines[customer_id]` | `dim_customer[customer_id]` |
| `fact_order_lines[salesperson_id]` | `dim_employee[employee_id]` |
| `fact_payments[transaction_date_key]` | `dim_date[date_key]` |
| `fact_payments[customer_id]` | `dim_customer[customer_id]` |
| `fact_inventory_movements[movement_date_key]` | `dim_date[date_key]` |
| `fact_inventory_movements[product_id]` | `dim_product[product_id]` |
| `fact_stock[product_id]` | `dim_product[product_id]` |
| `fact_sales_targets[period_date_key]` | `dim_date[date_key]` |
| `fact_sales_targets[employee_id]` | `dim_employee[employee_id]` |
| `fact_sales_targets[department_id]` | `dim_department[department_id]` |
| `customer_summary[customer_id]` | `dim_customer[customer_id]` |
| `customer_rfm[customer_id]` (CSV) | `dim_customer[customer_id]` |
| `customer_churn[customer_id]` (CSV) | `dim_customer[customer_id]` |

Do not relate `dim_employee` to `dim_department`. `dim_employee` already
carries `department_name`, and a second path to `dim_department` would make
target filtering ambiguous.

Then add the measures from `power-bi/measures.dax` (*Modeling > New measure*).

## 4. Dashboards

The three dashboards from the requirements, with the measures and fields for each visual:

**Executive Sales.** Cards: Order Value, Orders, Average Order Value, Sales
Growth %, Payments Received. Line chart: Order Value by `dim_date[year_month]`.
Bar charts: Order Value by `dim_product[product_name]` (top N) and by
`dim_customer[customer_name]` (top N). Slicer on `dim_date[date]`.

**Customer Intelligence.** Cards: Ordering Customers, New Customers, Repeat
Customer Rate, Average Lifetime Value, High Churn Risk Customers. Bar chart:
customers by `customer_rfm[segment]`. Table: `customer_churn` sorted by
`churn_risk`. Map or bar chart: customers by `dim_customer[country]`.

**Inventory.** Cards: Stock Value at Cost, Low Stock Products, Out of Stock
Products. Table: `dim_product[product_name]`, `fact_stock[quantity_available]`,
`fact_stock[reorder_level]` and `fact_stock[stock_status]`. Column chart: Units
In and Units Out by `dim_date[year_month]`.

## Manual steps (Power BI Desktop)

These cannot be automated from the repository and need the Power BI Desktop application:

1. Create the login (step 1) and connect (step 2).
2. Rename the queries, mark the date table and create the relationships (step 3).
3. Paste the measures and build the three report pages (step 4).
4. Save the report as `power-bi/NexaSales.pbix` if you want it in the repository. A `.pbix` with *Import* mode contains a copy of the data; commit it only when that data may be shared.
5. To publish to the Power BI service, an on-premises data gateway is needed to reach a local PostgreSQL. After the Azure deployment (Day 26), point the connection at the Azure database instead.

## Refreshing

- **Direct connection:** *Home > Refresh* reloads the views.
- **CSV:** run the export again, then refresh.

The bi migration is additive and has a downgrade (`DROP SCHEMA bi CASCADE`).
After re-applying it, run `create_bi_reader.sql` again to restore the grants.
