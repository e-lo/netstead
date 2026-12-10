# Netstead + corral v1.0 — beta program

Thanks for trying the v1.0 beta. This page tells you what the beta is, what to expect, and how to get the most useful feedback to us.

## What's in the beta

Two Python packages, versioned together:

| Package (PyPI name) | Import | Version | What it is |
|---|---|---|---|
| **`dbcorral`** | `corral` | `1.0.0b2` | Generic Frictionless Data Package engine — lazy DuckDB (via ibis), validation, scope, edit/rollback. |
| **`netstead`** | `netstead` | `1.0.0b2` | GMNS-specific toolkit on top — quality rules, network-aware scope, clean/edit, NL selection, the browser Workbench, HTTP server, MCP. |

Most users only install `netstead`. `dbcorral` comes as a transitive dependency. The two
packages version in lockstep.

> `1.0.0b2` is the version in `pyproject.toml` on `main`. Neither package has been published to PyPI or
> tagged as a release under these names yet: the beta installs from the `main` branch on GitHub, so what you
> get is whatever `main` holds on the day you install. The earlier preview was tagged as
> `gmnspy-v1.0.0-beta.1` / `datagrove-v1.0.0-beta.1` before the October 2026 rename.

## Install the beta

The first PyPI release under the new names is pending, so the beta installs from GitHub. Name both
packages in one command (`dbcorral` cannot be resolved from PyPI yet, so it has to be given explicitly):

=== "uv (recommended)"

    ```bash
    uv init --bare
    uv add \
      "dbcorral @ git+https://github.com/e-lo/netstead.git@main#subdirectory=packages/corral" \
      "netstead[all] @ git+https://github.com/e-lo/netstead.git@main#subdirectory=packages/netstead"
    ```

=== "uv pip / pip"

    ```bash
    pip install \
      "dbcorral @ git+https://github.com/e-lo/netstead.git@main#subdirectory=packages/corral" \
      "netstead[all] @ git+https://github.com/e-lo/netstead.git@main#subdirectory=packages/netstead"
    ```

`uv init --bare` makes a new folder a uv project, which `uv add` needs; skip it when you add netstead to a project you already have.

Once `netstead` is on PyPI these become `uv add 'netstead[all]'` / `pip install 'netstead[all]'` /
`pipx install 'netstead[all]'`.

See the [install guide](https://e-lo.github.io/netstead/netstead/install/) for extras + the `zsh` quoting note.

After install, confirm everything works:

```bash
netstead doctor
```

That should report all green. If anything fails, [file a beta-feedback issue](#how-to-report) with the doctor output.

Then run `netstead setup` (optional). It checks which language model this machine can run, asks four settings
questions and saves only what you change. The Workbench (`netstead app`) opens the same setup the first time you
start it, and its Help menu (the life-buoy icon) has **Run setup again** and **Take the click tour**, a tour on a
copy of the sample network.

## Try it on the bundled fixture

A small real network (Leavenworth, WA — the whole city, OSM-derived) ships in the wheel so you can try things without finding data:

```bash
# Print the bundled-fixture path
LV=$(uv run python -c "from netstead.fixtures import leavenworth; print(leavenworth.csv_dir())")

# Walk the basic surface
uv run netstead info $LV
uv run netstead validate $LV --html /tmp/lv-report.html && open /tmp/lv-report.html
uv run netstead quality $LV
uv run netstead app $LV          # the browser Workbench at http://127.0.0.1:8850
```

The [Workbench quickstart](https://e-lo.github.io/netstead/netstead/quickstart-workbench/) walks through the
Workbench on the same network: select, validate, fix, replay as Python, save a copy.

Or in Python:

```python
import netstead
from netstead.fixtures import leavenworth

net = netstead.read(leavenworth.csv_dir())            # netstead.Network
report = netstead.validate(net)                       # ValidationReport
print(f"{net.links.count()} links, {len(report.issues)} issues")
```

## What we want from beta users

In rough priority order:

1. **Wrong-answer bugs.** A command exits 0 but the result is wrong. These are the hardest to catch in CI and the most important to find before GA.
2. **"It crashed loading my data."** Pull / strip / synthesize the shape of your data, file with a reproduction. Even an env mismatch report is useful.
3. **"I expected X to do Y but it did Z."** Friction. Where our docs say one thing and the code does another. Where the error message doesn't tell you what to fix.
4. **First-touch experience.** Did you install it from cold, run the quickstart, and have everything work? Where did you stumble?
5. **Performance at your network's scale.** Run `netstead bench /path/to/your/network` and tell us the wall-time numbers.

Less critical:

6. Suggestions for v1.1+ features.
7. "Have you considered building X?" — yes; we have a roadmap. File anyway, but expect "after GA."

## What's IN scope for beta fixes

- Wrong-answer bugs (any severity).
- Crashes on real-world data shapes.
- Documented behavior that's actually missing or different.
- Missing error messages / unhelpful tracebacks.
- Docs gaps where a user genuinely couldn't proceed.

## What's OUT of scope for beta fixes (will land in v1.1 or later)

- New features (unless trivial).
- Performance refactors beyond fixing pathological regressions.
- API surface additions (we want the v1.0 surface to settle, not grow).
- Windows support (community-maintained only).

## How to report

[**Open a beta-feedback issue →**](https://github.com/e-lo/netstead/issues/new?template=beta-feedback.md)

The template asks for:

1. What you tried to do (one sentence).
2. What happened.
3. The shortest reproduction we can run.
4. The output of `netstead doctor --json`.

You don't have to fill every section — anything beats a silent fail.

## What we don't promise during beta

- Turnaround SLAs. This is volunteer time.
- API stability from one beta to the next (or, while the beta installs from `main`, from one week to the next). We'll try to avoid breaking changes but the surface may shift if early users find sharp edges.
- Patches against an older install. Reinstall from `main` (or upgrade to the newest release once there is one) before reporting.

## When does it ship?

The next step is an **alpha release**: the first PyPI publish and release tags under the new names. GA
(`netstead` 1.0.0 and `dbcorral` 1.0.0) follows once beta and alpha feedback stops turning up critical bugs.
There are no dates; [`packages/netstead/docs/roadmap.md`](packages/netstead/docs/roadmap.md) tracks status.

## Roadmap beyond v1.0

Planned and in-flight work is indexed in [`docs/design/README.md`](docs/design/README.md); the
[status and roadmap page](https://e-lo.github.io/netstead/netstead/roadmap/) summarizes it. After the alpha
release, the Workbench work is **chat-first**: chat becomes the main way to work, backed by an intent schema and
verb lexicon, proactive findings, model routing by task complexity with a cost guard, and minimal scenarios.
Other candidates (not promised):

- More network-cleanup ops (`split_link_at_node`, `snap_to_reference` — [#152](https://github.com/e-lo/netstead/issues/152)).
- Polygon and CRS-aware scope operations.
- More quality rules (community contributions welcome).

## Thank you

Beta-program participation is unpaid open-source work, and it makes the GA release massively better. If you find a real issue, you'll get credit in the v1.0.0 changelog acknowledgements.

— Elizabeth Sall + maintainers
