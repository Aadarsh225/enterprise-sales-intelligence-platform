# Data Engineering: CSV and Excel Imports and Data Quality

This guide covers loading customers and products from CSV files or Excel workbooks, and checking the quality of the data in NexaSales. Both work through the web app and the API; CSV imports also run from the command line.

## 1. CSV and Excel imports

### How an import runs

1. **Parse.** The file is either UTF-8 CSV or an Excel `.xlsx` workbook (Day 32), with a header row. Column names ignore case and surrounding spaces. Blank lines are skipped.
   - **CSV:** a byte-order mark is allowed. Values may be quoted, so commas inside quotes are kept.
   - **Excel:** only the first worksheet is read, and its rows go through exactly the same checks as a CSV. Row numbers in errors are the spreadsheet's own row numbers. Formula cells count as their last calculated value. Numbers are read as Excel shows them: to 15 significant digits, so 19.99 stays `19.99`. TRUE/FALSE cells read as `true`/`false`. Older `.xls` files are not supported; save them as `.xlsx` or CSV.
2. **Normalize.** Every value is trimmed and empty cells count as "not given". Booleans accept `true/false`, `yes/no`, `y/n` and `1/0`.
3. **Validate.** Each row is checked with the same rules as the API, plus:
   - categories and suppliers must already exist;
   - codes and SKUs must not already exist, in the database or earlier in the same file.
4. **Load.** A dry run writes nothing. A real run writes every valid row in one transaction, but only when no row has errors, unless invalid rows are skipped.

Every run, including dry runs, is recorded in the `import_batches` table. It keeps the status, the row counts and up to 500 row errors. Created records also appear in the audit log, attributed to the person who ran the import.

| Status | Meaning |
|---|---|
| `VALIDATED` | A dry run. Nothing was written. |
| `IMPORTED` | Rows were written. |
| `REJECTED` | A real run that wrote nothing because rows had errors. |

The whole file is refused, and no batch is recorded, when:
- it is empty or has no data rows;
- it has more than 5,000 rows;
- columns are unknown, duplicated or missing;
- it is not valid CSV or not UTF-8;
- it is not a readable `.xlsx` workbook, or the workbook is larger than 5 MB.

Workbooks are read with Python's standard library only, with no extra dependency. Each workbook is treated as untrusted:
- the archive and each part read from it are size-limited, which guards against zip bombs;
- XML with a DOCTYPE or entity declarations is refused;
- only the parts that hold cell values are opened. Macros, external links and embedded objects are never read.

### Customers file

| Column | Required | Notes |
|---|---|---|
| `customer_code` | yes | 3–30 characters, unique |
| `customer_type` | yes | `BUSINESS` or `INDIVIDUAL` (any case) |
| `company_name` | no | up to 200 characters |
| `first_name`, `last_name` | no | up to 100 characters each |
| `email` | no | a valid email address |
| `phone` | no | up to 30 characters |
| `is_active` | no | default `true` |

### Products file

| Column | Required | Notes |
|---|---|---|
| `product_code` | yes | 3–30 characters, unique |
| `name` | yes | 2–200 characters |
| `unit_price`, `cost_price` | yes | greater than 0, at most 2 decimals |
| `description` | no | |
| `category` | no | an existing category **name** (any case) |
| `supplier` | no | an existing supplier **code** (any case) |
| `sku` | no | unique |
| `quantity_on_hand` | no | default 0. A positive quantity is recorded in the stock ledger as "Opening stock (CSV import)". |
| `is_active` | no | default `true` |

### In the web app

Open **Data import** (ADMIN and MANAGER):
1. Choose the records type and a CSV or `.xlsx` file. **Template** downloads the header row as CSV; Excel opens it, and you can save it as `.xlsx`.
2. Click **Validate** to see the row counts and any problem, by line and column.
3. Click **Import N rows**. If some rows failed, click **Import N valid rows, skip M** instead.

The history below the form lists every run.

### From the command line

Run these from `backend/` with the virtual environment active. They use the database configured in `backend/.env`.

```powershell
python -m scripts.import_csv customers .\customers.csv                    # validate only
python -m scripts.import_csv products .\products.csv --commit             # load if every row is valid
python -m scripts.import_csv products .\products.csv --commit --skip-invalid
python -m scripts.import_csv customers .\customers.csv --commit --user admin@example.com
```

The exit code tells you the outcome:
- `0`: validated or imported;
- `1`: rows were rejected;
- `2`: the file or the arguments could not be used.

### Through the API

`POST /api/v1/imports/{customers|products}` with this JSON body:

```json
{"file_name": "customers.csv", "content": "<the CSV text>", "dry_run": true, "skip_invalid": false}
```

For a workbook, add `"file_type": "xlsx"` and send the file base64-encoded as `content`. The body is limited to 2,000,000 characters, which is about 1.5 MB of workbook. Content that is not valid base64 gets 422. `file_type` defaults to `csv`, so existing callers are unaffected. The command-line tool reads CSV only.

See `docs/frontend-integration.md` for the history and template endpoints.

## 2. Data-quality checks

The checks only read data. Each check is a query for the records that break a rule. It reports how many records it examined, how many fail, and up to five examples.

| Entity | Check | Severity |
|---|---|---|
| Customers | Business customers without a company name | warning |
| Customers | Individual customers without a first or last name | warning |
| Customers | Active customers with neither email nor phone | warning |
| Customers | Customers sharing an email address (ignoring case) | warning |
| Products | Active products priced below cost | warning |
| Products | Products without a category | warning |
| Products | Products without a supplier | warning |
| Products | Inactive products still holding stock | warning |
| Inventory | Stock on hand that differs from the sum of the stock ledger | error |
| Orders | Subtotal different from the sum of the lines, or total different from subtotal − discount + tax | error |
| Orders | Orders without items | error |
| Orders | Completed payments above the order total | error |
| Orders | Delivered orders not paid in full | warning |
| Employees | Active employees in inactive departments | warning |

**Errors** mean the data contradicts itself. **Warnings** mean a record is valid but incomplete or suspicious.

Products created before the stock ledger existed (Day 15) have no opening-stock entry. The inventory check reports them until an adjustment is recorded.

You can run the checks in three ways:
- **Web app:** the **Data quality** page (ADMIN, MANAGER, ANALYST), with a "failing checks only" filter.
- **API:** `GET /api/v1/data-quality`, or `?entity=orders` for one entity.
- **Command line:** run `python -m scripts.data_quality_report` from `backend/`. Add `--entity` to limit it to one entity or `--json` for JSON output. It exits with `1` when an error-severity check fails, so it can gate a pipeline. Warnings alone exit with `0`.
