"""add bi reporting views

Creates the read-only ``bi`` schema: a star schema of views over the
operational tables for Power BI and other reporting tools. Views only; no
table, column or row changes. Definitions follow the API's rules (UTC days,
cancelled orders flagged, payments counted when COMPLETED, low stock as on the
Inventory page, targets achieved as on the Sales targets page).

Revision ID: 7d3f9a1c2b64
Revises: 5b7e2c91d3a4
Create Date: 2026-12-13 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '7d3f9a1c2b64'
down_revision: Union[str, Sequence[str], None] = '5b7e2c91d3a4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


TODAY_UTC = "(now() AT TIME ZONE 'UTC')::date"


def utc_day(column: str) -> str:
    return f"({column} AT TIME ZONE 'UTC')::date"


def date_key(day: str) -> str:
    return f"to_char({day}, 'YYYYMMDD')::integer"


CUSTOMER_NAME = (
    "COALESCE(c.company_name, NULLIF(concat_ws(' ', c.first_name, c.last_name), ''), c.customer_code)"
)

VIEWS = {
    # Calendar from 1 January of the earliest year with activity to 31 December next year.
    "dim_date": f"""
        WITH bounds AS (
            SELECT date_trunc('year', LEAST(
                       {TODAY_UTC},
                       COALESCE((SELECT MIN({utc_day('order_date')}) FROM public.orders), {TODAY_UTC}),
                       COALESCE((SELECT MIN({utc_day('transaction_date')}) FROM public.payments), {TODAY_UTC}),
                       COALESCE((SELECT MIN(target_period) FROM public.sales_targets), {TODAY_UTC})
                   ))::date AS first_day,
                   (date_trunc('year', {TODAY_UTC}) + interval '2 years' - interval '1 day')::date AS last_day
        )
        SELECT {date_key('d')} AS date_key,
               d AS date,
               EXTRACT(YEAR FROM d)::integer AS year,
               EXTRACT(QUARTER FROM d)::integer AS quarter,
               'Q' || EXTRACT(QUARTER FROM d)::integer AS quarter_label,
               EXTRACT(MONTH FROM d)::integer AS month,
               to_char(d, 'FMMonth') AS month_name,
               to_char(d, 'Mon') AS month_short,
               to_char(d, 'YYYY-MM') AS year_month,
               date_trunc('month', d)::date AS month_start,
               date_trunc('week', d)::date AS week_start,
               EXTRACT(WEEK FROM d)::integer AS iso_week,
               EXTRACT(DAY FROM d)::integer AS day_of_month,
               EXTRACT(ISODOW FROM d)::integer AS day_of_week,
               to_char(d, 'FMDay') AS day_name,
               EXTRACT(ISODOW FROM d) IN (6, 7) AS is_weekend
        FROM bounds, generate_series(bounds.first_day, bounds.last_day, interval '1 day') AS g(day),
             LATERAL (SELECT g.day::date AS d) AS days
    """,
    "dim_customer": f"""
        SELECT c.id AS customer_id,
               c.customer_code,
               {CUSTOMER_NAME} AS customer_name,
               c.customer_type,
               c.company_name,
               a.city,
               a.state_province,
               a.country,
               c.is_active,
               {utc_day('c.created_at')} AS customer_since
        FROM public.customers c
        LEFT JOIN LATERAL (
            SELECT ca.city, ca.state_province, ca.country
            FROM public.customer_addresses ca
            WHERE ca.customer_id = c.id
            ORDER BY (ca.address_type = 'BILLING') DESC, ca.is_default DESC, ca.created_at
            LIMIT 1
        ) a ON true
    """,
    "dim_product": """
        SELECT p.id AS product_id,
               p.product_code,
               p.sku,
               p.name AS product_name,
               p.category_id,
               COALESCE(cat.name, 'Uncategorized') AS category_name,
               p.supplier_id,
               s.supplier_code,
               COALESCE(s.name, 'No supplier') AS supplier_name,
               p.unit_price,
               p.cost_price,
               p.unit_price - p.cost_price AS unit_margin,
               p.is_active
        FROM public.products p
        LEFT JOIN public.categories cat ON cat.id = p.category_id
        LEFT JOIN public.suppliers s ON s.id = p.supplier_id
    """,
    "dim_department": """
        SELECT d.id AS department_id, d.name AS department_name, d.is_active
        FROM public.departments d
    """,
    "dim_employee": """
        SELECT e.id AS employee_id,
               e.employee_code,
               e.first_name || ' ' || e.last_name AS employee_name,
               e.department_id,
               d.name AS department_name,
               e.job_title,
               e.hire_date,
               e.is_active
        FROM public.employees e
        JOIN public.departments d ON d.id = e.department_id
    """,
    # One row per order; amounts paid follow the order details page.
    "fact_orders": f"""
        SELECT o.id AS order_id,
               o.order_number,
               o.order_date,
               {utc_day('o.order_date')} AS order_day,
               {date_key(utc_day('o.order_date'))} AS order_date_key,
               o.order_status,
               o.order_status = 'CANCELLED' AS is_cancelled,
               o.customer_id,
               o.salesperson_id,
               o.subtotal,
               o.discount_amount,
               o.tax_amount,
               o.total_amount,
               COALESCE(pay.paid, 0) AS amount_paid,
               COALESCE(pay.pending, 0) AS amount_pending,
               GREATEST(o.total_amount - COALESCE(pay.paid, 0), 0) AS balance_due,
               CASE WHEN COALESCE(pay.paid, 0) >= o.total_amount THEN 'PAID'
                    WHEN COALESCE(pay.paid, 0) > 0 THEN 'PARTIALLY_PAID'
                    ELSE 'UNPAID' END AS payment_status,
               COALESCE(items.lines, 0) AS line_count,
               COALESCE(items.units, 0) AS units
        FROM public.orders o
        LEFT JOIN (
            SELECT order_id,
                   SUM(amount) FILTER (WHERE payment_status = 'COMPLETED') AS paid,
                   SUM(amount) FILTER (WHERE payment_status = 'PENDING') AS pending
            FROM public.payments GROUP BY order_id
        ) pay ON pay.order_id = o.id
        LEFT JOIN (
            SELECT order_id, COUNT(*) AS lines, SUM(quantity) AS units
            FROM public.order_items GROUP BY order_id
        ) items ON items.order_id = o.id
    """,
    # One row per order line. Cost uses the product's current cost price: the
    # system does not record the cost at the time of sale.
    "fact_order_lines": f"""
        SELECT i.id AS order_line_id,
               i.order_id,
               o.order_number,
               {utc_day('o.order_date')} AS order_day,
               {date_key(utc_day('o.order_date'))} AS order_date_key,
               o.order_status,
               o.order_status = 'CANCELLED' AS is_cancelled,
               o.customer_id,
               o.salesperson_id,
               i.product_id,
               i.position AS line_number,
               i.quantity,
               i.unit_price,
               i.discount_amount,
               i.line_total,
               p.cost_price AS current_unit_cost,
               i.quantity * p.cost_price AS estimated_cost,
               i.line_total - i.quantity * p.cost_price AS estimated_margin
        FROM public.order_items i
        JOIN public.orders o ON o.id = i.order_id
        JOIN public.products p ON p.id = i.product_id
    """,
    "fact_payments": f"""
        SELECT pm.id AS payment_id,
               pm.order_id,
               o.customer_id,
               pm.payment_reference,
               pm.payment_method,
               pm.payment_status,
               pm.amount,
               pm.transaction_date,
               {utc_day('pm.transaction_date')} AS transaction_day,
               {date_key(utc_day('pm.transaction_date'))} AS transaction_date_key
        FROM public.payments pm
        JOIN public.orders o ON o.id = pm.order_id
    """,
    "fact_inventory_movements": f"""
        SELECT t.id AS movement_id,
               t.product_id,
               t.transaction_type,
               t.quantity,
               t.reference_type,
               t.reference_id,
               t.created_at,
               {utc_day('t.created_at')} AS movement_day,
               {date_key(utc_day('t.created_at'))} AS movement_date_key
        FROM public.inventory_transactions t
    """,
    # Current stock per product and location, with the Inventory page's status rules.
    "fact_stock": """
        SELECT s.product_id,
               s.location_code,
               s.quantity_on_hand,
               s.quantity_reserved,
               s.quantity_on_hand - s.quantity_reserved AS quantity_available,
               s.reorder_level,
               s.reorder_level > 0 AND s.quantity_on_hand - s.quantity_reserved <= s.reorder_level AS is_low_stock,
               CASE WHEN s.quantity_on_hand - s.quantity_reserved <= 0 THEN 'Out of stock'
                    WHEN s.reorder_level > 0 AND s.quantity_on_hand - s.quantity_reserved <= s.reorder_level THEN 'Low stock'
                    ELSE 'In stock' END AS stock_status,
               (s.quantity_on_hand * p.cost_price) AS stock_value_at_cost
        FROM public.inventory s
        JOIN public.products p ON p.id = s.product_id
    """,
    # Achieved values follow the Sales targets page: non-cancelled orders in
    # the target's UTC month credited to the employee or the department's employees.
    "fact_sales_targets": f"""
        SELECT t.id AS target_id,
               CASE WHEN t.employee_id IS NOT NULL THEN 'Employee' ELSE 'Department' END AS owner_type,
               t.employee_id,
               COALESCE(t.department_id, e.department_id) AS department_id,
               t.target_period AS period_start,
               {date_key('t.target_period')} AS period_date_key,
               t.target_amount,
               COALESCE(a.value, 0) AS achieved_amount,
               COALESCE(a.orders, 0) AS achieved_orders,
               CASE WHEN t.target_amount > 0 THEN ROUND(COALESCE(a.value, 0) * 100 / t.target_amount, 1) END AS achievement_percent
        FROM public.sales_targets t
        LEFT JOIN public.employees e ON e.id = t.employee_id
        LEFT JOIN LATERAL (
            SELECT SUM(o.total_amount) AS value, COUNT(*) AS orders
            FROM public.orders o
            WHERE o.order_status <> 'CANCELLED'
              AND o.order_date >= (t.target_period::timestamp AT TIME ZONE 'UTC')
              AND o.order_date < ((t.target_period + interval '1 month')::timestamp AT TIME ZONE 'UTC')
              AND (
                  (t.employee_id IS NOT NULL AND o.salesperson_id = t.employee_id)
                  OR (t.employee_id IS NULL AND o.salesperson_id IN (
                      SELECT id FROM public.employees WHERE department_id = t.department_id))
              )
        ) a ON true
    """,
    # Lifetime figures per customer from non-cancelled orders; customers who
    # never ordered are included with zeros.
    "customer_summary": f"""
        SELECT c.id AS customer_id,
               MIN({utc_day('o.order_date')}) AS first_order_day,
               MAX({utc_day('o.order_date')}) AS last_order_day,
               COUNT(o.id) AS orders,
               COALESCE(SUM(o.total_amount), 0) AS lifetime_value,
               CASE WHEN COUNT(o.id) > 0 THEN ROUND(SUM(o.total_amount) / COUNT(o.id), 2) END AS average_order_value,
               {TODAY_UTC} - MAX({utc_day('o.order_date')}) AS days_since_last_order
        FROM public.customers c
        LEFT JOIN public.orders o ON o.customer_id = c.id AND o.order_status <> 'CANCELLED'
        GROUP BY c.id
    """,
}


def upgrade() -> None:
    """Create the bi schema and its views."""
    op.execute("CREATE SCHEMA IF NOT EXISTS bi")
    op.execute("COMMENT ON SCHEMA bi IS 'Read-only reporting views for Power BI (see docs/power-bi.md)'")
    for name, body in VIEWS.items():
        op.execute(f"CREATE OR REPLACE VIEW bi.{name} AS {body}")


def downgrade() -> None:
    """Drop the bi schema and every view in it."""
    op.execute("DROP SCHEMA IF EXISTS bi CASCADE")
