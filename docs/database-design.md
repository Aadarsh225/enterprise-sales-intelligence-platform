# NexaSales — Database Design

## 1. Overview

The NexaSales Enterprise Sales Intelligence Platform uses PostgreSQL as its primary relational database.

The database is designed to support:

- User authentication and authorization
- Role-Based Access Control (RBAC)
- Customer management
- Product and category management
- Supplier management
- Sales and order management
- Payment tracking
- Inventory management
- Employee and department management
- Sales targets
- Audit logging
- Analytics and reporting

The database follows relational database principles, normalization, referential integrity, and production-oriented design practices.

---

# 2. Database Design Principles

The database follows these principles:

1. Use UUIDs as technical primary keys.
2. Use foreign keys to maintain referential integrity.
3. Use unique constraints for business identifiers.
4. Use `NOT NULL` for required fields.
5. Use `BOOLEAN` fields for status flags.
6. Use timestamps for record lifecycle tracking.
7. Use `NUMERIC` for financial values.
8. Avoid storing passwords in plain text.
9. Use junction tables for many-to-many relationships.
10. Avoid unnecessary duplication of data.
11. Prefer deactivation over deleting historical business records.
12. Maintain audit information for important system actions.
13. Use indexes on frequently searched and joined columns.
14. Preserve historical sales and transaction information.
15. Keep authentication, business data, and audit data logically separated.

---

# 3. Entity Groups

## 3.1 Identity & Security

- `users`
- `roles`
- `permissions`
- `user_roles`
- `role_permissions`

## 3.2 Customers

- `customers`
- `customer_addresses`

## 3.3 Products

- `products`
- `categories`
- `suppliers`

## 3.4 Sales

- `orders`
- `order_items`
- `payments`

## 3.5 Inventory

- `inventory`
- `inventory_transactions`

## 3.6 Organization

- `employees`
- `departments`
- `sales_targets`

## 3.7 Auditing

- `audit_logs`

---

# 4. Identity & Security

## 4.1 users

**Purpose:** Represents a person who can access the NexaSales platform.

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Unique technical identifier |
| `email` | VARCHAR(255) | NOT NULL, UNIQUE | Login email |
| `password_hash` | VARCHAR(255) | NOT NULL | Securely hashed password |
| `first_name` | VARCHAR(100) | NOT NULL | User first name |
| `last_name` | VARCHAR(100) | NOT NULL | User last name |
| `is_active` | BOOLEAN | NOT NULL, DEFAULT TRUE | Account status |
| `created_at` | TIMESTAMP | NOT NULL | Creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |

### Design Decisions

- Passwords must never be stored in plain text.
- Only password hashes are stored.
- Email is unique because it is used as the login identifier.
- Users are not assigned roles directly.
- Roles are assigned through `user_roles`.
- `is_active` allows an account to be disabled without deleting historical records.

---

## 4.2 roles

**Purpose:** Represents a logical security role assigned to users.

### Initial Roles

- `ADMIN`
- `MANAGER`
- `SALES`
- `ANALYST`

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Unique role identifier |
| `name` | VARCHAR(50) | NOT NULL, UNIQUE | Role name |
| `description` | VARCHAR(255) | NOT NULL | Role description |
| `is_active` | BOOLEAN | NOT NULL, DEFAULT TRUE | Role status |
| `created_at` | TIMESTAMP | NOT NULL | Creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |

### Design Decisions

Roles are separated from users so that the same role can be assigned to many users.

Roles receive permissions through `role_permissions`.

---

## 4.3 permissions

**Purpose:** Represents an individual capability within the application.

### Permission Naming Convention

Permissions follow:

```text
resource:action
```

Examples:

```text
customer:create
customer:read
customer:update
customer:delete

order:create
order:read
order:update
order:delete

inventory:read
inventory:update
```

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Unique permission identifier |
| `name` | VARCHAR(100) | NOT NULL, UNIQUE | Permission name |
| `resource` | VARCHAR(50) | NOT NULL | Protected resource |
| `action` | VARCHAR(50) | NOT NULL | Allowed action |
| `description` | VARCHAR(255) | NOT NULL | Permission description |
| `is_active` | BOOLEAN | NOT NULL, DEFAULT TRUE | Permission status |
| `created_at` | TIMESTAMP | NOT NULL | Creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |

---

## 4.4 user_roles

**Purpose:** Junction table connecting users and roles.

### Relationship

```text
users 1 ─── N user_roles N ─── 1 roles
```

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `user_id` | UUID | NOT NULL, FK → users.id | User identifier |
| `role_id` | UUID | NOT NULL, FK → roles.id | Role identifier |
| `created_at` | TIMESTAMP | NOT NULL | Assignment timestamp |

### Primary Key

```text
PRIMARY KEY (user_id, role_id)
```

A separate ID is not required because the combination of user and role uniquely identifies the assignment.

---

## 4.5 role_permissions

**Purpose:** Junction table connecting roles and permissions.

### Relationship

```text
roles 1 ─── N role_permissions N ─── 1 permissions
```

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `role_id` | UUID | NOT NULL, FK → roles.id | Role identifier |
| `permission_id` | UUID | NOT NULL, FK → permissions.id | Permission identifier |
| `created_at` | TIMESTAMP | NOT NULL | Assignment timestamp |

### Primary Key

```text
PRIMARY KEY (role_id, permission_id)
```

### RBAC Flow

```text
users
  ↓
user_roles
  ↓
roles
  ↓
role_permissions
  ↓
permissions
```

A user receives permissions through the roles assigned to that user.

---

# 5. Customers

## 5.1 customers

**Purpose:** Represents a customer who purchases products or services.

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Technical identifier |
| `customer_code` | VARCHAR(30) | NOT NULL, UNIQUE | Human-readable customer identifier |
| `customer_type` | VARCHAR(20) | NOT NULL | Individual or business |
| `company_name` | VARCHAR(200) | NULL | Business customer company name |
| `first_name` | VARCHAR(100) | NULL | Individual customer first name |
| `last_name` | VARCHAR(100) | NULL | Individual customer last name |
| `email` | VARCHAR(255) | NULL | Customer email |
| `phone` | VARCHAR(30) | NULL | Customer phone |
| `is_active` | BOOLEAN | NOT NULL, DEFAULT TRUE | Customer status |
| `created_at` | TIMESTAMP | NOT NULL | Creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |

### Customer Types

- `INDIVIDUAL`
- `BUSINESS`

### Design Decisions

- `id` is the technical identifier.
- `customer_code` is the business identifier.
- Email is not globally unique because business or household customers may share an email address.
- Phone numbers are stored as text.
- Customer addresses are stored separately.
- Historical customer records should not normally be physically deleted.

---

## 5.2 customer_addresses

**Purpose:** Represents addresses belonging to customers.

### Relationship

```text
customers 1 ─── N customer_addresses
```

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Address identifier |
| `customer_id` | UUID | NOT NULL, FK → customers.id | Address owner |
| `address_type` | VARCHAR(20) | NOT NULL | Address purpose |
| `address_line_1` | VARCHAR(255) | NOT NULL | Main address |
| `address_line_2` | VARCHAR(255) | NULL | Additional address information |
| `city` | VARCHAR(100) | NOT NULL | City |
| `state_province` | VARCHAR(100) | NULL | State or province |
| `postal_code` | VARCHAR(20) | NULL | Postal code |
| `country` | VARCHAR(100) | NOT NULL | Country |
| `is_default` | BOOLEAN | NOT NULL, DEFAULT FALSE | Default address |
| `created_at` | TIMESTAMP | NOT NULL | Creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |

### Address Types

- `HOME`
- `OFFICE`
- `BILLING`
- `SHIPPING`
- `OTHER`

---

# 6. Products

## 6.1 categories

**Purpose:** Organizes products into logical categories.

### Relationship

```text
categories 1 ─── N products
```

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Category identifier |
| `name` | VARCHAR(100) | NOT NULL, UNIQUE | Category name |
| `description` | VARCHAR(255) | NULL | Category description |
| `is_active` | BOOLEAN | NOT NULL, DEFAULT TRUE | Category status |
| `created_at` | TIMESTAMP | NOT NULL | Creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |

### Examples

- Electronics
- Office Equipment
- Furniture
- Software
- Accessories

---

## 6.2 suppliers

**Purpose:** Represents businesses or organizations that supply products.

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Supplier identifier |
| `supplier_code` | VARCHAR(30) | NOT NULL, UNIQUE | Business supplier identifier |
| `name` | VARCHAR(200) | NOT NULL | Supplier name |
| `email` | VARCHAR(255) | NULL | Supplier email |
| `phone` | VARCHAR(30) | NULL | Supplier phone |
| `address` | VARCHAR(255) | NULL | Supplier address |
| `city` | VARCHAR(100) | NULL | Supplier city |
| `country` | VARCHAR(100) | NULL | Supplier country |
| `is_active` | BOOLEAN | NOT NULL, DEFAULT TRUE | Supplier status |
| `created_at` | TIMESTAMP | NOT NULL | Creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |

### Design Decisions

Supplier contact information is stored in the supplier entity because it is primarily used for supplier management.

---

## 6.3 products

**Purpose:** Represents a product sold through NexaSales.

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Product identifier |
| `product_code` | VARCHAR(50) | NOT NULL, UNIQUE | Business product identifier |
| `name` | VARCHAR(200) | NOT NULL | Product name |
| `description` | TEXT | NULL | Product description |
| `category_id` | UUID | NOT NULL, FK → categories.id | Product category |
| `supplier_id` | UUID | NOT NULL, FK → suppliers.id | Product supplier |
| `sku` | VARCHAR(100) | NOT NULL, UNIQUE | Stock Keeping Unit |
| `unit_price` | NUMERIC(12,2) | NOT NULL | Selling price |
| `cost_price` | NUMERIC(12,2) | NOT NULL | Product cost |
| `is_active` | BOOLEAN | NOT NULL, DEFAULT TRUE | Product status |
| `created_at` | TIMESTAMP | NOT NULL | Creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |

### Design Decisions

- `NUMERIC(12,2)` is used for financial values.
- SKU is unique.
- Products are normally deactivated rather than deleted.
- Product cost and selling price allow profitability analysis.
- Category and supplier are maintained through foreign keys.

---

# 7. Sales

## 7.1 orders

**Purpose:** Represents a customer's sales order.

### Relationship

```text
customers 1 ─── N orders
```

```text
orders 1 ─── N order_items
```

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Order identifier |
| `order_number` | VARCHAR(30) | NOT NULL, UNIQUE | Human-readable order number |
| `customer_id` | UUID | NOT NULL, FK → customers.id | Customer placing the order |
| `order_status` | VARCHAR(30) | NOT NULL | Current order status |
| `order_date` | TIMESTAMP | NOT NULL | Order creation time |
| `shipping_address` | TEXT | NULL | Snapshot of shipping address |
| `billing_address` | TEXT | NULL | Snapshot of billing address |
| `subtotal` | NUMERIC(12,2) | NOT NULL | Total before discounts/tax |
| `discount_amount` | NUMERIC(12,2) | NOT NULL, DEFAULT 0 | Discount amount |
| `tax_amount` | NUMERIC(12,2) | NOT NULL, DEFAULT 0 | Tax amount |
| `total_amount` | NUMERIC(12,2) | NOT NULL | Final order amount |
| `created_at` | TIMESTAMP | NOT NULL | Creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |

### Initial Order Statuses

- `PENDING`
- `CONFIRMED`
- `PROCESSING`
- `SHIPPED`
- `DELIVERED`
- `CANCELLED`

### Design Decision

Shipping and billing addresses are stored as snapshots so that historical orders preserve the address used when the order was created.

---

## 7.2 order_items

**Purpose:** Represents individual products within an order.

### Relationship

```text
orders 1 ─── N order_items
products 1 ─── N order_items
```

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Order item identifier |
| `order_id` | UUID | NOT NULL, FK → orders.id | Parent order |
| `product_id` | UUID | NOT NULL, FK → products.id | Purchased product |
| `quantity` | INTEGER | NOT NULL | Quantity purchased |
| `unit_price` | NUMERIC(12,2) | NOT NULL | Product price at purchase time |
| `discount_amount` | NUMERIC(12,2) | NOT NULL, DEFAULT 0 | Discount for this item |
| `line_total` | NUMERIC(12,2) | NOT NULL | Final line amount |
| `created_at` | TIMESTAMP | NOT NULL | Creation timestamp |

### Important Design Decision

`unit_price` is stored in `order_items` even though `products` already contains a price.

Example:

```text
Product current price = $800

Order created:
unit_price = $750
```

If the product price later changes to `$900`, the historical order must still show `$750`.

Therefore, the order item stores the **price at the time of purchase**.

---

## 7.3 payments

**Purpose:** Represents payments associated with customer orders.

### Relationship

```text
orders 1 ─── N payments
```

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Payment identifier |
| `order_id` | UUID | NOT NULL, FK → orders.id | Related order |
| `payment_reference` | VARCHAR(100) | NOT NULL, UNIQUE | External/internal payment reference |
| `payment_method` | VARCHAR(30) | NOT NULL | Payment method |
| `payment_status` | VARCHAR(30) | NOT NULL | Payment status |
| `amount` | NUMERIC(12,2) | NOT NULL | Payment amount |
| `transaction_date` | TIMESTAMP | NOT NULL | Payment time |
| `created_at` | TIMESTAMP | NOT NULL | Creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |

### Payment Methods

- `CASH`
- `CARD`
- `BANK_TRANSFER`
- `ONLINE`
- `OTHER`

### Payment Statuses

- `PENDING`
- `COMPLETED`
- `FAILED`
- `REFUNDED`
- `CANCELLED`

Multiple payment records allow partial payments, refunds, and payment retries.

---

# 8. Inventory

## 8.1 inventory

**Purpose:** Represents the current stock state of products.

### Relationship

```text
products 1 ─── N inventory
```

The design allows inventory to support multiple locations or warehouses in the future.

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Inventory record identifier |
| `product_id` | UUID | NOT NULL, FK → products.id | Product |
| `location_code` | VARCHAR(50) | NOT NULL | Warehouse/store location |
| `quantity_on_hand` | INTEGER | NOT NULL, DEFAULT 0 | Current physical stock |
| `quantity_reserved` | INTEGER | NOT NULL, DEFAULT 0 | Stock reserved for orders |
| `reorder_level` | INTEGER | NOT NULL, DEFAULT 0 | Minimum stock threshold |
| `updated_at` | TIMESTAMP | NOT NULL | Last inventory update |

### Constraints

```text
quantity_on_hand >= 0
quantity_reserved >= 0
reorder_level >= 0
quantity_reserved <= quantity_on_hand
```

A unique constraint should exist on:

```text
(product_id, location_code)
```

This prevents duplicate inventory records for the same product at the same location.

---

## 8.2 inventory_transactions

**Purpose:** Records changes to inventory.

### Relationship

```text
products 1 ─── N inventory_transactions
```

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Transaction identifier |
| `product_id` | UUID | NOT NULL, FK → products.id | Product affected |
| `transaction_type` | VARCHAR(30) | NOT NULL | Type of stock movement |
| `quantity` | INTEGER | NOT NULL | Quantity changed |
| `reference_type` | VARCHAR(50) | NULL | Source transaction type |
| `reference_id` | UUID | NULL | Related transaction identifier |
| `notes` | TEXT | NULL | Additional information |
| `created_by` | UUID | NULL, FK → users.id | User who created the transaction |
| `created_at` | TIMESTAMP | NOT NULL | Transaction timestamp |

### Transaction Types

- `PURCHASE`
- `SALE`
- `RETURN`
- `ADJUSTMENT`
- `DAMAGE`
- `TRANSFER`

Inventory transactions provide an auditable history of stock movements.

---

# 9. Organization

## 9.1 departments

**Purpose:** Represents an organizational department.

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Department identifier |
| `name` | VARCHAR(100) | NOT NULL, UNIQUE | Department name |
| `description` | VARCHAR(255) | NULL | Department description |
| `is_active` | BOOLEAN | NOT NULL, DEFAULT TRUE | Department status |
| `created_at` | TIMESTAMP | NOT NULL | Creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |

### Example Departments

- Sales
- Finance
- Operations
- Marketing
- IT
- Management

---

## 9.2 employees

**Purpose:** Represents an employee working for the organization.

### Relationship

```text
departments 1 ─── N employees
```

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Employee identifier |
| `employee_code` | VARCHAR(30) | NOT NULL, UNIQUE | Business employee identifier |
| `user_id` | UUID | NULL, UNIQUE, FK → users.id | Optional linked system user |
| `department_id` | UUID | NOT NULL, FK → departments.id | Employee department |
| `first_name` | VARCHAR(100) | NOT NULL | Employee first name |
| `last_name` | VARCHAR(100) | NOT NULL | Employee last name |
| `email` | VARCHAR(255) | NOT NULL, UNIQUE | Employee email |
| `phone` | VARCHAR(30) | NULL | Employee phone |
| `job_title` | VARCHAR(100) | NULL | Employee job title |
| `hire_date` | DATE | NOT NULL | Employment start date |
| `is_active` | BOOLEAN | NOT NULL, DEFAULT TRUE | Employment status |
| `created_at` | TIMESTAMP | NOT NULL | Creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |

### Design Decision

`user_id` is optional because not every employee necessarily needs an application account.

If an employee needs system access, the employee can be linked to a `users` record.

---

## 9.3 sales_targets

**Purpose:** Stores sales targets assigned to employees or organizational units.

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Target identifier |
| `employee_id` | UUID | NULL, FK → employees.id | Employee responsible for target |
| `department_id` | UUID | NULL, FK → departments.id | Department responsible for target |
| `target_period` | DATE | NOT NULL | Target period |
| `target_amount` | NUMERIC(14,2) | NOT NULL | Sales target amount |
| `created_at` | TIMESTAMP | NOT NULL | Creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |

### Design Rule

At least one of the following should be provided:

```text
employee_id
department_id
```

A target can therefore belong to an individual employee or a department.

---

# 10. Auditing

## 10.1 audit_logs

**Purpose:** Records important actions performed within the application.

Audit logging supports:

- Security investigations
- Compliance
- User activity tracking
- Troubleshooting
- Change history

### Columns

| Column | Data Type | Constraints | Purpose |
|---|---|---|---|
| `id` | UUID | PRIMARY KEY, NOT NULL | Audit record identifier |
| `user_id` | UUID | NULL, FK → users.id | User who performed the action |
| `action` | VARCHAR(100) | NOT NULL | Action performed |
| `resource_type` | VARCHAR(100) | NOT NULL | Type of affected resource |
| `resource_id` | UUID | NULL | Identifier of affected resource |
| `old_values` | JSONB | NULL | Previous values |
| `new_values` | JSONB | NULL | New values |
| `ip_address` | VARCHAR(45) | NULL | Source IP address |
| `user_agent` | TEXT | NULL | Client information |
| `created_at` | TIMESTAMP | NOT NULL | Audit timestamp |

### Example Actions

```text
USER_LOGIN
USER_LOGOUT
CREATE_CUSTOMER
UPDATE_CUSTOMER
DELETE_CUSTOMER
CREATE_ORDER
UPDATE_ORDER
UPDATE_INVENTORY
CHANGE_ROLE
```

### Design Decisions

Audit logs should generally be append-only.

Existing audit records should not be modified during normal application operation.

---

# 11. Complete Relationship Model

The main database relationships are:

```text
users
  │
  ├── user_roles ─── roles
  │                    │
  │                    └── role_permissions ─── permissions
  │
  ├── employees
  │
  ├── inventory_transactions
  │
  └── audit_logs


customers
  │
  ├── customer_addresses
  │
  └── orders
        │
        ├── order_items ─── products
        │                       │
        │                       ├── categories
        │                       │
        │                       ├── suppliers
        │                       │
        │                       └── inventory
        │
        └── payments


departments
  │
  ├── employees
  │
  └── sales_targets


products
  │
  ├── order_items
  ├── inventory
  └── inventory_transactions
```

---

# 12. Cardinality Summary

| Relationship | Cardinality |
|---|---|
| users → user_roles | 1:N |
| roles → user_roles | 1:N |
| roles → role_permissions | 1:N |
| permissions → role_permissions | 1:N |
| customers → customer_addresses | 1:N |
| customers → orders | 1:N |
| categories → products | 1:N |
| suppliers → products | 1:N |
| orders → order_items | 1:N |
| products → order_items | 1:N |
| orders → payments | 1:N |
| products → inventory | 1:N |
| products → inventory_transactions | 1:N |
| departments → employees | 1:N |
| departments → sales_targets | 1:N |
| employees → sales_targets | 1:N |
| users → employees | 1:0..1 |
| users → audit_logs | 1:N |

---

# 13. Primary Keys

All main entities use UUID primary keys:

```text
users.id
roles.id
permissions.id
customers.id
customer_addresses.id
categories.id
suppliers.id
products.id
orders.id
order_items.id
payments.id
inventory.id
inventory_transactions.id
departments.id
employees.id
sales_targets.id
audit_logs.id
```

Junction tables use composite primary keys:

```text
user_roles
PRIMARY KEY (user_id, role_id)

role_permissions
PRIMARY KEY (role_id, permission_id)
```

---

# 14. Foreign Keys

The major foreign-key relationships are:

```text
user_roles.user_id
    → users.id

user_roles.role_id
    → roles.id

role_permissions.role_id
    → roles.id

role_permissions.permission_id
    → permissions.id

customer_addresses.customer_id
    → customers.id

products.category_id
    → categories.id

products.supplier_id
    → suppliers.id

orders.customer_id
    → customers.id

order_items.order_id
    → orders.id

order_items.product_id
    → products.id

payments.order_id
    → orders.id

inventory.product_id
    → products.id

inventory_transactions.product_id
    → products.id

inventory_transactions.created_by
    → users.id

employees.user_id
    → users.id

employees.department_id
    → departments.id

sales_targets.employee_id
    → employees.id

sales_targets.department_id
    → departments.id

audit_logs.user_id
    → users.id
```

---

# 15. Important Constraints

The database should enforce important business rules wherever practical.

## Required values

Required business fields should use:

```text
NOT NULL
```

## Unique values

The following should be unique:

```text
users.email
roles.name
permissions.name
customers.customer_code
categories.name
suppliers.supplier_code
products.product_code
products.sku
orders.order_number
payments.payment_reference
employees.employee_code
employees.email
```

## Financial values

Financial columns should use:

```text
NUMERIC(12,2)
```

or:

```text
NUMERIC(14,2)
```

for larger sales targets.

## Quantity constraints

Inventory quantities should not become negative unless a deliberate business rule allows it.

---

# 16. Indexing Strategy

Indexes will be created for frequently searched and joined columns.

Initial indexes should include:

```text
users.email

customers.customer_code
customers.email

products.product_code
products.sku
products.category_id
products.supplier_id

orders.order_number
orders.customer_id
orders.order_date
orders.order_status

order_items.order_id
order_items.product_id

payments.order_id
payments.payment_reference

inventory.product_id
inventory.location_code

inventory_transactions.product_id
inventory_transactions.created_at

employees.employee_code
employees.department_id

sales_targets.employee_id
sales_targets.department_id
sales_targets.target_period

audit_logs.user_id
audit_logs.resource_type
audit_logs.resource_id
audit_logs.created_at
```

Indexes should be added based on actual query patterns and production performance rather than indexing every column.

---

# 17. Normalization

The database will generally follow **Third Normal Form (3NF)**.

### First Normal Form

Each field should contain a single logical value.

Example:

```text
Incorrect:
phone_numbers = "9800000000,9811111111"
```

Instead, separate phone-related records or values where appropriate.

### Second Normal Form

Non-key attributes should depend on the complete primary key.

This is especially important for junction tables such as:

```text
user_roles
role_permissions
```

### Third Normal Form

Non-key attributes should depend on the key and not on another non-key attribute.

For example, department information is not duplicated in every employee record beyond the department foreign key.

---

# 18. Historical Data Strategy

Historical business data is important for analytics.

The system should avoid deleting records that are referenced by:

- Orders
- Payments
- Inventory transactions
- Audit logs
- Analytics

Instead, entities such as customers, products, suppliers, employees, and departments generally use:

```text
is_active = FALSE
```

when they are no longer active.

This preserves historical information.

---

# 19. Financial Data Strategy

Financial values will use:

```text
NUMERIC(12,2)
```

or an appropriate larger precision where required.

Examples:

```text
unit_price
cost_price
subtotal
discount_amount
tax_amount
total_amount
payment.amount
sales_targets.target_amount
```

Floating-point types such as `FLOAT` should not be used for financial amounts because of potential precision problems.

---

# 20. Timestamp Strategy

The initial database design uses:

```text
TIMESTAMP
```

for record lifecycle and transaction timestamps.

Important timestamp fields include:

```text
created_at
updated_at
order_date
transaction_date
```

During implementation, the application will consistently generate and update these values.

For a distributed cloud deployment, timezone handling should be standardized, preferably using UTC.

---

# 21. Soft Deactivation Strategy

The following entities use `is_active`:

```text
users
roles
permissions
customers
categories
suppliers
products
departments
employees
```

This allows the system to preserve historical records while preventing inactive entities from being used in new business operations.

---

# 22. Data Integrity Strategy

Data integrity will be maintained through:

- Primary keys
- Foreign keys
- Unique constraints
- NOT NULL constraints
- CHECK constraints
- Composite keys
- Application-level validation
- Database transactions

The application will use Pydantic validation before database operations, while PostgreSQL will provide the final database-level integrity layer.

---

# 23. Transaction Strategy

Operations involving multiple related records should use database transactions.

Example order creation:

```text
BEGIN TRANSACTION

Create order
    ↓
Create order items
    ↓
Update inventory
    ↓
Create payment record if applicable
    ↓
Create audit record

COMMIT
```

If one critical operation fails:

```text
ROLLBACK
```

This prevents partially completed business transactions.

---

# 24. Order and Inventory Consistency

When an order is successfully processed, inventory must be updated consistently.

Example:

```text
Product stock = 100

Customer purchases = 3

New stock = 97
```

The inventory update and related order operations should occur within an appropriate database transaction.

Inventory transactions provide a historical record of the stock change.

---

# 25. Audit Strategy

Important security and business operations should generate audit records.

Examples:

```text
Login
Logout
Role assignment
Permission changes
Customer creation
Customer update
Order creation
Order cancellation
Inventory adjustment
Payment changes
```

Audit logs should provide enough information to determine:

- Who performed the action
- What action occurred
- Which resource was affected
- When it occurred
- What changed
- Where the request originated

---

# 26. Final Entity List

The final initial database contains 18 entities/tables:

### Identity & Security

1. `users`
2. `roles`
3. `permissions`
4. `user_roles`
5. `role_permissions`

### Customers

6. `customers`
7. `customer_addresses`

### Products

8. `categories`
9. `suppliers`
10. `products`

### Sales

11. `orders`
12. `order_items`
13. `payments`

### Inventory

14. `inventory`
15. `inventory_transactions`

### Organization

16. `departments`
17. `employees`
18. `sales_targets`

### Auditing

19. `audit_logs`

**Note:** The design contains **19 tables**, including the audit table.

---

# 27. Database Design Status

| Entity | Status |
|---|---|
| `users` | Designed |
| `roles` | Designed |
| `permissions` | Designed |
| `user_roles` | Designed |
| `role_permissions` | Designed |
| `customers` | Designed |
| `customer_addresses` | Designed |
| `categories` | Designed |
| `suppliers` | Designed |
| `products` | Designed |
| `orders` | Designed |
| `order_items` | Designed |
| `payments` | Designed |
| `inventory` | Designed |
| `inventory_transactions` | Designed |
| `departments` | Designed |
| `employees` | Designed |
| `sales_targets` | Designed |
| `audit_logs` | Designed |

---

# 28. Next Implementation Phase

After completing the conceptual database design, implementation will proceed in the following order:

```text
Database Design
      ↓
PostgreSQL Setup
      ↓
SQLAlchemy Models
      ↓
Alembic Configuration
      ↓
Initial Migration
      ↓
Database Creation
      ↓
Constraints & Indexes
      ↓
Seed Roles & Permissions
      ↓
Database Testing
```

The database design should be reviewed and refined during implementation when real query patterns and application requirements become clearer.

---

# 29. Implementation Notes (Day 11)

The schema is implemented as SQLAlchemy models in `backend/app/models/` and
created by Alembic migrations in `backend/alembic/versions/`. All 19 tables,
their primary keys (UUID, `gen_random_uuid()`), foreign keys, unique and check
constraints and indexes follow this design, with the deviations below.

| Area | Design | Implementation | Reason |
|---|---|---|---|
| `products.category_id`, `products.supplier_id` | Required | Nullable | The existing Product API accepts products without a category or supplier; requiring them would break existing clients. |
| `products.sku` | Required, unique | Optional, unique | The existing API has no SKU field; it is accepted when supplied. Several products may have no SKU. |
| Product stock | — | Stored in `inventory` at location `MAIN` | The API's `quantity_on_hand` is read from and written to the product's `MAIN` inventory row instead of a column on `products`. |
| `orders.notes` | — | Added (TEXT, nullable) | The existing Order API accepts and returns notes. |
| `order_items.position` | — | Added (INTEGER) | Keeps order lines in the order they were submitted. |
| Order numbers | — | `order_number_seq` → `ORD-00001` | Numbers stay unique under concurrent requests. |
| API identifiers | Integer IDs in the old in-memory API | UUID strings | Follows this design's UUID primary keys. Clients must treat IDs as strings. |
| References in request bodies | — | Unknown customer, product, category or supplier → 404 | Consistent with the existing "not found" responses. |
| Deleting referenced rows | — | `ON DELETE RESTRICT` → HTTP 409 | Customers with orders and products on orders cannot be deleted. |
| Money | NUMERIC(12,2) | Decimal arithmetic, rounded half up to cents | JSON responses keep returning numbers. |
| First administrator | — | Assigned with `python -m app.cli assign-role` | Registration never grants roles, so no one can become ADMIN through the API. |

Setup and operating instructions: [database-setup.md](database-setup.md).
