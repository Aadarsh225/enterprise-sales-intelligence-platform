# NexaSales — Frontend and Backend Integration

This document records the API contract the frontend relies on and how the
Next.js frontend talks to the FastAPI backend.

## 1. Starting point (Day 12 inspection)

| Area | Finding |
|---|---|
| Frontend | Next.js 16.5 App Router, React 19, TypeScript (strict), Tailwind CSS 4, lucide-react, Recharts. `cacheComponents` is enabled. |
| Pages | One page (`app/page.tsx`): a dashboard rendered entirely from hard-coded sample data. |
| Components | `Sidebar`, `Header`, `StatCard`, `RevenueChart`, `RecentOrders`. Navigation links point to `/customers`, `/products`, `/orders`, `/analytics` and `/settings`, which did not exist. |
| API access | None: no API client, no authentication UI. |
| Frontend tests | None. Type checking and ESLint pass. |
| Backend | FastAPI under `/api/v1`, JWT bearer authentication, RBAC from PostgreSQL, UUID identifiers. No CORS configuration. |

## 2. Response envelope

Successful responses:

```json
{ "success": true, "message": "Customer created successfully", "data": { } }
```

Errors raised by the API (`HTTPException`) use FastAPI's format:

```json
{ "detail": "Customer code already exists" }
```

Validation errors (422) return `detail` as a list of
`{ "loc": [...], "msg": "...", "type": "..." }`. Database-level errors
handled globally use `{ "success": false, "message": "...", "data": null }`.

| Status | Meaning |
|---|---|
| 401 | Missing, invalid or expired token, or the user no longer exists |
| 403 | Inactive account, or the user's roles do not allow the action |
| 404 | Record (or a referenced customer, product, category or supplier) not found |
| 409 | Duplicate code, or the record is still referenced (cannot be deleted) |
| 422 | Request validation failed |
| 503 | Database unavailable |

## 3. Endpoints

All identifiers are UUID strings.

| Method and path | Roles | Body / result |
|---|---|---|
| `POST /auth/login` | public | `{email, password}` → `{access_token, token_type, user}`, plus `refresh_token` and `refresh_expires_at` (added Day 30) |
| `POST /auth/refresh` | public | `{refresh_token}` → `{access_token, token_type, refresh_token, refresh_expires_at}`. The old refresh token stops working. `refresh_token` is `null` if a parallel request already exchanged the same token: keep the one it returned. 401 if the token is unknown, expired, revoked or reused; 403 if the account is inactive (added Day 30) |
| `POST /auth/register` | public | `{first_name, last_name, email, password}` (grants no role) |
| `POST /auth/logout` | any authenticated user | records a `LOGOUT` audit event (added Day 29). With an optional body `{refresh_token}`, it also ends that session (Day 30). Access tokens are stateless and stay valid until they expire |
| `GET /auth/me` | any authenticated user | token claims `sub`, `email`, `exp`, plus `first_name`, `last_name`, active `roles` and the `permissions` granted through them (profile fields added on Day 12, additively) |
| `GET /health`, `GET /health/database` | public | service and database status |
| `GET /customers`, `GET /customers/{id}` | all four roles | customer(s). Since Day 18: `?search=` (code, company, contact name, email), `?customer_type=`, `?is_active=`, `?sort=oldest\|newest`, and paging (see below) |
| `GET /customers/{id}/addresses` | all four roles | the customer's addresses, grouped by type with the default first (added Day 18) |
| `POST /customers/{id}/addresses`, `PUT /customers/{id}/addresses/{address_id}`, `DELETE /customers/{id}/addresses/{address_id}` | ADMIN, MANAGER, SALES | `address_type` (`HOME`/`OFFICE`/`BILLING`/`SHIPPING`/`OTHER`), `address_line_1`, optional `address_line_2`, `city`, optional `state_province`, `postal_code` (≤ 20), `country` (≥ 2), `is_default`. One default per type: marking a default clears the previous one. Removing an address is an edit of the customer |
| `GET /customers/{id}/purchase-history` | all four roles | `summary` (`order_count`, `cancelled_count`, `total_spent`, `average_order_value`, `amount_paid`, `balance_due`, `first_order_date`, `last_order_date`), `top_products` (up to 5 by spend) and `orders` (newest first). Cancelled orders are listed but not totalled (added Day 18) |
| `POST /customers`, `PUT /customers/{id}` | ADMIN, MANAGER, SALES | `customer_code` (3–30), `customer_type` (`INDIVIDUAL`/`BUSINESS`), optional `company_name`, `first_name`, `last_name`, `email`, `phone` |
| `DELETE /customers/{id}` | ADMIN | 409 if the customer has orders |
| `GET /products`, `GET /products/{id}` | all four roles | product(s). Since Day 18: `?search=` (code, name, SKU), `?category_id=`, `?supplier_id=`, `?is_active=`, and paging |
| `POST /products`, `PUT /products/{id}` | ADMIN, MANAGER | `product_code` (3–30), `name` (2–200), optional `description`, `sku`, `category_id`, `supplier_id`; `unit_price`, `cost_price` (> 0, two decimals), `quantity_on_hand` (≥ 0), `is_active` |
| `DELETE /products/{id}` | ADMIN | 409 if the product is on an order |
| `GET /categories`, `GET /categories/{id}` | all four roles | categories with `product_count` (added Day 13) |
| `POST /categories`, `PUT /categories/{id}` | ADMIN, MANAGER | `name` (2–100, unique ignoring case), optional `description`, `is_active` |
| `DELETE /categories/{id}` | ADMIN | 409 if products use the category |
| `GET /suppliers`, `GET /suppliers/{id}` | all four roles | suppliers with `product_count` (added Day 13) |
| `POST /suppliers`, `PUT /suppliers/{id}` | ADMIN, MANAGER | `supplier_code` (3–30, unique), `name`, optional `email`, `phone`, `address`, `city`, `country`, `is_active` |
| `DELETE /suppliers/{id}` | ADMIN | 409 if products use the supplier |
| `GET /orders`, `GET /orders/{id}` | all four roles | order(s) with items and server-calculated totals. Since Day 18: `?search=` (order number), `?status=`, `?customer_id=`, `?salesperson_id=`, `?date_from=`/`?date_to=` (UTC days, inclusive), `?sort=oldest\|newest`, and paging |
| `POST /orders`, `PUT /orders/{id}` | ADMIN, MANAGER, SALES | `customer_id`, `items[{product_id, quantity, unit_price}]` (at least one), `shipping_address`, `billing_address` (≥ 5 chars), optional `notes`. For SALES, `unit_price` must be the product's catalogue price; on update, the price already stored on that order for the product is also accepted. Otherwise the API returns 422 (Day 29). ADMIN and MANAGER may set any price |
| `GET /users`, `GET /users/{id}` | ADMIN | sign-in accounts: `id`, `first_name`, `last_name`, `email`, `is_active`, `roles`, `created_at`. Filters `search` (name or email), `role` (a role name, or `NONE`), `is_active`, plus paging (added Day 29) |
| `GET /users/roles` | ADMIN | the active roles: `name` and `description` |
| `PUT /users/{id}/roles` | ADMIN | body `{roles: [...]}` replaces the user's roles. The response is the user plus `assigned` and `revoked`; each change is audited. 409 if you'd remove your own ADMIN role or the last active administrator's; 422 for an unknown role |
| `PUT /users/{id}/status` | ADMIN | body `{is_active}`. Audited as a users UPDATE. 409 if you'd deactivate yourself or the last active administrator |
| `DELETE /orders/{id}` | ADMIN | 409 if the order has payments |
| `GET /payments`, `GET /payments/{id}` | all four roles | payment(s), newest first; `?order_id=<uuid>` filters by order (added Day 14); since Day 18 also `?payment_status=`, `?payment_method=` and paging |
| `POST /payments` | ADMIN, MANAGER, SALES | `order_id`, `payment_method` (`CASH`/`CARD`/`BANK_TRANSFER`/`ONLINE`/`OTHER`), `payment_status` (default `COMPLETED`), `amount` (> 0, two decimals), optional `payment_reference` (3–100, unique; generated when omitted) and `transaction_date` (not in the future). 409 for a cancelled order; 422 if completed plus pending payments would exceed the order total |
| `PUT /payments/{id}` | ADMIN, MANAGER, SALES | same fields without `order_id`. Only pending payments can be edited; PENDING can become COMPLETED, FAILED or CANCELLED, COMPLETED can only become REFUNDED; other changes return 409 |
| `DELETE /payments/{id}` | ADMIN | 409 for COMPLETED or REFUNDED payments, which are kept as financial records |
| `GET /inventory` | all four roles | stock per product: `quantity_on_hand`, `quantity_reserved`, `quantity_available`, `reorder_level`, `low_stock`; `?low_stock=true` lists only low-stock products (added Day 15) |
| `GET /inventory/{product_id}` | all four roles | one product's stock level |
| `PUT /inventory/{product_id}/reorder-level` | ADMIN, MANAGER | `{reorder_level}` (≥ 0; 0 turns the low-stock flag off). Low stock means available units at or below the level |
| `GET /inventory/movements` | all four roles | the inventory ledger, newest first; `?product_id=` filters. Quantities are signed (+ in, − out); order sales carry `reference_type` `ORDER` and the order id |
| `POST /inventory/movements` | ADMIN, MANAGER | `product_id`, `transaction_type` (`PURCHASE`, `RETURN`, `DAMAGE` with a positive `quantity`; `ADJUSTMENT` with a signed, non-zero one), optional `notes` (≤ 500). 409 when stock out exceeds available stock. Returns `{movement, stock}` |
| `GET /departments`, `GET /departments/{id}` | all four roles | departments with `employee_count` (added Day 16) |
| `POST /departments`, `PUT /departments/{id}` | ADMIN, MANAGER | `name` (2–100, unique ignoring case), optional `description`, `is_active` |
| `DELETE /departments/{id}` | ADMIN | 409 if the department has employees or sales targets |
| `GET /employees`, `GET /employees/{id}` | all four roles | employees with `department_name` and `full_name`; `?department_id=` and `?is_active=` filter |
| `POST /employees`, `PUT /employees/{id}` | ADMIN, MANAGER | `employee_code` (3–30, unique), `department_id` (must be active when newly assigned), `first_name`, `last_name`, `email` (unique, stored in lower case), optional `phone`, `job_title`, `hire_date` (not in the future), `is_active` |
| `DELETE /employees/{id}` | ADMIN | 409 if the employee is a salesperson on orders or has sales targets |
| `GET /sales-targets`, `GET /sales-targets/{id}` | all four roles | targets with `achieved_amount`, `order_count` and `progress_percent` computed from non-cancelled orders in the month (UTC) credited to the employee, or to the department's employees; `?period=`, `?employee_id=`, `?department_id=` filter |
| `POST /sales-targets`, `PUT /sales-targets/{id}` | ADMIN, MANAGER | exactly one of `employee_id` or `department_id`, `target_period` (any day; stored as the month start), `target_amount` (> 0). One target per owner and month (409) |
| `DELETE /sales-targets/{id}` | ADMIN | |
| `GET /audit-logs` | ADMIN | the audit trail, newest first (added Day 17): `items` (`action` `CREATE`/`UPDATE`/`DELETE`/`LOGIN`/`LOGIN_FAILED`/`LOGOUT`/`ROLE_ASSIGNED`/`ROLE_REVOKED`, `resource_type` table name, `resource_id`, `old_values`, `new_values`, `user_email`, `user_name`, `ip_address`, `user_agent`), `total`, `limit`, `offset`. Filters: `resource_type`, `resource_id`, `user_id`, `action`, `created_from`, `created_to`; `limit` 1–500 (default 100), `offset`. Read-only |
| `POST /imports/{resource}` | ADMIN, MANAGER | `resource` is `customers` or `products`. Body `{file_name, content, file_type (default "csv"), dry_run (default true), skip_invalid (default false)}`. `content` is the CSV text, or with `file_type: "xlsx"` the workbook base64-encoded (Day 32). The limits are 2,000,000 characters and 5,000 rows. Returns the import batch with `status` (`VALIDATED` dry run, `IMPORTED`, `REJECTED`), row counts and `errors` (`row` is the file line). 422 for an unusable file (added Day 19) |
| `GET /imports`, `GET /imports/{id}` | ADMIN, MANAGER | import history, newest first (`error_count` in the list, `errors` on one import); `?resource_type=` and paging |
| `GET /imports/templates/{resource}` | ADMIN, MANAGER | the CSV columns: `required`, `optional`, `header`, `max_rows` |
| `GET /data-quality` | ADMIN, MANAGER, ANALYST | rule checks over live data: `summary` and `checks` (`severity`, `examined`, `failing`, up to 5 `sample` records); `?entity=` filters (added Day 19). Read-only |

Order responses also include `order_date` (ISO 8601 with time zone), added on
Day 12 for the dashboard's recent-orders table and monthly chart. The field is
additive; existing clients are unaffected.

Since Day 14 order responses also carry a payment summary, again additively:
`amount_paid` (completed payments), `amount_pending` (pending payments),
`balance_due` (`total_amount` minus `amount_paid`, never below zero) and
`payment_status` (`UNPAID`, `PARTIALLY_PAID` or `PAID`). An order total cannot be
reduced below the amount already paid or pending (409).

Since Day 15 orders take stock: creating an order deducts each product's
quantity (409 "Insufficient stock for <code>: N available, M requested" when
there is not enough), editing moves only the difference and deleting returns
it. Product create and update record their `quantity_on_hand` changes in the
ledger as adjustments, and deleting a product removes its ledger.

Since Day 16 orders accept an optional `salesperson_id` (an active employee;
404 "Salesperson not found", 422 "Salesperson is inactive") and return it.
On update, leaving the field out keeps the current salesperson and `null`
clears it, so existing clients are unaffected.

Since Day 21 the backend also serves predictive insights under `/insights`
(every role may read them): `forecast` (`granularity`, `metric=order_value|orders`,
`horizon`), `churn` (paged, filterable by `risk_level`), `churn/summary`,
`anomalies/days` and `anomalies/orders` (period defaults to the last 90 days).
Each response says whether the model had enough history (`available`) and, if
not, why (`reason`). The Insights page (`/insights`) shows all three. See
`docs/predictive-insights.md` for the methods.

Since Day 20 the backend computes sales analytics under `/analytics` (every
role may read them): `summary` (KPIs with the change from the previous period
of the same length), `trend` (`granularity=day|week|month`, every bucket
present, empty ones as zero), `status`, `top-products`, `top-customers`,
`categories`, `salespeople`, and RFM customer segmentation in `rfm` (paged
like the other lists, filterable by `segment`) and `rfm/segments`. Day 31
added `regions` (`level=country|state|city`), `cohorts` (`months`,
`month_to=YYYY-MM`) and `inventory-turnover` (default 90 days,
`sort=fastest|slowest`), which the Reports page (`/reports`) uses. Day 32
added k-means customer clusters in `clusters` and `clusters/customers` (`as_of`,
optional `k`; the members list is paged and filterable by `cluster`). Periods are
whole UTC days set by `date_from` and `date_to` (default: the last 30 days, at
most five years); RFM takes an `as_of` day. The Analytics page (`/analytics`)
and the Customer segments page (`/analytics/segments`) read only these
endpoints. See `docs/analytics.md` for the definitions.

Since Day 19 administrators and managers can load customers and products from
CSV files, and since Day 32 Excel `.xlsx` workbooks, on the Data import page (`/data-import`): a file is validated first
and imported only when every row is valid, or with the invalid rows skipped.
The Data quality page (`/data-quality`) runs the rule checks for ADMIN, MANAGER
and ANALYST. Navigation links to both are shown only to those roles. See
`docs/data-engineering.md` for file formats and the command-line tools.

Since Day 18 the customer, product, order, payment and employee lists accept
filters and opt-in paging. Without `limit` they return every match as a list,
exactly as before. With `limit` (1–500) and optional `offset` they return
`{items, total, limit, offset}`, where `total` counts every match. `offset`
without `limit` is refused (422). Text search ignores case and treats `%` and
`_` literally. The Customers page searches and pages on the server (25 per
page, newest first); customer details show addresses and purchase history, and
a new order fills its addresses from the customer's default shipping and
billing addresses without overwriting typed text.

Since Day 17 every change made through the API is audited. Creating, updating
or deleting users, customers, customer addresses, categories, suppliers,
products, orders, payments, departments, employees and sales targets writes an
`audit_logs` row in the same transaction, attributed to the signed-in user with
the caller's IP address and user agent. Updates record only the changed fields.
Registrations, sign-ins and failed sign-ins (with the reason) are recorded too.
Password hashes and passwords are never stored. Stock changes are already
recorded in the inventory ledger, so stock rows are not audited separately.
The admin-only Audit log page (`/audit`) reads `GET /audit-logs`; its
navigation link is hidden from other roles.

The dashboard computes its widgets from the record lists; period analytics
are on the Analytics page (see above). It shows:

| Widget | Source |
|---|---|
| Total Order Value | Sum of `total_amount` over non-cancelled orders (order value, not confirmed revenue) |
| Total Orders, Total Customers | Counts from `GET /orders` and `GET /customers` |
| Growth Rate | Marked "Not available" on the dashboard; period-over-period change is shown on the Analytics page |
| Order Value Overview chart | Monthly sum of non-cancelled order totals by `order_date` |
| Recent Orders | The five most recent orders, with customer and product names |

The dashboard loads complete lists; the backend has no pagination yet.

## 4. Authentication architecture

The backend authenticates with `Authorization: Bearer <JWT>`. To keep the token
out of reach of browser JavaScript, the Next.js server acts as a
backend-for-frontend (BFF):

```text
Browser ──(same origin, HttpOnly cookie)──▶ Next.js route handlers ──(Bearer JWT)──▶ FastAPI
```

- `POST /api/auth/login` calls FastAPI's login and stores the JWT in an
  `HttpOnly`, `SameSite=Strict` cookie (`Secure` in production) that expires
  with the token. The refresh token goes in a second cookie of the same kind,
  `nexasales_refresh`, which lasts until the session ends. Neither token is
  returned to the browser.
- When the access token has expired or has under a minute left, `proxy.ts`
  (page loads) and the gateway (API calls) exchange the refresh token at
  `POST /auth/refresh` and store the new tokens. The gateway also retries a
  401 once after a refresh. The refresh token is only sent to `/auth/refresh`
  and `/auth/logout`. If the session can't be continued, both cookies are
  deleted and the user is sent to sign in.
- `/api/backend/...` forwards requests to FastAPI under `/api/v1/...`, adding
  the bearer token from the cookie. FastAPI remains the only authority for
  authentication and authorization.
- `POST /api/auth/logout` calls FastAPI's `POST /auth/logout` with the
  session token and the refresh token, so the sign-out is audited and the
  session revoked, then deletes both cookies. The backend call is best
  effort: the cookies are deleted even if it fails.
- `POST /api/auth/register` forwards only `first_name`, `last_name`, `email`
  and `password` to FastAPI's public `POST /auth/register`. It is same-origin
  only and starts no session; the new account has no role until an
  administrator assigns one.
- Mutating requests to the BFF must come from the same origin (the `Origin`
  header is checked) in addition to the `SameSite=Strict` cookie, which
  protects against cross-site request forgery.
- Because the browser only talks to the Next.js origin, FastAPI needs no CORS
  configuration.
- `proxy.ts` redirects requests without a valid-looking, unexpired session
  cookie to `/login` (an optimistic check). `/login` and `/register` are the
  only public pages, and signed-in users are sent from them to the dashboard. Pages then confirm the session with
  `/auth/me`; a 401 from the backend ends the session.

`NEXT_PUBLIC_API_URL` holds the FastAPI base URL. It is not a secret; the
Next.js server uses it to reach FastAPI.

## 5. Frontend features

| Page | Backend calls | Notes |
|---|---|---|
| `/login` | `POST /api/auth/login` | Client validation, generic error for bad credentials, "session expired" and "signed out" notices, safe `next` redirect (relative paths only), link to create an account |
| `/register` | `POST /api/auth/register` | Create account: first and last name, email, password entered twice, checked with the API's rules; duplicate email shown on the field; success message explains that an administrator must assign a role |
| `/` Dashboard | `GET /orders`, `/customers`, `/products` | See section 3; no invented KPIs |
| `/customers` | customer CRUD | Search, details dialog, create/edit form with field errors (409 duplicate code mapped to the field), delete confirmation (409 when the customer has orders) |
| `/products` | product CRUD | Prices kept as decimal strings (at most 2 decimals), 409 duplicate code/SKU and 404 unknown category/supplier mapped to fields |
| `/categories`, `/suppliers` | catalogue CRUD | Categories and suppliers belong to the product catalogue and use the product permissions (`product:create` etc.). The product form picks them from lists instead of typing IDs, and the product list and details show their names. Deleting one that products still use returns 409; deactivate it instead. |
| `/orders` | order CRUD + customer/product lists | Customer and product chosen from lists loaded from the API (no free-typed UUIDs), several item lines, quantity 1–2,147,483,647, unit price defaulting to the catalogue price. For users without MANAGER or ADMIN, the price is read-only and follows the chosen product. The form shows an *estimated* total; the toast, list and details show the server's `total_amount`. `?view=<id>` deep-links to an order's details. |
| `/payments` | `GET /payments`; order details use `GET/POST/PUT/DELETE /payments` | Order details show the payment status, amount paid, pending payments and balance due, list the order's payments and let permitted users record a payment (amount defaults to the open balance, which excludes pending payments), complete, fail or cancel a pending payment, refund a completed one, or delete one that is not a financial record. The orders list has a Payment column. `/payments` is a read-only, searchable register whose rows link to their orders. |
| `/inventory` | `GET /inventory`, `GET/POST /inventory/movements`, `PUT /inventory/{id}/reorder-level` | Stock per product with In stock / Low stock / Out of stock badges, a low-stock filter and search. Users with `product:update` record stock in, stock out and adjustments and set reorder levels; everyone can open a product's ledger, whose sales link to their orders. The order form shows units in stock for each product. |
| `/employees`, `/departments`, `/targets` | employee, department and sales target CRUD | Employees are picked from active departments; departments and employees with history cannot be deleted (deactivate them). Targets are set per employee or department and month and show target, achieved value, order count and a progress bar, all from the API. The order form offers active employees as salesperson and order details show who is credited. Controls follow `employee:*` and `target:*`. |
| `/analytics` | `GET /analytics/summary`, `/trend`, `/status`, `/top-products`, `/top-customers`, `/categories`, `/salespeople` | Period presets (7, 30, 90 days, 12 months) and custom UTC ranges; KPI cards with the change from the previous period; sales trend by day, week or month with a tooltip and a table view; breakdowns by status, product, customer, category and salesperson. |
| `/analytics/segments` | `GET /analytics/rfm/segments`, `GET /analytics/rfm`, `GET /analytics/clusters`, `GET /analytics/clusters/customers` | RFM segment summary and a paged list of scored customers, filterable by segment and reference day. Below them, the k-means clusters for the same day: automatic or chosen k, and the customers of a chosen cluster. Results loaded for an earlier day or k are never shown. |
| `/reports` | `GET /analytics/regions`, `/cohorts`, `/inventory-turnover`, `/top-products`, `/top-customers`, `/categories`, `/salespeople` | Choose a report and its period or options. Each shows a table and a note that defines its figures, and can be downloaded as CSV (built in the browser from the same data, with formula-like text neutralised) or printed. A table loaded for an earlier selection is never shown under a new title. |
| `/insights` | `GET /insights/forecast`, `/churn`, `/churn/summary`, `/anomalies/days`, `/anomalies/orders` | Sales forecast with its 80% range, method and backtest; churn risk by level with a paged customer list; unusual sales days and orders. Each panel explains when there is not enough history. |
| `/users` | `GET /users`, `GET /users/roles`, `PUT /users/{id}/roles`, `PUT /users/{id}/status` | ADMIN only. Search by name or email; filter by role (including *No role*) and status. Edit roles with checkboxes, and activate or deactivate with a confirmation. Your own row is marked and can't be deactivated. |
| `/settings` | `GET /auth/me` | Name, email, roles, permission matrix and session expiry (read-only; there are no profile endpoints) |

Every form uses a synchronous submit lock (`useSubmitLock`), so repeated clicks or Enter presses in the same tick send one request. Every list has loading, empty, error and "access restricted" (403) states. Unknown routes show a 404 page, and unexpected rendering errors are caught by a root error boundary.

## 6. Role-based access in the frontend

The backend enforces access with `require_role(...)` on every endpoint. Its seeded `role_permissions` table describes the same matrix:

| Resource | Read | Create / update | Delete |
|---|---|---|---|
| Customers | ADMIN, MANAGER, SALES, ANALYST | ADMIN, MANAGER, SALES | ADMIN |
| Products | ADMIN, MANAGER, SALES, ANALYST | ADMIN, MANAGER | ADMIN |
| Orders | ADMIN, MANAGER, SALES, ANALYST | ADMIN, MANAGER, SALES | ADMIN |
| Payments (use the order permissions) | ADMIN, MANAGER, SALES, ANALYST | ADMIN, MANAGER, SALES | ADMIN |
| Inventory (uses the product permissions) | ADMIN, MANAGER, SALES, ANALYST | ADMIN, MANAGER (movements, reorder levels) | — |
| Employees and departments (`employee:*`, added Day 16) | ADMIN, MANAGER, SALES, ANALYST | ADMIN, MANAGER | ADMIN |
| Sales targets (`target:*`, added Day 16) | ADMIN, MANAGER, SALES, ANALYST | ADMIN, MANAGER | ADMIN |

`GET /auth/me` returns the user's active roles and permission names, read from PostgreSQL. The backend tests in `tests/test_permissions.py` assert that these permissions equal the enforced matrix for every role.

The frontend uses `can("order:create")` and similar checks from `AuthProvider` only to **hide** controls the user cannot use:
- create buttons;
- edit and delete row actions;
- empty-state wording.

A user without a role sees a notice instead of failing silently. Hidden controls are a convenience, not a protection. A forged request is still refused with 403 by the backend; the UI shows it as "Access restricted" and keeps the session.

## 7. Verification

- **TypeScript and lint:** `npx tsc --noEmit`, `npm run lint` and `next build` all pass.
- **Backend:** `pytest` runs against the isolated `nexasales_test` database.
- **End to end:** `e2e/` drives headless Chrome against the production build and the backend, using a separate `nexasales_e2e_test` database. It covers:
  - auth;
  - the dashboard;
  - customers, products, categories, suppliers, inventory, orders, payments, employees, departments and sales targets;
  - RBAC for all four roles and a user without a role;
  - navigation, the 404 page and a 375 px layout.

  See `e2e/README.md`.
