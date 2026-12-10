---
name: gmns-convert
description: Convert GMNS (or any corral) data between csv, parquet, duckdb, and zip-csv formats. Use when the user has data in one storage format and needs another — e.g. CSVs to parquet for a faster pipeline, or duckdb to CSV for sharing.
---

# gmns-convert

Use this skill when the user has GMNS (or generic Frictionless) data in one
format and wants it in another: CSV folders, Parquet files, DuckDB
databases, or zipped CSV bundles. The validation and authoring skills
should not be your first stop for this — `gmns-convert` is purely about
round-tripping a `Package` between storage backends.

All format conversion preserves the `datapackage.json` schema, so a
round-trip is lossless for typed columns. (Notable exception: WKT geometry
columns survive any format; native geo types are not normalized.)

## Workflow

1. **Confirm the source is valid first.** A bad source produces a bad
   destination. Run `netstead info <src>` (or `corral info <src>` for a
   non-GMNS package) to be sure the tables read cleanly.
2. **Pick the destination format:**
   - **CSV folder** — human-readable, diff-friendly, slow on big tables
   - **Parquet folder** — fastest reads, typed, smaller on disk; preferred
     for pipelines
   - **DuckDB** — single-file database, great for ad-hoc SQL queries
   - **Zip CSV** — single-file portable bundle; nice for email/uploads
3. **Run the convert command.** `netstead convert` and `corral convert`
   are the same command. The format is inferred from the destination's
   extension (`.duckdb`, `.zip`; a bare directory becomes Parquet) or set
   with `--format csv|parquet|duckdb|zipcsv`:
   ```bash
   netstead convert <src> <dest> --format parquet
   ```
4. **Validate the destination.** `netstead validate <dest>` (or
   `corral validate <dest>`) after every conversion. A round-trip should
   produce no new issues.

## Format choice cheat-sheet

| Use case                              | Pick     |
| ------------------------------------- | -------- |
| Sharing with a non-Python collaborator | CSV zip  |
| Loading into a pipeline               | Parquet  |
| Interactive SQL exploration           | DuckDB   |
| Version-controlled in git             | CSV      |
| Largest networks (>10M links)         | Parquet  |

## Example: Leavenworth CSV → Parquet round-trip

Using the bundled Leavenworth fixture:

```bash
netstead convert \
    packages/netstead/netstead/fixtures/leavenworth/csv \
    ./leavenworth_parquet \
    --format parquet --json
# {"source": "...", "dest": "./leavenworth_parquet", "format": "parquet",
#  "engine": "IbisEngine", "table_count": 9, "total_rows": 1239}

netstead validate ./leavenworth_parquet --json | jq '[.issues[] | select(.severity == "error")] | length'
# 0
```

`validate --json` emits `{"header": ..., "issues": [...]}`; count or
filter the `issues` list by `severity`.

Programmatic equivalent:

```python
from corral import Package

src = Package.from_source("packages/netstead/netstead/fixtures/leavenworth/csv")
src.write("./leavenworth_parquet", format="parquet")

# Round-trip check
dst = Package.from_source("./leavenworth_parquet")
assert not dst.validate().has_errors
```

## Example: CSV → DuckDB for ad-hoc SQL

```python
from corral import Package

pkg = Package.from_source("./my_network")
pkg.write("./my_network.duckdb", format="duckdb")
```

```bash
duckdb ./my_network.duckdb \
  "SELECT facility_type, COUNT(*) AS n
     FROM link
    GROUP BY 1
    ORDER BY n DESC;"
```

## Example: zip a package for sharing

```python
from corral import Package

Package.from_source("./my_network").write("./my_network.zip", format="zip")
```

`format="zip"` is an alias for `"zipcsv"`. The recipient runs
`netstead validate my_network.zip` directly against the zip — no unpack
step needed.

## Pitfalls

- **Write to a fresh destination.** `write()` raises `FileExistsError`
  for an existing destination unless you pass `overwrite=True`; the
  `convert` command has no overwrite flag, so delete the old output first
  or pick a new path. An overwrite is staged beside the destination and
  swapped in when complete, so a failed write leaves the old copy intact.
- **Parquet column types are stricter than CSV.** A CSV column that happens
  to be all integers but is declared `string` will write a string column.
  If you want typed numeric output, fix the schema first.
- **DuckDB writes one file** — losing the file loses everything. CSV/Parquet
  directories degrade more gracefully under partial corruption.
- **Geometry encoding depends on the writer.** `netstead.Network.write(...,
  format="parquet")` writes geometry tables as GeoParquet (WKB with `geo`
  metadata) and CSV as WKT text. The `convert` command and a bare
  `corral.Package` keep geometry as WKT text in every format.

## See also

- `corral-validate` — validate before and after conversion
- `gmns-validate` — GMNS-specific checks on the converted output
- `packages/corral/corral/io/` — read/write backends per format
