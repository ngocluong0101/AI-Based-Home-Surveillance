"""
@author: Ngoc Luong <ngocluongg0101@gmail.com>
"""

import json
import logging
import os
import stat
import sys
import time
from pathlib import Path

import pytest

from engine_manager.manager import CameraSpec, EngineManager, ManagerConfig, write_cameras_file

FAKE = str(Path(__file__).with_name("fake_engine.py"))


def cam(i, uri=None):
    return CameraSpec(i, uri or f"rtsp://user:pw{i}@10.0.0.{i}/stream")


@pytest.fixture
def make_manager(tmp_path, monkeypatch):
    rec = tmp_path / "rec"
    rec.mkdir()
    monkeypatch.setenv("FAKE_ENGINE_DIR", str(rec))
    managers = []

    def factory(mode="run", token=None, **cfg):
        monkeypatch.setenv("FAKE_MODE", mode)
        defaults = dict(command=[sys.executable, FAKE], engine_args=["--config", "x.txt"],
                        runtime_dir=tmp_path / "run", token=token, stop_timeout=3.0,
                        backoff_base=0.2, backoff_max=0.8, stable_after=30.0, poll_interval=0.05,
                        reload_after=0.2)
        defaults.update(cfg)
        m = EngineManager(ManagerConfig(**defaults))
        m.start()
        managers.append(m)
        return m

    factory.rec = rec
    yield factory
    for m in managers:
        m.stop()


def wait_for(pred, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = pred()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError("timed out")


def runs(rec):
    return [json.loads(p.read_text()) for p in sorted(rec.glob("run-*.json"), key=lambda p: int(p.stem[4:]))]


def test_nothing_runs_without_cameras(make_manager):
    m = make_manager()
    time.sleep(0.3)
    st = m.status()
    assert st["state"] == "stopped" and st["pid"] is None and st["starts"] == 0


def test_starts_with_the_cameras_and_keeps_secrets_out_of_argv(make_manager):
    m = make_manager(token="s3cret")
    m.set_cameras([cam(2), cam(1)], revision="r1")
    wait_for(lambda: len(runs(make_manager.rec)) == 1 and m.status()["state"] == "running")

    run = runs(make_manager.rec)[0]
    argv = run["argv"]
    assert argv[argv.index("--config") + 1] == "x.txt"
    assert "--cameras-file" in argv
    assert not any("pw1" in a or "pw2" in a or "s3cret" in a for a in argv)   # not visible in `ps`
    assert run["token"] == "s3cret"                                           # through the environment
    assert run["mode_bits"] == "0o600"                                        # the engine insists on this
    assert "[camera.1]\nuri=rtsp://user:pw1@10.0.0.1/stream" in run["cameras"]
    assert run["cameras"].index("[camera.1]") < run["cameras"].index("[camera.2]")   # sorted by id

    st = m.status()
    assert st["running_cameras"] == [1, 2] and st["desired_cameras"] == [1, 2]
    assert st["revision"] == "r1" and st["pid"] and st["starts"] == 1 and st["started_at"]


def test_no_token_means_the_variable_is_not_set(make_manager, monkeypatch):
    monkeypatch.setenv("DS_ENGINE_TOKEN", "left-over-from-the-parent")
    m = make_manager(token=None)
    m.set_cameras([cam(1)])
    wait_for(lambda: len(runs(make_manager.rec)) == 1)
    assert runs(make_manager.rec)[0]["token"] is None


def test_the_same_list_does_not_restart(make_manager):
    m = make_manager()
    m.set_cameras([cam(1)], revision="a")
    wait_for(lambda: m.status()["state"] == "running")
    pid = m.status()["pid"]
    m.set_cameras([cam(1)], revision="b")   # same cameras, new revision only
    time.sleep(0.5)
    assert m.status()["pid"] == pid and m.status()["starts"] == 1 and m.status()["revision"] == "b"


def test_a_changed_list_restarts_gracefully(make_manager):
    m = make_manager()
    m.set_cameras([cam(1)])
    wait_for(lambda: m.status()["state"] == "running")
    first = m.status()["pid"]

    m.set_cameras([cam(1), cam(2)])
    wait_for(lambda: m.status()["starts"] == 2 and m.status()["state"] == "running")
    wait_for(lambda: len(runs(make_manager.rec)) == 2)
    st = m.status()
    assert st["pid"] != first and st["running_cameras"] == [1, 2]
    assert st["last_exit_code"] == 0   # it was stopped with SIGTERM and exited by itself


def test_a_changed_uri_restarts_too(make_manager):
    m = make_manager()
    m.set_cameras([cam(1, "rtsp://a/1")])
    wait_for(lambda: m.status()["state"] == "running")
    m.set_cameras([cam(1, "rtsp://b/1")])
    wait_for(lambda: m.status()["starts"] == 2 and m.status()["state"] == "running")
    wait_for(lambda: len(runs(make_manager.rec)) == 2)
    assert "uri=rtsp://b/1" in runs(make_manager.rec)[1]["cameras"]


def test_empty_list_stops_the_engine(make_manager):
    m = make_manager()
    m.set_cameras([cam(1)])
    wait_for(lambda: m.status()["state"] == "running")
    m.set_cameras([])
    wait_for(lambda: m.status()["state"] == "stopped")
    st = m.status()
    assert st["pid"] is None and st["running_cameras"] == [] and st["last_exit_code"] == 0
    m.set_cameras([cam(1)])   # and it can be started again
    wait_for(lambda: m.status()["starts"] == 2 and m.status()["state"] == "running")


def test_a_crash_is_restarted_with_growing_delays(make_manager):
    m = make_manager(mode="crash")
    m.set_cameras([cam(1)])
    wait_for(lambda: len(runs(make_manager.rec)) >= 3)   # not `starts`: a process counts before it has written its record
    st = m.status()
    assert st["last_exit_code"] == 3
    stamps = [p.stat().st_mtime for p in sorted(make_manager.rec.glob("run-*.json"))]
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    assert gaps[1] > gaps[0] + 0.1   # 0.2 s, then 0.4 s (plus the 0.2 s it ran)


def test_a_program_that_cannot_start_is_retried_not_fatal(make_manager):
    m = make_manager(command=["/nonexistent/ds_engine"])
    m.set_cameras([cam(1)])
    wait_for(lambda: m.status()["state"] == "backoff" and m.status()["last_error"])
    assert "could not start" in m.status()["last_error"]
    assert "pw1" not in m.status()["last_error"]


def test_a_finished_engine_is_not_restarted(make_manager):
    m = make_manager(mode="finish")
    m.set_cameras([cam(1)])
    wait_for(lambda: m.status()["state"] == "exited")
    time.sleep(0.6)
    assert m.status()["starts"] == 1 and m.status()["last_exit_code"] == 0
    # a different list does start it again
    m.set_cameras([cam(1), cam(2)])
    wait_for(lambda: m.status()["starts"] == 2)


def test_an_engine_that_ignores_sigterm_is_killed(make_manager):
    m = make_manager(mode="stubborn", stop_timeout=0.5)
    m.set_cameras([cam(1)])
    wait_for(lambda: m.status()["state"] == "running")
    pid = m.status()["pid"]
    t0 = time.monotonic()
    m.set_cameras([])
    wait_for(lambda: m.status()["state"] == "stopped")
    assert time.monotonic() - t0 < 4
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
    assert m.status()["last_exit_code"] == -9


def test_stop_stops_the_engine(make_manager):
    m = make_manager()
    m.set_cameras([cam(1)])
    wait_for(lambda: m.status()["state"] == "running")
    pid = m.status()["pid"]
    m.stop()
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def test_engine_output_is_logged_without_passwords(make_manager, caplog):
    caplog.set_level(logging.INFO, logger="engine")
    m = make_manager()
    m.set_cameras([cam(1)])
    wait_for(lambda: any("source_id=0" in r.message for r in caplog.records))
    m.set_cameras([])
    wait_for(lambda: any("Stopping" in r.message for r in caplog.records))
    text = "\n".join(r.message for r in caplog.records)
    assert "hunter2" not in text and "rtsp://***@10.0.0.5/stream" in text


def test_cameras_file_format(tmp_path):
    path = tmp_path / "d" / "cameras.ini"
    write_cameras_file(path, [CameraSpec(3, "rtsp://u:p@h/a;b#c"), CameraSpec(4, r"file:///C:\v.mp4")])
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    text = path.read_text()
    assert "[camera.3]\nuri=rtsp://u:p@h/a;b#c\n" in text
    assert r"uri=file:///C:\\v.mp4" in text   # a backslash is doubled in the key-file format
    assert list(path.parent.iterdir()) == [path]   # no temp file left


def test_cameras_file_carries_the_settings_that_are_set(tmp_path):
    path = tmp_path / "cameras.ini"
    write_cameras_file(path, [
        CameraSpec(1, "rtsp://h/a", conf_threshold=0.6, absence_timeout=30.0, ai_enabled=False),
        CameraSpec(2, "rtsp://h/b", conf_threshold=0.0, absence_timeout=0.5, ai_enabled=True),
        CameraSpec(3, "rtsp://h/c"),   # nothing set: the engine's own defaults apply
    ])
    text = path.read_text()
    assert "[camera.1]\nuri=rtsp://h/a\nconf_threshold=0.6\nabsence_timeout=30.0\nai_enabled=false\n" in text
    assert "[camera.2]\nuri=rtsp://h/b\nconf_threshold=0.0\nabsence_timeout=0.5\nai_enabled=true\n" in text
    third = text.split("[camera.3]")[1]
    assert third.strip() == "uri=rtsp://h/c"   # no key at all, so an older engine and a newer one read it alike


def test_cameras_file_writes_the_fall_network_only_when_it_is_on(tmp_path):
    path = tmp_path / "cameras.ini"
    write_cameras_file(path, [
        CameraSpec(1, "rtsp://h/a", behaviors=("fall",), fall_net=2),
        CameraSpec(2, "rtsp://h/b", behaviors=("fall",), fall_net=0),
        CameraSpec(3, "rtsp://h/c", behaviors=("fall",)),
    ])
    parts = path.read_text().split("[camera.")
    assert "fall_net=2\n" in parts[1]
    assert "fall_net" not in parts[2] and "fall_net" not in parts[3]   # 0 = the engine's default: no key, an older engine reads it alike


def test_cameras_file_writes_the_network_thresholds_only_with_the_network(tmp_path):
    path = tmp_path / "cameras.ini"
    write_cameras_file(path, [
        CameraSpec(1, "rtsp://h/a", behaviors=("fall",), fall_net=1, fall_net_thr=0.95, fall_net_k=5),
        CameraSpec(2, "rtsp://h/b", behaviors=("fall",), fall_net=0, fall_net_thr=0.95, fall_net_k=5),   # network off: they mean nothing
        CameraSpec(3, "rtsp://h/c", behaviors=("fall",), fall_net=2),                                      # not given: the engine's defaults
    ])
    parts = path.read_text().split("[camera.")
    assert "fall_net=1\nfall_net_thr=0.95\nfall_net_k=5\n" in parts[1]
    assert "fall_net_thr" not in parts[2] and "fall_net_k" not in parts[2]
    assert "fall_net=2\n" in parts[3] and "fall_net_thr" not in parts[3]


def hups(rec):
    return [json.loads(p.read_text()) for p in sorted(rec.glob("hup-[0-9]*.json"), key=lambda p: int(p.stem[4:]))]


def test_a_changed_setting_is_reloaded_without_a_restart(make_manager):
    m = make_manager()
    m.set_cameras([CameraSpec(1, "rtsp://a/1", conf_threshold=0.25)], revision="a")
    wait_for(lambda: m.status()["state"] == "running")
    pid = m.status()["pid"]
    m.set_cameras([CameraSpec(1, "rtsp://a/1", conf_threshold=0.25)], revision="b")   # nothing changed
    time.sleep(0.5)
    assert m.status()["starts"] == 1 and hups(make_manager.rec) == []

    m.set_cameras([CameraSpec(1, "rtsp://a/1", conf_threshold=0.6, ai_enabled=False)], revision="c")
    wait_for(lambda: len(hups(make_manager.rec)) == 1)
    # the file was already rewritten when the engine got the signal
    seen = hups(make_manager.rec)[0]["cameras"]
    assert "conf_threshold=0.6" in seen and "ai_enabled=false" in seen
    st = m.status()
    assert st["pid"] == pid and st["starts"] == 1 and st["reloads"] == 1 and st["state"] == "running"
    assert len(runs(make_manager.rec)) == 1   # one process, never started again

    # and the list now counts as applied: the same settings again do nothing
    m.set_cameras([CameraSpec(1, "rtsp://a/1", conf_threshold=0.6, ai_enabled=False)], revision="d")
    time.sleep(0.5)
    assert len(hups(make_manager.rec)) == 1 and m.status()["reloads"] == 1


def test_a_young_engine_is_not_signalled_before_it_can_take_it(make_manager):
    m = make_manager(reload_after=1.0)
    m.set_cameras([CameraSpec(1, "rtsp://a/1", conf_threshold=0.25)])
    wait_for(lambda: m.status()["state"] == "running")
    t0 = time.monotonic()
    m.set_cameras([CameraSpec(1, "rtsp://a/1", conf_threshold=0.6)])
    time.sleep(0.5)
    assert hups(make_manager.rec) == []   # still too young
    wait_for(lambda: len(hups(make_manager.rec)) == 1)
    assert time.monotonic() - t0 >= 0.9
    assert m.status()["starts"] == 1


def test_settings_changed_twice_end_with_the_last_values(make_manager):
    m = make_manager()
    m.set_cameras([CameraSpec(1, "rtsp://a/1")])
    wait_for(lambda: m.status()["state"] == "running")
    time.sleep(0.4)
    m.set_cameras([CameraSpec(1, "rtsp://a/1", conf_threshold=0.5)])
    wait_for(lambda: m.status()["reloads"] == 1)
    m.set_cameras([CameraSpec(1, "rtsp://a/1", conf_threshold=0.7)])
    wait_for(lambda: m.status()["reloads"] == 2)
    wait_for(lambda: len(hups(make_manager.rec)) == 2)
    assert "conf_threshold=0.7" in hups(make_manager.rec)[1]["cameras"]
    assert m.status()["starts"] == 1


def test_a_changed_setting_together_with_a_new_camera_restarts(make_manager):
    m = make_manager()
    m.set_cameras([CameraSpec(1, "rtsp://a/1", conf_threshold=0.25)])
    wait_for(lambda: m.status()["state"] == "running")
    m.set_cameras([CameraSpec(1, "rtsp://a/1", conf_threshold=0.6), CameraSpec(2, "rtsp://a/2")])
    wait_for(lambda: m.status()["starts"] == 2 and m.status()["state"] == "running")
    wait_for(lambda: len(runs(make_manager.rec)) == 2)
    assert "conf_threshold=0.6" in runs(make_manager.rec)[1]["cameras"]
    assert m.status()["reloads"] == 0


def test_cameras_come_and_go_within_the_room_without_a_restart(make_manager):
    m = make_manager(max_cameras=4)
    m.set_cameras([cam(1), cam(2)])
    wait_for(lambda: m.status()["state"] == "running")
    assert m.status()["capacity"] == 4
    argv = runs(make_manager.rec)[0]["argv"]
    assert argv[argv.index("--max-cameras") + 1] == "4"   # room for 4 although 2 run
    pid = m.status()["pid"]

    m.set_cameras([cam(1), cam(2), cam(3)])            # a camera comes
    wait_for(lambda: len(hups(make_manager.rec)) == 1)
    assert "[camera.3]" in hups(make_manager.rec)[0]["cameras"]
    m.set_cameras([cam(2), cam(3)])                    # one goes
    wait_for(lambda: len(hups(make_manager.rec)) == 2)
    assert "[camera.1]" not in hups(make_manager.rec)[1]["cameras"]
    m.set_cameras([cam(2), cam(3), cam(5), cam(6)])    # two more: now full
    wait_for(lambda: len(hups(make_manager.rec)) == 3)

    st = m.status()
    assert st["pid"] == pid and st["starts"] == 1 and st["reloads"] == 3
    assert st["running_cameras"] == [2, 3, 5, 6]
    assert len(runs(make_manager.rec)) == 1


def test_a_list_bigger_than_the_room_restarts_with_more_room(make_manager):
    m = make_manager(max_cameras=2)
    m.set_cameras([cam(1), cam(2)])
    wait_for(lambda: m.status()["state"] == "running")
    m.set_cameras([cam(1), cam(2), cam(3)])
    wait_for(lambda: m.status()["starts"] == 2 and m.status()["state"] == "running")
    wait_for(lambda: len(runs(make_manager.rec)) == 2)
    argv = runs(make_manager.rec)[1]["argv"]
    assert argv[argv.index("--max-cameras") + 1] == "3"   # never fewer places than cameras
    assert m.status()["capacity"] == 3 and hups(make_manager.rec) == []


def test_without_room_a_new_camera_restarts_as_before(make_manager):
    m = make_manager()   # max_cameras = 0: exactly the cameras given
    m.set_cameras([cam(1)])
    wait_for(lambda: m.status()["state"] == "running")
    assert "--max-cameras" not in runs(make_manager.rec)[0]["argv"]
    m.set_cameras([cam(1), cam(2)])
    wait_for(lambda: m.status()["starts"] == 2 and m.status()["state"] == "running")
    assert hups(make_manager.rec) == []


def test_removing_the_last_camera_stops_the_engine_not_reloads_it(make_manager):
    m = make_manager(max_cameras=4)
    m.set_cameras([cam(1)])
    wait_for(lambda: m.status()["state"] == "running")
    m.set_cameras([])
    wait_for(lambda: m.status()["state"] == "stopped")
    assert hups(make_manager.rec) == []


def test_an_engine_that_cannot_apply_a_reload_is_restarted(make_manager, monkeypatch):
    monkeypatch.setenv("FAKE_RELOAD_FAIL", "1")   # this engine answers every SIGHUP with "reload: nothing applied"
    m = make_manager(max_cameras=4)
    m.set_cameras([cam(1)])
    wait_for(lambda: m.status()["state"] == "running")
    first = m.status()["pid"]

    m.set_cameras([cam(1), cam(2)])
    wait_for(lambda: m.status()["starts"] == 2 and m.status()["state"] == "running")
    wait_for(lambda: len(runs(make_manager.rec)) == 2)
    assert m.status()["pid"] != first
    assert len(hups(make_manager.rec)) == 1                    # it was asked once, said it could not
    assert "[camera.2]" in runs(make_manager.rec)[1]["cameras"]   # and the new process has the whole list
    time.sleep(0.5)
    assert m.status()["starts"] == 2                           # no restart loop


def test_hot_reload_can_be_turned_off(make_manager):
    m = make_manager(hot_reload=False)
    m.set_cameras([CameraSpec(1, "rtsp://a/1", conf_threshold=0.25)])
    wait_for(lambda: m.status()["state"] == "running")
    m.set_cameras([CameraSpec(1, "rtsp://a/1", conf_threshold=0.6)])
    wait_for(lambda: m.status()["starts"] == 2 and m.status()["state"] == "running")
    assert hups(make_manager.rec) == []


def test_bad_uris_are_refused_before_anything_changes(make_manager):
    m = make_manager()
    with pytest.raises(ValueError):
        m.set_cameras([cam(1, "rtsp://h/x\ny")])
    assert m.status()["desired_cameras"] == []


def test_from_env_passes_the_heartbeat_url_to_the_engine(monkeypatch):
    from src import config

    monkeypatch.setattr(config, "ENGINE_HEARTBEAT_URL", "http://127.0.0.1:8000/internal/heartbeat")
    args = ManagerConfig.from_env().engine_args
    assert args[args.index("--heartbeat-url") + 1] == "http://127.0.0.1:8000/internal/heartbeat"

    monkeypatch.setattr(config, "ENGINE_HEARTBEAT_URL", "")   # no heartbeat wanted
    assert "--heartbeat-url" not in ManagerConfig.from_env().engine_args


def test_the_heartbeat_url_follows_the_events_url_by_default():
    import importlib
    import os
    from unittest import mock

    from src import config

    env = {"ENGINE_BACKEND_URL": "http://10.0.0.5:9000/internal/events", "ENGINE_HEARTBEAT_URL": ""}
    try:
        with mock.patch.dict(os.environ, env):
            importlib.reload(config)
            assert config.ENGINE_HEARTBEAT_URL == "http://10.0.0.5:9000/internal/heartbeat"
        with mock.patch.dict(os.environ, {"ENGINE_BACKEND_URL": "http://10.0.0.5:9000/other", "ENGINE_HEARTBEAT_URL": ""}):
            importlib.reload(config)
            assert config.ENGINE_HEARTBEAT_URL == ""   # cannot guess where it would be
    finally:
        importlib.reload(config)


def test_from_env_passes_the_stream_url_only_when_set(monkeypatch):
    from src import config

    monkeypatch.setattr(config, "ENGINE_STREAM_URL", "rtmp://127.0.0.1:1935/live")
    args = ManagerConfig.from_env().engine_args
    assert args[args.index("--stream-url") + 1] == "rtmp://127.0.0.1:1935/live"

    monkeypatch.setattr(config, "ENGINE_STREAM_URL", "")
    assert "--stream-url" not in ManagerConfig.from_env().engine_args


def test_status_tells_the_places_of_the_running_engine_and_the_configured_ones(make_manager):
    m = make_manager(max_cameras=4)
    assert m.status()["capacity"] == 0 and m.status()["max_cameras"] == 4   # nothing runs yet
    m.set_cameras([cam(1)])
    wait_for(lambda: m.status()["state"] == "running")
    assert m.status()["capacity"] == 4
    m.set_cameras([])
    wait_for(lambda: m.status()["state"] == "stopped")
    assert m.status()["capacity"] == 0                                      # it does not keep the places of a dead engine
