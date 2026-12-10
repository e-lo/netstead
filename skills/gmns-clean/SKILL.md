---
name: gmns-clean
description: Apply network-editing operations (simplify geometries, merge close nodes, drop orphan nodes, recompute lengths) to a GMNS network inside a transactional Session that commits on clean exit or rolls back. Use when the user wants to tidy a network without risking destructive changes.
---

# gmns-clean

Use this skill when a user wants to clean up a GMNS network — drop orphan
nodes, merge nodes that sit almost on top of each other, simplify
overdetailed link geometries, or recompute link lengths from the shapes —
and wants to preview the result before keeping it. The `netstead.clean`
operations all run inside a `corral.editing.Session`, which records every
change so it can be undone: the session commits when the `with` block
exits cleanly and rolls back when the block raises or you call
`session.rollback()`.

This skill requires the `[clean]` extra, which pulls in `shapely`,
`geopandas` and `pyproj`. netstead is not on PyPI yet, so install it from
GitHub:

```bash
pip install \
  "dbcorral @ git+https://github.com/e-lo/netstead.git@main#subdirectory=packages/corral" \
  "netstead[clean] @ git+https://github.com/e-lo/netstead.git@main#subdirectory=packages/netstead"
# or, in this repo:
uv sync --extra clean
```

For *finding* what needs cleaning, use `gmns-validate` first — the quality
warnings tell you which operations to run.

## Workflow

1. **Check quality first** so you know what's actually wrong:
   ```bash
   netstead quality ./net --json | jq '.issues | group_by(.code)
       | map({code: .[0].code, count: length})'
   ```
2. **Open a `Session` around the network.** The `with` block is the
   transaction boundary: a clean exit commits, an exception rolls
   everything back.
3. **Run clean ops in this order** (geometry before topology):
   1. `simplify_geometry` — drop redundant vertices on link shapes
   2. `merge_close_nodes` — collapse near-duplicate nodes (rewires their
      links to the survivor)
   3. `remove_orphans` — drop nodes with no incident links
   4. `recompute_lengths` — rewrite `link.length` from the shapes
4. **Inspect each op's `EditResult.diff`** (`rows_added`, `rows_removed`,
   `rows_changed`, plus capped before/after samples) before leaving the
   block. Call `s.rollback()` if it looks wrong.
5. **Write after the `with` block**, once the session has committed:
   `net.write(dest, format=...)`. Writing inside the block warns with
   `OutOfSyncWarning`.
6. **Re-validate** the written network to confirm the issue counts dropped
   and no new errors appeared.

From the shell, each op is a `netstead clean` subcommand that opens the
session, commits it and writes the result. `--dry-run` prints the diff and
writes nothing; without `--dest` the result is written back over the source
in its own format:

```bash
netstead clean merge-close-nodes ./net --threshold-m 0.0005 --dry-run
netstead clean remove-orphans ./net --dest ./net_clean
netstead clean simplify-geometry ./net --dest ./net_clean --mode douglas_peucker --tolerance 0.00001
netstead clean recompute-lengths ./net --dest ./net_clean --geodesic
```

## Example

End-to-end clean of the bundled Leavenworth network (WGS84 coordinates, so
distances are in degrees):

```python
import netstead
from netstead.fixtures import leavenworth
from netstead.clean import merge_close_nodes, recompute_lengths, remove_orphans, simplify_geometry
from corral.editing import Session

net = netstead.read(leavenworth.csv_dir())

with Session(net) as s:
    shape_edit = simplify_geometry(net, s, mode="redundant_only")
    node_edit, link_edit = merge_close_nodes(net, s, threshold_m=0.0005)  # ~56 m here
    orphan_edit = remove_orphans(net, s)
    length_edit = recompute_lengths(net, s, geodesic=True)
    print(f"merged away {node_edit.diff.rows_removed} nodes, "
          f"dropped {orphan_edit.diff.rows_removed} orphans")
# committed here

net.write("./network_clean", format="csv")
```

Rollback example (the block raises, so no changes survive):

```python
with Session(net) as s:
    node_edit, _ = merge_close_nodes(net, s, threshold_m=0.0005)
    if node_edit.diff.rows_removed > 100:
        raise RuntimeError("too aggressive; aborting")  # rolls back
```

Or stay in the block and undo explicitly with `s.rollback()`.

## Per-op notes

- **`simplify_geometry(net, s, mode="redundant_only", tolerance=0.0)`** —
  `redundant_only` drops vertices collinear with their neighbors within
  `tolerance` (no accuracy lost at `0.0`); `mode="douglas_peucker"` runs
  shapely's simplify with `tolerance`. Tolerance is in CRS units (degrees
  on WGS84). Edits whichever table holds the shapes: `link.geometry` when
  inline, else the `geometry` table; read `result.edit.table`.
- **`merge_close_nodes(net, s, threshold_m=5.0)`** — finds node clusters
  within `threshold_m` (CRS units despite the name), keeps the lowest
  `node_id` per cluster, rewrites `from_node_id` / `to_node_id` on every
  incident link, and drops the merged nodes. Returns a **list** of two
  `EditResult`s: `[node_result, link_result]`. Both are whole-table
  replaces, so `rows_changed` counts every row; read `rows_removed` on the
  node result.
- **`remove_orphans(net, s)`** — removes nodes with no incident links.
- **`recompute_lengths(net, s, geodesic=False)`** — rewrites `link.length`
  from each link's shape (inline or via `geometry_id`); `geodesic=True`
  gives metres on a WGS84 network.

## Pitfalls

- **`threshold_m` and `tolerance` are in coordinate units.** On a WGS84
  network the default `threshold_m=5.0` is five *degrees* and would
  collapse a whole city. Use something like `0.00005` (about 5 m).
- **Order matters.** Run `remove_orphans` *after* `merge_close_nodes` —
  the merge can leave nodes with no links.
- **Geometry simplification doesn't repair bad shapes.** If geometries are
  malformed (self-intersecting), fix them upstream first.
- **The Session holds snapshots in memory.** Whole-table replaces snapshot
  the affected table; on very large networks, commit periodically.

## See also

- `gmns-validate` — find what needs cleaning before you start
- `gmns-author` — row-level edits as an alternative to ops
- Cookbook: `packages/netstead/docs/cookbook/edit-with-rollback.md`
- `packages/netstead/tests/test_clean.py` — runnable examples for every op
- `packages/corral/corral/editing/session.py` — Session internals
