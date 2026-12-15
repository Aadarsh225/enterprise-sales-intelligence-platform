# Run every end-to-end check suite in order and report a combined result.
# Requires the E2E backend on :8001 and the Next.js frontend on :3001 (see README.md).
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $here "..\backend\venv\Scripts\python.exe"

$suites = @(
    @{ Name = "auth"; Command = { & $python (Join-Path $here "check_auth.py") } },
    @{ Name = "dashboard"; Command = { node (Join-Path $here "check_dashboard.mjs") } },
    @{ Name = "customers"; Command = { node (Join-Path $here "check_customers.mjs") } },
    @{ Name = "customer-records"; Command = { node (Join-Path $here "check_customer_records.mjs") } },
    @{ Name = "products"; Command = { node (Join-Path $here "check_products.mjs") } },
    @{ Name = "catalog"; Command = { node (Join-Path $here "check_catalog.mjs") } },
    @{ Name = "orders"; Command = { node (Join-Path $here "check_orders.mjs") } },
    @{ Name = "payments"; Command = { node (Join-Path $here "check_payments.mjs") } },
    @{ Name = "inventory"; Command = { node (Join-Path $here "check_inventory.mjs") } },
    @{ Name = "organization"; Command = { node (Join-Path $here "check_organization.mjs") } },
    @{ Name = "audit"; Command = { node (Join-Path $here "check_audit.mjs") } },
    @{ Name = "data"; Command = { node (Join-Path $here "check_data.mjs") } },
    @{ Name = "analytics"; Command = { node (Join-Path $here "check_analytics.mjs") } },
    @{ Name = "insights"; Command = { node (Join-Path $here "check_insights.mjs") } },
    @{ Name = "reports"; Command = { node (Join-Path $here "check_reports.mjs") } },
    @{ Name = "excel-clusters"; Command = { node (Join-Path $here "check_excel_clusters.mjs") } },
    @{ Name = "system"; Command = { node (Join-Path $here "check_system.mjs") } },
    @{ Name = "security"; Command = { node (Join-Path $here "check_security.mjs") } },
    @{ Name = "register"; Command = { node (Join-Path $here "check_register.mjs") } },
    @{ Name = "users"; Command = { node (Join-Path $here "check_users.mjs") } },
    @{ Name = "session"; Command = { node (Join-Path $here "check_session.mjs") } },
    @{ Name = "rbac"; Command = { node (Join-Path $here "check_rbac.mjs") } },
    @{ Name = "ux"; Command = { node (Join-Path $here "check_ux.mjs") } }
)

$failed = @()
foreach ($suite in $suites) {
    Write-Host "`n######## $($suite.Name) ########"
    & $suite.Command
    if ($LASTEXITCODE -ne 0) { $failed += $suite.Name }
}

if ($failed.Count -gt 0) {
    Write-Host "`nFAILED suites: $($failed -join ', ')"
    exit 1
}
Write-Host "`nAll $($suites.Count) suites passed."
