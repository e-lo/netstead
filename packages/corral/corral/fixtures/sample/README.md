# corral sample fixture — books / authors / venues

## What this is

A tiny, deliberately-generic Frictionless data package bundled inside the `corral` wheel. Three tables (`author`, `venue`, `book`) with two foreign-key relationships and one WKT geometry column. The rows themselves are a few KB; the whole directory is about 1 MB, almost all of it the DuckDB file's fixed overhead.

Used by `corral`'s own doctests and docs examples so the engine surface (Package / Table / view / FK validator / format adapters) can demonstrate itself without importing any domain package.

## Why it exists separate from `netstead.fixtures.leavenworth`

`netstead` ships its own canonical example fixture — the Leavenworth, WA GMNS network. That fixture is fine for netstead's own doctests, but it's a GMNS network: importing it from corral's doctests would make `corral` look like a GMNS tool and would create an upward dependency from the generic engine to a specific domain layer.

The repo enforces this with an import-linter contract:

```toml
[[tool.importlinter.contracts]]
name = "corral must not depend on netstead"
type = "forbidden"
source_modules = ["corral"]
forbidden_modules = ["netstead"]
```

So corral needs its own bundled fixture. This is it. The domain is books-and-bookstores precisely to make the composition boundary visible — a developer reading `corral.Package.from_source.__doc__` should immediately see that corral is a generic engine, not a transportation tool.

## Contents

| Table    | Rows | Notes                                                                     |
| -------- | ---- | ------------------------------------------------------------------------- |
| `author` | 5    | `id` (PK), `name`, `country`                                              |
| `venue`  | 4    | `id` (PK), `name`, `geometry` (WKT POINT in EPSG:4326)                    |
| `book`   | 10   | `id` (PK), `title`, `author_id` (FK), `published_year`, `venue_id` (FK)   |

Foreign keys:

- `book.author_id -> author.id`
- `book.venue_id -> venue.id`

The `venue.geometry` column carries WKT POINTs at real bookstores (Powell's in Portland, Strand in NYC, Shakespeare & Co. in Paris, Books Kinokuniya in Shinjuku) so the spatial-scope view helpers (`from_bbox`, `from_polygon`, `from_geometry_buffer`) have something to filter against.

## Storage variants

All variants hold the same data so format adapters can round-trip and assert equality.

- `csv/`         — one CSV per table (most readable on disk)
- `parquet/`     — one Parquet per table (smallest + fastest)
- `sample.duckdb` — single-file DuckDB database (lets the `DuckdbAdapter` doctests
  exercise `scan` / `read` against a real on-disk file)

Plus `datapackage.json` (the Frictionless manifest, with the schemas inline) at the fixture root. The `csv/` and `parquet/` directories have no manifest of their own, so pass `spec=sample.DATAPACKAGE` when you load them.

`venue.geometry` is stored as WKT text in all three variants, including the Parquet files. That predates the [geometry encoding ADR](https://github.com/e-lo/netstead/blob/main/docs/design/2026-10-01-geometry-encoding-adr.md); a Parquet directory written by `Package.write` stores geometry as WKB with GeoParquet metadata instead.

## Use

```python
from corral.fixtures import sample
from corral import read

print(sample.summary())           # tables, row counts, FKs and the paths below
print(sample.csv_dir())           # .../csv/
print(sample.parquet_dir())       # .../parquet/
print(sample.duckdb_path())       # .../sample.duckdb
print(sample.DATAPACKAGE)         # .../datapackage.json (also sample.datapackage_path())

pkg = read(sample.csv_dir(), spec=sample.DATAPACKAGE)   # a corral.Package
pkg["book"].count()               # -> 10
pkg.validate().issues             # -> [] (clean)
```

## How to regenerate

The CSVs are authored by hand (small enough to keep readable in PRs). The Parquet and DuckDB files are generated from the CSVs and the column types declared in `datapackage.json`:

```bash
# Parquet
uv run python -c "
import pandas as pd, pyarrow as pa, pyarrow.parquet as pq
from pathlib import Path
root = Path('packages/corral/corral/fixtures/sample')
schemas = {
    'author': pa.schema([('id', pa.int64()), ('name', pa.string()), ('country', pa.string())]),
    'venue':  pa.schema([('id', pa.int64()), ('name', pa.string()), ('geometry', pa.string())]),
    'book':   pa.schema([('id', pa.int64()), ('title', pa.string()), ('author_id', pa.int64()), ('published_year', pa.int64()), ('venue_id', pa.int64())]),
}
for name, schema in schemas.items():
    df = pd.read_csv(root / 'csv' / f'{name}.csv')
    pq.write_table(pa.Table.from_pandas(df, schema=schema, preserve_index=False), root / 'parquet' / f'{name}.parquet', compression='snappy')
"

# DuckDB
uv run python -c "
import duckdb
from pathlib import Path
root = Path('packages/corral/corral/fixtures/sample')
db = root / 'sample.duckdb'
db.unlink(missing_ok=True)
con = duckdb.connect(str(db))
for name in ['author', 'venue', 'book']:
    con.execute(f\"CREATE TABLE {name} AS SELECT * FROM read_csv_auto('{root / 'csv' / (name + '.csv')}')\")
con.close()
"
```

## License

The fixture data is published under CC0-1.0 (public domain). Bookstore coordinates are approximate; bookstore names are public-record landmarks.
