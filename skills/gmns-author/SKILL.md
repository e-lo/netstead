---
name: gmns-author
description: Author or edit a GMNS network from scratch — the minimum link.csv + node.csv schema, common pitfalls, and a validate-as-you-go loop. Use when the user wants to construct a small GMNS network programmatically or hand-edit one.
---

# gmns-author

Use this skill when a user says "I want to build a GMNS network for X,"
"how do I make a node table?", "what columns do I need in link.csv?", or
asks for a minimal working example. This skill is about *creating* GMNS
data; for *checking* an existing network, use `gmns-validate`.

A GMNS network needs, at minimum, two CSVs: `node.csv` and `link.csv`.
You do not need a `datapackage.json`: `netstead` applies its vendored GMNS
spec (0.97 by default) to a plain directory of CSVs named after the spec's
tables. The full spec defines many more tables (lane, signal, segment,
etc.) but they are all optional. Start small, validate, then add tables as
needed.

## Workflow

1. **Decide what you're modeling.** Nodes are intersections / endpoints;
   links are the roadway segments between them. Every link references two
   nodes by id.
2. **Write `node.csv` first.** Required by the spec:
   - `node_id` (integer, unique, primary key)
   - `x_coord` (number, longitude in WGS84 unless your `config` table says otherwise)
   - `y_coord` (number, latitude)
   Optional but common: `name`, `node_type`, `ctrl_type`, `zone_id`.
3. **Write `link.csv`.** Required by the spec:
   - `link_id` (integer, unique, primary key)
   - `from_node_id` (integer, FK → node.node_id)
   - `to_node_id` (integer, FK → node.node_id)
   - `directed` (boolean; a two-way street is two directed links)
   Common optional columns: `length`, `lanes`, `free_speed`, `capacity`,
   `facility_type`, `allowed_uses`, `geometry` (WKT LINESTRING) or
   `geometry_id` (FK → the `geometry` table). Units for `length` and
   `free_speed` are declared once for the network in the optional `config`
   table.
4. **Validate after every change.** Run `netstead validate <dir> --json`
   between edits. Fix `schema.required` and `fk.missing_target` before
   adding more rows. Also run `netstead quality <dir>` for data-quality
   warnings.
5. **Load it programmatically** with `Network.from_source(path)` to confirm
   it round-trips through the netstead data model.

## Example

A 3-node, 2-link network — the smallest useful GMNS example. Save these
two files in a fresh directory `./tiny-gmns`:

`node.csv`

```csv
node_id,x_coord,y_coord,node_type
1,-120.6615,47.5965,
2,-120.6602,47.5961,
3,-120.6588,47.5957,
```

`link.csv`

```csv
link_id,from_node_id,to_node_id,directed,length,lanes,free_speed,capacity,facility_type
101,1,2,true,105.4,2,40,1800,local
102,2,3,true,108.7,2,40,1800,local
```

Validate and load:

```bash
netstead validate ./tiny-gmns --json | jq '[.issues[] | select(.severity != "info")] | length'
# 0
```

The only findings are `info` ones: one `structural.missing_optional_resource`
per optional GMNS table the directory doesn't have (23 of them).

```python
from netstead import Network

net = Network.from_source("./tiny-gmns")
print(net.nodes.count(), "nodes;", net.links.count(), "links")
# 3 nodes; 2 links
```

To check the files against a particular spec version, pass it:
`netstead validate ./tiny-gmns --spec 0.96` or
`Network.from_source(path, spec_version="0.96")`. If you do ship a
`datapackage.json`, it should match the GMNS table schemas; the
`packages/netstead/netstead/spec/0.97/` directory holds the vendored
`datapackage.json` and one `<table>.schema.json` per table to copy from.

## Common pitfalls

- **Off-by-one node ids** in `from_node_id` / `to_node_id` → `fk.missing_target`.
  Always validate after appending links.
- **Lat/lon swapped** (`x_coord` is *longitude*, `y_coord` is *latitude*).
  If your nodes plot in the wrong hemisphere, you swapped them.
- **Mixed units.** Pick meters or feet for `length` and stick with it;
  declare the choice in the `config` table.
- **Nodes no link touches** raise no finding of their own (the
  `quality.disconnected_components` INFO may hint at them), but they often
  mean you forgot a link. `netstead clean remove-orphans` drops them.
- **Duplicate link_id when extending** — append, don't overwrite, and keep a
  max id counter.

## See also

- `gmns-validate` — interpreting the report after you save changes
- `gmns-convert` — once authored, convert to parquet for sharing
- `packages/netstead/docs/gmns-data-model.md` — full table inventory and field reference
- GMNS spec: <https://github.com/zephyr-data-specs/GMNS>
- Reference fixture: `packages/netstead/netstead/fixtures/leavenworth/csv/`
