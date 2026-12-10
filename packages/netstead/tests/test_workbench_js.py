"""Unit tests for the workbench's pure (import-free) front-end modules, run under node."""

import json
import re
import shutil

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")

SCHEMA = {
    "properties": {
        "viz": {"$ref": "#/$defs/VizSettings"},
        "app": {"$ref": "#/$defs/AppSettings"},
        "llm": {"$ref": "#/$defs/LLMSettings"},
        "validation": {"$ref": "#/$defs/ValidationSettings"},
        "io": {"$ref": "#/$defs/IOSettings"},
    },
    "$defs": {
        "VizSettings": {
            "description": "Map rendering.",
            "properties": {
                "basemap": {"default": "positron", "enum": ["positron", "esri"], "title": "Basemap", "type": "string"}
            },
        },
        "AppSettings": {
            "properties": {
                "port": {"default": 8850, "title": "Port", "type": "integer"},
                "approve_above_s": {"default": 90.0, "minimum": 0, "title": "Approve Above S", "type": "number"},
                "console": {"default": False, "title": "Console", "type": "boolean"},
            }
        },
        "LLMSettings": {"properties": {}},
        "ValidationSettings": {
            "properties": {"rules": {"additionalProperties": {}, "title": "Rules", "type": "object"}}
        },
        "IOSettings": {
            "properties": {
                "allowed_roots": {"items": {"type": "string"}, "title": "Allowed Roots", "type": "array"},
                "spec_version": {"anyOf": [{"type": "string"}, {"type": "null"}], "default": None, "title": "Spec"},
            }
        },
    },
}
PAYLOAD = {
    "schema": SCHEMA,
    "values": {
        "viz": {"basemap": "esri"},
        "app": {"port": 9000, "approve_above_s": 90.0, "console": False},
        "llm": {},
        "validation": {"rules": {"r1": {"enabled": False}}},
        "io": {"allowed_roots": ["/data"], "spec_version": None},
    },
    "sources": {
        "viz.basemap": "project",
        "app.port": "env",
        "app.approve_above_s": "default",
        "app.console": "default",
        "validation.rules.r1.enabled": "user",
        "io.allowed_roots": "env",
        "io.spec_version": "default",
    },
    "readonly": {"io.allowed_roots": "config only"},
    "restart": ["app.port", "app.console"],
    "notes": {"validation": "not used yet"},
}


def test_sections_skip_folded_llm_and_describe_each_field(node_module):
    secs = node_module("settingsform.js", ["sectionsFrom"], f"sectionsFrom({json.dumps(PAYLOAD)})")
    assert [s["name"] for s in secs] == ["viz", "app", "validation", "io"]
    viz, app, validation, io = secs
    assert viz["title"] == "Map" and viz["description"] == "Map rendering."
    assert (
        viz["fields"][0].items()
        >= {"key": "viz.basemap", "kind": "choice", "value": "esri", "source": "project"}.items()
    )
    port, approve, console = app["fields"]
    assert (port["kind"], port["restart"], approve["kind"], approve["min"], console["kind"]) == (
        "int",
        True,
        "float",
        0,
        "bool",
    )
    assert validation["note"] == "not used yet" and validation["fields"][0]["kind"] == "json"
    assert validation["fields"][0]["source"] == "user"  # the highest layer among its nested keys
    roots, spec = io["fields"]
    assert (roots["kind"], roots["readonly"]) == ("list", "config only")
    assert (spec["kind"], spec["nullable"]) == ("text", True)


@pytest.mark.parametrize(
    ("field", "raw", "expected"),
    [
        ({"kind": "int", "label": "Port"}, "9100", {"ok": True, "value": 9100}),
        ({"kind": "int", "label": "Port"}, "9.5", {"ok": False, "error": "Port: enter a whole number"}),
        ({"kind": "float", "label": "S"}, "", {"ok": True, "value": None}),
        ({"kind": "bool", "label": "C"}, False, {"ok": True, "value": False}),
        ({"kind": "list", "label": "T"}, " a, b ,,c ", {"ok": True, "value": ["a", "b", "c"]}),
        ({"kind": "json", "label": "R"}, '{"x": 1}', {"ok": True, "value": {"x": 1}}),
        ({"kind": "json", "label": "R"}, "{x", {"ok": False, "error": "R: not valid JSON"}),
        ({"kind": "choice", "label": "B"}, "esri", {"ok": True, "value": "esri"}),
    ],
)
def test_parse_input(node_module, field, raw, expected):
    assert (
        node_module("settingsform.js", ["parseInput"], f"parseInput({json.dumps(field)}, {json.dumps(raw)})")
        == expected
    )


def test_a_number_the_browser_cannot_parse_is_not_a_reset(node_module):
    """A partial number ("-", "1e") reads as "" with validity.badInput: it must not delete the saved value."""
    got = node_module(
        "settingsform.js",
        ["parseControl"],
        '[parseControl({ kind: "int", label: "Port" }, { type: "number", value: "", badInput: true }),'
        ' parseControl({ kind: "int", label: "Port" }, { type: "number", value: "", badInput: false }),'
        ' parseControl({ kind: "bool", label: "C" }, { type: "checkbox", value: "on", checked: true })]',
    )
    assert got == [
        {"ok": False, "error": "Port: enter a whole number"},
        {"ok": True, "value": None},
        {"ok": True, "value": True},
    ]


def test_clearing_a_value_from_another_layer_points_to_reset(node_module):
    got = node_module(
        "settingsform.js",
        ["clearHint"],
        '[clearHint({ label: "Basemap", source: "project" }, "user"),'
        ' clearHint({ label: "B", source: "user" }, "user"),'
        ' clearHint({ label: "B", source: "default" }, "user"), clearHint({ label: "B", source: "env" }, "user")]',
    )
    assert "project" in got[0] and "Reset" in got[0] and got[1:] == [None, None, None]


def test_field_kind_nullable_enum_and_source_precedence(node_module):
    got = node_module(
        "settingsform.js",
        ["fieldKind", "sourceOf"],
        '[fieldKind({ anyOf: [{ enum: ["a", "b"], type: "string" }, { type: "null" }] }),'
        ' sourceOf({ "x.y": "project" }, "x.y"),'
        ' sourceOf({ "r.a": "user", "r.b": "env", "r.c": "project" }, "r"),'
        ' sourceOf({ "r.a": "session", "r.b": "env" }, "r"), sourceOf({ "rx": "env" }, "r")]',
    )
    assert got[0] == {"kind": "choice", "options": ["a", "b"], "nullable": True}
    assert got[1:] == ["project", "env", "session", "default"]


def test_reset_targets_the_layer_the_value_comes_from(node_module):
    got = node_module(
        "settingsform.js",
        ["resetScope"],
        '["default","user","project","env","session"].map(source => resetScope({ source }))',
    )
    assert got == [None, "user", "project", None, "session"]


def test_scope_note_warns_when_a_higher_layer_wins(node_module):
    got = node_module(
        "settingsform.js",
        ["scopeNote"],
        '[scopeNote({ source: "env" }, "user"), scopeNote({ source: "project" }, "session"),'
        ' scopeNote({ source: "user" }, "project"), scopeNote({ source: "default", restart: true }, "session")]',
    )
    assert "env" in got[0] and got[1] is None and got[2] is None and "launch" in got[3]


def test_sources_merge_focus_and_highlights_without_duplicates(node_module):
    got = node_module(
        "linking.js",
        ["sourcesFor"],
        '[sourcesFor({ table: "node", id: 7 }, new Set([1, 2])), sourcesFor({ table: "link", id: 2 }, new Set([1, 2])),'
        " sourcesFor(null, new Set())]",
    )
    assert got == [{"link": [1, 2], "node": [7]}, {"link": [1, 2]}, {}]


def test_rows_request_per_scope(node_module):
    expr = """(() => {
      const base = { selection: { link_ids: [5, 6] }, highlights: new Set([9]),
                     focus: { table: "node", id: 3 }, hops: 1 };
      return {
        all_link: rowsRequest({ ...base, scope: "all", table: "link" }),
        sel_link: rowsRequest({ ...base, scope: "selection", table: "link" }),
        sel_node: rowsRequest({ ...base, scope: "selection", table: "node" }),
        hl_lane: rowsRequest({ ...base, scope: "highlighted", table: "lane" }),
        rel_lane: rowsRequest({ ...base, scope: "related", table: "lane" }),
        empty_sel: rowsRequest({ ...base, selection: null, scope: "selection", table: "link" }),
        nothing: rowsRequest({ scope: "related", table: "lane", selection: null, highlights: new Set(), focus: null }),
      };
    })()"""
    got = node_module("linking.js", ["rowsRequest"], expr)
    sources = {"sources": {"link": [9], "node": [3]}, "hops": 1}
    tint = {"related": sources, "related_mode": "tint"}
    assert got["all_link"] == tint
    assert got["sel_link"] == {"ids": [5, 6], **tint}
    filter_by = {"related_mode": "filter", "tint": sources}  # the other tables are filtered *and* tinted
    assert got["sel_node"] == {"related": {"sources": {"link": [5, 6]}, "hops": 1}, **filter_by}
    assert got["hl_lane"] == {"related": {"sources": {"link": [9]}, "hops": 1}, **filter_by}
    assert got["rel_lane"] == {"related": {"sources": {"link": [9]}, "hops": 1}, **filter_by}  # highlights only
    assert got["empty_sel"] == {"ids": [], **tint}  # nothing selected shows no rows, not every row
    assert got["nothing"] == {"ids": []}


def test_related_scope_survives_a_row_click(node_module):
    """Clicking a row in the Related scope focuses it; the rows listed must not change (review finding)."""
    expr = """(() => {
      const base = { scope: "related", table: "node", selection: null, highlights: new Set([1]), hops: 1 };
      return [rowsRequest({ ...base, focus: null }).related,
              rowsRequest({ ...base, focus: { table: "node", id: 1 } }).related,
              rowsRequest({ ...base, highlights: new Set(), focus: { table: "node", id: 1 } })];
    })()"""
    before, after, focus_only = node_module("linking.js", ["rowsRequest"], expr)
    assert before == after == {"sources": {"link": [1]}, "hops": 1}
    assert focus_only == {"ids": []}  # a focus alone tints; the Related scope lists what is highlighted


def test_scope_hint_and_clamped_offset(node_module):
    got = node_module(
        "linking.js",
        ["scopeHint", "clampOffset"],
        '[scopeHint("selection", 0), scopeHint("related", 0), scopeHint("all", 0), scopeHint("related", 3),'
        " clampOffset(200, 100, 20), clampOffset(200, 100, 0), clampOffset(100, 100, 250), clampOffset(300, 100, 300)]",
    )
    assert got[0] == "Nothing selected." and "Highlight" in got[1] and got[2] == got[3] == ""
    assert got[4:] == [0, 200, 100, 200]


def test_row_marks(node_module):
    expr = """[
      rowMarks({ table: "link", id: 5, selection: { link_ids: [5] }, highlights: new Set([5]),
                 focus: { table: "link", id: 5 }, via: null }),
      rowMarks({ table: "lane", id: 5, selection: { link_ids: [5] }, highlights: new Set([5]),
                 focus: { table: "link", id: 5 }, via: "lane.link_id → link" }),
    ]"""
    assert node_module("linking.js", ["rowMarks"], expr) == [["sel", "hl", "focus"], ["rel"]]


def test_page_offset_and_id_coercion(node_module):
    got = node_module(
        "linking.js",
        ["coerceId", "pageOffset"],
        '[pageOffset(250, 100), pageOffset(0, 100), coerceId("12"), coerceId("A-1"), coerceId(""), coerceId("-4"),'
        ' coerceId("007"), coerceId("007", false), coerceId("12", false), coerceId("1e3"), coerceId("1.5"),'
        ' coerceId("9007199254740993"), coerceId(" 1")]',
    )
    assert got == [200, 0, 12, "A-1", "", -4, 7, "007", "12", "1e3", "1.5", "9007199254740993", " 1"]


def test_a_row_click_never_changes_the_recorded_selection():
    """Carried P1a bug: in filter-to-selection mode a row click collapsed the selection to that row."""
    import re

    from netstead.workbench.server import STATIC_DIR

    table = (STATIC_DIR / "js" / "table.js").read_text()
    body = re.search(r"function rowClick\(pkVal\) \{.*?\n\}", table, re.S)
    assert body, "table.js must define rowClick(pkVal)"
    assert "dispatch(" not in body.group(0) and "focus" in body.group(0)


def test_sections_skip_the_free_form_plugins_table(node_module):
    schema = {**SCHEMA, "properties": {**SCHEMA["properties"], "plugins": {"type": "object", "title": "Plugins"}}}
    payload = {**PAYLOAD, "schema": schema, "values": {**PAYLOAD["values"], "plugins": {"hello": {"count": 3}}}}
    secs = node_module("settingsform.js", ["sectionsFrom"], f"sectionsFrom({json.dumps(payload)})")
    assert "plugins" not in [s["name"] for s in secs]


NET = (
    "const net = {id2idx: new Map([[7, 0]]), nodeId2idx: new Map([[3, 1]]), linkStart: [0, 3],"
    " linkPositions: [0, 0, 1, 1, 2, 2], nodePositions: [9, 9, 5, 6]};"
)
STATE = (
    '{active: "a", issues: {a: {version: 1, stale: true, counts: {error: 1, warning: 2, info: 3}}},'
    ' edits: {a: {pending: 2, unsaved: 2, dirty: true, warnings: 4, truncated: false, last_source: "workbench"},'
    ' b: {pending: 1, unsaved: 0, dirty: false, warnings: 0, truncated: false, last_source: "cards"}}}'
)


def test_issues_query_string(node_module):
    got = node_module(
        "issuelist.js",
        ["issuesQuery"],
        'issuesQuery({severity: ["error", "warning"], table: "link", code: "", located: "yes", '
        'record: {table: "link", id: 7}}, 100, 50)',
    )
    assert got == "offset=100&limit=50&severity=error%2Cwarning&table=link&located=yes&record=link%3A7"


def test_anchor_positions(node_module):
    expr = (
        f"(() => {{ {NET} return [anchorPosition({{link: 7}}, net), anchorPosition({{node: 3}}, net), "
        "anchorPosition({lonlat: [1, 2]}, net), anchorPosition({link: 99}, net), anchorPosition(null, net)]; })()"
    )
    assert node_module("issuelist.js", ["anchorPosition"], expr) == [[1, 1], [5, 6], [1, 2], None, None]


def test_marker_points_keep_what_the_map_can_place(node_module):
    expr = (
        f"(() => {{ {NET} return markerPoints("
        "[{i: 0, severity: 'warning', table: 'link', key: 7, anchor: {link: 7}},"
        " {i: 1, severity: 'info', table: 'link', key: 99, anchor: {link: 99}}], net); })()"
    )
    assert node_module("issuelist.js", ["markerPoints"], expr) == [
        {"i": 0, "severity": "warning", "table": "link", "key": 7, "position": [1, 1]}
    ]


def test_record_issues_and_the_status_line(node_module):
    assert node_module("issuelist.js", ["recordIssues"], 'recordIssues({link: {"7": [0, 4]}}, "link", 7)') == [0, 4]
    assert node_module("issuelist.js", ["recordIssues"], 'recordIssues(null, "link", 7)') == []
    line = node_module(
        "issuelist.js",
        ["statusLine"],
        "statusLine({version: 2, stale: true, counts: {error: 0, warning: 272, info: 16}})",
    )
    assert line == "Validated v2: 272 warnings, 16 info · the network changed since: re-run"
    assert node_module("issuelist.js", ["statusLine"], "statusLine(null)") == "Not validated yet."


def test_the_issues_badge_counts_what_needs_attention(node_module):
    # errors win (red pill); info is never counted, but the tooltip lists everything
    assert node_module("issuelist.js", ["issuesBadge"], f"issuesBadge({STATE})") == {
        "text": "1",
        "tone": "error",
        "dirty": False,
        "title": "1 error, 6 warnings, 3 info",  # 2 validation warnings + 4 live edit warnings
    }


def test_the_issues_badge_falls_back_to_warnings_then_quiet(node_module):
    def state(counts):
        return f'{{active: "a", issues: {{a: {{version: 1, counts: {counts}}}}}, edits: {{a: {{}}}}}}'

    expr = (
        f"[issuesBadge({state('{error: 0, warning: 271, info: 16}')}),"
        f" issuesBadge({state('{error: 0, warning: 0, info: 16}')}),"
        f" issuesBadge({state('{error: 3, warning: 1, info: 16}')}),"
        f" issuesBadge({state('{error: 0, warning: 0, info: 0}')}),"
        " issuesBadge({active: 'b', edits: {}}), issuesBadge(null)]"
    )
    assert node_module("issuelist.js", ["issuesBadge"], expr) == [
        {"text": "271", "tone": "warn", "dirty": False, "title": "271 warnings, 16 info"},
        {"quiet": True, "dirty": False, "title": "16 info"},  # info alone raises no pill
        {"text": "3", "tone": "error", "dirty": False, "title": "3 errors, 1 warning, 16 info"},
        {"quiet": True, "dirty": False, "title": "clean"},
        {"quiet": True, "dirty": False, "title": "not run yet"},
        {"quiet": True, "dirty": False, "title": "not run yet"},
    ]


@pytest.mark.parametrize(
    ("raw", "sample", "want"),
    [
        ("45", 40, 45),
        ("abc", 40, "abc"),
        ("true", True, True),
        ("0", False, False),
        (" x ", "y", "x"),
        ("", 40, None),
        ("  ", "y", None),
        ("007", "1", "007"),
    ],
)
def test_parse_cell(node_module, raw, sample, want):
    got = node_module("editmodel.js", ["parseCell"], f"parseCell({json.dumps(raw)}, {json.dumps(sample)})")
    assert got == want


def test_a_bad_boolean_is_refused(node_module):
    expr = '(() => { try { parseCell("maybe", true); return "accepted"; } catch (e) { return e.message; } })()'
    assert "Enter true or false" in node_module("editmodel.js", ["parseCell"], expr)


def test_cell_and_delete_actions(node_module):
    fix = node_module(
        "editmodel.js",
        ["cellAction"],
        'cellAction({table: "link", ids: [1], column: "free_speed", raw: "30", current: 40, note: "why"})',
    )
    assert fix == {"type": "edit_cells", "table": "link", "ids": [1], "values": {"free_speed": 30}, "note": "why"}
    clear = node_module(
        "editmodel.js",
        ["cellAction"],
        'cellAction({table: "link", ids: [1, 2], column: "name", raw: "", current: "Main"})',
    )
    assert clear == {"type": "edit_cells", "table": "link", "ids": [1, 2], "values": {"name": None}}
    gone = node_module("editmodel.js", ["deleteAction"], 'deleteAction("link", [1])')
    assert gone == {"type": "delete_rows", "table": "link", "ids": [1]}
    planned = node_module("editmodel.js", ["deleteAction"], 'deleteAction("link", [1], {version: 0, note: "n"})')
    assert planned == {"type": "delete_rows", "table": "link", "ids": [1], "note": "n", "expected_version": 0}


def test_the_save_confirmation_says_when_the_live_check_failed(node_module):
    def prompt(info):
        return node_module("editmodel.js", ["savePrompt"], f"savePrompt({json.dumps(info)})")

    assert prompt({"check_failed": False, "truncated": False, "warnings": []}) == ""
    assert prompt(None) == ""
    two = prompt({"check_failed": False, "truncated": False, "warnings": [{"message": "a"}, {"message": "b"}]})
    assert two.startswith("2 edit warnings are still open:\n• a\n• b")
    crashed = prompt({"check_failed": True, "truncated": False, "count": 0, "warnings": []})
    assert crashed.startswith("The live edit check failed") and "warning" not in crashed.split("\n")[0]
    assert crashed.endswith("Save the copy anyway?")
    cut = prompt({"check_failed": True, "truncated": True, "count": 60, "warnings": [{"message": "w"}] * 50})
    assert "stopped early" in cut and "found 60 warnings" in cut and "… and 50 more" in cut


def test_what_a_finished_save_and_validation_say(node_module):
    base = {"output": "/out/copy", "version": 3, "edits_saved": 2, "notes": ["1 table(s) differ from the source: link"]}

    def saved(**extra):
        return node_module("editmodel.js", ["savedText"], f"savedText({json.dumps({**base, **extra})})")

    assert saved() == "Saved a copy to /out/copy (2 edits). 1 table(s) differ from the source: link"
    assert "closed while saving" in saved(closed_while_saving=True)
    assert "copy holds version 3" in saved(edited_while_saving=True)
    expr = "[validatedText({superseded: true}), validatedText({superseded: false})]"
    said = node_module("editmodel.js", ["validatedText"], expr)
    assert said[0].startswith("A newer validation finished first") and said[1] == ""


def test_the_record_schema_and_what_changed(node_module):
    cols = (
        '[{name: "link_id", kind: "num"}, {name: "name", kind: "str"}, {name: "lanes", kind: "num"},'
        ' {name: "directed", kind: "bool"}, {name: "geometry", kind: "geom"}]'
    )
    schema = node_module("editmodel.js", ["recordSchema"], f'recordSchema({cols}, "link_id")')
    assert list(schema["properties"]) == ["name", "lanes", "directed"]
    assert schema["properties"]["lanes"] == {"title": "lanes", "anyOf": [{"type": "number"}, {"type": "null"}]}
    one = node_module("editmodel.js", ["recordSchema"], f'recordSchema({cols}, "link_id", ["lanes"])')
    assert list(one["properties"]) == ["lanes"]
    changed = node_module(
        "editmodel.js",
        ["changedValues"],
        'changedValues({name: "Main", lanes: 1, directed: true}, {lanes: 2, directed: true},'
        ' ["name", "lanes", "directed"])',
    )
    assert changed == {"name": None, "lanes": 2}  # a field cleared in the form is left out of its value: null


def test_cell_warnings_index_one_table(node_module):
    expr = (
        'cellWarnings([{table: "link", key: 1, column: "from_node_id", message: "m1"},'
        ' {table: "node", key: 1, column: "ctrl_type", message: "m2"},'
        ' {table: "link", key: 1, column: "directed", message: "m3"}], "link")'
    )
    assert node_module("editmodel.js", ["cellWarnings"], expr) == {"1": {"from_node_id": ["m1"], "directed": ["m3"]}}


def test_delete_plan_text(node_module):
    text = node_module(
        "editmodel.js", ["deletePlanText"], 'deletePlanText({table: "link", rows: {lane: 2, link: 1}, refused: null})'
    )
    assert text == "Delete 1 link row? This also deletes 2 lane rows. Undo is in the Changes pane."
    refused = node_module(
        "editmodel.js", ["deletePlanText"], 'deletePlanText({table: "node", rows: {}, refused: "node 1 is still used"})'
    )
    assert refused == "node 1 is still used"


def test_pending_lines_badges_and_undo(node_module):
    lines = node_module(
        "editmodel.js",
        ["pendingLine"],
        '[pendingLine({seq: 2, note: "link 1: lanes = 2", source: "workbench"}),'
        ' pendingLine({seq: 3, note: "x", source: "cards"})]',
    )
    assert lines == ["#2 link 1: lanes = 2", "#3 x [cards]"]
    badges = node_module(
        "editmodel.js",
        ["dirtyBadge"],
        "[dirtyBadge({dirty: true, unsaved: 2}), dirtyBadge({dirty: true, unsaved: 0}),"
        " dirtyBadge({dirty: false}), dirtyBadge(null)]",
    )
    assert badges == ["2 staged", "changed since saved", "", ""]
    panel = node_module(
        "editmodel.js", ["editsBadge"], f'[editsBadge({STATE}), editsBadge({{...{STATE}, active: "b"}})]'
    )
    assert panel == [{"text": "2", "dirty": True, "title": "2 staged changes"}, None]
    one = node_module(
        "editmodel.js", ["editsBadge"], 'editsBadge({active: "a", edits: {a: {dirty: true, unsaved: 1}}})'
    )
    assert one["title"] == "1 staged change"
    blocked = node_module(
        "editmodel.js",
        ["undoBlocked"],
        '[undoBlocked({pending: 1, last_source: "workbench"}), undoBlocked({pending: 1, last_source: "cards"}),'
        ' undoBlocked({pending: 1, last_source: "python"}), undoBlocked({pending: 0})]',
    )
    assert blocked == [
        "",
        "The last change was made by cards; undo it there.",
        "The last change was made from Python; undo it there.",
        "Nothing to undo.",
    ]
    assert node_module("editmodel.js", ["editSummary"], f"editSummary({STATE}).unsaved") == 2


ENTRIES = (
    '[{seq: 4, source: "workbench", saved: false, rows: {link: 2}, cells: {link: {keys: [7, 8], fields: ["lanes"]}}},'
    ' {seq: 3, source: "workbench", saved: false, rows: {node: 1}, cells: {node: {keys: [9001], fields: ["*"]}}},'
    ' {seq: 2, source: "cards", saved: false, rows: {link: 1}, cells: {}},'
    ' {seq: 1, source: "workbench", saved: true, rows: {link: 1}, cells: {link: {keys: [5], fields: ["name"]}}}]'
)


def test_staged_cells_come_from_the_changes_no_saved_copy_holds(node_module):
    got = node_module(
        "editmodel.js",
        ["stagedCells", "isStaged"],
        f"(() => {{ const s = stagedCells({{entries: {ENTRIES}}});"
        ' return [s, isStaged(s, "link", 7, "lanes"), isStaged(s, "link", "8", "lanes"),'
        ' isStaged(s, "link", 7, "name"), isStaged(s, "node", 9001, "x_coord"), isStaged(s, "link", 5, "name"),'
        ' isStaged(null, "link", 7, "lanes")]; })()',
    )
    assert got == [
        {"link": {"7": ["lanes"], "8": ["lanes"]}, "node": {"9001": ["*"]}},  # link 5's change is saved: no outline
        True,
        True,  # keys match as text (a row's key from the DOM is a string)
        False,
        True,  # an added row is staged in every field
        False,
        False,
    ]


def test_a_change_row_says_what_changed_and_its_state(node_module):
    got = node_module(
        "editmodel.js",
        ["changeDetail", "changeTarget", "STAGED_TIP"],
        f"(() => {{ const e = {ENTRIES}; return [e.map(changeDetail), e.map(changeTarget), STAGED_TIP]; }})()",
    )
    assert got[0] == ["2 link · Staged", "1 node · Staged", "1 link · Staged", "1 link · Saved"]
    links, nodes = {"table": "link", "ids": [7, 8]}, {"table": "node", "ids": [9001]}
    assert got[1] == [links, nodes, None, {"table": "link", "ids": [5]}]  # a plugin's change set no cells here
    assert got[2] == "Staged: applied in this session, not saved. Save a copy or put it in a card."


@pytest.mark.parametrize(
    ("seqs", "want"),
    [
        ([4], {"count": 1, "reason": ""}),
        ([4, 3], {"count": 2, "reason": ""}),
        ([], {"count": 0, "reason": "Select changes to undo."}),
        ([3], {"count": 0, "reason": "Only the newest changes can be undone: select #4 too."}),
        ([4, 1], {"count": 0, "reason": "Only the newest changes can be undone: select #3, #2 too."}),
        ([4, 3, 2], {"count": 0, "reason": "#2 was made by cards; undo it there."}),
    ],
)
def test_undo_selected_takes_only_the_newest_run_of_workbench_changes(node_module, seqs, want):
    assert node_module("editmodel.js", ["undoSelection"], f"undoSelection({ENTRIES}, {seqs})") == want


def test_the_save_icon_shows_the_staged_count(node_module):
    got = node_module(
        "editmodel.js",
        ["saveIconState"],
        "[saveIconState({dirty: true, unsaved: 2}), saveIconState({dirty: true, unsaved: 0}),"
        " saveIconState({dirty: false, unsaved: 0}), saveIconState(null)]",
    )
    assert got == [
        {"count": "2", "dirty": True, "tip": "Save a copy… (2 staged changes)"},
        {"count": "", "dirty": True, "tip": "Save a copy… (changed since saved)"},  # an undo of a saved change: a dot
        {"count": "", "dirty": False, "tip": "Save a copy…"},
        {"count": "", "dirty": False, "tip": "Save a copy…"},
    ]


@pytest.mark.parametrize(
    ("event", "multiline", "want"),
    [
        ({"key": "Enter"}, False, "apply"),
        ({"key": "Enter", "metaKey": True}, False, "apply"),
        ({"key": "Enter", "ctrlKey": True}, True, "apply"),  # Cmd/Ctrl+Enter applies in every edit form
        ({"key": "Enter"}, True, None),  # a plain Enter is a new line in a multi-line field
        ({"key": "Enter", "shiftKey": True}, False, None),
        ({"key": "Enter", "isComposing": True}, False, None),  # an IME confirming a word
        ({"key": "Escape"}, False, "cancel"),
        ({"key": "a"}, False, None),
    ],
)
def test_edit_keys(node_module, event, multiline, want):
    expr = f"editKey({json.dumps(event)}, {{multiline: {json.dumps(multiline)}}})"
    assert node_module("editmodel.js", ["editKey"], expr) == want


def test_a_field_with_allowed_values_is_edited_with_a_select(node_module):
    got = node_module(
        "editmodel.js",
        ["fieldControl"],
        '[fieldControl({kind: "str", enum: ["a", "b"]}, "b"), fieldControl({kind: "str", enum: ["a"]}, "z"),'
        ' fieldControl({kind: "num", enum: [1, 2]}, 2), fieldControl({kind: "bool", enum: null}, true),'
        ' fieldControl({kind: "str", enum: null}, "x"), fieldControl({kind: "num", enum: null}, 3)]',
    )
    assert got == [
        {"select": ["", "a", "b"], "list": False},
        {"select": ["", "a", "z"], "list": False},  # an out-of-enum value stays offered: it is what the field holds
        {"select": ["", "1", "2"], "list": False},
        {"select": ["", "true", "false"], "list": False},
        {"select": None, "list": True},  # free text completes from the column's values
        {"select": None, "list": False},
    ]


@pytest.mark.parametrize(
    ("prev", "nxt", "want"),
    [
        ("a@1", "a@2", "edited"),
        ("a@1", "b@1", "switched"),
        (None, "a@0", "switched"),
        ("a@1", None, "switched"),
        ("a@1", "a@1", "same"),
        ("a-2@1", "a@2", "switched"),
    ],
)
def test_net_change(node_module, prev, nxt, want):
    assert node_module("linking.js", ["netChange"], f"netChange({json.dumps(prev)}, {json.dumps(nxt)})") == want


def test_row_marks_flag_issues_and_edit_warnings(node_module):
    expr = (
        'rowMarks({table: "link", id: 1, selection: null, highlights: new Set(), focus: null, via: null,'
        " issues: 2, warned: true})"
    )
    assert node_module("linking.js", ["rowMarks"], expr) == ["iss", "warn"]


def test_only_non_key_scalar_cells_are_edited_in_place(node_module):
    expr = (
        '[{name: "link_id", kind: "num"}, {name: "name", kind: "str"}, {name: "geometry", kind: "geom"},'
        ' {name: "directed", kind: "bool"}, undefined].map(c => cellEditable(c, "link_id"))'
    )
    assert node_module("editmodel.js", ["cellEditable"], expr) == [False, True, False, True, False]


def test_cell_options_offer_the_spec_values_then_the_existing_ones(node_module):
    expr = '[cellOptions({enum: ["b", "a"]}, ["b", "c"]), cellOptions({enum: null}, ["z", "y"]), cellOptions({}, null)]'
    assert node_module("editmodel.js", ["cellOptions"], expr) == [["a", "b", "c"], ["y", "z"], []]


def test_list_options_complete_the_last_token_of_a_comma_list(node_module):
    expr = (
        '[listOptions("", ["auto", "bike"]), listOptions("auto, b", ["auto", "bike"]),'
        ' listOptions("auto,", ["auto", "bike"])]'
    )
    assert node_module("editmodel.js", ["listOptions"], expr) == [
        ["auto", "bike"],
        ["auto, auto", "auto, bike"],
        ["auto,auto", "auto,bike"],
    ]


def test_leaving_a_cell_applies_only_changed_text(node_module):
    expr = (
        '[shouldApplyOnLeave("none", "none"), shouldApplyOnLeave(" none ", "none"),'
        ' shouldApplyOnLeave("angle", "none"), shouldApplyOnLeave("", null), shouldApplyOnLeave("", "none"),'
        ' shouldApplyOnLeave("30", 30)]'
    )
    assert node_module("editmodel.js", ["shouldApplyOnLeave"], expr) == [False, False, True, False, True, False]


def test_an_empty_cell_parses_by_its_column_kind(node_module):
    expr = '[cellSample(null, "num"), cellSample(null, "bool"), cellSample(null, "str"), cellSample(3, "str")]'
    assert node_module("editmodel.js", ["cellSample"], expr) == [0, False, "", 3]
    refused = (
        '(() => { try { parseCell("maybe", cellSample(null, "bool")); return "sent"; }'
        ' catch (e) { return "refused"; } })()'
    )
    assert node_module("editmodel.js", ["parseCell", "cellSample"], refused) == "refused"


SEL = {
    "status": "ambiguous",
    "net_id": "n",
    "link_ids": [1, 2],
    "intent": {"facility": {"name": "Cherry"}},
    "anchors": [
        {
            "role": "from",
            "node_id": 53,
            "kind": "intersection",
            "detail": "d",
            "anchor": "Prospect",
            "pinned": False,
            "candidates": [],
            "lon": 1,
            "lat": 2,
        },
        {
            "role": "to",
            "node_id": 60,
            "kind": "intersection",
            "detail": "d",
            "anchor": "West Center",
            "pinned": False,
            "candidates": [{"node_id": 61, "lon": 3, "lat": 4}, {"node_id": 62}],
            "lon": 5,
            "lat": 6,
        },
    ],
    "anchors_unplaced": [],
}


def test_anchor_rows_list_candidates_and_mark_unplaced_ones(node_module):
    rows = node_module("selectmodel.js", ["anchorRows"], f"anchorRows({json.dumps(SEL)})")
    assert [r["role"] for r in rows] == ["from", "to"]
    assert rows[1]["candidates"] == [{"nodeId": 61, "placed": True}, {"nodeId": 62, "placed": False}]
    assert rows[1]["canUnpin"] is False
    assert rows[1]["canPin"] is True and rows[0]["canPin"] is False  # only an anchor with other candidates
    unplaced = {**SEL, "anchors": SEL["anchors"][:1], "anchors_unplaced": [{**SEL["anchors"][1], "pinned": True}]}
    rows = node_module("selectmodel.js", ["anchorRows"], f"anchorRows({json.dumps(unplaced)})")
    assert rows[1]["unplaced"] is True and rows[1]["canUnpin"] is True and rows[1]["canPin"] is False


def test_candidate_points_are_only_placed_candidates(node_module):
    pts = node_module("selectmodel.js", ["candidatePoints"], f"candidatePoints({json.dumps(SEL)})")
    assert pts == [{"role": "to", "node_id": 61, "lon": 3, "lat": 4}]
    assert node_module("selectmodel.js", ["candidatePoints"], "candidatePoints(null)") == []


def test_export_choices_follow_status_and_kind(node_module):
    expr = (
        f"[exportChoices({json.dumps(SEL)}), exportChoices({json.dumps({**SEL, 'status': 'resolved'})}),"
        f" exportChoices({json.dumps({**SEL, 'status': 'resolved', 'intent': None})}), exportChoices(null),"
        f" exportChoices({json.dumps({**SEL, 'status': 'not_found'})})]"
    )
    amb, res, ids, none, lost = node_module("selectmodel.js", ["exportChoices"], expr)
    assert amb == {"resolved": False, "query": False, "reason": "Pin the ambiguous anchors first."}
    assert res == {"resolved": True, "query": True, "reason": ""}
    assert ids["query"] is False and none["reason"] == "Nothing is selected."
    assert lost["resolved"] is False and lost["reason"] == "Nothing was found to export."


def test_export_choice_falls_back_to_what_the_selection_allows(node_module):
    options = {
        "forms": {"segment": "This selection has no named segment; use Link list", "link_list": None},
        "id_systems": {"gmns": None, "osm": None, "gers": "no column"},
    }
    expr = (
        f"[validChoice({json.dumps(options)}, {{form: 'segment', ids: 'gers'}}),"
        f" validChoice({json.dumps(options)}, {{form: 'link_list', ids: 'osm'}}),"
        " validChoice({}, {form: 'segment', ids: 'osm'})]"
    )
    assert node_module("selectmodel.js", ["validChoice"], expr) == [
        {"form": "link_list", "ids": "gmns"},
        {"form": "link_list", "ids": "osm"},
        {"form": "segment", "ids": "osm"},
    ]


def test_export_params(node_module):
    expr = (
        "[exportParams({what: 'fragment', form: 'segment', ids: 'osm'}),"
        " exportParams({what: 'projectcard', form: 'link_list', ids: 'gmns', name: 'two links'})]"
    )
    assert node_module("selectmodel.js", ["exportParams"], expr) == [
        "what=fragment&form=segment&id_system=osm",
        "what=projectcard&form=link_list&id_system=gmns&name=two+links",
    ]


def test_selection_badge(node_module):
    expr = (
        f"[selectionBadge({json.dumps(SEL)}), selectionBadge({json.dumps({**SEL, 'status': 'resolved'})}),"
        " selectionBadge(null)]"
    )
    assert node_module("selectmodel.js", ["selectionBadge"], expr) == [
        {"text": "?", "dirty": False, "title": "an anchor is ambiguous"},
        {"text": "2", "dirty": False, "title": "2 selected links"},
        None,
    ]
    one = node_module(
        "selectmodel.js",
        ["selectionBadge"],
        f"selectionBadge({json.dumps({**SEL, 'status': 'resolved', 'link_ids': [7]})})",
    )
    assert one["title"] == "1 selected link"


def test_link_widths_scale_a_numeric_property(node_module):
    net = {"L": {"count": 3}, "linkStart": [0, 2, 4, 6], "linkLanes": [1, 1, 1]}
    prop = {"name": "lanes", "kind": "continuous", "values": [1, None, 3], "min": 1, "max": 3}
    expr = f"Array.from(buildLinkWidths({json.dumps(net)}, {{width_by: 'lanes'}}, {json.dumps(prop)}))"
    assert node_module("palette.js", ["buildLinkWidths"], expr) == [1.5, 1.5, 1, 1, 10, 10]
    n, p = json.dumps(net), json.dumps(prop)
    off = f"[buildLinkWidths({n}, {{width_by: 'none'}}, {p}), buildLinkWidths({n}, {{width_by: 'lanes'}}, null)]"
    assert node_module("palette.js", ["buildLinkWidths"], off) == [None, None]


def test_unmatched_links_are_dimmed(node_module):
    net = {"L": {"count": 2}, "linkStart": [0, 1, 2], "attrsIds": None}
    expr = (
        f"Array.from(dimUnmatched(new Uint8Array([9,9,9,222, 9,9,9,222]), {json.dumps(net)}, [10, 20], new Set([20])))"
    )
    assert node_module("palette.js", ["dimUnmatched"], expr) == [9, 9, 9, 40, 9, 9, 9, 222]


def test_the_filtered_scope_adds_the_view_filter(node_module):
    vf = {"table": "link", "where": [{"col": "lanes", "op": "gte", "val": 2}]}
    expr = (
        f"[combinedFilter([{{col:'name',op:'contains',val:'a'}}], 'filtered', 'link', {json.dumps(vf)}),"
        f" combinedFilter([], 'all', 'link', {json.dumps(vf)}),"
        f" combinedFilter([], 'filtered', 'node', {json.dumps(vf)}),"
        " combinedFilter([], 'filtered', 'link', null)]"
    )
    on, off, other, none = node_module("linking.js", ["combinedFilter"], expr)
    assert on == [{"col": "lanes", "op": "gte", "val": 2}, {"col": "name", "op": "contains", "val": "a"}]
    assert off is None and other is None and none is None
    hint = node_module("linking.js", ["scopeHint"], "[scopeHint('filtered', 0), scopeHint('filtered', 3)]")
    assert hint == ["No link matches the filter (Layers → Filter links).", ""]
    nodes = node_module(
        "linking.js", ["scopeHint"], "[scopeHint('filtered', 0, 'node'), scopeHint('filtered', 40, 'node')]"
    )
    assert nodes == ["Filtered applies to links: every row is listed."] * 2
    assert node_module("linking.js", ["scopeHint"], "scopeHint('all', 40, 'node')") == ""


def test_a_stale_pin_is_named_and_turns_off_the_query_form(node_module):
    stale = {**SEL, "status": "resolved", "intent": {"to_node": 60, "from_anchor": "a"}, "stale_pins": [60]}
    expr = f"[staleAnchors({json.dumps(stale)}), staleNotes({json.dumps(stale)}), exportChoices({json.dumps(stale)})]"
    anchors, notes, choice = node_module("selectmodel.js", ["staleAnchors", "staleNotes", "exportChoices"], expr)
    assert anchors == [{"role": "to", "nodeId": 60}]
    assert notes[0].startswith("The to anchor's pinned node 60 is no longer on the facility.")
    assert choice["resolved"] is True and choice["query"] is False and "re-pinned" in choice["reason"]
    fresh = {**stale, "stale_pins": []}
    assert node_module("selectmodel.js", ["staleNotes"], f"staleNotes({json.dumps(fresh)})") == []


@pytest.mark.parametrize(
    ("op", "raw", "want"),
    [
        ("eq", "007", "007"),  # a text key stays text: the server reads it as the column's type
        ("gte", " 2 ", "2"),
        ("contains", "Main St", "Main St"),
        ("eq", "", ""),
        ("isnull", "anything", None),
        ("notnull", "", None),
    ],
)
def test_a_filter_value_is_sent_as_typed(node_module, op, raw, want):
    assert node_module("filtermodel.js", ["filterValue"], f"filterValue({json.dumps(op)}, {json.dumps(raw)})") == want


def _filter_server(where, count=12):
    return {"active": "n1", "filters": {"n1": {"table": "link", "where": where, "count": count}}}


def test_a_recorded_filter_is_restored_into_the_controls(node_module):
    one = _filter_server([{"col": "ref", "op": "eq", "val": "007"}])
    empty = _filter_server([{"col": "name", "op": "isnull", "val": None}], count=None)
    view, nulls = node_module(
        "filtermodel.js", ["filterView"], f"[filterView({json.dumps(one)}), filterView({json.dumps(empty)})]"
    )
    assert view == {
        "mode": "controls",
        "count": "12 links match",
        "canClear": True,
        "note": "",
        "controls": {"col": "ref", "op": "eq", "val": "007", "valDisabled": False},
    }
    assert nulls["controls"] == {"col": "name", "op": "isnull", "val": "", "valDisabled": True}
    assert nulls["count"] == "filter no longer applies"


def test_no_filter_resets_the_controls(node_module):
    for server in ({"active": "n1", "filters": {}}, {"active": "n1", "filters": {"n2": {"where": []}}}, None):
        view = node_module("filtermodel.js", ["filterView"], f"filterView({json.dumps(server)})")
        assert view == {
            "mode": "none",
            "count": "",
            "canClear": False,
            "note": "",
            "controls": {"op": "eq", "val": "", "valDisabled": False},
        }


def test_a_filter_the_controls_cannot_send_back_is_shown_read_only(node_module):
    in_list = _filter_server([{"col": "ref", "op": "in", "val": ["a", "<b>"]}])
    several = _filter_server([{"col": "lanes", "op": "gte", "val": 2}, {"col": "name", "op": "notnull", "val": None}])
    a, b = node_module(
        "filtermodel.js", ["filterView"], f"[filterView({json.dumps(in_list)}), filterView({json.dumps(several)})]"
    )
    assert a["mode"] == "readonly" and "controls" not in a and a["canClear"] is True
    assert a["note"] == "Set from Python: ref in a, <b>."  # escaped by the panel (textContent)
    assert b["note"] == "Set from Python: lanes ≥ 2 and name is not empty."


def test_the_filter_key_changes_only_with_the_recorded_filter(node_module):
    s1 = _filter_server([{"col": "lanes", "op": "gte", "val": 2}])
    s2 = {**s1, "filters": {"n1": {**s1["filters"]["n1"], "count": 99}}}
    s3 = _filter_server([{"col": "lanes", "op": "gte", "val": 3}])
    none, other = {"active": "n1", "filters": {}}, {"active": "n2", "filters": {}}
    expr = f"[{', '.join(f'filterKey({json.dumps(s)})' for s in (s1, s2, s3, none, other))}]"
    k1, k2, k3, kn, ko = node_module("filtermodel.js", ["filterKey"], expr)
    assert k1 == k2 and k1 != k3 and kn != ko and kn != k1


def test_focus_moves_to_unpin_after_a_pin(node_module):
    expr = (
        "[unpinAfterPin('pin-to-60'), unpinAfterPin('pin-from-a-b'), unpinAfterPin('unpin-to'), unpinAfterPin('use-x')]"
    )
    assert node_module("selectmodel.js", ["unpinAfterPin"], expr) == ["unpin-to", "unpin-from", None, None]


ASSIST_PAYLOAD = {
    "turns": [
        {"id": 1, "role": "user", "text": "set lanes", "steps": [], "draft_id": None, "error": None},
        {"id": 2, "role": "assistant", "text": "", "draft_id": 3, "error": None, "steps": [
            {"summary": "select “x”", "python": "app.do(Select(...))", "status": "done", "result": "resolved: 2 links"},
            {"summary": "set lanes = 3 on 2 links", "python": "app.do(EditCells(...))", "status": "drafted",
             "result": ""},
        ]},
    ],
    "draft": {"id": 3, "turn_id": 2, "status": "pending", "actions": [{"type": "edit_cells"}]},
    "status": {"provider": "ollama", "model": "qwen2.5:7b", "local": True, "used": {"ollama/qwen2.5:7b": 1234},
               "budget": 200000, "busy": False, "sends": ["a"], "error": None},
}  # fmt: skip


def test_step_rows_and_status_labels(node_module):
    rows = node_module("assistmodel.js", ["stepRows"], f"stepRows({json.dumps(ASSIST_PAYLOAD['turns'][1])})")
    assert [r["label"] for r in rows] == ["Done", "Awaiting approval"]
    assert rows[0]["result"] == "resolved: 2 links"
    expr = "stepRows({steps: [{status: 'superseded'}, {status: 'stale'}, {status: 'odd'}]}).map(r => r.label)"
    assert node_module("assistmodel.js", ["stepRows"], expr) == [
        "Replaced by a newer question", "Out of date: the network changed", "odd"
    ]  # fmt: skip
    assert node_module("assistmodel.js", ["stepRows"], "stepRows({})") == []


def test_the_pending_draft_and_the_badge(node_module):
    p = json.dumps(ASSIST_PAYLOAD)
    stale = json.dumps({**ASSIST_PAYLOAD, "draft": {**ASSIST_PAYLOAD["draft"], "status": "stale"}})
    expr = f"[pendingDraft({p}), assistBadge({p}), assistBadge({{turns: [], draft: null}}), assistBadge({stale})]"
    draft, badge, none, gone = node_module("assistmodel.js", ["pendingDraft", "assistBadge"], expr)
    assert draft == {"id": 3, "steps": 1} and badge == "1" and none is None and gone is None


def test_budget_text(node_module):
    remote = {**ASSIST_PAYLOAD["status"], "local": False, "provider": "anthropic", "model": "h",
              "used": {"anthropic/h": 12000, "openai/g": 3000}, "remote_used": 15000}  # fmt: skip
    no_model = {**ASSIST_PAYLOAD["status"], "model": None, "used": {"ollama": 7}}
    expr = (
        f"[budgetText({json.dumps(ASSIST_PAYLOAD['status'])}), budgetText({json.dumps(remote)}),"
        f" budgetText({json.dumps(no_model)}), usageKey('ollama', null), usageKey('ollama', 'q')]"
    )
    local, rem, bare, k1, k2 = node_module("assistmodel.js", ["budgetText", "usageKey"], expr)
    assert local == "1,234 tokens used (local model: no limit)"
    assert rem == "15,000 of 200,000 tokens used this session (all remote models)"  # every remote model counts
    assert bare == "7 tokens used (local model: no limit)" and (k1, k2) == ("ollama", "ollama/q")  # as usage_key


def test_the_command_bar_routes_enter_to_select_and_mod_enter_to_ask(node_module):
    expr = (
        "[barRoute({key:'Enter'}), barRoute({key:'Enter', ctrlKey:true}),"
        " barRoute({key:'Enter', metaKey:true}), barRoute({key:'a'})]"
    )
    assert node_module("assistmodel.js", ["barRoute"], expr) == ["select", "ask", "ask", None]


def test_settings_switches_save_what_is_on_screen_and_list_only_offerable_actions(node_module):
    expr = "switchedOn([{checked: true, id: 'a'}, {checked: false, id: 'b'}, {checked: true, id: 'c'}])"
    assert node_module("assistmodel.js", ["switchedOn"], expr) == ["a", "c"]
    actions = [
        {"type": "style", "plugin": None, "assistant": True},
        {"type": "open_network", "plugin": None, "assistant": False},  # the server says: never offered
        {"type": "loud.shout", "plugin": "loud", "assistant": True},  # a plugin's: under Plugins instead
    ]
    got = node_module("assistmodel.js", ["offerableCore"], f"offerableCore({json.dumps(actions)}).map(a => a.type)")
    assert got == ["style"]


# ---------------------------------------------------------------------------- icons.js


ICON_NAMES = [
    "undo", "redo", "gear", "terminal", "code", "save", "folder-open", "play", "download", "check-circle",
    "alert-triangle", "x-circle", "circle", "filter", "x", "chevron-down", "layers", "crosshair", "grip", "life-buoy",
    "target", "sparkles", "skip-forward", "arrow-right", "mouse-pointer-click",
]  # fmt: skip


def test_icon_renders_an_inline_svg_that_is_hidden_from_readers_by_default(node_module):
    svg = node_module("icons.js", ["icon"], 'icon("undo")')
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert 'aria-hidden="true"' in svg and 'viewBox="0 0 24 24"' in svg and 'stroke="currentColor"' in svg
    assert 'width="18"' in svg and 'height="18"' in svg
    assert 'width="22"' in node_module("icons.js", ["icon"], 'icon("undo", {size: 22})')


def test_a_labelled_icon_is_an_image_for_readers(node_module):
    svg = node_module("icons.js", ["icon"], 'icon("gear", {label: "Settings"})')
    assert 'role="img"' in svg and 'aria-label="Settings"' in svg and "aria-hidden" not in svg


def test_an_unknown_icon_throws(node_module):
    expr = '(() => { try { icon("nope"); return null; } catch (e) { return e.message; } })()'
    assert "nope" in node_module("icons.js", ["icon"], expr)


def test_the_icon_set_has_every_name_the_workbench_uses(node_module):
    names = node_module("icons.js", ["ICONS"], "Object.keys(ICONS)")
    assert set(ICON_NAMES) <= set(names)


def test_every_data_icon_in_index_is_in_the_set(node_module):
    from netstead.workbench.server import STATIC_DIR

    html = (STATIC_DIR / "index.html").read_text()
    used = set(re.findall(r'data-icon="([\w-]+)"', html))
    assert used  # the header, dock and footer carry icon buttons
    assert used <= set(node_module("icons.js", ["ICONS"], "Object.keys(ICONS)"))


def test_a_prototype_key_is_not_an_icon(node_module):
    expr = '(() => { try { icon("toString"); return null; } catch (e) { return e.message; } })()'
    assert "toString" in node_module("icons.js", ["icon"], expr)


def test_redo_is_blocked_without_a_redo_stack(node_module):
    def blocked(summary):
        return node_module("editmodel.js", ["redoBlocked"], f"redoBlocked({summary})")

    reason = blocked("{redo_count: 0}")
    assert isinstance(reason, str) and reason
    assert blocked("{redo_count: 2}") == ""  # like undoBlocked: "" when allowed
    assert blocked("null") and blocked("{pending: 1}")  # no summary, or no redo_count


# --- netbuf.js: direction arrows (beta item 16) ---------------------------------------------------------------


def test_midpoint_by_length_halves_the_path_length_not_the_vertex_count(node_module):
    mid = "midpointByLength"
    assert node_module("netbuf.js", [mid], f"{mid}([[0,0],[10,0],[10,10]])") == [10, 0]
    assert node_module("netbuf.js", [mid], f"{mid}([[0,0],[4,0]])") == [2, 0]
    assert node_module("netbuf.js", [mid], f"{mid}([[0,0],[10,0],[10,30]])") == [10, 10]  # inside a segment
    # Many short vertices then one long segment: the middle vertex would sit near the start.
    assert node_module("netbuf.js", [mid], f"{mid}([[0,0],[1,0],[2,0],[3,0],[100,0]])") == [50, 0]
    assert node_module("netbuf.js", [mid], f"{mid}([[5,5]])") is None
    assert node_module("netbuf.js", [mid], f"{mid}([[5,5],[5,5]])") == [5, 5]  # zero length: the first point


def test_build_arrows_places_one_arrow_per_link_row_on_its_offset_side(node_module):
    paths = "[[[0,0],[4,0]], [[7,7]], [[0,0],[0,2],[0,4]]]"
    on = node_module("netbuf.js", ["buildArrows"], f"buildArrows({paths}, {{offset: true}})")
    off = node_module("netbuf.js", ["buildArrows"], f"buildArrows({paths}, {{offset: false}})")
    bare = node_module("netbuf.js", ["buildArrows"], f"buildArrows({paths})")
    assert [a["side"] for a in on] == [1, 1]
    assert [a["side"] for a in off] == [0, 0]
    assert [a["side"] for a in bare] == [0, 0]
    # A one-point path has no arrow, but the others keep their link index.
    assert [a["link"] for a in on] == [0, 2]
    # The position is the midpoint by length; the angle turns an up-pointing icon along the travel direction.
    assert [a["position"] for a in on] == [[2, 0], [0, 2]]
    assert [a["angle"] for a in on] == [-90, 0]
    mids = node_module(
        "netbuf.js",
        ["buildArrows", "midpointByLength"],
        f"buildArrows({paths}).map(a => [a.position, midpointByLength({paths}[a.link])])",
    )
    assert all(pos == mid for pos, mid in mids)


def test_link_paths_splits_the_flat_vertex_buffer_per_link(node_module):
    expr = "linkPaths(3, [0, 2, 3, 5], new Float32Array([0,0, 1,1, 2,2, 3,3, 4,4]))"
    assert node_module("netbuf.js", ["linkPaths"], expr) == [[[0, 0], [1, 1]], [[2, 2]], [[3, 3], [4, 4]]]


def test_arrow_pixel_offset_follows_the_right_hand_offset_line(node_module):
    # Screen pixels, +y down (deck's getPixelOffset). The offset is `amt` path widths to the right of travel,
    # the side the PathStyleExtension draws a positive offset on.
    def off(angle, side, width, amt=0.8):
        got = node_module("netbuf.js", ["arrowPixelOffset"], f"arrowPixelOffset({angle}, {side}, {width}, {amt})")
        return [round(v, 6) for v in got]

    assert off(-90, 1, 10) == [0, 8]  # eastbound: right is south, i.e. down the screen
    assert off(0, 1, 10) == [8, 0]  # northbound: right is east
    assert off(90, 1, 10) == [0, -8]  # westbound: right is north
    assert off(180, 1, 5) == [-4, 0]  # southbound: right is west
    assert off(-90, 0, 10) == [0, 0]  # offsets off: on the centerline


@pytest.mark.parametrize(("zoom", "size"), [(12, 8), (13, 8), (14, 10), (15, 12), (18, 18), (22, 18)])
def test_arrow_size_grows_with_zoom_between_8_and_18_px(node_module, zoom, size):
    assert node_module("netbuf.js", ["arrowSize"], f"arrowSize({zoom})") == size


@pytest.mark.parametrize(("zoom", "scale"), [(8, 0.4), (11, 0.4), (12.5, 0.7), (14, 1), (18, 1)])
def test_node_markers_shrink_when_zoomed_out(node_module, zoom, scale):
    assert node_module("netbuf.js", ["nodeRadiusScale"], f"nodeRadiusScale({zoom})") == pytest.approx(scale)


# ---- gridfilter.js: the table's per-column filter model and its chip text ----

_GF = ["createGridFilter", "chipText"]


def _gf(node_module, body: str):
    """Evaluate ``body`` with ``f`` bound to a fresh model."""
    return node_module("gridfilter.js", _GF, f"(() => {{ const f = createGridFilter(); {body} }})()")


def test_grid_filter_conditions_map_each_spec_to_a_server_condition(node_module):
    body = """
      f.setFilter("free_speed", {kind: "num", op: "gt", val: 40});
      f.setFilter("lanes", {kind: "num", op: "between", lo: 35, hi: 45});
      f.setFilter("name", {kind: "text", val: "Pine"});
      f.setFilter("shape", {kind: "empty", op: "isnull"});
      f.setFilter("allowed_uses", {kind: "set", mode: "any_of", values: ["auto", "truck"], listLike: true});
      f.setFilter("facility_type", {kind: "set", mode: "any_of", values: ["primary"], listLike: false});
      f.setFilter("roadway", {kind: "set", mode: "none_of", values: ["residential"], listLike: false});
      return [f.conditions(), f.active()];"""
    conds, active = _gf(node_module, body)
    assert conds == [
        {"col": "free_speed", "op": "gt", "val": 40},
        {"col": "lanes", "op": "between", "val": [35, 45]},
        {"col": "name", "op": "contains", "val": "Pine"},
        {"col": "shape", "op": "isnull", "val": None},
        {"col": "allowed_uses", "op": "any_of", "val": ["auto", "truck"]},
        {"col": "facility_type", "op": "in", "val": ["primary"]},  # a plain column: membership, not tokens
        {"col": "roadway", "op": "none_of", "val": ["residential"]},  # none_of works on plain cells too
    ]
    assert active == ["free_speed", "lanes", "name", "shape", "allowed_uses", "facility_type", "roadway"]


def test_grid_filter_bool_set_sends_booleans_not_their_names(node_module):
    body = (
        'f.setFilter("managed", {kind: "set", mode: "any_of", values: ["True"], listLike: false, bool: true});'
        " return f.conditions();"
    )
    assert _gf(node_module, body) == [{"col": "managed", "op": "in", "val": [True]}]


def test_grid_filter_remove_clear_get_and_a_replaced_column(node_module):
    body = """
      f.setFilter("a", {kind: "num", op: "eq", val: 1});
      f.setFilter("b", {kind: "text", val: "x"});
      f.setFilter("a", {kind: "num", op: "lt", val: 2});   // replaces, keeps its place
      const afterReplace = f.conditions();
      f.remove("b"); const afterRemove = f.active(); const gone = f.get("b"); const kept = f.get("a");
      f.setFilter("c", null); // a null spec is a removal, not an error
      f.setFilter("a", {kind: "num", op: "eq", val: 3}); f.clear();
      return [afterReplace, afterRemove, gone, kept, f.active(), f.conditions()];"""
    after_replace, after_remove, gone, kept, active, conds = _gf(node_module, body)
    assert after_replace == [{"col": "a", "op": "lt", "val": 2}, {"col": "b", "op": "contains", "val": "x"}]
    assert after_remove == ["a"] and gone is None and kept == {"kind": "num", "op": "lt", "val": 2}
    assert active == [] and conds == []


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        ('{kind: "num", op: "gt", val: "abc"}', "number"),
        ('{kind: "num", op: "between", lo: 5, hi: 1}', "between"),
        ('{kind: "num", op: "like", val: 1}', "operator"),
        ('{kind: "set", mode: "any_of", values: [], listLike: true}', "value"),
        ('{kind: "set", mode: "all_of", values: ["a"], listLike: false}', "all of"),
        ('{kind: "text", val: "  "}', "text"),
        ('{kind: "color"}', "kind"),
    ],
)
def test_grid_filter_refuses_a_malformed_spec(node_module, spec, message):
    body = f'try {{ f.setFilter("c", {spec}); return null; }} catch (e) {{ return e.message; }}'
    got = _gf(node_module, body)
    assert got and message in got.lower()


@pytest.mark.parametrize(
    ("col", "spec", "text"),
    [
        ("free_speed", '{kind: "num", op: "gt", val: 40}', "free_speed > 40"),
        ("free_speed", '{kind: "num", op: "gte", val: 40}', "free_speed ≥ 40"),
        ("free_speed", '{kind: "num", op: "ne", val: 40}', "free_speed ≠ 40"),
        ("free_speed", '{kind: "num", op: "between", lo: 35, hi: 45}', "free_speed 35–45"),  # noqa: RUF001 (an en dash)
        ("name", '{kind: "text", val: "Pine"}', 'name contains "Pine"'),
        (
            "allowed_uses",
            '{kind: "set", mode: "any_of", values: ["auto", "truck"], listLike: true}',
            "allowed_uses any of auto, truck",
        ),
        (
            "allowed_uses",
            '{kind: "set", mode: "all_of", values: ["auto", "truck"], listLike: true}',
            "allowed_uses all of auto, truck",
        ),
        (
            "facility_type",
            '{kind: "set", mode: "none_of", values: ["residential"]}',
            "facility_type none of residential",
        ),
        ("lanes", '{kind: "empty", op: "isnull"}', "lanes is empty"),
        ("lanes", '{kind: "empty", op: "notnull"}', "lanes is not empty"),
    ],
)
def test_grid_filter_chip_text(node_module, col, spec, text):
    assert node_module("gridfilter.js", _GF, f'chipText("{col}", {spec})') == text
    assert _gf(node_module, f'f.setFilter("{col}", {spec}); return f.chipText("{col}");') == text


def test_grid_filter_chip_text_elides_a_long_value_list(node_module):
    spec = '{kind: "set", mode: "any_of", values: ["a", "b", "c", "d", "e", "f"], listLike: true}'
    assert node_module("gridfilter.js", _GF, f'chipText("u", {spec})') == "u any of a, b, c, d +2"


# ---- resize.js: panel sizes (the map/table split percentage, the side column width) ----

SIZE_DEFAULTS = {"split": 55, "side": 330, "details": 320}


@pytest.mark.parametrize(
    ("kind", "value", "expected"),
    [
        ("split", 95, 80),
        ("split", 5, 20),
        ("split", 40, 40),
        ("side", 100, 240),
        ("side", 9999, 720),
        ("side", 500, 500),
        ("details", 100, 260),
        ("details", 9999, 640),
        ("details", 400, 400),
    ],
)
def test_clamp_size_keeps_each_panel_within_its_range(node_module, kind, value, expected):
    assert node_module("resize.js", ["clampSize"], f'clampSize("{kind}", {value})') == expected


def parse_sizes(node_module, stored: str):
    return node_module("resize.js", ["parseSizes"], f"parseSizes({stored})")


def test_clamp_size_of_a_non_number_is_the_default(node_module):
    assert node_module("resize.js", ["clampSize"], 'clampSize("split", NaN)') == 55
    assert node_module("resize.js", ["clampSize"], 'clampSize("side", "wide")') == 330


def test_size_defaults_match_the_stylesheet(node_module):
    assert node_module("resize.js", ["DEFAULTS"], "DEFAULTS") == SIZE_DEFAULTS


@pytest.mark.parametrize("stored", ['"garbage"', "null", '"[1,2]"', '"42"', '""'])
def test_parse_sizes_falls_back_to_defaults_on_garbage(node_module, stored):
    assert parse_sizes(node_module, stored) == SIZE_DEFAULTS


def test_parse_sizes_reads_valid_fields(node_module):
    got = parse_sizes(node_module, """'{"split":40,"side":500,"details":400}'""")
    assert got == {"split": 40, "side": 500, "details": 400}


def test_parse_sizes_defaults_each_bad_field_on_its_own(node_module):
    assert parse_sizes(node_module, """'{"split":"x","side":500}'""") == {"split": 55, "side": 500, "details": 320}
    assert parse_sizes(node_module, """'{"split":40}'""") == {
        "split": 40,
        "side": 330,
        "details": 320,
    }  # an older store
    # an out-of-range number is clamped, not dropped
    assert parse_sizes(node_module, """'{"split":99,"side":1,"details":9999}'""") == {
        "split": 80,
        "side": 240,
        "details": 640,
    }


def test_serialize_sizes_round_trips(node_module):
    expr = "parseSizes(serializeSizes({split: 40, side: 500, details: 400}))"
    assert node_module("resize.js", ["parseSizes", "serializeSizes"], expr) == {
        "split": 40,
        "side": 500,
        "details": 400,
    }
    raw = node_module("resize.js", ["serializeSizes"], "serializeSizes({split: 40, side: 500, details: 400, extra: 1})")
    assert json.loads(raw) == {"split": 40, "side": 500, "details": 400}


# ---- recents.js: the Open menu's recent networks ----


def recent_entries(node_module, stored, limit=None):
    args = json.dumps(stored) + (f", {limit}" if limit is not None else "")
    return node_module("recents.js", ["recentEntries"], f"recentEntries({args})")


def test_recent_entries_keep_newest_first_and_cap_at_three(node_module):
    stored = [{"source": f"/n/{i}", "label": f"net{i}"} for i in range(5)]
    assert recent_entries(node_module, stored) == [
        {"label": "net0", "path": "/n/0"},
        {"label": "net1", "path": "/n/1"},
        {"label": "net2", "path": "/n/2"},
    ]
    assert len(recent_entries(node_module, stored, 5)) == 5


def test_recent_entries_dedupe_by_path_keeping_the_newest(node_module):
    stored = [{"source": "/a", "label": "first"}, {"source": "/b", "label": "b"}, {"source": "/a", "label": "older"}]
    assert recent_entries(node_module, stored) == [{"label": "first", "path": "/a"}, {"label": "b", "path": "/b"}]


def test_recent_entries_leave_out_the_click_tour_copy(node_module):
    stored = [
        {"source": "/var/folders/x/T/netstead-tour-ab12/leavenworth", "label": "Leavenworth (tour)"},
        {"source": "C:\\Temp\\netstead-tour-cd34\\leavenworth", "label": "Leavenworth (tour)"},
        {"source": "/data/netstead-tours-notes/net", "label": "mine"},
    ]
    assert recent_entries(node_module, stored) == [{"label": "mine", "path": "/data/netstead-tours-notes/net"}]


def test_recent_entries_tolerate_garbage(node_module):
    assert recent_entries(node_module, None) == []
    assert recent_entries(node_module, [{"label": "no source"}, None, {"source": "/x/"}]) == [
        {"label": "x", "path": "/x/"}
    ]


# ---- validity.js: the header's validity light ----


def validity(node_module, server):
    return node_module("validity.js", ["validityState"], f"validityState({json.dumps(server)})")


def _validated(counts, stale=False):
    return {"active": "n", "issues": {"n": {"version": 2, "stale": stale, "counts": counts}}}


def test_validity_unknown_without_a_validation(node_module):
    assert validity(node_module, None) == {"level": "unknown", "icon": "circle", "tip": "Not validated yet"}
    assert validity(node_module, {"active": "n", "issues": {}})["level"] == "unknown"
    assert (
        validity(node_module, {"active": "n", "issues": {"other": {"version": 1, "counts": {}}}})["level"] == "unknown"
    )


def test_validity_stale_after_the_network_changed(node_module):
    v = validity(node_module, {"active": "n", "issues": {"n": {"version": 4, "stale": True, "counts": {"error": 2}}}})
    assert v == {
        "level": "stale",
        "icon": "circle",
        "tip": "Validated v4; the network changed since: re-run validation",
    }


def test_validity_error_warn_and_clean_with_plurals(node_module):
    assert validity(node_module, _validated({"error": 3, "warning": 1, "info": 16})) == {
        "level": "error",
        "icon": "x-circle",
        "tip": "3 errors, 1 warning, 16 info",
    }
    assert validity(node_module, _validated({"error": 1})) == {"level": "error", "icon": "x-circle", "tip": "1 error"}
    assert validity(node_module, _validated({"warning": 1, "info": 16})) == {
        "level": "warn",
        "icon": "alert-triangle",
        "tip": "1 warning, 16 info",
    }
    assert validity(node_module, _validated({"warning": 2})) == {
        "level": "warn",
        "icon": "alert-triangle",
        "tip": "2 warnings",
    }
    assert validity(node_module, _validated({"info": 5})) == {
        "level": "clean",
        "icon": "check-circle",
        "tip": "Valid: 0 errors, 0 warnings, 5 info",
    }
    assert validity(node_module, _validated({})) == {
        "level": "clean",
        "icon": "check-circle",
        "tip": "Valid: 0 errors, 0 warnings",
    }


# ---- palette.js: node colors follow the links' palette rules

_NODE_STYLE = 'ramp: "Blues", node_ramp: "YlOrRd", colors: {nodes: [1, 2, 3]}'


def test_node_colors_single_categorical_continuous_and_null(node_module):
    expr = (
        "(() => { const net = {N: {count: 3}}; const rows = c => [0, 1, 2].map(i => [...c.slice(i * 4, i * 4 + 4)]);"
        f" const single = buildNodeColors(net, {{node_color_by: 'none', {_NODE_STYLE}}}, null);"
        f" const cat = buildNodeColors(net, {{node_color_by: 'ctrl_type', {_NODE_STYLE}}},"
        " {name: 'ctrl_type', kind: 'categorical', categories: ['stop', 'yield'], values: ['stop', null, 'yield']});"
        f" const num = buildNodeColors(net, {{node_color_by: 'z', {_NODE_STYLE}}},"
        " {name: 'z', kind: 'continuous', min: 0, max: 10, values: [0, 5, 10]});"
        f" const other = buildNodeColors(net, {{node_color_by: 'ctrl_type', {_NODE_STYLE}}},"
        " {name: 'z', kind: 'continuous', values: [1, 2, 3]});"
        " return [rows(single), rows(cat), rows(num), rows(other)]; })()"
    )
    single, cat, num, other = node_module("palette.js", ["buildNodeColors"], expr)
    assert single == [[1, 2, 3, 150]] * 3 and other == single  # no property, or the wrong one: the single color
    assert cat == [[228, 66, 62, 215], [205, 208, 214, 215], [57, 126, 184, 215]]  # palette, null, palette
    assert num == [[255, 237, 160, 215], [254, 178, 76, 215], [240, 59, 32, 215]]  # the ramp's ends and middle


def test_nodes_use_their_own_ramp_and_the_ramp_menu_lists_the_ramps(node_module):
    expr = (
        "(() => { const net = {N: {count: 2}};"
        " const p = {name: 'z', kind: 'continuous', min: 0, max: 1, values: [0, 1]};"
        " const style = {node_color_by: 'z', ramp: 'Blues', node_ramp: 'Viridis', colors: {nodes: [1, 2, 3]}};"
        " const c = buildNodeColors(net, style, p);"
        " return [[...c.slice(0, 3)], [...c.slice(4, 7)]]; })()"
    )
    assert node_module("palette.js", ["buildNodeColors"], expr) == [[68, 1, 84], [253, 231, 37]]  # Viridis, not Blues
    menu = node_module("palette.js", ["rampMenu"], 'rampMenu("Blues")')
    assert [m["name"] for m in menu] == ["YlOrRd", "Blues", "Viridis"]
    assert [m["selected"] for m in menu] == [False, True, False]
    assert all(m["gradient"].startswith("linear-gradient(90deg, rgb(") for m in menu)
    assert node_module("palette.js", ["rampGradient"], 'rampGradient("nope") === rampGradient("YlOrRd")') is True


def test_node_style_semantic_for_ctrl_type_generic_otherwise(node_module):
    expr = (
        "(() => { const net = {N: {count: 5}};"
        " const rows = (c, n) => [...Array(n).keys()].map(i => [...c.slice(i * 4, i * 4 + 4)]);"
        f" const ct = buildNodeStyle(net, {{node_color_by: 'ctrl_type', {_NODE_STYLE}}},"
        " {name: 'ctrl_type', kind: 'categorical', categories: ['signal', 'no_control', 'odd'],"
        " values: ['no_control', 'signal', 'odd', null, 'signal']});"
        f" const gen = buildNodeStyle(net, {{node_color_by: 'z', {_NODE_STYLE}}},"
        " {name: 'z', kind: 'categorical', categories: ['a', 'b'], values: ['a', 'b', 'a', 'b', 'a']});"
        f" const none = buildNodeStyle(net, {{node_color_by: 'none', {_NODE_STYLE}}}, null);"
        " return [rows(ct.colors, 5), [...ct.radii], ct.order && [...ct.order], rows(gen.colors, 2), [...gen.radii],"
        " gen.order, rows(none.colors, 1), [...none.radii], none.order]; })()"
    )
    got = node_module("palette.js", ["buildNodeStyle"], expr)
    ct, ct_r, order, gen, gen_r, gen_order, none, none_r, none_order = got
    assert ct[1][:3] == [214, 39, 40] and ct_r[1] == 7 and ct_r[4] == 7  # signal: red, 7 px
    assert ct[0] == [150, 155, 165, 150] and ct_r[0] == 2.5  # no_control: grey, 2.5 px
    assert ct[2][:3] == [77, 175, 74] and ct_r[2] == 2  # unknown value: its generic palette color, default radius
    assert ct[3][:3] == [205, 208, 214] and ct_r[3] == 2  # null: the default
    assert order[-2:] == [1, 4]  # signals draw last
    assert gen[0][:3] == [228, 66, 62] and gen[1][:3] == [57, 126, 184] and set(gen_r) == {2} and gen_order is None
    assert none[0] == [1, 2, 3, 150] and set(none_r) == {2} and none_order is None


# ---- issuegroups.js: the Validate panel's client-side grouping (mirrors corral.reports.grouping.group_issues)

_STRUCTURAL = (
    "[0, 1, 2].map(k => ({i: k, code: 'structural.missing_optional_resource', severity: 'info', "
    "category: 'structural', table: ['zone', 'config', 'curb_seg'][k], row: null, anchor: null}))"
)


def test_structural_findings_without_a_row_fold_into_one_group(node_module):
    got = node_module("issuegroups.js", ["groupIssues"], f"groupIssues({_STRUCTURAL})")
    assert len(got) == 1 and got[0]["group"] is True
    assert (got[0]["code"], got[0]["severity"], got[0]["count"]) == ("structural.missing_optional_resource", "info", 3)
    assert got[0]["tables"] == ["zone", "config", "curb_seg"] and [i["i"] for i in got[0]["issues"]] == [0, 1, 2]


def test_located_and_lone_findings_stand_alone_in_report_order(node_module):
    expr = (
        "groupIssues([{i: 0, code: 'fk.unverifiable', severity: 'warning', category: 'referential', table: 'link',"
        " row: 3},"
        " {i: 1, code: 'structural.unexpected_resource', severity: 'warning', category: 'structural', table: 'x',"
        " row: null},"
        " {i: 2, code: 'fk.unverifiable', severity: 'warning', category: 'referential', table: 'link', row: 4},"
        " {i: 3, code: 'structural.missing_optional_resource', severity: 'info', table: 'a', row: null},"
        " {i: 4, code: 'structural.missing_optional_resource', severity: 'info', table: 'b', row: null},"
        " {i: 5, code: 'structural.missing_optional_resource', severity: 'warning', table: 'c', row: null}])"
        ".map(g => g.group ? ['group', g.code, g.count] : ['one', g.issue.i])"
    )
    assert node_module("issuegroups.js", ["groupIssues"], expr) == [
        ["one", 0],
        ["one", 1],  # a group of one is not a group
        ["one", 2],  # rows never group, even with a shared code
        ["group", "structural.missing_optional_resource", 2],  # the category may be read from the code's prefix
        ["one", 5],  # another severity is another key
    ]
    assert node_module("issuegroups.js", ["groupIssues"], "groupIssues(null)") == []


def test_a_group_summarises_like_corral_with_a_name_limit(node_module):
    expr = (
        "(() => { const g = groupIssues(Array.from({length: 10}, (_, k) => ("
        "{code: 'structural.missing_optional_resource', severity: 'info', category: 'structural', table: 't' + k,"
        " row: null})))[0];"
        " return [groupSummary(g), groupSummary(g, 2),"
        " groupSummary({code: 'structural.odd', count: 2, tables: ['a', 'b']})]; })()"
    )
    assert node_module("issuegroups.js", ["groupIssues", "groupSummary"], expr) == [
        "optional resources absent: t0, t1, t2, t3, t4, t5, t6, t7 (+2 more)",
        "optional resources absent: t0, t1 (+8 more)",
        "2 findings on: a, b",
    ]


def test_located_means_an_anchor_the_map_can_use(node_module):
    expr = (
        "[located({anchor: {link: 7}}), located({anchor: {node: 2}}), located({anchor: {lonlat: [1, 2]}}),"
        " located({anchor: null}), located({key: 7}), located(null)]"
    )
    assert node_module("issuegroups.js", ["located"], expr) == [True, True, True, False, False, False]


def test_thinking_text_adds_seconds_after_three(node_module):
    expr = (
        "[thinkingText({provider: 'ollama', model: 'qwen', elapsedMs: 1200}),"
        " thinkingText({provider: 'ollama', model: 'qwen', elapsedMs: 7200}),"
        " thinkingText({provider: 'ollama', model: '', elapsedMs: 0}), thinkingText({elapsedMs: 100})]"
    )
    got = node_module("assistmodel.js", ["thinkingText"], expr)
    assert got == ["Thinking… (ollama · qwen)", "Thinking… 7 s", "Thinking… (ollama)", "Thinking…"]


def test_place_search_shows_real_errors_not_no_matches(node_module):
    names = ["candidatesHTML"]

    def render(result_js: str) -> str:
        return node_module("placesearch.js", names, f"candidatesHTML({result_js})")

    assert "No matches." in render("{candidates: []}")
    listed = render('{candidates: [{display_name: "King County <WA>", type: "administrative"}]}')
    assert 'data-i="0"' in listed and "King County &lt;WA&gt;" in listed and "No matches" not in listed
    missing = render('{error: Object.assign(new Error("requires the osm extra"), {status: 501})}')
    assert "Place search needs the [osm] extra: requires the osm extra" in missing and "No matches" not in missing
    failed = render('{error: Object.assign(new Error("place search failed: Timeout: slow"), {status: 502})}')
    assert "Place search failed: Timeout: slow" in failed and "failed: place search failed" not in failed


def test_build_modes_are_roads_and_paths_and_legacy_names_map(node_module):
    names = ["toggleMode", "normalizeModes", "modesProblem", "MODES"]

    def run(expr):
        return node_module("buildmodes.js", names, expr)

    assert run("MODES.map(m => m.id)") == ["roads", "paths"]
    assert run('toggleMode(["roads"], "paths", true)') == ["roads", "paths"]
    assert run('toggleMode(["paths", "roads"], "roads", false)') == ["paths"]
    assert run('toggleMode([], "paths", true)') == ["paths"]
    assert run('normalizeModes("drive")') == ["roads"]
    assert run('normalizeModes("bike")') == ["roads", "paths"]
    assert run('normalizeModes(["all"])') == ["roads", "paths"]
    assert run('normalizeModes(["paths", "boat"])') == ["paths"]
    assert run('normalizeModes("hovercraft")') == ["roads"]
    assert run("modesProblem([])") != "" and run('modesProblem(["roads"])') == ""


def test_related_steps_control_shows_only_for_the_related_scope(node_module):
    names = ["hopsView", "hopsFromValue", "HOPS_TIP"]

    def run(expr):
        return node_module("hops.js", names, expr)

    assert run('hopsView("related", 2)') == {"hidden": False, "value": "2"}
    assert run('hopsView("related", 1)') == {"hidden": False, "value": "1"}
    for scope in ("all", "selection", "highlighted", "filtered"):
        assert run(f'hopsView("{scope}", 2)')["hidden"] is True
    assert run('[hopsFromValue("2"), hopsFromValue("1"), hopsFromValue("x")]') == [2, 1, 1]
    assert "1 step" in run("HOPS_TIP") and "2 steps" in run("HOPS_TIP")


INFO = {
    "installed": {"osm": False, "overture": True},
    "install": {
        "osm": {"uv": "uv add 'x[osm]'", "pip": "pip install 'x[osm]'"},
        "overture": {"uv": "uv add 'x[overture]'", "pip": "pip install 'x[overture]'"},
        "osm,overture": {"uv": "uv add 'x[osm,overture]'", "pip": "pip install 'x[osm,overture]'"},
    },
    "docs_url": "https://example.test/install/",
}


def test_extras_a_choice_needs(node_module):
    names = ["extrasFor", "missingExtras"]

    def run(expr):
        return node_module("extrasnotice.js", names, expr)

    assert run('extrasFor("osm")') == ["osm"] and run('extrasFor("overture")') == ["overture"]
    assert run('extrasFor("overture", {place: true})') == ["overture", "osm"] and run('extrasFor("local")') == []
    installed = json.dumps(INFO["installed"])
    assert run(f'missingExtras(["overture", "osm"], {installed})') == ["osm"]
    assert run('missingExtras(["osm"], null)') == []  # not answered yet: do not block


def test_extras_notice_shows_both_commands_with_copy_and_the_docs_link(node_module):
    names = ["noticeHTML"]
    html = node_module("extrasnotice.js", names, f'noticeHTML(["osm"], {json.dumps(INFO)})')
    assert "Install the [osm] extra to use this:" in html
    assert html.index("uv add") < html.index("pip install") and html.count("data-copy") == 2
    assert 'href="https://example.test/install/"' in html and "How to install" in html
    both = node_module("extrasnotice.js", names, f'noticeHTML(["overture", "osm"], {json.dumps(INFO)})')
    assert "[overture] and [osm] extras" in both and "x[osm,overture]" in both
    assert node_module("extrasnotice.js", names, f"noticeHTML([], {json.dumps(INFO)})") == ""


def test_related_explanation_is_generic_or_uses_the_real_answer(node_module):
    names = ["relatedExplanation", "subjectOf", "GENERIC"]

    def run(expr):
        return node_module("relatedhelp.js", names, expr)

    generic = run("GENERIC")
    assert run("relatedExplanation({})") == generic
    assert run('relatedExplanation({subject: "link 1", related: null})') == generic
    text = " ".join(generic)
    for key in ("lane.link_id = 17", "link_tod.link_id = 17", "link.from_node_id", "lane_tod.lane_id"):
        assert key in text
    assert run('subjectOf({table: "link", id: 17}, [1, 2])') == "link 17"
    assert run("subjectOf(null, [1, 2])") == "2 highlighted links" and run("subjectOf(null, [])") == ""
    node = {"table": "node", "hop": 1, "via": ["link.from_node_id"], "count": 2, "partial": False}
    lane = {"table": "lane", "hop": 1, "via": ["lane.link_id"], "count": 1, "partial": False}
    related = {"hops": 1, "tables": [node, lane]}
    lines = run(f'relatedExplanation({{subject: "link 1", related: {json.dumps(related)}}})')
    assert lines[0].startswith("For link 1") and "2 node rows (link.from_node_id)" in lines[1]
    assert "1 lane row (lane.link_id)" in lines[1] and "Choose 2 steps" in lines[-1]
    two = dict(related, hops=2)
    lines = run(f'relatedExplanation({{subject: "link 1", related: {json.dumps(two)}}})')
    assert "nothing more in this network" in lines[2]


def test_tab_labels_say_what_the_badge_means(node_module):
    got = node_module(
        "tabs.js",
        ["tabLabel", "countOf"],
        '[tabLabel("Edit", {text: "1", dirty: true, title: countOf(1, "unsaved edit")}), tabLabel("Edit", null),'
        ' tabLabel("Find", {text: "16", title: "16 selected links"}), tabLabel("Find", 3), countOf(0, "edit")]',
    )
    assert got == ["Edit — 1 unsaved edit", "Edit", "Find — 16 selected links", "Find — 3", "0 edits"]


STYLE_ON = {"color_by": "facility_type", "node_color_by": "ctrl_type"}
STYLE_OFF = {"color_by": "none", "node_color_by": "none"}


def _patch(node_module, kind, style):
    return node_module(
        "viewmodel.js", ["swatchPatch"], f"swatchPatch({json.dumps(kind)}, [1, 2, 3], {json.dumps(style)})"
    )


def test_a_swatch_pick_turns_off_that_layers_color_by_in_the_same_action(node_module):
    assert _patch(node_module, "nodes", STYLE_ON) == {"colors": {"nodes": [1, 2, 3]}, "node_color_by": "none"}
    assert _patch(node_module, "links", STYLE_ON) == {"colors": {"links": [1, 2, 3]}, "color_by": "none"}
    assert _patch(node_module, "nodes", STYLE_OFF) == {"colors": {"nodes": [1, 2, 3]}}
    assert _patch(node_module, "selection", STYLE_ON) == {"colors": {"selection": [1, 2, 3]}}


def test_swatch_tooltips_say_when_a_color_by_is_on(node_module):
    def tip(kind, style):
        return node_module("viewmodel.js", ["swatchTip"], f"swatchTip({json.dumps(kind)}, {json.dumps(style)})")

    assert tip("nodes", STYLE_ON) == "Single color (turns off Color nodes by: ctrl_type)"
    assert tip("links", STYLE_ON) == "Single color (turns off Color links by: facility_type)"
    assert tip("nodes", STYLE_OFF) == "Node color"


def test_the_layers_card_is_open_unless_stored_as_closed(node_module):
    names = ["parseCardOpen", "CARD_KEY"]
    assert node_module("viewmodel.js", names, "CARD_KEY") == "wb.layers.open"
    expr = 'parseCardOpen("false"), parseCardOpen("true"), parseCardOpen(null), parseCardOpen("garbage")'
    assert node_module("viewmodel.js", names, f"[{expr}]") == [False, True, True, True]


def test_a_click_picks_nodes_over_links_and_never_a_hidden_layer(node_module):
    def pick(hits, show, hidden=()):
        expr = f"pickPriority({json.dumps(hits)}, {json.dumps({'show': show})}, new Set({json.dumps(list(hidden))}))"
        return node_module("pickmodel.js", ["pickPriority"], expr)

    both = [{"layerId": "links", "index": 4}, {"layerId": "nodes", "index": 2}]
    on = {"links": True, "nodes": True}
    assert pick(both, on)["layerId"] == "nodes"
    assert pick(both, {"links": True, "nodes": False})["layerId"] == "links"
    assert pick(both[:1], {"links": False, "nodes": True}) is None
    with_overlay = [*both, {"layerId": "hello.dots", "index": 0}]
    assert pick(with_overlay, on)["layerId"] == "hello.dots"
    assert pick(with_overlay, on, ["hello.dots"])["layerId"] == "nodes"
    assert pick([], on) is None


# ---- llmstatus.js: the header robot's status (color from readiness; privacy stays in the tooltip words)

_OLLAMA = '{provider: "ollama", label: "Ollama", kind: "local", usable: true, configured: true}'
_DOWN = (
    '{provider: "ollama", label: "Ollama", kind: "local", usable: false, configured: false,'
    ' error: "Ollama is not running"}'
)
_NOKEY = '{provider: "anthropic", label: "Anthropic", kind: "remote", usable: false, configured: false, error: null}'
_KEYED = '{provider: "anthropic", label: "Anthropic", kind: "remote", usable: true, configured: true}'


def test_the_robot_status_is_green_yellow_or_red(node_module):
    calls = [
        f"{{provider: 'ollama', row: {_OLLAMA}, model: 'qwen2.5:7b', privacy: 'Nothing leaves this machine.'}}",
        "{provider: 'stub', privacy: 'Offline pattern parser: nothing leaves this machine.'}",
        f"{{provider: 'ollama', row: {_DOWN}, model: 'qwen2.5:7b'}}",
        f"{{provider: 'ollama', row: {_OLLAMA}, model: 'qwen2.5:7b', modelMissing: true}}",
        f"{{provider: 'anthropic', row: {_NOKEY}, model: 'claude-x'}}",
        f"{{provider: 'anthropic', row: {_KEYED}, model: 'claude-x'}}",
        "{provider: 'nope', row: null}",
    ]
    expr = "[" + ", ".join(f"llmStatus({c})" for c in calls) + "]"
    got = node_module("llmstatus.js", ["llmStatus"], expr)
    assert [g["state"] for g in got] == [
        "ready",
        "offline",
        "unavailable",
        "unavailable",
        "unavailable",
        "ready",
        "unavailable",
    ]
    assert got[0]["text"] == "Language model: Ollama · qwen2.5:7b — ready. Nothing leaves this machine."
    assert got[1]["text"].startswith("Language model: Offline (pattern) — offline pattern parser only.")
    assert "not available: Ollama is not running" in got[2]["text"]
    assert "qwen2.5:7b is not installed; run: ollama pull qwen2.5:7b" in got[3]["text"]
    assert "no Anthropic API key is set" in got[4]["text"]
    assert "nope is not set up" in got[6]["text"]


_TYPES = (
    "[{code: 'quality.high_speed_residential', severity: 'warning', count: 271,"
    " fix_hint: 'Lower the speed.', tables: ['link']},"
    " {code: 'x.info', severity: 'info', count: 400, fix_hint: null, tables: ['node']},"
    " {code: 'a.err', severity: 'error', count: 2, fix_hint: 'Fix it.', tables: ['link']},"
    " {code: 'b.warn', severity: 'warning', count: 271, fix_hint: null, tables: []},"
    " {code: 'structural.missing_optional_resource', severity: 'info', count: 3, fix_hint: 'h',"
    " tables: ['lane', 'zone', 'use']}]"
)


def test_type_groups_order_by_severity_then_count(node_module):
    got = node_module("issuegroups.js", ["orderGroups"], f"orderGroups({_TYPES}).map(g => g.code)")
    assert got == [
        "a.err",  # errors first, however few
        "b.warn",  # warnings: equal counts break on code
        "quality.high_speed_residential",
        "x.info",  # then info, largest first
        "structural.missing_optional_resource",
    ]
    assert node_module("issuegroups.js", ["orderGroups"], "orderGroups(null)") == []


def test_type_group_titles_blurbs_and_totals(node_module):
    names = ["groupTitle", "groupBlurb", "totalsLine", "typeOptionLabel", "remaining", "typeKey"]
    expr = (
        f"(() => {{ const g = {_TYPES}; return [groupTitle(g[0]), groupBlurb(g[0]), groupBlurb(g[1]), groupBlurb(g[4]),"
        " totalsLine(287, g), totalsLine(1, [g[0]]), totalsLine(0, []), typeOptionLabel('a.b', 1234),"
        " remaining(271, 50), remaining(5, 9), typeKey(g[0])]; })()"
    )
    assert node_module("issuegroups.js", names, expr) == [
        "quality.high_speed_residential · warning · 271",
        "Lower the speed.",  # the rule's hint, shown once for the group
        "",
        "optional resources absent: lane, zone, use",  # structural groups name their resources, as before
        "287 findings in 5 types",
        "1 finding in 1 type",
        "No findings",
        "a.b (1,234)",
        221,
        0,
        "quality.high_speed_residential\u0000warning",
    ]


def test_examples_list_renders_one_open_button_per_example(node_module):
    items = [
        {"id": "a", "name": "Alpha <WA>", "description": "A & B", "links": 1234, "nodes": 56, "source": "/x/a b"},
        {"id": "b", "name": "Beta", "description": "Second", "links": 7, "nodes": 3, "source": "/x/b"},
    ]
    html = node_module("examplesmodel.js", ["examplesHTML"], f"examplesHTML({json.dumps(items)})")
    assert html.index("Included examples") < html.index("Alpha")
    assert html.count("data-example-source=") == 2 and 'data-example-source="/x/a b"' in html
    assert "Alpha &lt;WA&gt;" in html and "A &amp; B" in html and "1,234 links, 56 nodes" in html
    assert node_module("examplesmodel.js", ["examplesHTML"], "examplesHTML([])") == ""


def test_a_group_with_no_finding_on_the_map_says_so(node_module):
    blurbs = node_module(
        "issuegroups.js",
        ["groupBlurb"],
        "[groupBlurb({code: 'quality.x', fix_hint: 'Fix it.', count: 3, located: 0}),"
        " groupBlurb({code: 'quality.x', fix_hint: 'Fix it.', count: 3, located: 2}),"
        " groupBlurb({code: 'quality.y', count: 2, located: 0}),"
        " groupBlurb({code: 'quality.z', fix_hint: 'Hint.', count: 1})]",
    )
    assert blurbs == ["Fix it. (not on the map)", "Fix it.", "(not on the map)", "Hint."]


def test_find_form_sentences_match_what_the_offline_parser_reads(node_module):
    from netstead.select.parse import StubParser

    f = {
        "street": " Pine  Street ",
        "from": "Orchard Street",
        "to": "Central Avenue",
        "type": "Residential",
        "ids": "59 60,61",
    }
    got = node_module(
        "findmodel.js",
        ["patternSentence"],
        f"['street', 'between', 'type', 'ids'].map(p => patternSentence(p, {json.dumps(f)}))",
    )
    assert got == [
        "Pine Street",
        "Pine Street between Orchard Street and Central Avenue",
        "All Residential links",
        "Links 59, 60, 61",
    ]
    street, between, kind, ids = (StubParser().parse(s) for s in got)
    assert street.facility.name == "Pine Street" and street.from_anchor is None
    assert (between.from_anchor, between.to_anchor) == ("Orchard Street", "Central Avenue")
    assert kind.select_all and kind.conditions == {"facility_type": ["residential"]}
    assert ids.link_ids == [59, 60, 61]


def test_find_form_required_blanks_and_messages(node_module):
    expr = """[
      requiredMissing("street", { street: "" }),
      requiredMissing("between", { street: "Pine Street", from: " ", to: "Central" }),
      requiredMissing("ids", { ids: "5, x" }),
      requiredMissing("type", { type: "primary" }),
      patternSentence("between", { street: "Pine Street", from: "A" }),
      missingMessage("between", { street: "Pine Street" }),
      missingMessage("ids", { ids: "5, x" }),
      missingMessage("street", { street: "Pine Street" })
    ]"""
    got = node_module("findmodel.js", ["requiredMissing", "patternSentence", "missingMessage"], expr)
    assert got == [
        ["street"],
        ["from"],
        ["ids"],
        [],
        "",
        "Fill in: From cross street, To cross street.",
        "Ids: type link ids as whole numbers, like 59, 60.",
        "",
    ]


def test_find_form_cross_choices_and_mode(node_module):
    expr = """[
      crossChoices(["A", "B", "C"], ["C", "B"], "b"),
      crossChoices(["A", "B"], null, ""),
      crossChoices(["A", "B"], [], "A"),
      useForm("stub"), useForm("ollama"), parseIds("1, 2"), parseIds("1 a"), parseIds("")
    ]"""
    got = node_module("findmodel.js", ["crossChoices", "useForm", "parseIds"], expr)
    assert got == [["C"], ["A", "B"], ["B"], True, False, [1, 2], None, None]


def test_a_changed_provider_or_model_is_reported_once_and_the_first_pair_is_not_a_change(node_module):
    expr = """(() => {
      const a = {provider: "stub", model: null}, b = {provider: "ollama", model: "qwen2.5:7b"};
      const first = selectionChange(null, a);
      const same = selectionChange(first.key, a);
      const provider = selectionChange(first.key, b);
      const model = selectionChange(provider.key, {provider: "ollama", model: "llama3.1:8b"});
      const none = selectionChange(provider.key, null);
      return [first, same, provider, model, none];
    })()"""
    first, same, provider, model, none = node_module("llmstatus.js", ["selectionChange"], expr)
    assert first == {"key": "stub|", "changed": False}  # the page loaded it already
    assert same["changed"] is False
    assert provider == {"key": "ollama|qwen2.5:7b", "changed": True}
    assert model["changed"] is True
    assert none == {"key": "", "changed": True}


def test_find_buttons_say_how_select_and_ask_differ(node_module):
    offline, model = node_module(
        "findmodel.js", ["findButtonTips"], '[findButtonTips("stub"), findButtonTips("anthropic")]'
    )
    assert offline["select"] == "Select links: matches street names in this network"
    assert model["select"] == "Select links: the language model reads your request, then it is matched to this network"
    assert model["ask"] == "Ask the assistant: a language model that can select, style and edit for you"
    assert offline["ask"] == "Ask needs a language model: choose one with the robot icon"
    assert (offline["askReady"], model["askReady"]) == (False, True)


_ASSISTANT_REMOTE = (
    '{provider: "anthropic", model: "claude-haiku-5-5", local: false,'
    ' sends: ["your question", "column names"], compact: false}'
)


def test_the_assistant_privacy_summary_is_one_line_with_the_detail_apart(node_module):
    expr = (
        f"[privacySummary({_ASSISTANT_REMOTE}), privacySummary({{provider: 'stub'}}),"
        " privacySummary({provider: 'ollama', model: 'qwen2.5:7b', local: true, sends: [],"
        " compact: true, tools: [1, 2]}),"
        " privacySummary({error: 'no provider'})]"
    )
    remote, stub, local, error = node_module("assistmodel.js", ["privacySummary"], expr)
    assert (
        remote["line"] == "Runs on anthropic · claude-haiku-5-5; it sees column names and summaries, never your tables."
    )
    assert "a remote service) receives: your question; column names. Never your network tables" in remote["detail"]
    assert stub["line"].startswith("Runs offline") and "sends nothing anywhere" in stub["detail"]
    assert local["line"].startswith("Runs on ollama · qwen2.5:7b;") and "on this machine" in local["detail"]
    assert "nothing beyond your question" in local["detail"] and "compact tool set (2 tools" in local["detail"]
    assert error == {"line": "no provider", "detail": ""}


# ---- setupmodel.js: the first-run setup wizard's pure decisions

_SETUP_VALUES = (
    "{llm: {allow_remote: true, quality: {project_context: 'auto'}},"
    " assistant: {cost_guard_usd: 1.0, monthly_cap_usd: null},"
    " io: {allowed_roots: [], default_format: 'parquet', spec_version: '0.95'}}"
)


def test_setup_steps_are_welcome_ai_settings_tour(node_module):
    assert node_module("setupmodel.js", ["STEPS"], "STEPS") == ["welcome", "ai", "settings", "tour"]


def test_setup_ai_path_follows_the_probe(node_module):
    probes = [
        "{container: 'podman', ollama: {installed: false, running: false}}",
        "{container: null, ollama: {installed: true, running: true}}",
        "{container: null, ollama: {installed: true, running: false}}",
        "{container: null, ollama: {installed: false, running: false}}",
        "{container: 'docker', ollama: {installed: false, running: true}}",
    ]
    expr = "[" + ", ".join(f"aiPath({p})" for p in probes) + "]"
    assert node_module("setupmodel.js", ["aiPath"], expr) == [
        "container",
        "ollama-running",
        "ollama-stopped",
        "ollama-missing",
        "ollama-running",  # a container that already reaches Ollama on the host
    ]


def test_setup_initial_answers_read_the_settings(node_module):
    got = node_module("setupmodel.js", ["initialAnswers"], f"initialAnswers({_SETUP_VALUES})")
    assert got == {
        "allowRemote": True,
        "projectContext": "auto",
        "costGuardUsd": 1.0,
        "monthlyCapUsd": None,
        "format": "parquet",
        "spec": "0.95",
    }


def test_setup_writes_only_the_changed_settings(node_module):
    expr = (
        f"(() => {{ const a = initialAnswers({_SETUP_VALUES});"
        " return [settingWrites(a, {...a}), settingWrites(a, {...a, allowRemote: false}),"
        " settingWrites(a, {...a, format: 'csv', monthlyCapUsd: 20})]; })()"
    )
    none, one, two = node_module("setupmodel.js", ["initialAnswers", "settingWrites"], expr)
    assert none == []
    assert one == [{"key": "llm.allow_remote", "value": False}]
    assert two == [
        {"key": "assistant.monthly_cap_usd", "value": 20},
        {"key": "io.default_format", "value": "csv"},
    ]


def test_setup_never_writes_the_allowed_folders(node_module):
    # The action API refuses io.allowed_roots at every scope: the wizard shows them and `netstead setup` changes them.
    expr = (
        f"(() => {{ const v = {_SETUP_VALUES}; const a = initialAnswers(v);"
        " return settingWrites(a, {...a, roots: ['/data']}); })()"
    )
    assert node_module("setupmodel.js", ["initialAnswers", "settingWrites"], expr) == []


_SETUP_FN = ["initialAnswers", "settingWrites", "selectionWrite", "withAIDefault"]


def test_setup_rerun_without_changes_writes_nothing(node_module):
    # A user on qwen3:8b with cloud allowed clicks through every step: no [select], no allow_remote, nothing.
    expr = (
        f"(() => {{ const a = initialAnswers({_SETUP_VALUES});"
        " const after = withAIDefault(a, {aiChanged: false, aiChoice: 'local'});"
        " return {settings: settingWrites(a, after),"
        "  select: selectionWrite({provider: 'ollama', model: 'qwen3:8b'},"
        "   {provider: 'ollama', model: 'qwen3:4b'}, false)};"
        " })()"
    )
    assert node_module("setupmodel.js", _SETUP_FN, expr) == {"settings": [], "select": None}


def test_setup_first_run_or_changed_ai_step_writes_its_defaults(node_module):
    expr = (
        f"(() => {{ const a = initialAnswers({_SETUP_VALUES});"
        " const after = withAIDefault(a, {aiChanged: true, aiChoice: 'local'});"
        " return {settings: settingWrites(a, after),"
        "  select: selectionWrite({provider: 'stub', model: null}, {provider: 'ollama', model: 'qwen3:4b'}, true)};"
        " })()"
    )
    assert node_module("setupmodel.js", _SETUP_FN, expr) == {
        "settings": [{"key": "llm.allow_remote", "value": False}],
        "select": {"provider": "ollama", "model": "qwen3:4b"},
    }


_SETUP_RUN = ["initialAnswers", "settingWrites", "selectionWrite", "withAIDefault", "aiStepChanged", "isFreshInstall"]


def _click_through(node_module, *, state, select, saved_choice, choice, provider=None):
    # What a user who clicks Next through every step writes: the Settings step's writes and the [select] write.
    expr = (
        f"(() => {{ const a = initialAnswers({_SETUP_VALUES});"
        f" const fresh = isFreshInstall({state}, {saved_choice});"
        f" const changed = aiStepChanged({{fresh, savedChoice: {saved_choice}, choice: {choice},"
        f"  savedProvider: {select}.provider, provider: {provider or 'null'}}});"
        f" const after = withAIDefault(a, {{aiChanged: changed, aiChoice: {choice}}});"
        " return {fresh, settings: settingWrites(a, after),"
        f"  select: selectionWrite({select}, {{provider: 'ollama', model: 'qwen3:4b'}}, changed)}}; }})()"
    )
    return node_module("setupmodel.js", _SETUP_RUN, expr)


def test_setup_upgrader_clicking_through_writes_nothing(node_module):
    # Configured before onboarding existed: qwen3:8b selected, allow_remote true, no onboarding state.
    got = _click_through(
        node_module,
        state="null",
        select="{provider: 'ollama', model: 'qwen3:8b'}",
        saved_choice="'local'",
        choice="'local'",
    )
    assert got == {"fresh": False, "settings": [], "select": None}


def test_setup_upgrader_on_a_cloud_model_clicking_through_writes_nothing(node_module):
    expr = (
        "aiStepChanged({fresh: isFreshInstall(null, 'cloud'), savedChoice: 'cloud', choice: 'cloud',"
        " savedProvider: 'anthropic', provider: 'anthropic'})"
    )
    assert node_module("setupmodel.js", _SETUP_RUN, expr) is False


def test_setup_true_first_run_writes_the_recommendation(node_module):
    # No onboarding state and no model chosen (the stub): the preselected local model and its defaults are saved.
    got = _click_through(
        node_module, state="null", select="{provider: 'stub', model: null}", saved_choice="null", choice="'local'"
    )
    assert got == {
        "fresh": True,
        "settings": [{"key": "llm.allow_remote", "value": False}],
        "select": {"provider": "ollama", "model": "qwen3:4b"},
    }


def test_setup_ai_step_changed_compares_with_the_saved_answer(node_module):
    cases = [
        "{fresh: false, savedChoice: null, choice: 'none'}",  # Not now on a stub: same as before
        "{fresh: false, savedChoice: null, choice: null}",
        "{fresh: false, savedChoice: 'local', choice: 'cloud', provider: 'anthropic'}",
        "{fresh: false, savedChoice: 'cloud', choice: 'cloud', savedProvider: 'anthropic', provider: 'openai'}",
        "{fresh: true, savedChoice: null, choice: 'none'}",
    ]
    expr = "[" + ", ".join(f"aiStepChanged({c})" for c in cases) + "]"
    assert node_module("setupmodel.js", ["aiStepChanged"], expr) == [False, False, True, True, True]
    expr = (
        "[isFreshInstall(null, null), isFreshInstall({setup: null}, null), isFreshInstall(null, 'local'),"
        " isFreshInstall({setup: 'skipped'}, null)]"
    )
    assert node_module("setupmodel.js", ["isFreshInstall"], expr) == [True, True, False, False]


def test_setup_select_is_written_only_when_it_differs(node_module):
    expr = (
        "[selectionWrite({provider: 'anthropic', model: 'claude-opus-5-5'},"
        "  {provider: 'anthropic', model: 'claude-opus-5-5'}, true),"
        " selectionWrite({provider: 'anthropic', model: null}, null, true)]"
    )
    assert node_module("setupmodel.js", ["selectionWrite"], expr) == [None, None]


def test_setup_ai_default_turns_cloud_on_only_when_off(node_module):
    expr = (
        "[withAIDefault({allowRemote: false, projectContext: 'auto'}, {aiChanged: true, aiChoice: 'cloud'}),"
        " withAIDefault({allowRemote: true, projectContext: 'on'}, {aiChanged: true, aiChoice: 'cloud'}),"
        " withAIDefault({allowRemote: true, projectContext: 'on'},"
        "  {aiChanged: true, aiChoice: 'gateway', baseUrl: 'http://127.0.0.1:4000/v1'})]"
    )
    assert node_module("setupmodel.js", ["withAIDefault"], expr) == [
        {"allowRemote": True, "projectContext": "auto"},
        {"allowRemote": True, "projectContext": "on"},
        {"allowRemote": True, "projectContext": "on"},
    ]


def test_setup_test_connection_says_where_cloud_turns_on(node_module):
    expr = (
        "[remoteOffText(false, {provider: 'anthropic', local: false}), remoteOffText(true, {local: false}),"
        " remoteOffText(false, {local: true}), remoteOffText(false, null)]"
    )
    off, *rest = node_module("setupmodel.js", ["remoteOffText"], expr)
    assert "turn them on in the next step" in off
    assert rest == [None, None, None]


def test_setup_asks_about_spending_only_after_a_cloud_provider(node_module):
    expr = (
        "[showSpending({allowRemote: true}, 'remote'), showSpending({allowRemote: true}, 'local'),"
        " showSpending({allowRemote: true}, null), showSpending({allowRemote: false}, 'remote')]"
    )
    assert node_module("setupmodel.js", ["showSpending"], expr) == [True, False, False, False]


def test_setup_allow_remote_default_follows_the_ai_choice(node_module):
    expr = (
        "[allowRemoteFor('none'), allowRemoteFor('local'), allowRemoteFor('cloud'),"
        " allowRemoteFor('gateway', 'http://127.0.0.1:4000/v1'), allowRemoteFor('gateway', 'https://llm.agency.gov/v1'),"
        " allowRemoteFor(null)]"
    )
    assert node_module("setupmodel.js", ["allowRemoteFor"], expr) == [False, False, True, None, True, None]


def test_setup_what_may_leave_maps_to_two_settings(node_module):
    expr = (
        "[leaveChoice({allowRemote: false, projectContext: 'on'}),"
        " leaveChoice({allowRemote: true, projectContext: 'on'}),"
        " leaveChoice({allowRemote: true, projectContext: 'auto'}),"
        " withLeaveChoice({allowRemote: true, projectContext: 'on'}, 'requests'),"
        " withLeaveChoice({allowRemote: true, projectContext: 'off'}, 'notes'),"
        " withLeaveChoice({allowRemote: true, projectContext: 'off'}, 'nothing')]"
    )
    got = node_module("setupmodel.js", ["leaveChoice", "withLeaveChoice"], expr)
    assert got[:3] == ["nothing", "notes", "requests"]
    assert got[3] == {"allowRemote": True, "projectContext": "auto"}
    assert got[4] == {"allowRemote": True, "projectContext": "on"}
    assert got[5] == {"allowRemote": False, "projectContext": "off"}


def test_setup_opens_on_first_launch_only(node_module):
    cases = [
        "{state: {setup: 'done'}, writable: true, exposed: false}",
        "{state: {setup: 'skipped'}, writable: true, exposed: false}",
        "{state: {setup: 'waiting', waiting_on: 'ollama'}, writable: true, exposed: false}",
        "{state: null, writable: true, exposed: false}",
        "{state: {setup: null}, writable: true, exposed: false}",
        "{state: null, writable: false, exposed: true}",
        "{state: null, writable: false, exposed: false}",
    ]
    expr = "[" + ", ".join(f"shouldOpen({c})" for c in cases) + "]"
    assert node_module("setupmodel.js", ["shouldOpen"], expr) == [
        None,
        None,
        None,
        "wizard",
        "wizard",  # closed part way: reopen where they were
        "notice",
        "wizard",
    ]


def test_setup_waiting_text_for_the_robot(node_module):
    expr = (
        "[waitingText({setup: 'waiting', waiting_on: 'ollama'}), waitingText({setup: 'waiting', waiting_on: 'key'}),"
        " waitingText({setup: 'done', waiting_on: null}), waitingText(null)]"
    )
    assert node_module("setupmodel.js", ["waitingText"], expr) == [
        "Waiting on IT to install Ollama",
        "Waiting on an API key",
        None,
        None,
    ]


def test_setup_container_base_url(node_module):
    expr = "[containerBaseUrl('podman'), containerBaseUrl('docker')]"
    assert node_module("setupmodel.js", ["containerBaseUrl"], expr) == [
        "http://host.containers.internal:11434",
        "http://host.docker.internal:11434",
    ]


def test_setup_robot_tooltip_appends_the_waiting_text(node_module):
    expr = "llmStatus({provider: 'stub', waiting: 'Waiting on an API key'}).text"
    got = node_module("llmstatus.js", ["llmStatus"], expr)
    assert got == "Language model: Offline (pattern) — offline pattern parser only. Waiting on an API key."


# --- the spotlight tour (tourmodel.js, tourclick.js) ---

_TOUR_STEPS = (
    "[{id: 'a', target: 'a', text: 'A', finish: 'next'},"
    " {id: 'b', target: 'b', text: 'B', finish: {hub: 'core.details_shown'}},"
    " {id: 'c', target: 'c', text: 'C', finish: {history: ['x.made', 'undo_edit']}},"
    " {id: 'd', target: 'd', text: 'D', finish: {history: 'style'}}]"
)
_TOUR = ["start", "advance", "skip", "onEvent", "persisted", "resumeIndex"]


def test_tour_on_event_advances_only_on_the_matching_event(node_module):
    expr = (
        f"(() => {{ const s = start({_TOUR_STEPS}, 1);"
        " return [onEvent(s, {hub: 'core.other'}).index, onEvent(s, {history: 'core.details_shown'}).index,"
        " onEvent(s, {hub: 'core.details_shown'}).index, onEvent(start("
        f"{_TOUR_STEPS}, 3), {{history: 'style'}}).status]; }})()"
    )
    assert node_module("tourmodel.js", _TOUR, expr) == [1, 1, 2, "done"]


def test_tour_history_list_matches_either_type(node_module):
    expr = (
        f"(() => {{ const s = start({_TOUR_STEPS}, 2);"
        " return [onEvent(s, {history: 'x.made'}).index, onEvent(s, {history: 'undo_edit'}).index,"
        " onEvent(s, {history: 'edit_cells'}).index]; })()"
    )
    assert node_module("tourmodel.js", _TOUR, expr) == [3, 3, 2]


def test_tour_next_steps_ignore_events(node_module):
    expr = (
        f"(() => {{ const s = start({_TOUR_STEPS});"
        " return [onEvent(s, {hub: 'core.details_shown'}).index, onEvent(s, {history: 'style'}).index,"
        " advance(s).index]; })()"
    )
    assert node_module("tourmodel.js", _TOUR, expr) == [0, 0, 1]


def test_tour_persisted_and_resume(node_module):
    expr = (
        f"(() => {{ const s = start({_TOUR_STEPS}, 3);"
        " return [persisted(s), persisted(advance(s)), persisted(skip(s)), skip(s).status,"
        " resumeIndex('step:3'), resumeIndex('done'), resumeIndex('skipped'), resumeIndex(null),"
        f" start({_TOUR_STEPS}, 9).index, onEvent(skip(s), {{history: 'style'}}).status]; }})()"
    )
    assert node_module("tourmodel.js", _TOUR, expr) == [
        "step:3",
        "done",
        "skipped",
        "skipped",
        3,
        0,
        0,
        0,
        0,
        "skipped",
    ]


def test_tour_click_tour_has_the_eight_steps(node_module):
    steps = node_module("tourclick.js", ["CLICK_TOUR"], "CLICK_TOUR")
    assert [s["id"] for s in steps] == ["map", "layers", "details", "edit", "changes", "validate", "card", "next"]
    for s in steps:
        assert "\n" not in s["text"] and len(s["text"]) <= 120, s["id"]
        assert s["target"]
    finish = {s["id"]: s["finish"] for s in steps}
    assert finish == {
        "map": "next",
        "layers": {"history": "style"},
        "details": {"hub": "core.details_shown"},
        "edit": {"history": "edit_cells"},
        "changes": "next",
        "validate": {"history": "run_validation"},
        "card": {"history": ["project_cards.card_from_changes", "undo_edit"]},
        "next": "next",
    }


def test_tour_card_step_names_only_discarding_without_the_cards_plugin(node_module):
    expr = "[clickTour({cards: true}), clickTour({cards: false})].map(t => t.find(s => s.id === 'card').text)"
    with_cards, without = node_module("tourclick.js", ["clickTour"], expr)
    assert "a card" in with_cards
    assert "a card" not in without and "discard" in without
