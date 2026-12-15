# NexaSales Enterprise Sales Intelligence Platform
## Development Log

This document records the work completed during the development of the NexaSales Enterprise Sales Intelligence Platform.

---

# Day 1 — Project Initialization & Architecture

**Date:** December 1, 2026

**Phase:** Architecture & Requirements

**Status:** Completed

---

## 1. Objective

The objective of Day 1 was to establish the foundation of the NexaSales Enterprise Sales Intelligence Platform before beginning application development.

The focus was on:

- Project initialization
- Repository setup
- Project structure
- Requirements definition
- Initial system architecture
- Git configuration
- Initial documentation
- First GitHub commit

No application code was developed on Day 1.

---

## 2. Project Repository

A GitHub repository was created for the project:

`enterprise-sales-intelligence-platform`

The local project was connected to the GitHub repository and the `main` branch was configured to track `origin/main`.

---

## 3. Initial Project Structure

The following project structure was created:

```text
enterprise-sales-intelligence-platform/
├── backend/
├── frontend/
├── database/
├── data-engineering/
├── analytics/
├── infrastructure/
├── tests/
├── docs/
│   ├── architecture.md
│   └── requirements.md
├── .gitignore
└── README.md
```

The directories represent the major components of the future platform.

---

## 4. Requirements Documentation

A requirements document was created:

```text
docs/requirements.md
```

The document defines:

- Project objectives
- Business requirements
- User roles
- Authentication requirements
- Authorization requirements
- Customer management
- Product management
- Sales management
- Payment management
- Inventory management
- Employee management
- Audit logging
- Data engineering
- Analytics
- Machine learning
- Power BI
- Cloud infrastructure
- Security
- Testing
- DevOps
- Monitoring
- Technology stack

---

## 5. Architecture Documentation

An initial architecture document was created:

```text
docs/architecture.md
```

The initial architecture identifies the major system layers:

```text
Users
   ↓
React / Next.js
   ↓
FastAPI
   ├── PostgreSQL
   └── Python Data Processing
          ↓
      Analytics / ML
          ↓
       Power BI
```

The architecture was intentionally kept simple at this stage.

Cloud infrastructure such as Azure services will be introduced progressively during later development phases.

---

## 6. README Documentation

The root-level `README.md` was created to document:

- Project purpose
- Technology stack
- Project structure
- Development roadmap
- Development philosophy
- Documentation references
- Current project status

---

## 7. Git Configuration

A `.gitignore` file was created to prevent unnecessary or sensitive files from being committed.

The `.gitignore` includes rules for:

- Python cache files
- Virtual environments
- Environment variables
- IDE files
- Node modules
- Build files
- Logs
- Local databases
- Temporary files
- Data files
- Certificates and keys

This establishes a basic security-conscious Git workflow from the beginning.

---

## 8. Git Workflow

The initial project files were staged and committed.

Initial commit:

```text
chore: initialize project architecture
```

The commit was successfully pushed to GitHub.

The local `main` branch is configured to track:

```text
origin/main
```

---

## 9. Key Decisions Made

### Decision 1 — Incremental Development

The project will be developed in phases rather than attempting to build the entire platform simultaneously.

### Decision 2 — Modular Architecture

The application will separate:

- Frontend
- Backend
- Database
- Data Engineering
- Analytics
- Infrastructure
- Testing

### Decision 3 — PostgreSQL

PostgreSQL was selected as the primary transactional database.

### Decision 4 — FastAPI

FastAPI was selected as the Python backend framework.

### Decision 5 — React / Next.js

React / Next.js was selected for the frontend.

### Decision 6 — Azure

Microsoft Azure was selected as the target cloud platform.

### Decision 7 — Power BI

Power BI was selected as the primary business intelligence platform.

### Decision 8 — Production-Oriented Development

The project will incorporate:

- Authentication
- RBAC
- Security
- Testing
- Docker
- CI/CD
- Monitoring
- Cloud deployment
- Data engineering
- Analytics
- Machine learning

---

## 10. Technologies Identified

| Area | Technology |
|---|---|
| Frontend | React / Next.js |
| Backend | Python / FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| Data Processing | Pandas / NumPy |
| BI | Power BI |
| Cloud | Microsoft Azure |
| Containers | Docker |
| CI/CD | GitHub Actions |
| Testing | Pytest |
| Monitoring | Azure Application Insights |

---

## 11. What Was Learned

During Day 1, the following concepts were established:

- How to initialize a project repository
- How local Git repositories connect to GitHub
- How branches track remote branches
- Why `.gitignore` is important
- Why project architecture should be planned before implementation
- Why requirements should be documented before coding
- How a large full-stack platform can be divided into manageable components
- Why cloud infrastructure should be introduced incrementally
- Why production-oriented systems require security, testing, monitoring, and DevOps from the overall design stage

---

## 12. Challenges / Issues

No major technical issues were encountered during Day 1.

The initial Git repository and project structure were successfully created and pushed to GitHub.

---

## 13. Day 1 Deliverables

The following deliverables were completed:

- [x] GitHub repository
- [x] Local Git repository
- [x] Initial project structure
- [x] `.gitignore`
- [x] `README.md`
- [x] `requirements.md`
- [x] `architecture.md`
- [x] Initial Git commit
- [x] GitHub push
- [x] Remote branch tracking

---

## 14. Next Steps — Day 2

Day 2 will focus on **Database Engineering**.

Planned activities:

- Identify database entities
- Define entity attributes
- Define primary keys
- Define foreign keys
- Define relationships
- Determine cardinality
- Apply normalization principles
- Identify constraints
- Identify indexes
- Design the transactional database schema
- Prepare the initial PostgreSQL implementation

No FastAPI implementation will begin until the database design is sufficiently defined.

---

## Day 1 Status

**COMPLETED**

The project foundation has been successfully established.

# Day 2 — Database Engineering

**Date:** 2026-12-02  
**Project:** Cloud-Based Enterprise Sales Intelligence Platform  
**Company:** NexaSales  
**Phase:** Database Engineering

---

## 1. Objective

The objective of Day 2 was to design the complete relational database architecture for the NexaSales Enterprise Sales Intelligence Platform.

The focus was on understanding the business requirements and converting them into a normalized PostgreSQL database design with:

- Entities
- Attributes
- Primary keys
- Foreign keys
- Relationships
- Constraints
- Indexing strategy
- Normalization
- Data integrity
- Historical data handling
- RBAC/security structure
- Auditability

No backend API, frontend, cloud deployment, Docker, Power BI, or machine learning implementation was started on Day 2.

---

## 2. Work Completed

### 2.1 Identified Database Entities

The complete database model was defined with **19 tables**.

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

---

## 3. Identity and Security Design

A production-style Role-Based Access Control (RBAC) model was designed.

The relationship is:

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

The four initial application roles are:

- ADMIN
- MANAGER
- SALES
- ANALYST

Users are not directly assigned permissions.

Instead:

- A user receives one or more roles.
- A role receives one or more permissions.
- The user inherits the permissions through the assigned roles.

This provides a flexible and scalable authorization structure.

---

## 4. User Management

The `users` table was designed to store application users.

Important design decisions:

- UUID is used as the technical primary key.
- Email is unique and acts as the login identifier.
- Passwords are never stored directly.
- Only password hashes are stored.
- Users can be deactivated using `is_active`.
- Roles are handled separately through `user_roles`.

---

## 5. Role Management

The `roles` table stores application roles.

Initial roles:

```text
ADMIN
MANAGER
SALES
ANALYST
```

Roles have:

- Unique names
- Descriptions
- Active/inactive status
- Creation timestamp
- Update timestamp

Permissions are intentionally separated from roles through the `role_permissions` table.

---

## 6. Permission Management

The `permissions` table represents individual system capabilities.

The permission naming convention is:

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

inventory:update
```

This allows permissions to be managed independently from roles.

---

## 7. Many-to-Many Relationships

Two important junction tables were identified.

### `user_roles`

Connects:

```text
users ↔ roles
```

A user can have multiple roles, and a role can belong to multiple users.

A composite primary key is used:

```text
(user_id, role_id)
```

### `role_permissions`

Connects:

```text
roles ↔ permissions
```

A role can have multiple permissions, and a permission can be assigned to multiple roles.

A composite primary key is used:

```text
(role_id, permission_id)
```

No unnecessary surrogate IDs are required for these pure junction tables.

---

## 8. Customer Database Design

Two tables were created for customer management:

```text
customers
customer_addresses
```

### `customers`

Stores customer identity and business information.

Important design decisions:

- UUID technical identifier
- Human-readable `customer_code`
- Support for individual and business customers
- Optional company name
- Customer contact information
- Active/inactive status
- Separate address management

### `customer_addresses`

Stores multiple addresses for each customer.

A customer can have:

```text
HOME
OFFICE
BILLING
SHIPPING
OTHER
```

The address is separated from the customer table to avoid repeating address information.

Relationship:

```text
customers 1 ───── N customer_addresses
```

---

## 9. Product and Catalog Design

The product domain was designed with three main entities:

```text
categories
suppliers
products
```

### `categories`

Stores product categories.

### `suppliers`

Stores supplier information.

### `products`

Stores product information including:

- Product code
- SKU
- Product name
- Description
- Category
- Supplier
- Unit price
- Cost price
- Active status

Relationships:

```text
categories 1 ───── N products

suppliers 1 ───── N products
```

This avoids duplicating category and supplier information in every product record.

---

## 10. Sales Database Design

The sales system contains:

```text
orders
order_items
payments
```

### `orders`

Represents a customer order.

It stores:

- Order number
- Customer
- Order date
- Order status
- Shipping address snapshot
- Billing address snapshot
- Subtotal
- Discount
- Tax
- Total amount

The shipping and billing address stored with an order are treated as historical snapshots.

This is intentional because a customer may change their address after placing an order.

---

## 11. Order Items

The `order_items` table represents the products contained within an order.

Relationship:

```text
orders 1 ───── N order_items
```

Important fields include:

- Order
- Product
- Quantity
- Unit price
- Discount
- Line total

The unit price is stored on the order item rather than relying only on the current product price.

This preserves the historical price used when the order was created.

---

## 12. Payment Design

The `payments` table stores payment transactions related to orders.

Relationship:

```text
orders 1 ───── N payments
```

Multiple payment records are allowed because an order may have:

- One payment
- Multiple partial payments
- Different payment attempts
- Refund or payment-related history

Payment status and payment method are stored separately from the order itself.

---

## 13. Inventory Design

Inventory was divided into:

```text
inventory
inventory_transactions
```

### `inventory`

Represents the current inventory state of a product at a location.

It stores values such as:

- Product
- Location
- Quantity on hand
- Quantity reserved
- Reorder level

A unique combination of:

```text
(product_id, location_code)
```

identifies inventory for a product at a specific location.

---

## 14. Inventory Transaction Ledger

The `inventory_transactions` table records inventory movements.

Examples include:

```text
PURCHASE
SALE
RETURN
ADJUSTMENT
TRANSFER
```

Each transaction records:

- Product
- Location
- Transaction type
- Quantity
- Reference information
- Notes
- User who created the transaction
- Creation timestamp

Inventory transactions are treated as an important historical ledger.

The transaction quantity is stored as a positive quantity, while the transaction type determines whether inventory increases or decreases.

---

## 15. Organization Design

The organization structure contains:

```text
departments
employees
sales_targets
```

### `departments`

Stores organizational departments.

### `employees`

Stores employee information and can optionally be linked to an application user.

Relationship:

```text
departments 1 ───── N employees
```

### `sales_targets`

Stores sales targets assigned either to:

- An employee
- A department

The design ensures that a target belongs to exactly one target owner.

This supports future sales-performance analytics.

---

## 16. Audit Logging

The `audit_logs` table was designed to provide application-level auditing.

The audit system can record:

- User
- Action
- Resource type
- Resource ID
- Previous values
- New values
- IP address
- User agent
- Timestamp

JSON/JSONB-style storage for old and new values allows flexible auditing without creating separate audit tables for every business entity.

Audit logs should be treated as historical records and should not normally be modified after creation.

---

## 17. Primary Key Strategy

UUIDs were selected as the primary key strategy for the major entities.

Reasons:

- Globally unique identifiers
- Suitable for distributed/cloud systems
- Avoid predictable sequential IDs
- Useful for future integrations
- Good fit for enterprise applications

Junction tables use composite primary keys where appropriate.

Example:

```text
user_roles
PRIMARY KEY (user_id, role_id)
```

and:

```text
role_permissions
PRIMARY KEY (role_id, permission_id)
```

---

## 18. Foreign Key Strategy

Foreign keys are used to maintain relationships between entities.

Examples:

```text
customer_addresses.customer_id
    → customers.id

orders.customer_id
    → customers.id

order_items.order_id
    → orders.id

order_items.product_id
    → products.id

products.category_id
    → categories.id

products.supplier_id
    → suppliers.id
```

Foreign keys are an important part of maintaining database integrity.

---

## 19. Constraint Strategy

The database design includes constraints for:

- Primary keys
- Foreign keys
- Unique business identifiers
- Required fields
- Non-negative monetary values
- Valid quantities
- Valid relationships
- Active/inactive states

Examples:

```text
email must be unique
customer_code must be unique
product SKU must be unique
order_number must be unique
payment_reference must be unique
```

Financial values should not be allowed to become negative unless explicitly required by a future business rule.

---

## 20. Indexing Strategy

Indexes will be added to frequently queried columns.

Potential indexed fields include:

```text
users.email

customers.customer_code
customers.email

products.product_code
products.sku

orders.order_number
orders.customer_id
orders.order_date

order_items.order_id
order_items.product_id

payments.order_id

inventory.product_id
inventory.location_code

inventory_transactions.product_id
inventory_transactions.created_at

employees.employee_code
employees.department_id
```

Indexes will be implemented during the PostgreSQL implementation phase.

Indexes should be created based on expected query patterns rather than indexing every column.

---

## 21. Normalization

The database design follows relational normalization principles, primarily targeting **Third Normal Form (3NF)**.

The design avoids unnecessary duplication by separating:

- Customers from addresses
- Products from categories
- Products from suppliers
- Orders from order items
- Roles from permissions
- Users from roles
- Employees from departments
- Current inventory from inventory transactions

Some intentional historical snapshots are maintained where required.

Examples:

```text
orders.shipping_address
orders.billing_address
order_items.unit_price
```

These are intentional because historical transaction data must remain accurate even if the underlying customer or product information changes later.

---

## 22. Historical Data Strategy

Historical business information should not be destroyed simply because the current information changes.

Examples:

- Customer addresses may change.
- Product prices may change.
- Product information may change.
- Employee status may change.
- User accounts may be deactivated.

Therefore, the design uses:

- Historical transaction records
- Address snapshots
- Order-item price snapshots
- Active/inactive flags
- Audit logs
- Inventory transaction history

---

## 23. Timestamp Strategy

The production database will use UTC timestamps.

PostgreSQL `TIMESTAMPTZ` is preferred for timestamp fields.

Common fields include:

```text
created_at
updated_at
```

Some immutable transaction tables may only require:

```text
created_at
```

For example, an inventory transaction should generally behave like an append-only historical record.

---

## 24. Soft Deactivation Strategy

Important business entities should generally not be physically deleted when historical records depend on them.

Instead, entities such as:

```text
users
roles
products
customers
suppliers
employees
departments
```

can use:

```text
is_active
```

This allows the platform to preserve historical information while preventing inactive records from being used for new operations.

---

## 25. Inventory Integrity

Inventory must maintain consistency between:

```text
inventory
```

and:

```text
inventory_transactions
```

The current inventory quantity represents the current state.

The transaction table represents the historical movements that produced that state.

Important rules include:

```text
quantity_on_hand >= 0
quantity_reserved >= 0
quantity_reserved <= quantity_on_hand
transaction quantity > 0
```

The exact inventory update logic will be implemented later in the backend service layer and database transaction logic.

---

## 26. Order and Payment Integrity

Orders, order items, and payments must be handled using database transactions.

For example, creating an order may involve:

```text
1. Create order
2. Create order items
3. Validate inventory
4. Reserve/reduce inventory
5. Record payment
6. Commit transaction
```

If an important step fails, the transaction should roll back where appropriate.

This prevents partially completed business operations.

---

## 27. Audit Strategy

Important security and business operations should eventually generate audit records.

Examples:

```text
USER_LOGIN
USER_CREATED
USER_DEACTIVATED

CUSTOMER_CREATED
CUSTOMER_UPDATED

ORDER_CREATED
ORDER_UPDATED
ORDER_CANCELLED

PAYMENT_CREATED

INVENTORY_ADJUSTED

PRODUCT_CREATED
PRODUCT_UPDATED
```

The exact event naming convention will be finalized during backend implementation.

---

## 28. Entity Relationship Model

The high-level relationship model is:

```text
Users
  │
  └── User Roles ── Roles ── Role Permissions ── Permissions

Customers
  │
  ├── Customer Addresses
  │
  └── Orders
        │
        ├── Order Items ── Products
        │                    │
        │                    ├── Categories
        │                    └── Suppliers
        │
        └── Payments

Products
  │
  ├── Inventory
  │
  └── Inventory Transactions

Departments
  │
  └── Employees
        │
        └── Sales Targets

Departments
  └── Sales Targets

Users
  ├── Employees
  └── Audit Logs
```

---

## 29. Complete Relationship Summary

| Parent | Child | Relationship |
|---|---|---|
| users | user_roles | 1:N |
| roles | user_roles | 1:N |
| roles | role_permissions | 1:N |
| permissions | role_permissions | 1:N |
| customers | customer_addresses | 1:N |
| customers | orders | 1:N |
| categories | products | 1:N |
| suppliers | products | 1:N |
| orders | order_items | 1:N |
| products | order_items | 1:N |
| orders | payments | 1:N |
| products | inventory | 1:N |
| products | inventory_transactions | 1:N |
| departments | employees | 1:N |
| employees | sales_targets | 1:N |
| departments | sales_targets | 1:N |
| users | employees | 1:0..1 |
| users | audit_logs | 1:N |

---

## 30. Database Design Principles

The following principles were established:

1. Use UUIDs for technical identifiers.
2. Use foreign keys to maintain referential integrity.
3. Use unique constraints for business identifiers.
4. Avoid storing passwords in plain text.
5. Separate authentication from authorization.
6. Use RBAC instead of hard-coded role checks.
7. Normalize transactional data.
8. Preserve historical business information.
9. Use audit logs for important actions.
10. Use soft deactivation where historical records must be preserved.
11. Use database transactions for multi-step business operations.
12. Keep inventory movements as historical transactions.
13. Store financial values using PostgreSQL numeric/decimal types rather than floating-point types.
14. Use UTC timestamps.
15. Add indexes based on query patterns.
16. Keep business rules enforceable at the appropriate database or application layer.

---

## 31. Technologies Planned for Database Implementation

The database implementation will use:

- PostgreSQL
- SQLAlchemy
- Alembic
- Python
- FastAPI integration
- Docker later in the project
- Azure Database for PostgreSQL during cloud deployment

---

## 32. Documentation Created

The following database documentation was prepared:

```text
docs/database-design.md
```

This document contains the complete logical database design for the NexaSales platform.

---

## 33. Problems and Design Challenges

### Challenge 1: Designing RBAC correctly

Initially, users, roles, and permissions were identified.

During the design process, it became clear that a production RBAC system requires two junction tables:

```text
user_roles
role_permissions
```

This resulted in a more flexible many-to-many authorization model.

### Challenge 2: Preserving historical information

Customer addresses and product prices can change over time.

The solution was to preserve historical transaction information through:

- Order address snapshots
- Order-item price snapshots
- Inventory transaction history
- Audit logs

### Challenge 3: Inventory consistency

Current inventory and historical inventory movements serve different purposes.

The solution was to separate:

```text
inventory
```

from:

```text
inventory_transactions
```

---

## 34. Key Concepts Learned

During Day 2, the following database concepts were studied:

- Relational database design
- Entities
- Attributes
- Primary keys
- Foreign keys
- Composite primary keys
- One-to-many relationships
- Many-to-many relationships
- Junction tables
- Referential integrity
- Unique constraints
- Check constraints
- Indexes
- Normalization
- Third Normal Form
- Soft deletion/deactivation
- Historical data preservation
- Transactional integrity
- Audit logging
- RBAC database modeling
- Inventory ledger design
- Financial data types

---

## 35. Decisions Made

The major Day 2 architectural decisions were:

```text
Database:
PostgreSQL

Primary key:
UUID

Authorization:
RBAC

RBAC junction tables:
user_roles
role_permissions

Normalization:
3NF-oriented relational design

Financial values:
NUMERIC / DECIMAL

Timestamps:
UTC / TIMESTAMPTZ

Historical records:
Preserved

Business entity deletion:
Prefer deactivation over physical deletion

Inventory:
Current state + transaction ledger

Audit:
Dedicated audit_logs table
```

---

## 36. Deliverables

Day 2 deliverables:

- [x] Complete database entity identification
- [x] 19-table database model
- [x] Identity and security model
- [x] RBAC model
- [x] Customer model
- [x] Product model
- [x] Sales model
- [x] Inventory model
- [x] Organization model
- [x] Audit model
- [x] Primary key strategy
- [x] Foreign key strategy
- [x] Constraint strategy
- [x] Index strategy
- [x] Normalization strategy
- [x] Historical data strategy
- [x] Relationship model
- [x] Database design documentation

---

## 37. Day 2 Status

**Status: COMPLETED**

The logical database architecture is complete and ready to move into implementation.

No additional database design work is required before beginning the implementation phase unless a new business requirement is discovered.

---

# Next Step — Day 3

Day 3 will begin the actual database implementation.

Planned activities:

1. Install/verify PostgreSQL
2. Create the development database
3. Configure the project database connection
4. Set up SQLAlchemy
5. Set up Alembic
6. Create the initial database models
7. Generate the first migration
8. Apply the migration
9. Verify the database tables
10. Test the database connection
11. Commit the implementation to Git

**Day 2 ends here.**
**Day 3 begins with actual database implementation.**


## Day 3 — PostgreSQL Database Setup

**Date:** 2026-12-04  
**Status:** Completed (Initial Setup)

### Objective
Set up PostgreSQL and prepare the database structure for NexaSales.

### Work Completed
- Installed and verified PostgreSQL 18.4.
- Connected PostgreSQL to VS Code.
- Created the `nexasales_db` database.
- Verified the database connection and `public` schema.
- Created the database folder structure inside the project.
- Organized 19 SQL files into 7 business-domain folders.
- Started the initial `users` table implementation.

### Technologies Used
- PostgreSQL 18.4
- VS Code
- PostgreSQL VS Code Extension
- SQL
- Git and GitHub

### Key Concepts Learned
- PostgreSQL database connections.
- Database and schema management.
- SQL file organization.
- Executing SQL queries through VS Code.

### Pending Work
- Resolve the `users` table creation issue.
- Implement and verify all 19 database tables.
- Configure SQLAlchemy and Alembic.

### Deliverables
- [x] PostgreSQL installed and verified.
- [x] VS Code database connection established.
- [x] `nexasales_db` created.
- [x] Database SQL folder structure created.
- [x] 19 SQL files created.
- [ ] All database tables implemented.

**Next Step:** Day 4 — Frontend Development using Next.js, React and TypeScript.


# Day 4 – Frontend Development

## Objective
Build the NexaSales frontend dashboard using Next.js, React, TypeScript and Tailwind CSS.

## Work Completed
- Initialized Next.js frontend.
- Installed Lucide React and Recharts.
- Built the NexaSales dashboard.
- Created reusable Sidebar and Header components.
- Created StatCard, RevenueChart and RecentOrders components.
- Integrated components into page.tsx.
- Implemented responsive layouts.
- Added mobile hamburger navigation.
- Tested mobile, tablet and desktop screen sizes.

## Technologies Used
- Next.js
- React
- TypeScript
- Tailwind CSS
- Lucide React
- Recharts

## Concepts Learned
- Component-based architecture
- React props and state
- TypeScript interfaces
- Responsive design
- Tailwind CSS breakpoints
- Conditional rendering
- Mobile navigation

## Challenges
- Resolved a hydration warning caused by browser extensions.
- Organized the dashboard into reusable components.
- Adapted the interface for different screen sizes.

## Deliverables
- Functional NexaSales dashboard UI.
- Five reusable dashboard components.
- Responsive navigation.
- Mobile, tablet and desktop layouts.

## Next Steps
- Complete frontend documentation.
- Begin backend development with FastAPI.
- Connect the frontend to backend APIs.
- Implement authentication and authorization.


## Day 5 – Backend Development: FastAPI Foundation

**Objective:** Set up the Python backend environment and create the initial NexaSales REST API.

### Work Completed
- Verified Python 3.13.9 and pip 25.2.
- Created and activated a Python virtual environment.
- Installed FastAPI, Uvicorn, SQLAlchemy, Psycopg, Pydantic, Alembic, and supporting packages.
- Created the backend folder structure.
- Generated `requirements.txt`.
- Created the initial FastAPI application in `app/main.py`.
- Implemented the root (`GET /`) endpoint.
- Implemented the health check (`GET /health`) endpoint.
- Started the application using Uvicorn.
- Opened the automatically generated Swagger documentation at `/docs`.

### Technologies Used
- Python
- FastAPI
- Uvicorn
- SQLAlchemy
- PostgreSQL Psycopg driver
- Pydantic
- Alembic

### Concepts Learned
- Python virtual environments
- Dependency management
- REST API fundamentals
- FastAPI application structure
- HTTP GET endpoints
- API documentation with Swagger UI
- Running a development server with Uvicorn

### Pending Work
- Confirm successful responses from both endpoints.
- Connect FastAPI to PostgreSQL.
- Implement database models and migrations.

### Outcome
The initial NexaSales backend foundation has been created and the Swagger UI is accessible.

### Next Steps
Begin PostgreSQL integration using SQLAlchemy and configure the database connection.


## Day 6 – Backend Architecture

**Date:** December 6, 2026

**Objective:** Build a modular and maintainable FastAPI backend foundation.

**Tasks Completed:**
1. Organized backend architecture.
2. Implemented centralized configuration.
3. Configured environment variables and `.gitignore`.
4. Implemented versioned API routing (`/api/v1`).
5. Created standardized API response schemas.
6. Implemented custom exception handling.
7. Implemented centralized application logging.

**Technologies:** Python, FastAPI, Pydantic, Uvicorn, Git, GitHub.

**Key Learnings:** Modular architecture, API versioning, configuration management, exception handling, and logging.

**Next Steps:** Backend API development and request/response validation (Day 7).

**Status:** Day 6 technical implementation completed.


## Day 7 – Core Business APIs and Request Validation

**Objective:** Develop REST API endpoints for core business entities and verify request validation.

### Completed Tasks
- Reviewed REST API fundamentals: GET, POST, PUT, PATCH, and DELETE.
- Created Customer API structure and Pydantic schemas.
- Implemented Customer CRUD endpoints.
- Created Product API structure and Pydantic schemas.
- Implemented Product CRUD endpoints.
- Created Order and Order Item schemas.
- Implemented Order CRUD endpoints.
- Registered Customer, Product, and Order routers in the main API router.
- Verified API endpoints through Swagger UI.
- Tested request validation using valid and invalid payloads.
- Confirmed invalid Product data returns HTTP 422.
- Confirmed valid Product creation returns HTTP 201.

### Technical Concepts Practiced
- FastAPI APIRouter
- Pydantic request schemas
- Request validation and field constraints
- CRUD operations
- HTTP status codes
- REST API organization
- Swagger UI testing

### Current Implementation Notes
- Customer, Product, and Order data currently use temporary in-memory storage.
- PostgreSQL database integration is still pending.
- Data is not persistent across application restarts.

### Outcome
Successfully implemented and tested the core Customer, Product, and Order API endpoints. Verified that request validation rejects invalid input and accepts valid product data.

**Status:** Day 7 core API development and validation completed.


## Day 8 – User Authentication and Role-Based Access Control (RBAC)
Objective: Implement secure user authentication and establish role-based access control for backend API endpoints.
Completed Tasks
- Installed authentication dependencies: pwdlib[argon2], PyJWT, and python-multipart.
- Implemented secure password hashing using Argon2.
- Created the user registration endpoint.
- Implemented user login functionality.
- Implemented JWT access-token generation.
- Implemented JWT token verification.
- Created the current authenticated-user dependency using HTTP Bearer authentication.
- Created the RBAC foundation using role-based permission checks.
- Implemented and tested role-based access decisions.
- Protected Customer API endpoints with role-based access control.
- Protected Product API endpoints with role-based access control.
- Tested authentication and authorization functionality.
Technical Concepts Practiced
- Password hashing with Argon2
- User registration and login
- JWT authentication
- Access-token generation and verification
- HTTP Bearer authentication
- FastAPI dependencies
- Role-Based Access Control (RBAC)
- Endpoint authorization
- HTTP 401 and 403 status codes
Current Implementation Notes
- User roles currently use a temporary in-memory mapping.
- User authentication and role management are not yet integrated with PostgreSQL.
- Database-backed user management is still pending.
## Outcome
Successfully implemented the authentication system and RBAC foundation. Protected Customer and Product API endpoints and established role-based access restrictions for authenticated users.

## Status: Day 8 authentication and RBAC foundation completed.

 ## Day 9 – Order API Protection and Authorization Testing
Objective: Extend role-based access control to the Order API and verify authorization across Customer, Product, and Order APIs.
Completed Tasks
- Reviewed the existing Order API CRUD endpoints.
- Implemented role-based access control for all five Order API endpoints.
- Restricted order viewing operations to ADMIN, MANAGER, SALES, and ANALYST roles.
- Restricted order creation and updating to ADMIN, MANAGER, and SALES roles.
- Restricted order deletion to ADMIN only.
- Verified role restrictions using require_role dependencies.
- Checked Python syntax using compileall.
- Conducted end-to-end API testing.
- Tested missing, invalid, expired, and tampered JWT tokens.
- Tested unauthorized access and role-based permissions.
- Verified Order API create, read, update, and delete operations.
- Tested order calculations and request validation.
- Verified Customer and Product API authorization.
- Checked API route registration and Bearer authentication in OpenAPI documentation.
- Successfully passed 241 automated checks with 0 failures.
Technical Concepts Practiced
- Role-Based Access Control (RBAC)
- FastAPI dependency injection
- Endpoint-level authorization
- JWT security testing
- HTTP 401 Unauthorized
- HTTP 403 Forbidden
- HTTP 404 Not Found
- HTTP 422 Unprocessable Entity
- End-to-end API testing
- CRUD operation testing
- OpenAPI security documentation
Current Implementation Notes
- User roles are still simulated using an in-memory mapping.
- Customer, Product, and Order data still use temporary in-memory storage.
- PostgreSQL database integration is still pending.
- Order endpoints do not yet verify customer and product IDs against database records.
- Order unit prices are currently accepted from API requests.
Outcome
Successfully protected all Order API endpoints using role-based authorization. Verified authentication and authorization across Customer, Product, and Order APIs, with 241 automated checks passing and 0 failures.

## Status: Day 9 Order API RBAC implementation and testing completed.

## Day 10 – Backend Testing and Code Quality

**Objective:** Establish a structured backend testing environment, implement automated API tests, verify authentication and authorization mechanisms, and improve backend reliability through systematic testing.

### Completed Tasks

1. **Backend Testing Environment**
   - Installed and configured pytest for backend testing.
   - Installed httpx for FastAPI test client functionality.
   - Updated backend requirements.txt with testing dependencies.
   - Verified installed dependencies using pip check.
   - Confirmed that no broken requirements were found.

2. **Root and Health API Testing**
   - Created the backend tests directory.
   - Created tests/test_health.py.
   - Implemented automated tests for the root endpoint (GET /).
   - Implemented automated tests for the health endpoint (GET /api/v1/health).
   - Verified HTTP status codes and JSON response structures.
   - Successfully executed both tests.

3. **Git Configuration**
   - Updated the root .gitignore file.
   - Added __pycache__/ to prevent Python cache directories from being tracked.
   - Verified that generated Python cache files are ignored.

4. **Customer API Testing – Prepared**
   - Reviewed customer CRUD endpoints.
   - Inspected customer Pydantic schemas.
   - Reviewed authentication and role-based access restrictions.
   - Prepared test coverage for customer creation, retrieval, updating, deletion, validation, and error handling.

5. **Product API Testing – Planned**
   - Planned automated tests for product CRUD operations, validation, authentication, and authorization.

6. **Order API Testing – Planned**
   - Planned automated tests for order CRUD operations, role restrictions, validation, and error handling.

7. **Authentication and JWT Testing – Planned**
   - Planned tests for user registration, login, password hashing, JWT creation, token verification, and invalid or expired tokens.

8. **Role-Based Access Control Testing – Planned**
   - Planned authorization tests for ADMIN, MANAGER, SALES, and ANALYST roles.
   - Planned verification of restricted endpoint access.

9. **Error Handling and Final Verification – Planned**
   - Planned tests for HTTP 400, 401, 403, 404, 409, and 422 responses where applicable.
   - Planned complete backend test-suite execution and dependency verification.
   - Planned final code-quality and Git repository review.

### Technical Concepts Practiced

- Automated testing using pytest.
- FastAPI TestClient.
- HTTP endpoint testing.
- API response validation.
- Pydantic schema validation.
- JWT authentication testing.
- Role-Based Access Control (RBAC).
- Error handling and HTTP status codes.
- Python dependency management.
- Git version control and repository maintenance.

### Current Implementation Notes

- The backend testing environment has been configured.
- Root and health endpoint tests have been implemented and successfully verified.
- Customer API implementation, schemas, authentication, and permissions have been inspected.
- The backend continues to use temporary in-memory storage.
- PostgreSQL integration and database migrations remain postponed.
- Deprecation warnings related to FastAPI lifecycle events and the Starlette test client were observed and require future review.

### Test Results

- Tests executed: 2
- Passed: 2
- Failed: 0
- Warnings: 5 deprecation warnings.

### Outcome

Established the foundation for automated backend testing and verified the root and health endpoints successfully. Defined a structured testing approach covering customer, product, order, authentication, authorization, and error-handling functionality.

**Status:** Day 10 – Completed

---

## Day 11 – PostgreSQL Database Integration

**Objective:** Replace the temporary in-memory storage with PostgreSQL using SQLAlchemy and Alembic, and move authentication, RBAC, customers, products and orders onto the database.

### Completed Tasks

1. **Database Connectivity**
   - Diagnosed the connection problem: the backend had no database configuration at all, and `psql` was not on PATH. Leftover queries in `docs/` suggest `01_users.sql` was run against the default `postgres` database rather than `nexasales_db`.
   - Added `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` and `DB_PASSWORD` (or `DATABASE_URL`) settings. The URL is built with `URL.create()`, so special characters in passwords are escaped.
   - Added a diagnostic command, `python -m app.db.check`, which never prints the password.
   - Changed the `DEBUG` default to `False`.

2. **SQLAlchemy Infrastructure**
   - Added the engine with a connection pool (pre-ping, recycle, timeouts), the session factory and the `get_db` dependency (rollback on error, always closed).
   - Added global handlers: database unavailable → 503, integrity conflict → 409, invalid data → 422, other database errors → 500. All use the standard JSON error envelope without SQL or driver details.
   - Added `GET /api/v1/health/database`.

3. **Alembic Migrations**
   - Configured Alembic to read the URL from application settings.
   - Added the initial schema migration (19 tables and `order_number_seq`) and a migration that seeds the roles and permissions.
   - Verified `upgrade head`, `alembic check` (no drift) and a full downgrade/upgrade round trip.

4. **Models**
   - Implemented all 19 tables from the database design with UUID primary keys, foreign keys, unique and check constraints and indexes.
   - Documented the deviations in `docs/database-design.md`, section 29.

5. **Authentication and RBAC**
   - Users, roles and assignments are stored in PostgreSQL, with Argon2 password hashes.
   - JWT subjects are user UUIDs, which resolves the earlier UUID vs integer mismatch.
   - Each request checks that the user still exists and is active, and reads the user's roles from the database. Role changes therefore apply immediately.
   - Roles are assigned with `python -m app.cli`, never through the API.

6. **Customer, Product and Order APIs**
   - All CRUD operations run on PostgreSQL with the same routes and response format as before.
   - Duplicate codes return 409, unknown references return 404, and deleting referenced records returns 409.
   - Orders validate customers and products, calculate totals with Decimal arithmetic, and are written in a single transaction, so no partial orders are stored.

7. **Testing**
   - Tests run against an isolated database whose name must end in `_test`; they refuse to run against any other database.
   - Rewrote the customer, product, order, authentication, permission and error-handling tests for the database.
   - Added `tests/test_database.py`, covering connections, migrations, outages, error handlers and configuration safety.

### Test Results

- Tests executed: 576
- Passed: 576
- Failed: 0
- Skipped: 0
- Warnings: 1 (third-party Starlette/httpx deprecation)
- Verified against an isolated local PostgreSQL 18.4 test cluster.

### Current Implementation Notes

- API identifiers are now UUID strings instead of integers.
- The developer's own `nexasales_db` could not be verified during this session, because its password is only known to the developer. The setup steps are in `docs/database-setup.md`.

### Outcome

The backend now persists all business data in PostgreSQL, using versioned migrations and database-backed authentication and RBAC. A safety-checked integration test suite covers it.

## Day 12 – Frontend and Backend Integration

### Objective

Connect the Next.js frontend to the FastAPI backend with real data, secure authentication and role-aware UI, replacing all sample data.

### Work Completed

1. **API client and configuration.** `NEXT_PUBLIC_API_URL` selects the backend (default `http://127.0.0.1:8000/api/v1`). A typed client normalises the backend's three error formats into `ApiError`, with field errors for forms.

2. **Authentication (backend-for-frontend).**
   - Next.js route handlers log in through FastAPI and keep the JWT in an `HttpOnly`, `SameSite=Strict` cookie. JavaScript never sees the token, and nothing is stored in `localStorage`.
   - `/api/backend/*` forwards allow-listed API paths with the bearer token. Mutating requests require a same-origin `Origin` header.
   - `proxy.ts` redirects signed-out and expired sessions to `/login`. A backend 401 ends the session.

3. **Dashboard.**
   - Order value, order and customer counts, the monthly order-value chart and recent orders all come from real API data.
   - Growth is shown as "Not available"; no KPIs are invented.
   - Order responses gained `order_date` (additive).

4. **Customers, products and orders.**
   - Full CRUD with validation, server field errors, loading/empty/error states and success toasts.
   - Orders use customer and product pickers, multi-line items and an estimated total. The server's total is authoritative.
   - A synchronous submit lock prevents duplicate submissions. The order E2E test found that three clicks in one tick created three orders; the lock fixes that.

5. **Role-based access.**
   - `GET /auth/me` now also returns the user's name, active roles and permissions from PostgreSQL. The token claims are unchanged.
   - The UI hides create, edit and delete controls the user's role cannot use, and shows a notice to users without a role.
   - The backend still enforces every rule.

6. **Quality and UX.**
   - Added Analytics (real breakdowns only) and Settings (account and permissions) pages, fixing broken sidebar links.
   - Added a 404 page and an error boundary.
   - Removed the dead header search box and notification bell.
   - Pinned `turbopack.root`.

7. **End-to-end harness (`e2e/`).** Headless Chrome via the DevTools Protocol, with no new dependencies. It uses an isolated `nexasales_e2e_test` database and one generated user per role.

### Test Results

- Backend pytest: 584 passed, 0 failed. This includes the new `/auth/me` role and permission tests.
- TypeScript (`tsc --noEmit`), ESLint and `next build`: passed with no errors.
- End-to-end, against the production build: 7 suites passed.

  | Suite | Checks |
  |---|---|
  | auth | 31 |
  | dashboard | 22 |
  | customers | 27 |
  | products | 28 |
  | orders | 39 |
  | rbac | 106 |
  | ux | 46 |

- The developer database `nexasales_db` was not modified.

### Limitations

- The API has no pagination; lists load all records.
- There are no category, supplier, analytics-history or profile endpoints.
- Growth and trend metrics are therefore not shown.
- Role changes reach the UI on the next page load. The backend applies them immediately.

### Status

Day 12 frontend and backend integration completed.

## Day 13 – Categories and Suppliers

### Objective

Finish the product catalogue: manage categories and suppliers through the API and the frontend, and stop asking users to type raw IDs in the product form.

### Work Completed

1. **Backend APIs.**
   - Added `/categories` and `/suppliers` with list, get, create, update and delete.
   - Category names are unique ignoring case, and supplier codes are unique; duplicates return 409.
   - Lists include `product_count`. Deleting a category or supplier that products still use returns 409.
   - Both follow the product rules: every role can read, ADMIN and MANAGER can create and update, and only ADMIN can delete. No new permissions were invented.
2. **Frontend.**
   - New Categories and Suppliers pages with search, forms, field errors and delete confirmation.
   - The product form now uses category and supplier dropdowns.
   - The product list shows each product's category, and the details dialog shows category and supplier names.
   - Controls are hidden according to the user's product permissions.
3. **Tooling.** ESLint now ignores generated `.next` output anywhere in the tree. A stray nested build folder had made lint fail.

### Test Results

- Backend pytest: 622 passed. New `tests/test_catalog.py` covers CRUD, validation, duplicates, delete protection and every role.
- TypeScript, ESLint and `next build`: clean.
- End-to-end: 8 suites, 351 checks, all passing, including the new `check_catalog.mjs` (50 checks).

### Status

Day 13 completed.

## Day 14 – Payments

### Objective

Record payments against orders, so each order shows how much has been paid and what is still due.

### Work Completed

1. **Backend rules** (`app/services/payments.py`).
   - Methods: cash, card, bank transfer, online, other. Statuses: pending, completed, failed, refunded, cancelled.
   - Completed and pending payments together may not exceed the order total (422). The order row is locked while this is checked, so two requests cannot overpay an order.
   - A pending payment can be completed, failed or cancelled; a completed payment can only be refunded. Only pending payments can be edited.
   - Completed and refunded payments are financial records and cannot be deleted. Cancelled orders accept no payments.
   - References are unique; one is generated (`PAY-YYYYMMDD-XXXXXXXX`) when none is given. Transaction dates cannot be in the future.
2. **Backend API.** `/payments` with list (optionally by order), get, create, update and delete. Payments use the order permissions, so no new permissions were added.
3. **Orders.** Order responses gained `amount_paid`, `amount_pending`, `balance_due` and `payment_status` (additive). An order with payments cannot be deleted, and its total cannot drop below the amount paid or pending.
4. **Frontend.**
   - Order details show the payment summary and the order's payments. Permitted users can record a payment and complete, fail, cancel, refund or delete payments, as the rules allow.
   - The orders list has a Payment column.
   - A new `/payments` page lists all payments, with search and links to their orders.

### Test Results

- Backend pytest: 663 passed, including 41 new payment tests in `tests/test_payments.py`.
- TypeScript, ESLint and `next build`: clean.
- End-to-end: 9 suites, 425 checks, all passing, including the new `check_payments.mjs` (65 checks).
- The developer database `nexasales_db` was not modified.

### Notes

- Completed and refunded payments are never deleted, so E2E runs leave those orders in the E2E database; `e2e\backend.py --reset` clears it.

### Status

Day 14 completed.

## Day 15 – Inventory

### Objective

Track stock per product, record every stock change, flag low stock and stop orders from selling stock that is not there.

### Work Completed

1. **Inventory rules** (`app/services/inventory.py`).
   - Every stock change writes a signed entry to `inventory_transactions` (positive in, negative out).
   - Stock rows are locked in product order before changing, so concurrent orders cannot oversell or deadlock.
   - Stock out beyond the available quantity returns 409 with the product code and the available amount.
   - A product is low on stock when available units are at or below its reorder level (0 means not tracked).
2. **Orders.** Creating an order deducts stock as a SALE, editing moves only the difference (SALE or RETURN) and deleting returns it. A refused order leaves stock and ledger untouched.
3. **Products.** Opening stock and quantity changes from the product form are recorded as adjustments. Deleting a product (still only allowed when it is on no order) removes its ledger.
4. **Inventory API.** `/inventory` stock levels with a low-stock filter, reorder levels, and `/inventory/movements` for the ledger and for stock in (purchase, return), stock out (damage) and signed adjustments. It follows the product permissions.
5. **Frontend.**
   - New Inventory page with stock badges, a low-stock filter, movement and reorder dialogs, and per-product history.
   - The order form shows units in stock.

### Test Results

- Backend pytest: 710 passed, including 47 new tests in `tests/test_inventory.py`. One product test now expects the stock its order takes.
- TypeScript, ESLint and `next build`: clean.
- End-to-end: 10 suites, all passing, including the new `check_inventory.mjs` (58 checks). The dashboard fixture now stocks enough units for its orders.
- The developer database `nexasales_db` was not modified.

### Notes

- No migration was needed: the `inventory` and `inventory_transactions` tables already existed.
- Reserved quantities are always 0 for now; orders deduct stock directly.

### Status

Day 15 completed.

## Day 16 – Employees, Departments and Sales Targets

### Objective

Model the sales organization: departments and employees, monthly sales targets, and the salesperson credited on each order.

### Work Completed

1. **Migrations.**
   - `orders.salesperson_id`: an optional, indexed reference to `employees`. Existing orders keep no salesperson.
   - New `employee:*` and `target:*` permissions, granted to match the API: every role reads, ADMIN and MANAGER create and update, ADMIN deletes.
2. **Backend APIs.**
   - `/departments`: unique names and employee counts.
   - `/employees`: unique codes and emails, filters, active-department checks, and a future hire date is refused.
   - `/sales-targets`: one target per employee or department and month. Achieved value and progress are computed from non-cancelled orders credited to the salesperson.
   - Records with history (orders, targets, employees) cannot be deleted; deactivate them instead.
3. **Orders.** They accept an optional active salesperson. A PUT that omits the field keeps the current one, so the existing contract is unchanged.
4. **Frontend.**
   - New Employees, Departments and Sales targets pages, with progress bars on targets.
   - A salesperson picker in the order form, and the salesperson shown in order details.
   - The settings permission table lists the new permissions.

### Test Results

- Backend pytest: 835 passed. The new `tests/test_organization.py` has 45 tests, and the permission matrix now also covers employees and sales targets.
- TypeScript, ESLint and `next build`: clean.
- End-to-end: 11 suites, all passing, including the new `check_organization.mjs` (69 checks). The RBAC and UX suites expect the new permissions and pages.

### Database Notes

- The two additive migrations were applied to `nexasales_db`, `nexasales_test` and `nexasales_e2e_test`. No existing rows were changed or removed.

### Status

Day 16 completed.

## Day 17 – Audit Logging

### Objective

Record who changed which business record, when and from where, and give administrators a way to review it.

### Work Completed

1. **Audit service (`app/services/audit.py`).**
   - A SQLAlchemy `after_flush` hook writes one `audit_logs` row per created, updated or deleted record, in the same transaction as the change. A rolled-back request leaves no trace; a committed change always has one.
   - Audited: users, customers, customer addresses, categories, suppliers, products, orders, payments, departments, employees and sales targets. Stock rows, the stock ledger, order lines and role assignments are not audited row by row; the inventory ledger already records stock changes.
   - Updates store only the changed fields, before and after. `password_hash`, `created_at` and `updated_at` are never recorded. Money and dates are stored as strings.
   - Only sessions with an audit context are audited, so seed scripts and test fixtures are not.
2. **Actor context.** `get_current_user` stores the user id, IP address and user agent on the request's database session.
3. **Sign-ins.** Registration is recorded as a user CREATE. Logins are recorded as `LOGIN`; rejected logins as `LOGIN_FAILED` with the reason (unknown email, wrong password, inactive account). Passwords are never stored.
4. **API.** `GET /audit-logs`, ADMIN only and read-only, newest first. It filters by resource, record, user, action and date range, and pages with `limit` and `offset`.
5. **Frontend.**
   - New admin-only Audit log page (`/audit`) with resource and action filters, paging and per-entry before/after details.
   - Navigation items can now require a role; the Audit log link is hidden from other roles. The backend still enforces access.

### Test Results

- Backend pytest: 861 passed, including the new `tests/test_audit.py` (26 tests).
- TypeScript, ESLint and `next build`: clean.
- End-to-end: 12 suites, all passing, including the new `check_audit.mjs` (28 checks).

### Database Notes

- No migration was needed: the `audit_logs` table already existed. No existing rows were changed or removed.

### Status

Day 17 completed.

## Day 18 – Paging, Filters, Customer Addresses and Purchase History

### Objective

Let lists grow without loading everything, give customers real addresses, and show each customer's purchase history.

### Work Completed

1. **Paging and filters.**
   - A shared helper (`app/api/listing.py`) adds opt-in paging. Without `limit` the lists are unchanged; with `limit` they return `{items, total, limit, offset}`.
   - Customers: search, type, active, newest-first sort. Products: search, category, supplier, active. Orders: order-number search, status, customer, salesperson, UTC date range, newest-first sort. Payments: status and method. Employees: search.
   - Search ignores case and treats `%` and `_` as plain characters.
2. **Customer addresses.** `/customers/{id}/addresses` lists, adds, edits and removes addresses under the customer access rules. A customer has one default address per type; setting a new default clears the old one under a row lock, and each change is audited.
3. **Purchase history.** `/customers/{id}/purchase-history` returns totals, average order value, payments, balance due, first and last order dates, top products and every order. Everything is computed from real orders; cancelled orders are listed but not totalled.
4. **Frontend.**
   - The Customers page searches and pages on the server (25 per page, newest first) with a reusable pager.
   - Customer details show and manage addresses and show the purchase history with links to orders.
   - New orders fill their shipping and billing addresses from the customer's defaults without overwriting typed text.
   - The audit log's range now follows the loaded page.
5. **End-to-end reliability.** The helpers retry a request once after a reset keep-alive connection, never wait forever when closing the browser, and the inventory suite retries opening the order form.

### Test Results

- Backend pytest: 922 passed, 1 skipped (a paging case that does not apply to payments). New: `tests/test_listing.py` and `tests/test_customer_records.py`.
- TypeScript, ESLint and `next build`: clean.
- End-to-end: 13 suites, all passing, including the new `check_customer_records.mjs` (35 checks).

### Database Notes

- No migration was needed: the `customer_addresses` table already existed. No existing rows were changed or removed.

### Status

Day 18 completed.

## Day 19 – Data Engineering: CSV Imports and Data Quality

### Objective

Load customers and products from CSV files safely, and check the quality of the business data.

### Work Completed

1. **Import batches.** A new `import_batches` table records every import run: status, row counts, rejected-row errors and who ran it. The migration is additive.
2. **Ingest pipeline (`app/services/ingest.py`).**
   - Parses UTF-8 CSV and normalizes values.
   - Validates each row with the API's own schemas.
   - Resolves categories by name and suppliers by code.
   - Finds duplicates in the file and in the database.
   - Loads valid rows in one transaction. Product stock is recorded in the ledger as opening stock, and created records are audited.
3. **Import API.**
   - `POST /imports/{customers|products}`: a dry run by default, with an optional `skip_invalid`.
   - Import history and column templates. ADMIN and MANAGER only.
4. **Data-quality checks (`app/services/data_quality.py`).** Fourteen read-only rules cover customers, products, inventory, orders and employees. Each reports records examined, records failing and up to five examples. Served by `GET /data-quality` for ADMIN, MANAGER and ANALYST.
5. **Command-line tools.**
   - `python -m scripts.import_csv` validates or loads a file.
   - `python -m scripts.data_quality_report` prints the checks and exits 1 when an error-severity check fails, so it can gate a pipeline.
6. **Frontend.**
   - New Data import page: validate first, then import every row or only the valid ones. It shows row errors, offers a template and lists the history.
   - New Data quality page.
   - Navigation items can now name several roles.
7. **Docs.** New `docs/data-engineering.md` with file formats, usage and the list of checks.

### Test Results

- Backend pytest: 962 passed, 1 skipped. New: `tests/test_imports.py`, `tests/test_data_quality.py` and `tests/test_scripts.py`.
- TypeScript, ESLint and `next build`: clean.
- End-to-end: 14 suites, all passing, including the new `check_data.mjs` (39 checks), which uploads real CSV files through the browser.

### Database Notes

- The `import_batches` migration (`5b7e2c91d3a4`) was applied to `nexasales_db`, `nexasales_test` and `nexasales_e2e_test`. No existing rows were changed or removed.
- The data-quality report, run read-only against `nexasales_db`, found no business records yet, so every check passes.

### Status

Day 19 completed.

## Day 20 – Sales Analytics and RFM Customer Segmentation

### Objective

Replace the browser-side analytics with server-computed sales analytics, and segment customers by recency, frequency and spend.

### Work Completed

1. **Analytics service (`app/services/analytics.py`).**
   - Periods are whole UTC days, defaulting to the last 30 days and limited to five years.
   - The summary reports orders, order value, average order, ordering customers, units, cancelled orders and payments received, each compared with the previous period of the same length. A change is `null` when the previous value is zero.
   - The trend groups orders by day, week (from Monday) or month and includes empty buckets as zero.
   - Breakdowns by order status, product, customer, category ("Uncategorized" for none) and salesperson ("Unassigned" for none).
2. **RFM service (`app/services/rfm.py`).** Scores every customer with a non-cancelled order 1–5 on recency, frequency and monetary value by quintile, with ties sharing a score, and maps the recency and frequency scores to ten standard segments.
3. **API.** Nine read-only `GET /analytics/*` endpoints, open to every role. `/analytics/rfm` pages like the other lists and filters by segment; both RFM endpoints take an `as_of` day.
4. **Frontend.**
   - The Analytics page was rebuilt on the new endpoints: period presets and custom ranges, KPI cards with the previous-period change, a sales trend chart with a tooltip and a table view, and five breakdown tables.
   - New Customer segments page with the segment summary and a paged, filterable list of scored customers.
   - The navigation now highlights only the most specific matching item.
5. **Docs.** New `docs/analytics.md` with the definitions, endpoints and segment grid; `docs/frontend-integration.md` updated.

### Test Results

- Backend pytest: 1000 passed, 1 skipped. New: `tests/test_analytics.py` (38 tests covering roles, validation, UTC day boundaries, bucketing, breakdowns, quintile scoring and segments).
- TypeScript, ESLint and `next build`: clean.
- End-to-end: 15 suites, all passing, including the new `check_analytics.mjs` (53 checks comparing every figure on both pages with the API). `check_ux.mjs` was updated for the new Analytics page.

### Database Notes

- No schema changes. The analytics endpoints only read data.

### Status

Day 20 completed.

## Day 21 – Predictive Insights: Forecasting, Churn Risk and Anomalies

### Objective

Add the machine-learning layer from the requirements: sales forecasting, churn prediction and anomaly detection, without inventing figures when the data is too thin.

### Approach

The models are small, transparent statistical methods in plain Python (`app/services/ml/`), so no numerical libraries were added and every number can be traced to the orders behind it. A trained churn classifier was ruled out: it needs labelled history of customers who left, which a new system does not have. Every model reports `available: false` with a reason when the history is too short.

### Work Completed

1. **Sales forecast.**
   - Damped-trend exponential smoothing (Holt) on complete UTC days, weeks or months. The current, partial period is left out.
   - Parameters are chosen by grid search. The forecast comes with an 80% prediction interval and a backtest against a naive forecast.
   - Needs at least 8 periods of history.
2. **Churn risk.** Each customer's usual gap between order days, blended with the typical gap of repeat customers, gives the chance an active customer would already have ordered again. Levels are low, medium and high, with the expected next order and the days overdue.
3. **Anomaly detection.** Robust z-scores (median and median absolute deviation, threshold 3.5) flag:
   - sales days against the 28 days before them;
   - order totals against the past year's orders.
4. **API.** Five read-only `GET /insights/*` endpoints, open to every role. A shared `page_list` helper gives computed lists the same paging contract as the other lists.
5. **Frontend.** A new Insights page:
   - a forecast chart showing recorded values, the forecast and the 80% range, with a legend, a table view and the backtest stated;
   - a churn-risk summary and a paged list filterable by level;
   - unusual days and orders, with orders linking to their details.
6. **E2E seeding.** `e2e/seed_history.py` writes 140 days of dated orders into the E2E database only (the order API always stamps the current time), so the E2E suite exercises every model.
7. **Docs.** New `docs/predictive-insights.md`; `docs/frontend-integration.md` and `e2e/README.md` updated.

### Test Results

- Backend pytest: 1018 passed, 1 skipped. New: `tests/test_insights.py` (18 tests). A straight line is forecast exactly, churn risks match hand calculations, seeded spikes and drops are found, and the "not enough history" cases are covered.
- TypeScript, ESLint and `next build`: clean.
- End-to-end: 16 suites, all passing, including the new `check_insights.mjs` (35 checks comparing every panel with the API).

### Database Notes

- No schema changes. The insights endpoints only read data.
- Seeded history exists only in `nexasales_e2e_test`. `nexasales_db` was not touched; it has no orders yet, so every model there reports that more history is needed.

### Status

Day 21 completed.

## Day 22 – BI Views and the Power BI Dataset

### Objective

Prepare the data for Power BI: a reporting layer in PostgreSQL, secure read-only access, an offline export, and the measures for the three dashboards in the requirements.

### Work Completed

1. **bi schema (migration `7d3f9a1c2b64`).** Twelve read-only views forming a star schema. They follow the API's rules: UTC days with `YYYYMMDD` date keys, cancelled orders flagged, payments counted when completed, low stock and target achievement as on their pages. Customer emails, phone numbers, users and audit entries are not exposed.
   - Dimensions: `dim_date`, `dim_customer`, `dim_product`, `dim_department`, `dim_employee`.
   - Facts: `fact_orders`, `fact_order_lines`, `fact_payments`, `fact_inventory_movements`, `fact_stock`, `fact_sales_targets`.
   - Summary: `customer_summary`.
2. **CSV export (`python -m scripts.export_bi`).** Writes every view plus the RFM and churn scores from one read-only, consistent snapshot. Files are UTF-8 with a BOM, with a `manifest.json` of row counts. The `bi-export/` folder is ignored by Git.
3. **Read-only login (`power-bi/create_bi_reader.sql`).** Creates `nexasales_bi`, which can select from the `bi` views only, with read-only sessions. The password is set interactively and never stored.
4. **Power BI files.** `power-bi/nexasales.pbids` (a connection file) and `power-bi/measures.dax` (measures for executive sales, customer intelligence, inventory and sales targets).
5. **Docs.** New `docs/power-bi.md` (views, login, connection, relationships, dashboard layouts and the manual Desktop steps) and `power-bi/README.md`.

### Test Results

- Backend pytest: 1033 passed, 1 skipped.
  - `tests/test_bi_views.py` (10 tests) checks the views against the API: order payments, analytics totals, inventory status and sales-target achievement.
  - `tests/test_bi_reader.py` (3 tests) runs the role script inside a rolled-back transaction. The role can read `bi`, is refused `public` tables and writes, and no role is left behind.
  - `tests/test_scripts.py` has 2 new export tests.
- The export ran read-only against `nexasales_db`: 14 files. Every business view was empty, and `dim_date` covered 2026–2027.

### Database Notes

- Migration `7d3f9a1c2b64` (views only) was applied to `nexasales_db`, `nexasales_test` and `nexasales_e2e_test`. No tables or rows changed.
- The `nexasales_bi` role was not created on the server: creating a login with a password is left to the database owner (see `docs/power-bi.md`).

### Manual Steps Remaining

- Create the `nexasales_bi` login and set its password.
- In Power BI Desktop: connect, set up the model and build the three report pages, following `docs/power-bi.md`.

### Status

Day 22 completed (repository side). The Power BI Desktop work is manual.

## Day 23 – Docker

### Objective

Run the whole platform (PostgreSQL, the API and the web app) with one command, with no secrets in the images.

### Work Completed

1. **Backend image (`backend/Dockerfile`).** Python 3.13 slim with the pinned requirements. It runs as a non-root user and has a health check on `/api/v1/health`. `RUN_MIGRATIONS=true` applies Alembic migrations before Uvicorn starts.
2. **Frontend image (`frontend/Dockerfile`).** A multi-stage Node 24 build of the standalone Next.js server. It runs as the non-root `node` user and has a health check.
3. **Runtime backend address.** The web app now reads a server-only `BACKEND_API_URL` at start-up, ahead of the build-time `NEXT_PUBLIC_API_URL`, so one image can point at any backend. Standalone output is opt-in (`NEXT_OUTPUT=standalone`), so local `next start` and the E2E setup are unchanged.
4. **Compose stack (`docker-compose.yml`).**
   - PostgreSQL 18 with a persistent volume.
   - Start-up ordered by health checks.
   - Every port bound to `127.0.0.1`; the database is on 5433 to avoid a local PostgreSQL.
   - Secrets come from an ignored `.env`, documented in the root `.env.example`. Compose refuses to start without them.
5. **`.dockerignore` files.** Keep `.env` files, virtual environments, `node_modules`, build output and tests out of the images.
6. **Smoke test (`e2e/check_docker.mjs`).** Runs against a running stack.
7. **Docs.** New `docs/docker.md`: first start, first administrator, everyday commands (backup included), how the images are built.

### Test Results

All on a throwaway Compose project with generated secrets:

- Both images built; neither contains a `.env` file; both run as non-root users.
- All three containers became healthy, and the migrations created the 12 `bi` views.
- `e2e/check_docker.mjs`: 14/14 checks passed. These cover register, the role CLI in the container, sign in through the web app with an HttpOnly, SameSite=Strict cookie, a refused wrong password, a customer created and read back, and the analytics and insights endpoints.
- Data survived a restart.
- The database password and JWT secret did not appear in any container log.
- The documented `pg_dump` backup produced a valid UTF-8 SQL file.
- The local (non-Docker) frontend still passes type checking, lint and `next build`.

### Database Notes

- No schema changes. The throwaway stacks and their volumes were removed after testing. `nexasales_db` was not touched.

### Status

Day 23 completed.

## Day 24 – CI/CD with GitHub Actions

### Objective

Test every change automatically, and publish Docker images only for commits that passed.

### Work Completed

1. **CI workflow (`.github/workflows/ci.yml`).** Runs on every push to `main`, every pull request, and on demand. It has three jobs:
   - **Backend tests.** The full pytest suite against a throwaway PostgreSQL 18 service. The JWT secret is generated per run and masked.
   - **Frontend checks.** Type check, lint and production build.
   - **Docker stack smoke test.** Runs only when the first two jobs pass. It builds both images, starts the Compose stack with random masked secrets, runs `e2e/check_docker.mjs`, and always removes the stack.
2. **Fix for clean checkouts.** The first run failed its type check: `next-env.d.ts` and `.next/types` are generated and gitignored, so a fresh clone has no `LayoutProps` type. The frontend job now runs `npx next typegen` first. Verified in a fresh local clone: `tsc` fails before typegen and passes after.
3. **Publish workflow (`.github/workflows/publish.yml`).** When CI succeeds for a push to `main`, it builds the exact tested commit. It pushes `nexasales-backend` and `nexasales-frontend` to GitHub Container Registry, tagged `sha-<commit>` and `latest`, using the run's own `GITHUB_TOKEN`.
4. **Docs.** New `docs/ci-cd.md`.

### Test Results

- The workflow files parse as valid YAML.
- CI for commit `43eab9a`: Backend tests, Frontend checks and the Docker stack smoke test all passed on GitHub.

### Database Notes

- No schema changes. CI uses disposable databases only; no repository secrets are needed.

### Status

Day 24 completed.

## Day 25 – Logging and Monitoring

### Objective

Make the running platform observable without exposing personal data or secrets in logs.

### Work Completed

1. **Structured logging.**
   - `LOG_FORMAT=text|json` and `LOG_LEVEL`.
   - JSON output is one object per line and copies only a fixed list of fields.
   - Uvicorn's logs share the same handler. Docker Compose defaults to JSON.
2. **Request ids.** Every response has an `X-Request-ID` header, and every log line written during the request carries it. A safe incoming id is kept; anything else is replaced with a new one.
3. **Access log.**
   - One line per request: method, path, route template, status, duration and client IP.
   - Never logged: query strings, headers, bodies and exception messages.
   - Health probes are logged at DEBUG.
4. **Metrics.**
   - In-memory counts and timings per route template.
   - `GET /api/v1/monitoring/metrics` (ADMIN only) adds service info, database status and connection-pool usage.
5. **System status page (`/system`, admins only).** Shows health, uptime, request and error totals, the database pool and the busiest endpoints. Other roles don't see the link and get "Access restricted".
6. **E2E.**
   - New `e2e/check_system.mjs`.
   - `seed_history.py` now re-anchors the seeded order history to yesterday. Its dates had aged since Day 21, which broke the insights checks.
7. **Docs.** New `docs/monitoring.md`, including Azure Log Analytics usage.

### Test Results

- Backend: 1068 passed, 1 skipped. This includes 35 new observability tests: request ids, access logs, no query strings or tokens in logs, metrics, log formats and access control.
- E2E: all 17 suites passed. The new system suite passed 29/29.
- A real Uvicorn run with `LOG_FORMAT=json` was checked:
  - one JSON object per line;
  - the database password masked;
  - the query string absent from the log.
- Frontend type check and lint are clean.

### Database Notes

- No schema changes. `nexasales_db` was only read: the start-up connection check during the manual Uvicorn run, and health checks.

### Status

Day 25 completed.

## Day 27 – Security Hardening and Final Documentation

### Objective

Close the remaining security gaps and bring the documentation up to date with the finished platform.

### Work Completed

1. **Sign-in throttling.**
   - Five failed sign-ins for one email within 15 minutes lock that email: `429` with `Retry-After`.
   - The count comes from the existing `LOGIN_FAILED` audit records, so it holds across workers and restarts.
   - A successful sign-in resets it. Refused attempts are audited but not counted.
   - Configurable with `LOGIN_MAX_FAILURES` and `LOGIN_LOCKOUT_MINUTES`.
2. **No account enumeration by timing.** Unknown emails now run the same Argon2 check as wrong passwords.
3. **Production safety checks.** With `APP_ENV=production`, the API refuses to start if:
   - `JWT_SECRET_KEY` is shorter than 32 characters or is the example placeholder; or
   - `DEBUG` is on.
4. **Security headers.**
   - API: `nosniff`, `DENY` framing, `no-referrer`, a permissions policy, and `Cache-Control: no-store` on all API data.
   - Web app: the same headers plus a CSP that blocks framing, plugins, `<base>` and cross-site form posts, plus HSTS. No `X-Powered-By`, and no Uvicorn `server` header in the image.
5. **Dependency security.**
   - New CI job: `pip-audit` and `npm audit --audit-level=high`. Both are currently clean.
   - `.github/dependabot.yml`: weekly updates for pip, npm, GitHub Actions and Docker base images.
6. **E2E.** New `e2e/check_security.mjs`: headers on pages, the gateway and the API, and the throttle message in the real login form. It uses a random unregistered email, so no E2E account is locked.
7. **Docs.**
   - New `docs/security.md`, with a production checklist.
   - Root `README.md` rewritten: features, stack, architecture, Docker and local quick start, testing, structure, and a documentation index.
   - `ci-cd.md`, `e2e/README.md` and `backend/.env.example` updated.

### Test Results

- Backend: 1089 passed, 1 skipped (21 new hardening tests).
- E2E: all 18 suites passed. The new security suite passed 19/19.
- `pip-audit` and `npm audit` found no known vulnerabilities.

### Database Notes

- No schema changes. The throttle reads the existing audit log. `nexasales_db` was not touched.

### Status

Day 27 completed. Day 26 (Azure deployment) waits for access to an Azure subscription.

## Day 28 – Account Access

### Objective

Let people create accounts and let an administrator reset a forgotten password. Until now the web app only had a sign-in page, so a forgotten password locked the owner out.

### Work Completed

1. **`set-password` command.** `python -m app.cli set-password --email X`:
   - asks for the new password twice without showing it;
   - enforces the registration rule of 8–128 characters;
   - stores an Argon2 hash;
   - never prints or logs the password;
   - rejects unknown emails before prompting.

   It works the same inside Docker (`docker compose exec backend ...`).
2. **Create account page (`/register`).**
   - Fields: first and last name, email, and password entered twice. They are checked with the API's rules before sending.
   - A duplicate email is shown on the field. After success, the page says an administrator must assign a role.
   - The login page links to it. `/register` is public, and signed-in users are sent to the dashboard.
3. **Registration route (`/api/auth/register`).**
   - Accepts same-origin requests only.
   - Forwards only the four known fields and starts no session.
   - The existing API rule is unchanged: new accounts have **no role**, so they see the "no role assigned" notice and no business data until an administrator runs `assign-role`.
4. **E2E.** New `e2e/check_register.mjs`.
5. **Docs.** `README.md`, `database-setup.md`, `docker.md`, `frontend-integration.md` and `security.md`.

### Test Results

- Backend: 7 new CLI tests and the permission suite passed (246 tests). The CLI tests cover:
  - a reset followed by a real sign-in;
  - mismatched passwords;
  - length limits;
  - an unknown email;
  - an inactive account.
- E2E: all 19 suites passed. The new create-account suite passed 20/20. It covers:
  - validation;
  - account creation, recorded in the audit log without the password;
  - duplicate emails;
  - signing in without a role and being refused business data;
  - cross-site requests rejected.
- Frontend type check, lint and production build are clean.

### Database Notes

- No schema changes. Test accounts were created only in the test and E2E databases. `nexasales_db` was not touched. To reset your own password, run the `set-password` command yourself.

### Status

Day 28 completed. Azure deployment (Day 26) is postponed until the subscription has credit again.

## Day 29 – User Administration and Audit Gaps

### Objective

Close gaps found by the roadmap audit:
- roles could only be managed from the server command line;
- role changes and sign-outs were missing from the audit log;
- order prices were whatever the client sent.

### Work Completed

1. **User management API (`/users`, ADMIN only).**
   - List accounts with search, a role filter (including `NONE`), a status filter and paging.
   - Read one account, and list the active roles.
   - Replace a user's roles: `PUT /users/{id}/roles` returns what was assigned and revoked.
   - Activate or deactivate an account: `PUT /users/{id}/status`.
   - Rules that protect administrator access, enforced in one service (`app/services/user_admin.py`):
     - you can't remove your own ADMIN role or deactivate yourself;
     - the last active administrator can't lose ADMIN or be deactivated.
2. **Audited role changes.**
   - New audit actions `ROLE_ASSIGNED` and `ROLE_REVOKED` record the account, the role and `via` (`api` or `cli`).
   - `assign-role` and `revoke-role` now use the same service. Their messages are unchanged, and they also refuse to remove the last active administrator.
3. **Audited sign-outs.**
   - New `POST /auth/logout` records `LOGOUT`.
   - The web app's logout route calls it with the session token (best effort), then deletes the cookie.
   - Tokens stay stateless.
4. **Server-side order pricing.**
   - SALES must use the product's catalogue price. When editing an order, they may also keep a price already stored on that order for the same product.
   - MANAGER and ADMIN may agree any price.
   - Other prices get a 422 that names the product and its catalogue price.
   - The order form makes the price read-only for sales staff.
   - The request contract is unchanged.
   - This rule was chosen without an explicit decision and is easy to change: it lives in `PRICE_OVERRIDE_ROLES` and `_check_prices` in `app/api/orders.py`.
5. **Users page (`/users`).**
   - Admin navigation only.
   - Search and filters; edit roles with checkboxes; activate or deactivate with a confirmation.
   - Your own row is marked and can't be deactivated.
   - The audit page shows the three new actions.
6. **E2E.** New `e2e/check_users.mjs`, so `run_all.ps1` now runs 20 suites.
7. **Docs.** `security.md`, `frontend-integration.md`, `database-setup.md` and `README.md`.

### Test Results

- Backend: full suite 1125 passed, 1 skipped (run alone). New tests cover:
  - the users API: access, filters, audited role changes, self and last-admin protection, and deactivation;
  - CLI role auditing;
  - logout auditing;
  - the pricing rule.
- E2E: all 20 suites passed (928 checks). The new users suite passed 38/38.
- Frontend type check, lint and production build are clean.

### Database Notes

- No schema changes; the new audit actions use the existing `action` column. Tests ran only against the test and E2E databases, and `nexasales_db` was not touched.

### Status

Day 29 completed. Azure deployment (Day 26) is still postponed. Remaining audit items:
- refresh tokens;
- region, cohort and turnover analytics, and reports;
- Excel ingestion and customer clustering.

## Day 30 – Refresh Tokens

### Objective

Keep people signed in for a working week without long-lived access tokens. Until now the session ended when the 30-minute access token expired, and nothing could be revoked server-side.

### Work Completed

1. **Session storage (`refresh_tokens`, migration `8e4a6c2d1f57`).**
   - Each sign-in starts a session family.
   - Only a SHA-256 hash of each 256-bit refresh token is stored, with its expiry, use and revocation times, IP address and user agent.
   - A user's finished sessions are removed at their next sign-in.
2. **Rotation and reuse detection (`app/services/refresh_tokens.py`).**
   - Every refresh replaces the token, and a session never lasts beyond `REFRESH_TOKEN_EXPIRE_DAYS` (7) from sign-in.
   - A replaced token presented again within 30 seconds is treated as two browser requests racing: it gets a new access token only.
   - Presented later, it is treated as a copied token: the whole session is revoked and audited as `REFRESH_TOKEN_REUSED`.
3. **API.**
   - Login also returns `refresh_token` and `refresh_expires_at`. These are additive; existing fields are unchanged.
   - New public `POST /auth/refresh`.
   - `POST /auth/logout` accepts the refresh token and ends that session only, never another user's.
   - Deactivating an account (Users page or API) and `set-password` end all of the user's sessions.
4. **Web app.**
   - The refresh token is kept in a second HttpOnly, SameSite=Strict cookie.
   - `proxy.ts` (page loads) and the gateway (API calls) exchange an access token that has expired or has under a minute left, and store the new tokens.
   - The gateway retries a 401 once after a refresh.
   - Sign-out sends the refresh token for revocation and removes both cookies.
   - The audit page labels the new event.
5. **E2E.** New `e2e/check_session.mjs`, so `run_all.ps1` now runs 21 suites. Access-token expiry is simulated by removing or forging the access cookie.
6. **Docs.** `security.md`, `frontend-integration.md`, `database-setup.md`, `README.md` and `.env.example`.

### Test Results

- Backend: full suite 1163 passed, 1 skipped (run alone). New tests cover:
  - hashing;
  - session length;
  - rotation;
  - the grace period;
  - reuse revocation and its audit;
  - per-session sign-out;
  - deactivation and password-reset revocation;
  - bad requests;
  - tokens never written to the audit log.
- E2E: all 21 suites passed (898 checks). The new session suite passed 30/30.
- Frontend type check, lint and production build are clean.

### Database Notes

- New table `refresh_tokens`. Run `alembic upgrade head` on your own database before signing in; until then, signing in fails. Docker runs the migration itself (`RUN_MIGRATIONS=true`).
- `nexasales_db` was not touched by these changes or tests.

### Status

Day 30 completed. Azure deployment (Day 26) is still postponed. Remaining audit items:
- region, cohort and turnover analytics, and reports;
- Excel ingestion and customer clustering.

## Day 31 – Region, Cohort and Turnover Analytics, and Reports

### Objective

Cover the analytics the requirements list but the platform didn't have yet: sales by region, cohort analysis and inventory turnover. Also add a Reports view that people can download or print.

### Work Completed

1. **Sales by region (`GET /analytics/regions`).**
   - Non-cancelled order value, orders and customers by country, state or city.
   - Orders store their delivery address as free text, so each customer's region comes from their address book: the default shipping address first, then any default, any shipping address, then the oldest.
   - Customers without an address are reported as Unknown. Place names are grouped ignoring case and spaces.
2. **Cohort retention (`GET /analytics/cohorts`).**
   - Customers are grouped by the UTC month of their first non-cancelled order.
   - Each later month shows active customers, retention % and order value.
   - A size-weighted average row covers each month offset.
   - Options: `months` 1–36 and `month_to`.
3. **Inventory turnover (`GET /analytics/inventory-turnover`).**
   - Opening and closing stock are reconstructed from the inventory ledger.
   - Units sold are order sales net of order returns.
   - Reports average stock, turnover and days of inventory; value figures use the current cost price.
   - Defaults to 90 days; sort slowest or fastest first.
4. **Reports page (`/reports`, every role).**
   - Reports: the three new ones plus sales by product, customer, category and salesperson.
   - Each table has a note defining its figures.
   - CSV download: raw numbers, UTF-8 with BOM, and text that a spreadsheet would run as a formula is prefixed with `'`.
   - Print view without the app navigation.
   - Cohort retention is shaded on a single blue scale, with the percentage in every cell.
   - Fixed during testing: after switching reports, the previous report's rows could briefly show under the new title (and be downloaded). Each table is now tied to the selection it was built for.
5. **E2E.** New `e2e/check_reports.mjs`, so `run_all.ps1` now runs 22 suites.
6. **Docs.** `analytics.md` (definitions for all three), `frontend-integration.md` and `README.md`.

### Test Results

- Backend: full suite 1197 passed, 1 skipped (run alone). 34 new tests in `tests/test_analytics_reports.py` cover:
  - region grouping, address choice and levels;
  - cohort offsets, UTC months and weighted averages;
  - turnover from the ledger, including returns, damage and sold-out stock;
  - sorting, defaults, roles and validation.
- E2E: all 22 suites passed (944 checks). The new reports suite passed 34/34.
- Frontend type check, lint and production build are clean.

### Database Notes

- No schema changes. Everything is computed from existing orders, addresses and the inventory ledger. `nexasales_db` was not touched.

### Status

Day 31 completed. Azure deployment (Day 26) is still postponed. Remaining audit item: Excel ingestion and customer clustering.

## Day 32 – Excel Imports and Customer Clustering

### Objective

Close the last open audit items: Excel ingestion, and customer clustering in addition to the rule-based RFM segments.

### Work Completed

1. **Excel reader (`app/services/xlsx.py`).**
   - Reads the first worksheet of an `.xlsx` workbook with Python's standard library only, so no new dependency.
   - Handles shared, inline and rich-text strings, formula results, booleans and sparse cells.
   - Numbers are trimmed to Excel's 15 significant digits, so 19.99 stays `19.99`.
   - Treats uploads as untrusted. It refuses `.xls`, workbooks over 5 MB, zip bombs (each part and the total are size-limited), DOCTYPE/entity declarations, sheet paths outside the workbook and more than 200 columns.
2. **Excel imports.**
   - `POST /imports/{resource}` takes an optional `file_type` (`csv` by default, or `xlsx` with the workbook base64-encoded). Existing CSV callers are unchanged.
   - The CSV and Excel parsers now share one header/row step, so both get the same checks. Excel errors cite spreadsheet row numbers.
   - The Data import page accepts `.xlsx` and explains why `.xls` is refused.
3. **Customer clustering (`GET /analytics/clusters`, `/analytics/clusters/customers`, every role).**
   - Deterministic k-means in pure Python on standardised recency, log order count and log spend.
   - k is the caller's choice (2–8) or picked automatically by silhouette score (2–6, on a sample of at most 600 customers).
   - Clusters are numbered by spend, and each profile names only clear differences from the average customer ("Typical customers" otherwise).
   - About 2 seconds for 5,000 customers, after reusing the sample's distances across every k.
   - A **Clusters** panel on the Customer segments page shows:
     - the clusters, with the silhouette score in words;
     - a choice of k;
     - each cluster's customers.
   - Results loaded for an earlier day or k are never shown.
   - Fixed during testing: the first profiles called the cluster holding 99% of the E2E customers "low spenders" because its averages were a hair below the mean.
4. **E2E.**
   - New `e2e/check_excel_clusters.mjs` builds real workbooks with a small zip writer. `run_all.ps1` now runs 23 suites.
   - Two intermittent failures in the session suite turned out to be test races:
     - Two access tokens issued in the same second are identical.
     - A request from the still-open page refreshed the session and overwrote the revoked refresh cookie the test had just set.
   - Both are fixed in the test. The app behaved correctly in both cases.
5. **Docs.** `data-engineering.md`, `analytics.md`, `frontend-integration.md` and `README.md`.

### Test Results

- Backend: full suite 1247 passed, 1 skipped (run alone). 50 new tests:
  - `tests/test_xlsx.py`: values, layout and hostile files;
  - `tests/test_imports.py`: Excel imports through the API;
  - `tests/test_clusters.py`: k-means, silhouette, profiles, endpoints, roles and validation.
- E2E: all 23 suites passed (968 checks). The new suite passed 34/34, and the session suite passed six runs in a row after the fix.
- Frontend type check, lint and production build are clean.

### Database Notes

- No schema changes. Clusters are computed on request from existing orders and never stored. `nexasales_db` was not touched.

### Status

Day 32 completed. Every audit item is now done except the Azure deployment (Day 26), which is still postponed until a cloud subscription is available.
