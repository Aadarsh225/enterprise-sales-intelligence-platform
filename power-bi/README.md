# Power BI

Files for connecting Power BI to NexaSales. The full guide is in
[`docs/power-bi.md`](../docs/power-bi.md).

| File | Purpose |
|---|---|
| `create_bi_reader.sql` | Creates the read-only `nexasales_bi` database login (password set interactively) |
| `nexasales.pbids` | Double-click to open Power BI Desktop connected to `localhost:5432 / nexasales_db` |
| `measures.dax` | DAX measures for the Executive Sales, Customer Intelligence and Inventory dashboards |

Offline alternative: `python -m scripts.export_bi --out ..\bi-export` (from `backend/`).
