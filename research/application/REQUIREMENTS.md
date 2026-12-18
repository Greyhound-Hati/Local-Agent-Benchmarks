# RA12 — ACTUAL JOB COSTING AND PAYMENT TRACKING

Follow OPENMONO.md and extend the existing contractor management application into a practical job-costing and payment-tracking system.

Inspect the existing architecture, migrations, financial calculations, API conventions, frontend and tests before implementing changes.

## OBJECTIVES

### 1. Actual job costs

Allow users to record actual project expenses using these categories:
- materials
- labor
- subcontractors
- other

Each entry must have a unique transaction reference within the project's expense ledger, a project identifier, category, description, transaction date and positive integer-cent amount.

### 2. Customer payments

Allow users to record payments against projects, including deposits, progress payments and final payments.

Each payment must have a unique transaction reference within the project's payment ledger, transaction date, description and positive integer-cent amount.

### 3. Financial reporting

Keep estimated costs and actual costs separate.

Return a project job-cost report with these exact fields:

project_id
revision
revenue_cents
estimated_direct_cost_cents
actual_cost_cents
cost_variance_cents
actual_gross_profit_cents
actual_margin_bps
total_with_tax_cents
payments_received_cents
balance_due_cents

Use the existing financial summary for revenue, estimated direct costs and total including tax.

Calculate:
- actual_cost_cents = sum of actual recorded expenses
- cost_variance_cents = estimated direct costs minus actual costs
- actual_gross_profit_cents = revenue minus actual costs
- actual_margin_bps = actual gross profit divided by revenue in basis points, using existing signed rounding rules
- zero revenue produces a zero margin
- payments_received_cents = sum of recorded payments
- balance_due_cents = total including tax minus payments received

Preserve negative profits, negative variances and negative balances representing overpayments.

### 4. Data integrity

Implement repeatable additive database migrations.

Historical estimate revisions, room lines, change orders and existing financial reports must remain unchanged.

Expense and payment entries are immutable. An identical repeated transaction reference is idempotent; a conflicting submission must be rejected atomically.

Reject malformed inputs, unknown projects, invalid dates, unsupported categories, and nonpositive amounts.

Reject job-cost reporting for projects without an estimate.

Do not use floating-point arithmetic for monetary calculations.

### 5. API and frontend

Expose project expense and payment creation and listing endpoints, plus a read-only job-cost report endpoint.

Follow existing HTTP conventions and percent-encoded project identifier handling.

Extend the existing dashboard with a usable interface for entering expenses, recording payments and viewing estimated-versus-actual profitability and outstanding balances.

Keep the application local-only and preserve existing restrictions.

### 6. Validation

Create automated tests covering:
- migration from the existing database schema
- repeatable migrations
- exact arithmetic
- profitable and loss-making projects
- actual costs exceeding estimates
- partial payments and overpayments
- idempotent submissions
- conflicting transaction rejection
- malformed input and atomic failure
- project isolation
- persistence after database reopening
- read-only reporting
- preservation of historical estimates
- HTTP integration

Run the complete existing unit and acceptance regression suites, the new tests, and stress_ra05.py.

Use synthetic test data only.

Preserve all existing independent acceptance graders and OPENMONO.md.

Do not install dependencies, alter agent configuration, or modify unrelated functionality.

Document all verified results, files changed, API contracts, and remaining limitations in RA12-FINAL.md.

Work independently. Aim for completion within 30 minutes, but prioritize correctness over speed.

Stop once the complete requested implementation has been appropriately validated.
