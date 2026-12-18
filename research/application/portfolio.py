#!/usr/bin/env python3
"""AE01 portfolio financial reporting on top of projects.py.

Read-only module: builds a deterministic per-project financial report from
each project's LATEST estimate revision using the existing RA08 financial
calculation (approved change orders included, signed losses preserved).

Per-project rows contain: project_id, name, stage, revision, revenue_cents,
direct_cost_cents, gross_profit_cents, margin_bps, tax_cents and
total_with_tax_cents. Aggregate totals sum the monetary values; the aggregate
margin is recomputed from total gross profit over total revenue with the same
signed rounding rules (NOT an average of individual margins). Projects without
any saved estimate are listed separately under `skipped`.

No records are ever created, updated or deleted by this module.
"""

from ra08_core import LIFECYCLE_STAGES, margin_bps


def build_portfolio_report(store, stage=None):
    """Build the portfolio financial report dict from a ProjectStore.

    `stage` optionally restricts the report to projects in that lifecycle
    stage; unknown stages raise ValueError (HTTP 400 at the API layer).
    Rows are sorted deterministically by project_id. Raises ValueError for
    invalid input only — never mutates the store.
    """
    if stage is not None:
        if not isinstance(stage, str) or stage.strip() not in LIFECYCLE_STAGES:
            raise ValueError(
                f"stage: must be one of {', '.join(LIFECYCLE_STAGES)}")
        stage = stage.strip()

    projects = store.list_projects()
    rows = []
    skipped = []
    for project in projects:  # list_projects is sorted by project_id
        pid = project["project_id"]
        detail = store.get_project(pid)
        if stage is not None and detail["stage"] != stage:
            continue  # filtered out entirely: not reported, not skipped
        if not store.list_revisions(pid):
            skipped.append({"project_id": pid, "name": project["name"],
                            "stage": detail["stage"]})
            continue
        summary = store.get_financial_summary(pid)  # latest revision
        rows.append({
            "project_id": pid,
            "name": project["name"],
            "stage": detail["stage"],
            "revision": summary["revision"],
            "revenue_cents": summary["revenue_cents"],
            "direct_cost_cents": summary["direct_cost_cents"],
            "gross_profit_cents": summary["gross_profit_cents"],
            "margin_bps": summary["margin_bps"],
            "tax_cents": summary["tax_cents"],
            "total_with_tax_cents": summary["total_with_tax_cents"],
        })

    totals = {
        "revenue_cents": sum(r["revenue_cents"] for r in rows),
        "direct_cost_cents": sum(r["direct_cost_cents"] for r in rows),
        "gross_profit_cents": sum(r["gross_profit_cents"] for r in rows),
        "tax_cents": sum(r["tax_cents"] for r in rows),
        "total_with_tax_cents": sum(r["total_with_tax_cents"] for r in rows),
        "projects_reported": len(rows),
        "projects_skipped": len(skipped),
    }
    totals["margin_bps"] = margin_bps(totals["gross_profit_cents"],
                                      totals["revenue_cents"])

    return {
        "projects": rows,
        "totals": totals,
        "skipped": skipped,
    }