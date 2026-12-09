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
| `POST /auth/login` | public | `{email, password}` → `{access_token, token_type, user}` |
| `POST /auth/register` | public | `{first_name, last_name, email, password}` (grants no role) |
| `GET /auth/me` | any authenticated user | the current user |
| `GET /health`, `GET /health/database` | public | service and database status |
| `GET /customers`, `GET /customers/{id}` | all four roles | customer(s) |
| `POST /customers`, `PUT /customers/{id}` | ADMIN, MANAGER, SALES | `customer_code` (3–30), `customer_type` (`INDIVIDUAL`/`BUSINESS`), optional `company_name`, `first_name`, `last_name`, `email`, `phone` |
| `DELETE /customers/{id}` | ADMIN | 409 if the customer has orders |
| `GET /products`, `GET /products/{id}` | all four roles | product(s) |
| `POST /products`, `PUT /products/{id}` | ADMIN, MANAGER | `product_code` (3–30), `name` (2–200), optional `description`, `sku`, `category_id`, `supplier_id`; `unit_price`, `cost_price` (> 0, two decimals), `quantity_on_hand` (≥ 0), `is_active` |
| `DELETE /products/{id}` | ADMIN | 409 if the product is on an order |
| `GET /orders`, `GET /orders/{id}` | all four roles | order(s) with items and server-calculated totals |
| `POST /orders`, `PUT /orders/{id}` | ADMIN, MANAGER, SALES | `customer_id`, `items[{product_id, quantity, unit_price}]` (at least one), `shipping_address`, `billing_address` (≥ 5 chars), optional `notes` |
| `DELETE /orders/{id}` | ADMIN | |

Order responses also include `order_date` (ISO 8601 with time zone), added on
Day 12 for the dashboard's recent-orders table and monthly chart. The field is
additive; existing clients are unaffected.

The backend has no endpoints for categories, suppliers, payments, revenue
analytics or period-over-period metrics. The dashboard therefore shows:

| Widget | Source |
|---|---|
| Total Order Value | Sum of `total_amount` over non-cancelled orders (order value, not confirmed revenue) |
| Total Orders, Total Customers | Counts from `GET /orders` and `GET /customers` |
| Growth Rate | Marked "Not available" until a period analytics endpoint exists |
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
  with the token. The token is never returned to the browser.
- `/api/backend/...` forwards requests to FastAPI under `/api/v1/...`, adding
  the bearer token from the cookie. FastAPI remains the only authority for
  authentication and authorization.
- `POST /api/auth/logout` deletes the cookie.
- Mutating requests to the BFF must come from the same origin (the `Origin`
  header is checked) in addition to the `SameSite=Strict` cookie, which
  protects against cross-site request forgery.
- Because the browser only talks to the Next.js origin, FastAPI needs no CORS
  configuration.
- `proxy.ts` redirects requests without a valid-looking, unexpired session
  cookie to `/login` (an optimistic check). Pages then confirm the session with
  `/auth/me`; a 401 from the backend ends the session.

`NEXT_PUBLIC_API_URL` holds the FastAPI base URL. It is not a secret; the
Next.js server uses it to reach FastAPI.
