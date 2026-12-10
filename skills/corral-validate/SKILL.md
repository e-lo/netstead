---
name: corral-validate
description: Validate any Frictionless-aligned tabular data package using the corral CLI. Use when the user has a directory with datapackage.json + table files (CSV/Parquet) and wants schema, type, and foreign-key validation — independent of GMNS.
---

# corral-validate

Use this skill when a user points at a folder, zip, or DuckDB file containing a
Frictionless `datapackage.json` and asks "is this valid?", "what's wrong with
this data?", or wants to gate a pipeline on schema conformance.

`corral` is the generic Frictionless validation engine that underpins
`netstead`. It knows nothing about GMNS — it validates whatever schema your
`datapackage.json` declares. If the user's question is specifically about GMNS
semantics (lane counts, network connectivity, etc.), use the `gmns-validate`
skill instead.

## Workflow

1. **Locate the source.** A corral source is one of:
   - A directory of table files (CSV or Parquet), ideally with a
     `datapackage.json` at its root
   - A `.zip` (or `.csv.zip`) of CSVs, with or without a `datapackage.json`
   - A `.duckdb` file (one table per resource)
   - A single CSV or Parquet file, or a remote URL (`s3://`, `https://`, ...)

   Without a `datapackage.json` there is no schema to check against: the
   tables load with inferred types and the report carries one
   `structural.spec_missing` info plus a `structural.unexpected_resource`
   warning per table. In Python, pass `spec=` to point at a descriptor
   elsewhere.
2. **Run `corral info` first** to confirm corral can read the package
   and see which tables it found. This catches missing files, bad JSON, or
   wrong working directory before the slower validation pass.
3. **Run `corral validate <source> --json`** and capture stdout. The JSON
   shape is one document with a header line and the issue list:
   ```json
   {
     "header": "validation report: ./my_package",
     "issues": [
       {"severity": "error", "category": "schema", "code": "schema.required",
        "message": "...", "table": "link", "column": "from_node_id", "row": 14,
        "fix_hint": "...", "extra": {}}
     ]
   }
   ```
   The command exits non-zero when any `error` fires.
4. **Group issues by severity.** Always surface `error` first, then
   `warning`, then `info`. Within severity, group by `code` so the user sees
   "23 of these, all the same root cause" rather than a 200-line wall.
5. **Map common codes to remedies:**
   - `schema.required` → required column missing or null; check the source
     export
   - `schema.type` → cell can't parse as declared type; usually empty strings
     vs nulls, or commas in numeric fields
   - `schema.enum` → value outside the allowed list; check schema vs source
     vocabulary
   - `schema.unique` → duplicate values in a unique column or primary key
   - `fk.missing_target` → foreign key points at an id that doesn't exist in
     the parent table; usually a join key drift or stale export
   - `fk.unverifiable` → the FK's target table isn't in the package, so it
     can't be checked
   - `structural.missing_required_resource` → a table the spec requires is
     absent
   - `structural.missing_file` → `datapackage.json` declares a table whose
     file isn't on disk
6. **Suggest the next step.** There are no severity or table filter flags;
   filter the JSON with `jq` (`select(.severity == "error")`,
   `select(.table == "link")`). Without `--json`, the table folds repeated
   structural findings into one row; `--all` lists every finding.

## Example

Validate a package, count issues by code, print top offenders:

```bash
# Quick sanity check
corral info ./my_package

# Full validation, JSON output piped to jq
corral validate ./my_package --json \
  | jq '.issues | group_by(.code) | map({code: .[0].code, count: length})'
```

Example output:

```json
[
  {"code": "fk.missing_target", "count": 47},
  {"code": "schema.required", "count": 3},
  {"code": "schema.type", "count": 1}
]
```

Interpretation:

- 47 `fk.missing_target` from one table almost always means a join column was
  renamed or an upstream filter dropped rows. Don't fix 47 rows by hand —
  re-run the export.
- 3 `schema.required` is fixable inline; tell the user which rows.
- 1 `schema.type` is usually a single dirty cell; show the row and column.

For Python integration:

```python
from corral import Package
from corral.reports import Severity

pkg = Package.from_source("./my_package")
report = pkg.validate()  # ValidationReport
print(report.has_errors, report.is_clean, report.to_dict()["summary"])
for issue in report.issues:
    if issue.severity is Severity.ERROR:
        print(issue.code, issue.table, issue.row, issue.message)
```

`report.to_dict()["summary"]` holds the counts:
`{"error": N, "warning": N, "info": N, "data_quality": N, "is_clean": bool}`.

## Severity guidance

- `error` — schema violation; downstream consumers will break. Block the
  pipeline.
- `warning` — likely-bad data that still parses; surface to the user but
  don't block.
- `info` — advisory; e.g. "optional resource is not present".

When reporting to the user, never say "the data is valid" if there are
warnings. Say "0 errors, N warnings — here's what to look at."

## See also

- `gmns-validate` — GMNS-specific schema and quality codes
- `gmns-convert` — convert between corral-readable formats
- Frictionless Data spec: <https://specs.frictionlessdata.io/>
- Repo docs: `packages/corral/README.md`
