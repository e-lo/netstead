"""Tests for the click tour's backend: the Leavenworth copy, in place or in a tour-only process, and idle shutdown."""

import json
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from netstead.fixtures import leavenworth
from netstead.setup import tour as T
from netstead.workbench import CloseNetwork, OpenNetwork, Session, build_app
from netstead.workbench.paths import is_allowed
from netstead.workbench.server import IdleWatch

pytestmark = pytest.mark.usefixtures("no_network")


@pytest.fixture
def config_env(monkeypatch, isolated_env):
    for name, value in isolated_env.items():
        monkeypatch.setenv(name, value)


@pytest.fixture
def session(tmp_path, isolated_env, fake_keyring, config_env):
    return Session(project_dir=tmp_path, environ=isolated_env, keyring=fake_keyring)


@pytest.fixture
def client(session):
    return TestClient(build_app(session))


def _tree(root: Path) -> dict[str, float]:
    return {str(p.relative_to(root)): p.stat().st_mtime for p in root.rglob("*")}


def test_copy_sample_copies_every_csv_and_leaves_the_package_alone(tmp_path):
    package = leavenworth.csv_dir().parent
    before = _tree(package)
    net = T.copy_sample(tmp_path)
    assert net == tmp_path / "leavenworth"
    assert sorted(p.name for p in net.iterdir()) == sorted(p.name for p in leavenworth.csv_dir().glob("*.csv"))
    assert (tmp_path / "cards").is_dir()
    assert list((tmp_path / "cards").iterdir()) == []
    assert _tree(package) == before


def test_start_with_nothing_open_opens_a_temp_copy_in_place(client, session):
    r = client.post("/api/setup/tour/start")
    assert r.status_code == 200
    assert r.json() == {"mode": "in_place"}
    (net_id,) = session.registry.ids()
    source = Path(session.registry.get(net_id).source)
    assert source.name == "leavenworth"
    assert source.parent.name.startswith("netstead-tour-")
    assert not source.is_relative_to(leavenworth.csv_dir().parent)
    assert session.active == net_id
    client.post("/api/setup/tour/end")


def test_the_in_place_tour_open_stays_out_of_recent_networks(client, session, node_module):
    # main.js passes every history entry to rememberRecent, which skips sources recents.js calls tour copies.
    client.post("/api/setup/tour/start")
    (opened,) = [e for e in session.history if e.action["type"] == "open_network" and e.ok]
    source = opened.action["source"]
    assert node_module("recents.js", ["isTourCopy"], f"isTourCopy({json.dumps(source)})") is True
    client.post("/api/setup/tour/end")


def test_start_twice_in_place_reuses_the_tour_network(client, session):
    client.post("/api/setup/tour/start")
    again = client.post("/api/setup/tour/start")
    assert again.json() == {"mode": "in_place"}
    assert len(session.registry.ids()) == 1
    client.post("/api/setup/tour/end")


def test_end_in_place_closes_the_network_and_removes_the_folder(client, session):
    client.post("/api/setup/tour/start")
    (net_id,) = session.registry.ids()
    folder = Path(session.registry.get(net_id).source).parent
    r = client.post("/api/setup/tour/end")
    assert r.status_code == 200
    assert r.json() == {"ended": True}
    assert session.registry.ids() == []
    assert not folder.exists()
    assert not is_allowed(folder, session.settings)


@pytest.fixture
def cards_session(tmp_path, isolated_env, fake_keyring, config_env):
    cards_plugin = pytest.importorskip("netstead_project_cards.plugin")
    return Session(project_dir=tmp_path, environ=isolated_env, keyring=fake_keyring, plugins=[cards_plugin.plugin()])


def test_start_in_place_opens_the_tour_cards_folder_as_the_catalog(cards_session):
    client = TestClient(build_app(cards_session))
    client.post("/api/setup/tour/start")
    run = cards_session.tour
    assert Path(cards_session.state()["plugins"]["project_cards"]["catalog"]["path"]) == run.folder / "cards"
    client.post("/api/setup/tour/end")


def test_end_in_place_reopens_the_catalog_the_tour_replaced(cards_session):
    session, client = cards_session, TestClient(build_app(cards_session))
    cards = str(leavenworth.cards_dir())
    session.dispatch({"type": "project_cards.open_catalog", "path": cards})
    client.post("/api/setup/tour/start")
    assert session.state()["plugins"]["project_cards"]["catalog"]["path"] != cards
    client.post("/api/setup/tour/end")
    assert session.state()["plugins"]["project_cards"]["catalog"]["path"] == cards


def test_start_after_the_tour_network_was_closed_by_hand_clears_the_old_copy(client, session):
    client.post("/api/setup/tour/start")
    old = session.tour
    session.dispatch(CloseNetwork(net_id=old.net_id))
    assert client.post("/api/setup/tour/start").json() == {"mode": "in_place"}
    assert not old.folder.exists()
    assert session.tour.folder != old.folder
    client.post("/api/setup/tour/end")


def test_end_without_a_tour_is_a_no_op(client):
    assert client.post("/api/setup/tour/end").json() == {"ended": False}


class FakeProcess:
    def __init__(self, args, **kwargs):
        self.args, self.kwargs = args, kwargs

    def poll(self):
        return None

    def wait(self):
        return 0


def test_start_with_a_network_open_spawns_a_tour_process(client, session, monkeypatch):
    session.dispatch(OpenNetwork(source=str(leavenworth.csv_dir())))
    active = session.active
    spawned: list[FakeProcess] = []

    def fake_popen(args, **kwargs):
        spawned.append(FakeProcess(args, **kwargs))
        return spawned[-1]

    monkeypatch.setattr(T.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(T, "wait_until_listening", lambda port, proc, timeout=T.START_TIMEOUT_S: None)
    r = client.post("/api/setup/tour/start")
    assert r.status_code == 200
    data = r.json()
    assert data["mode"] == "process"
    (proc,) = spawned
    assert "--tour" in proc.args
    port = int(proc.args[proc.args.index("--port") + 1])
    assert port != 8850
    assert data["url"] == f"http://127.0.0.1:{port}/?tour=click"
    assert proc.kwargs["env"]["NETSTEAD_CONFIG_DIR"]
    assert session.registry.ids() == [active]
    assert session.active == active
    # A second request while that process runs points at it again.
    assert client.post("/api/setup/tour/start").json() == data
    assert len(spawned) == 1


def test_exposed_bind_refuses_tour_start(tmp_path, isolated_env, fake_keyring, config_env):
    session = Session(
        project_dir=tmp_path, environ={**isolated_env, "NETSTEAD_APP__HOST": "0.0.0.0"}, keyring=fake_keyring
    )
    c = TestClient(build_app(session))
    assert c.post("/api/setup/tour/start").status_code == 403
    assert c.post("/api/setup/tour/end").status_code == 403
    assert session.registry.ids() == []


def test_end_in_a_tour_process_stops_it(session):
    stopped = threading.Event()
    run = T.start_in_place(session)
    run.stop_process = stopped.set
    session.tour = run
    c = TestClient(build_app(session))
    try:
        assert c.post("/api/setup/tour/end").json() == {"ended": True}
        assert stopped.is_set()
        assert run.folder.exists()  # the process removes it as it exits, not the route
    finally:
        T.end_tour(session, run)


class FakeBus:
    def __init__(self):
        self.subscriber_count = 0


def test_idle_watch_fires_after_the_idle_time_with_no_clients():
    bus, fired = FakeBus(), threading.Event()
    watch = IdleWatch(bus, idle_s=0.2, on_idle=fired.set, poll_s=0.02)
    watch.start()
    try:
        assert not fired.wait(0.1)  # the startup grace
        assert fired.wait(1.0)
    finally:
        watch.stop()


def test_idle_watch_waits_while_a_client_is_connected():
    bus, fired = FakeBus(), threading.Event()
    bus.subscriber_count = 1
    watch = IdleWatch(bus, idle_s=0.3, on_idle=fired.set, poll_s=0.02)
    watch.start()
    try:
        assert not fired.wait(0.6)  # past the idle time, but a client is connected
        bus.subscriber_count = 0
        started = time.monotonic()
        assert fired.wait(2.0)
        assert time.monotonic() - started >= 0.2  # counted from the client leaving (less one poll), not from start
    finally:
        watch.stop()


def test_app_tour_mode_serves_the_copy_on_loopback_and_cleans_up(monkeypatch, isolated_env, config_env):
    from netstead import workbench
    from netstead.cli.commands.workbench import run_workbench

    monkeypatch.setenv("NETSTEAD_APP__HOST", "0.0.0.0")
    seen: dict = {}

    def fake_serve(session, *, idle_s=None):
        run = session.tour
        seen.update(host=session.settings.app.host, port=session.settings.app.port, idle_s=idle_s, folder=run.folder)
        seen["source"] = Path(session.registry.get(run.net_id).source)

    monkeypatch.setattr(workbench, "serve", fake_serve)
    run_workbench([], port=8899, tour=True)
    assert seen["host"] == "127.0.0.1"
    assert seen["port"] == 8899
    assert seen["idle_s"] == T.TOUR_IDLE_S
    assert seen["source"] == seen["folder"] / "leavenworth"
    assert not seen["folder"].exists()
