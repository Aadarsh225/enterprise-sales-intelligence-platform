# Sales Analytics and Customer Segmentation

Added on Day 20. Every figure is computed by PostgreSQL from the orders and
payments recorded in NexaSales. Nothing is estimated: a period without orders
reports zeros.

Code: `backend/app/services/analytics.py`, `backend/app/services/rfm.py`,
`backend/app/api/analytics.py`. Tests: `backend/tests/test_analytics.py`,
`e2e/check_analytics.mjs`.

## Definitions

| Term | Meaning |
|---|---|
| Period | Whole UTC days from `date_from` to `date_to`, both included. Default: the last 30 days ending today (UTC). At most 1,830 days (five years). |
| Order day | The UTC day of the order's `order_date`. An order placed at 01:00 in India (UTC+05:30) belongs to the previous UTC day. |
| Order value | Sum of `total_amount` of non-cancelled orders. It is what customers ordered, not necessarily what they have paid. |
| Payments received | Sum of completed payments whose `transaction_date` falls in the period. |
| Previous period | The same number of days immediately before the period. |
| Change | `(current − previous) ÷ previous × 100`. Reported as `null` when the previous value is zero. |

Cancelled orders are excluded everywhere except the status breakdown, which
lists every status, and the `cancelled_orders` count.

## Endpoints

All are `GET`, return the usual `{success, message, data}` envelope, and are
open to ADMIN, MANAGER, SALES and ANALYST. A user without a role gets 403; no
token gets 401. Invalid parameters get 422.

| Endpoint | Parameters | Returns |
|---|---|---|
| `/analytics/summary` | `date_from`, `date_to` | `period`, `previous_period`, `current` and `previous` totals (orders, order_value, average_order_value, customers, units, cancelled_orders, payments_received), `change_percent` per total |
| `/analytics/trend` | period, `granularity=day\|week\|month` (default `day`) | One point per bucket, `{period_start, orders, order_value}`, empty buckets included. Weeks start on Monday. At most 400 buckets. |
| `/analytics/status` | period | Every order status with orders, share and order value |
| `/analytics/top-products` | period, `limit` 1–100 (default 10) | Products ranked by order value (sum of line totals), with units and orders |
| `/analytics/top-customers` | period, `limit` | Customers ranked by order value, with orders and last order date (UTC) |
| `/analytics/categories` | period | Order value and units per category; products without one are "Uncategorized" |
| `/analytics/salespeople` | period | Orders and order value per credited employee; orders without one are "Unassigned" |
| `/analytics/rfm` | `as_of`, `segment`, `limit`, `offset` | Scored customers, highest spend first. Without `limit` a list; with it `{items, total, limit, offset}` |
| `/analytics/rfm/segments` | `as_of` | Per segment: customers, share, spend, share of spend, average days since last order, average orders |
| `/analytics/regions` | period, `level=country\|state\|city` (default `country`) | Orders, customers, order value and share per region (Day 31) |
| `/analytics/cohorts` | `months` 1–36 (default 12), `month_to` `YYYY-MM` (default this month) | One cohort per month with its new customers and, for each later month, active customers, retention % and order value; a size-weighted `average` per month offset (Day 31) |
| `/analytics/inventory-turnover` | period (default the last **90** days), `sort=fastest\|slowest` | Per product: opening, closing and average stock, units sold, turnover, days of inventory and cost of units sold; overall `summary` (Day 31) |
| `/analytics/clusters` | `as_of`, `k` 2–8 (default: chosen automatically) | k-means customer clusters: `k`, `k_selection`, `silhouette`, the score of each k tried (`candidates`), and per cluster its profile, customers, share, spend, share of spend and average recency, orders and spend (Day 32) |
| `/analytics/clusters/customers` | `as_of`, `k`, `cluster`, `limit`, `offset` | Clustered customers, highest spend first, with the RFM fields plus `cluster`. The same `as_of` and `k` always give the same clusters (Day 32) |

## Sales by region

Orders keep their delivery address as free text, so a customer's region comes
from their address book. The address used is chosen in this order:
1. the default shipping address;
2. any other default address;
3. any shipping address;
4. the oldest address.

Customers without an address are reported as **Unknown**. Place names are
grouped ignoring case and surrounding spaces, and each group is shown with the
spelling of its earliest address.

## Cohort retention

- A customer's **cohort** is the UTC month of their first non-cancelled order, ever.
- Month 0 is that month, so it is always 100%.
- For each later month, **retention** is the share of the cohort with at least one non-cancelled order in that month.
- Customers whose first order came before the report's first month are not in any cohort.
- The **average** row weights every cohort by its size. It only includes cohorts old enough to have reached that month.

## Inventory turnover

Every stock change writes a signed row to the inventory ledger, so the stock at any past moment is today's stock minus the movements since then. For each product over the period:

| Figure | Definition |
|---|---|
| Opening / closing stock | Units on hand when the period starts / ends |
| Units sold | Units that left through orders: order SALEs minus order RETURNs (edits and cancellations) recorded in the period. Damage and adjustments are not sales. |
| Average stock | (opening + closing) / 2 |
| Turnover | Units sold ÷ average stock; empty when the average is 0 |
| Days of inventory | Period days × average stock ÷ units sold: how long the average stock lasts at this rate; empty when nothing was sold |
| Cost of units sold, average stock value | At the product's **current** cost price, because past cost prices are not stored |

Products with no stock and no sales in the period are left out. The
`summary` turnover and days use the value totals across all products.

## RFM segmentation

Customers with at least one non-cancelled order placed on or before the
reference day (`as_of`, default today UTC) are scored. Customers who never
ordered are not scored.

| Measure | Value | Better when |
|---|---|---|
| Recency (R) | Days from the last order to `as_of` | Lower |
| Frequency (F) | Number of orders | Higher |
| Monetary (M) | Total order value | Higher |

Each measure is scored 1–5 by quintile among the scored customers:
`score = 1 + floor(5 × customers with a worse value ÷ all scored customers)`.
Customers with equal values get the same score, so with few customers or many
ties not every score is used.

The segment comes from the R and F scores:

| R \ F | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| **5** | New customers | Potential loyalists | Potential loyalists | Champions | Champions |
| **4** | Promising | Potential loyalists | Potential loyalists | Loyal customers | Loyal customers |
| **3** | About to sleep | About to sleep | Need attention | Loyal customers | Loyal customers |
| **2** | Hibernating | Hibernating | At risk | At risk | Can't lose |
| **1** | Hibernating | Hibernating | At risk | At risk | Can't lose |

Scores are relative: a customer's segment can change when other customers
order, even if that customer does nothing.

## Customer clusters (Day 32)

RFM segments sort customers into fixed boxes. Clusters instead let the data
show which groups exist. They use the same customers as RFM: everyone with a
non-cancelled order on or before `as_of`.

**Features.** Each customer is described by three features:
- days since the last order;
- log(1 + number of orders);
- log(1 + total order value).

The logarithms keep a few very large customers from dominating. Each feature
is standardised to a z-score, so all three count equally. A feature that is
the same for every customer carries no information and is set to 0.

**Algorithm.** k-means (Lloyd's algorithm) in pure Python, with no randomness:
- seeding starts at the customer nearest the overall mean, then repeatedly adds the customer farthest from the centres chosen so far;
- it iterates until no assignment changes, or at most 100 times;
- ties go to the lower number.

The same data and `k` therefore always give the same clusters. This is why the
summary and the member list can be requested separately.

**Choosing k.** Without `k`, every k from 2 to 6 is tried, and the one with the
best mean silhouette score is kept. The silhouette score compares each
customer's average distance to its own cluster with its distance to the
nearest other cluster:
- close to 1: well separated;
- about 0: overlapping;
- below 0: probably in the wrong cluster.

The page puts this into words. With more than 600 customers the score is
computed on an evenly spread sample of 600. A `k` larger than the number of
customers with distinct histories gets 422. With fewer than two such
customers there are no clusters, and the response says why.

**Numbering and profiles.** Clusters are numbered by total spend, largest
first. Each has a profile that names only clear differences from the average
customer, of more than 0.25 standard deviations, for example "Lapsed,
infrequent, low-spending customers". A cluster near the average on every
measure is "Typical customers".

**Cost.** For 5,000 customers, clustering takes about 2 seconds on a laptop,
including trying every k. Results are computed on request and never stored.

## Frontend

- **Analytics** (`/analytics`): period presets (7, 30, 90 days, 12 months) or a
  custom range; KPI cards with the change from the previous period; a sales
  trend chart (order value or orders, by day, week or month) with a tooltip and
  a table view; breakdowns by status, product, customer, category and
  salesperson. The trend groups by day up to 62 days, by week up to a year and
  by month beyond, unless the user picks otherwise.
- **Customer segments** (`/analytics/segments`): the segment summary and a
  paged list of scored customers, filterable by segment and reference day.
  Below them, the **Clusters** panel (Day 32) shows:
  - the k-means clusters for the same day, with the silhouette score in words;
  - a choice of the number of clusters (automatic, or 2–8);
  - the customers of a cluster, shown by clicking it.
- **Reports** (`/reports`, every role, Day 31). Reports available:
  - sales by region (country, state or city);
  - customer cohorts, with retention shaded on a single blue scale and the percentage written in every cell;
  - inventory turnover (slowest or fastest moving first);
  - sales by product, customer, category and salesperson (products and customers: up to 100 rows, highest order value first).

  Every report can be downloaded as CSV. Numbers are written unformatted, and the file is UTF-8 with a byte-order mark for Excel. Text that a spreadsheet would run as a formula (starting with `=`, `+`, `-` or `@`) is prefixed with `'`. Reports can also be printed without the app's navigation.
