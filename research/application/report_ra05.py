#!/usr/bin/env python3
"""RA05 reporting module: latest-estimate summaries in integer cents.

Builds a report over every project in a ProjectStore, using each project's
latest saved estimate revision. All money values are integer cents and the
final total follows  total = materials + labor + overhead - discount.

Public API:
    build_report(store) -> dict with "projects" (per-project summaries sorted
        by project ID) and "totals" (grand totals across reported projects).
    format_report(report) -> human-readable text summary.

Projects without any saved estimate are listed under "skipped" instead of
failing the whole report. Standard library only.
"""


def build_report(store):
    """Summarize the latest estimate of every project in `store`."""
    projects = []
    skipped = []
    for summary in store.list_projects():
        pid = summary["project_id"]
        try:
            est = store.get_estimate(pid)  # default: latest revision
        except ValueError:
            skipped.append({"project_id": pid, "name": summary["name"],
                            "reason": "no estimates saved"})
            continue
        projects.append({
            "project_id": pid,
            "name": summary["name"],
            "revision": est["revision"],
            "material_cents": est["material_cents"],
            "labor_cents": est["labor_cents"],
            "overhead_cents": est["overhead_cents"],
            "discount_cents": est["discount_cents"],
            "total_cents": est["total_cents"],
        })

    totals = {
        "projects_reported": len(projects),
        "projects_skipped": len(skipped),
        "material_cents": sum(p["material_cents"] for p in projects),
        "labor_cents": sum(p["labor_cents"] for p in projects),
        "overhead_cents": sum(p["overhead_cents"] for p in projects),
        "discount_cents": sum(p["discount_cents"] for p in projects),
        "total_cents": sum(p["total_cents"] for p in projects),
    }
    return {"projects": projects, "skipped": skipped, "totals": totals}


def format_report(report):
    """Render a report dict as aligned plain text (integer cents)."""
    lines = ["RA05 project estimate report", "=" * 40]
    for p in report["projects"]:
        lines.append(
            f"{p['project_id']} ({p['name']}) rev {p['revision']}: "
            f"materials={p['material_cents']} labor={p['labor_cents']} "
            f"overhead={p['overhead_cents']} discount=-{p['discount_cents']} "
            f"total={p['total_cents']}")
    for s in report["skipped"]:
        lines.append(f"{s['project_id']} ({s['name']}): skipped — {s['reason']}")
    t = report["totals"]
    lines.append("-" * 40)
    lines.append(
        f"TOTALS over {t['projects_reported']} projects "
        f"({t['projects_skipped']} skipped): "
        f"materials={t['material_cents']} labor={t['labor_cents']} "
        f"overhead={t['overhead_cents']} discount=-{t['discount_cents']} "
        f"total={t['total_cents']}")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    from projects import ProjectStore

    if len(sys.argv) != 2:
        print("usage: python3 report_ra05.py DB_PATH", file=sys.stderr)
        sys.exit(2)
    store = ProjectStore(sys.argv[1])
    try:
        print(format_report(build_report(store)))
    finally:
        store.close()