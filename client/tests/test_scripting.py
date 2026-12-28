import logging
import pathlib
import time
import types

from client.engine.scripting import Script, ScriptManager


class Recorder:
    def __init__(self):
        self.sent = []
        self.emitted = []


def make_manager(tmp_path):
    recorder = Recorder()
    manager = ScriptManager(
        send=recorder.sent.append, emit=recorder.emitted.append, scripts_dir=tmp_path
    )
    return manager, recorder


def wait_for(condition, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    return False


def test_run_script_puts_and_echoes(tmp_path):
    (tmp_path / "greet.py").write_text(
        "def main(s):\n    s.echo('hi ' + ' '.join(s.args))\n    s.put('look')\n"
    )
    manager, recorder = make_manager(tmp_path)
    manager.start("greet", ["there"])
    assert wait_for(lambda: any("exited" in e for e in recorder.emitted))
    assert "[greet] hi there" in recorder.emitted
    assert "[greet]> look" in recorder.emitted
    assert recorder.sent == ["look"]
    assert not manager.running


def test_echoes_and_commands_reach_the_debug_log(tmp_path):
    # #241: a hunt ended with "6 unrecognized answer(s)", the echoes had
    # scrolled off the window, and the log held none of them — two could
    # not be traced from the game log alone. Every echo is logged at
    # INFO now, every command a script puts at DEBUG.
    (tmp_path / "greet.py").write_text(
        "def main(s):\n    s.echo('hi there')\n    s.put('look')\n"
    )
    manager, recorder = make_manager(tmp_path)
    records = []

    class Grab(logging.Handler):
        def emit(self, record):
            records.append((record.levelname, record.getMessage()))

    handler = Grab(level=logging.DEBUG)
    old_level = manager.log.level
    manager.log.addHandler(handler)
    manager.log.setLevel(logging.DEBUG)
    try:
        manager.start("greet", [])
        assert wait_for(lambda: any("exited" in e for e in recorder.emitted))
    finally:
        manager.log.removeHandler(handler)
        manager.log.setLevel(old_level)
    assert ("INFO", "[greet] hi there") in records
    assert ("DEBUG", "[greet]> look") in records


def test_get_with_zero_timeout_polls_queued_frames_without_blocking(tmp_path):
    # go2 drains stale compass frames this way before each move.
    manager, recorder = make_manager(tmp_path)
    script = Script("t", [], manager)
    script.feed("n e", "compass")
    script.feed("s w", "compass")
    assert script.get(timeout=0, streams=("compass",)) == "n e"
    assert script.get(timeout=0, streams=("compass",)) == "s w"
    assert script.get(timeout=0, streams=("compass",)) is None  # queue drained


def test_clear_drops_the_unread_lines_and_the_flags_keep_their_catch(tmp_path):
    # #392: a parent that waited on a child held the child's traffic
    # and read a stale refusal as the answer to its own GET.
    manager, recorder = make_manager(tmp_path)
    script = Script("t", [], manager)
    script.flag("gone", r"referring")
    script.feed("What were you referring to?\n", "")
    script.feed("You count out 75 pieces of material there.\n", "")
    assert script.clear() == 2
    assert script.get(timeout=0) is None
    assert script.flagged("gone") == "What were you referring to?\n"


def test_script_emit_targets_a_stream(tmp_path):
    (tmp_path / "mirror.py").write_text(
        "def main(s):\n    s.emit('psst', 'thoughts')\n"
    )
    recorder = Recorder()
    streamed = []
    manager = ScriptManager(
        send=recorder.sent.append,
        emit=recorder.emitted.append,
        emit_stream=lambda text, stream: streamed.append((text, stream)),
        scripts_dir=tmp_path,
    )
    manager.start("mirror", [])
    assert wait_for(lambda: streamed)
    assert streamed == [("psst", "thoughts")]


def test_script_emit_without_stream_sink_falls_back_to_plain(tmp_path):
    (tmp_path / "mirror.py").write_text(
        "def main(s):\n    s.emit('psst', 'thoughts')\n"
    )
    manager, recorder = make_manager(tmp_path)
    manager.start("mirror", [])
    assert wait_for(lambda: "psst" in recorder.emitted)


def test_waitfor_matches_fed_lines(tmp_path):
    (tmp_path / "watch.py").write_text(
        "def main(s):\n"
        "    line = s.waitfor(r'troll', timeout=5)\n"
        "    s.echo('saw: ' + str(line))\n"
    )
    manager, recorder = make_manager(tmp_path)
    manager.start("watch", [])
    assert wait_for(lambda: manager.running)
    manager.feed("A troll lumbers in.", "")
    assert wait_for(
        lambda: any("saw: A troll lumbers in." in e for e in recorder.emitted)
    )


def test_stop_interrupts_sleeping_script(tmp_path):
    (tmp_path / "loop.py").write_text(
        "def main(s):\n    while True:\n        s.sleep(10)\n"
    )
    manager, recorder = make_manager(tmp_path)
    manager.start("loop", [])
    assert wait_for(lambda: "loop" in manager.running)
    manager.handle_command(";stop loop")
    assert wait_for(lambda: any("stopped" in e for e in recorder.emitted))
    assert wait_for(lambda: not manager.running)


def test_a_cleanup_put_goes_out_after_the_stop_and_a_plain_one_does_not(tmp_path):
    # ;cast stopped between the GET and the stow left the piece in hand
    # (2026-09-20): a finally: clause puts it back with cleanup=True.
    (tmp_path / "hold.py").write_text(
        "def main(s):\n"
        "    try:\n"
        "        s.sleep(10)\n"
        "    finally:\n"
        "        s.put('wear my anklet', cleanup=True)\n"
        "        s.put('look')\n"  # a plain put after the stop raises again
    )
    manager, recorder = make_manager(tmp_path)
    manager.start("hold", [])
    assert wait_for(lambda: "hold" in manager.running)
    manager.handle_command(";stop hold")
    assert wait_for(lambda: any("hold stopped" in e for e in recorder.emitted))
    assert recorder.sent == ["wear my anklet"]
    assert not any("crashed" in e for e in recorder.emitted)


def test_a_cleanup_put_under_a_stun_is_held_until_the_stun_passes(
    tmp_path, monkeypatch
):
    # #318: a `;stop boxes` under the laughing gas's stun sent GET and
    # WEAR blind ("You are still stunned.") and the gauntlets stayed in
    # the backpack.
    import client.engine.scripting as scripting

    monkeypatch.setattr(scripting, "CLEANUP_POLL", 0.01)
    (tmp_path / "hold.py").write_text(
        "def main(s):\n"
        "    try:\n"
        "        s.sleep(10)\n"
        "    finally:\n"
        "        s.put('get my gauntlets', cleanup=True)\n"
        "        s.put('wear my gauntlets', cleanup=True)\n"
    )
    manager, recorder = make_manager(tmp_path)
    manager.state = types.SimpleNamespace(indicator={"IconSTUNNED": "y"})
    manager.start("hold", [])
    assert wait_for(lambda: "hold" in manager.running)
    manager.handle_command(";stop hold")
    assert wait_for(lambda: any("hold stopped" in e for e in recorder.emitted))
    time.sleep(0.1)
    assert recorder.sent == []  # held while stunned
    assert any("holding the cleanup" in e for e in recorder.emitted)
    manager.state.indicator = {"IconSTUNNED": "n"}
    assert wait_for(lambda: len(recorder.sent) == 2)
    assert recorder.sent == ["get my gauntlets", "wear my gauntlets"]


def test_a_held_cleanup_goes_out_anyway_after_the_hold(tmp_path, monkeypatch):
    import client.engine.scripting as scripting

    monkeypatch.setattr(scripting, "CLEANUP_POLL", 0.01)
    monkeypatch.setattr(scripting, "CLEANUP_HOLD_SECONDS", 0.05)
    manager, recorder = make_manager(tmp_path)
    manager.state = types.SimpleNamespace(indicator={"IconSTUNNED": "y"})
    manager.send_cleanup("wear my knuckles", "boxes")
    assert wait_for(lambda: recorder.sent == ["wear my knuckles"])


def test_a_cleanup_with_the_character_free_goes_out_at_once(tmp_path):
    manager, recorder = make_manager(tmp_path)
    manager.state = types.SimpleNamespace(indicator={})
    manager.send_cleanup("wear my anklet", "cast")
    assert recorder.sent == ["wear my anklet"]


def test_crash_is_reported_with_location(tmp_path):
    (tmp_path / "boom.py").write_text("def main(s):\n    raise ValueError('kaboom')\n")
    manager, recorder = make_manager(tmp_path)
    manager.start("boom", [])
    assert wait_for(lambda: any("crashed" in e for e in recorder.emitted))
    crash = next(e for e in recorder.emitted if "crashed" in e)
    assert "kaboom" in crash and "boom.py" in crash


def test_double_start_is_refused(tmp_path):
    (tmp_path / "loop.py").write_text(
        "def main(s):\n    while True:\n        s.sleep(10)\n"
    )
    manager, recorder = make_manager(tmp_path)
    manager.start("loop", [])
    assert wait_for(lambda: "loop" in manager.running)
    manager.start("loop", [])
    assert any("already running" in e for e in recorder.emitted)
    manager.stop_all()


def _script_with_state(tmp_path, **state):
    manager, recorder = make_manager(tmp_path)
    defaults = {"server_time": None, "roundtime": 0, "casttime": 0}
    manager.state = types.SimpleNamespace(**{**defaults, **state})
    return Script("t", [], manager), manager.state


def test_waitrt_sleeps_out_roundtime(tmp_path):
    script, state = _script_with_state(tmp_path, server_time=100, roundtime=103)
    slept = []

    def fake_sleep(seconds):
        slept.append(seconds)
        state.server_time = 104  # a fresher prompt arrived while sleeping

    script.sleep = fake_sleep
    script.waitrt()
    assert len(slept) == 1 and 3 <= slept[0] <= 3.5


def test_waitrt_trusts_local_sleep_without_fresh_prompts(tmp_path):
    script, state = _script_with_state(tmp_path, server_time=100, casttime=102)
    slept = []
    script.sleep = lambda seconds: slept.append(seconds)  # clock never advances
    script.waitrt(cast=True)
    assert len(slept) == 1, "must not spin when no new prompt arrives"


def test_a_roundtime_slept_out_is_not_slept_again_without_a_prompt(tmp_path):
    # probe.ask waits the PERCEIVE's 3 s out, then ;astral's own waitrt
    # before the move slept them again: no prompt had come, so the stale
    # server time still showed the roundtime running (2026-10-10).
    script, state = _script_with_state(tmp_path, server_time=100, roundtime=103)
    slept = []
    script.sleep = lambda seconds: slept.append(seconds)  # no prompt arrives
    script.waitrt()
    script.waitrt()
    assert len(slept) == 1
    state.server_time, state.roundtime = 104, 108  # the next command's
    script.waitrt()
    assert len(slept) == 2


def test_a_forming_pattern_holds_only_a_cast(tmp_path):
    # #249: a plain waitrt after PREPARE slept the cast time out as if it
    # were a roundtime, and the swing meant to fill the formation went out
    # only after "You feel fully prepared". A cast time alone holds
    # nothing but the CAST, which asks for it.
    script, state = _script_with_state(tmp_path, server_time=100, casttime=130)
    script.sleep = lambda seconds: (_ for _ in ()).throw(AssertionError("slept"))
    script.waitrt()
    slept = []
    script.sleep = lambda seconds: slept.append(seconds)
    script.waitrt(cast=True)
    assert len(slept) == 1 and 30 <= slept[0] <= 30.5


def test_waitrt_is_a_noop_outside_roundtime(tmp_path):
    script, state = _script_with_state(tmp_path, server_time=100, roundtime=90)
    script.sleep = lambda seconds: (_ for _ in ()).throw(AssertionError("slept"))
    script.waitrt()


def test_handle_command_list_and_unknown(tmp_path):
    (tmp_path / "hello.py").write_text("def main(s):\n    pass\n")
    manager, recorder = make_manager(tmp_path)
    manager.handle_command(";list")
    assert any("available" in e and "hello" in e for e in recorder.emitted)
    manager.handle_command(";nosuch")
    assert any("no script named 'nosuch'" in e for e in recorder.emitted)


ECHO_COMMANDS = (
    "def main(s):\n"
    "    while True:\n"
    "        line = s.command(timeout=5)\n"
    "        if line is None:\n"
    "            return\n"
    "        s.echo('got: ' + line)\n"
)


def test_typing_the_script_name_with_a_line_delivers_it(tmp_path):
    # ;lnet chat hey  (while lnet runs) hands "chat hey" to the script.
    (tmp_path / "lnet.py").write_text(ECHO_COMMANDS)
    manager, recorder = make_manager(tmp_path)
    manager.start("lnet", [])
    assert wait_for(lambda: manager.running)
    manager.handle_command(";lnet chat hey")
    assert wait_for(lambda: "[lnet] got: chat hey" in recorder.emitted)
    manager.stop_all()


def test_bare_name_on_a_running_script_is_still_refused(tmp_path):
    (tmp_path / "lnet.py").write_text(ECHO_COMMANDS)
    manager, recorder = make_manager(tmp_path)
    manager.start("lnet", [])
    assert wait_for(lambda: manager.running)
    manager.handle_command(";lnet")
    assert any("already running" in e for e in recorder.emitted)
    manager.stop_all()


def test_chat_shorthand_reaches_the_lnet_script(tmp_path):
    # ;chat hey folks  is lich muscle memory for  ;lnet chat hey folks
    (tmp_path / "lnet.py").write_text(ECHO_COMMANDS)
    manager, recorder = make_manager(tmp_path)
    manager.start("lnet", [])
    assert wait_for(lambda: manager.running)
    manager.handle_command(";chat hey folks")
    assert wait_for(lambda: "[lnet] got: chat hey folks" in recorder.emitted)
    manager.stop_all()


def test_chat_shorthand_starts_lnet_from_cold_and_queues_the_line(tmp_path):
    (tmp_path / "lnet.py").write_text(ECHO_COMMANDS)
    manager, recorder = make_manager(tmp_path)
    manager.handle_command(";chat hey folks")
    assert wait_for(lambda: "[lnet] got: chat hey folks" in recorder.emitted)
    manager.stop_all()


def test_help_lists_scripts_with_docstring_summaries(tmp_path):
    (tmp_path / "walk.py").write_text(
        '"""Walk somewhere:  ;walk <place>\n\nThe long story."""\ndef main(s):\n    pass\n'
    )
    (tmp_path / "bare.py").write_text("def main(s):\n    pass\n")
    manager, recorder = make_manager(tmp_path)
    manager.handle_command(";help")
    assert any("walk — Walk somewhere:  ;walk <place>" in e for e in recorder.emitted)
    assert any("bare — (no help)" in e for e in recorder.emitted)


def test_help_prints_full_docstring_without_running_the_script(tmp_path):
    (tmp_path / "walk.py").write_text(
        '"""Walk somewhere.\n\nThe long story."""\nraise SystemExit("must not run")\n'
    )
    manager, recorder = make_manager(tmp_path)
    manager.handle_command(";help walk")
    assert any("The long story." in e for e in recorder.emitted)


def test_name_help_prints_the_docstring_without_running_the_script(tmp_path):
    (tmp_path / "walk.py").write_text(
        '"""Walk somewhere.\n\nThe long story."""\nraise SystemExit("must not run")\n'
    )
    manager, recorder = make_manager(tmp_path)
    manager.handle_command(";walk help")
    assert any("The long story." in e for e in recorder.emitted)
    assert not manager.alive("walk")


def test_name_help_on_a_running_script_prints_the_docstring_and_hands_it_nothing(
    tmp_path,
):
    (tmp_path / "waiter.py").write_text(
        '"""Wait about:  ;waiter\n\nThe manual."""\n'
        "def main(s):\n"
        "    while True:\n"
        "        line = s.command(timeout=5)\n"
        "        if line:\n"
        "            s.echo(f'got {line}')\n"
    )
    manager, recorder = make_manager(tmp_path)
    manager.handle_command(";waiter")
    manager.handle_command(";waiter help")
    manager.handle_command(";waiter status")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not any(
        "got status" in e for e in recorder.emitted
    ):
        time.sleep(0.05)
    assert any("The manual." in e for e in recorder.emitted)
    assert any("got status" in e for e in recorder.emitted)
    assert not any("got help" in e for e in recorder.emitted)
    manager.stop("waiter")


def test_help_unknown_script(tmp_path):
    manager, recorder = make_manager(tmp_path)
    manager.handle_command(";help nosuch")
    assert any("no script named 'nosuch'" in e for e in recorder.emitted)


def test_a_return_word_at_a_stopped_script_does_not_start_it(tmp_path):
    # #298: `;remedies return` twenty seconds after `;stop train` had
    # taken the task down started a training run with "return" as an
    # argument the script ignored. Not running: nothing to return from.
    (tmp_path / "waiter.py").write_text(
        '"""Wait about:  ;waiter\n\nThe manual."""\n'
        "def main(s):\n"
        "    s.echo('started')\n"
        "    while True:\n"
        "        line = s.command(timeout=5)\n"
        "        if line:\n"
        "            s.echo(f'got {line}')\n"
        "        if line == 'return':\n"
        "            return\n"
    )
    manager, recorder = make_manager(tmp_path)
    manager.handle_command(";waiter return")
    assert any(
        "waiter is not running — nothing to return from" in e for e in recorder.emitted
    )
    assert not any("started" in e for e in recorder.emitted)
    # Running, the word is handed over as before; other words still launch.
    manager.handle_command(";waiter")
    manager.handle_command(";waiter return")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not any(
        "got return" in e for e in recorder.emitted
    ):
        time.sleep(0.05)
    assert any("got return" in e for e in recorder.emitted)
    manager.stop("waiter")


def test_k_and_kill_are_stop_aliases(tmp_path):
    (tmp_path / "waiter.py").write_text(
        "def main(s):\n    while True:\n        s.sleep(5)\n"
    )
    manager, recorder = make_manager(tmp_path)
    manager.start("waiter", [])
    assert wait_for(lambda: manager.running.get("waiter"))
    manager.handle_command(";k waiter")  # lich muscle memory
    assert wait_for(lambda: not manager.running)
    assert any("waiter stopped" in e for e in recorder.emitted)
    # ;kill with nothing running answers like ;stop does.
    manager.handle_command(";kill")
    assert any("nothing to stop" in e for e in recorder.emitted)


LOOPER = "def main(s):\n    while True:\n        s.sleep(0.05)\n"


def test_stop_by_unique_prefix(tmp_path):
    # ;k mech stops mechlore when nothing else matches the prefix.
    (tmp_path / "mechlore.py").write_text(LOOPER)
    manager, recorder = make_manager(tmp_path)
    manager.start("mechlore", [])
    assert wait_for(lambda: "mechlore" in manager.running)
    manager.stop("mech")
    assert wait_for(lambda: any("mechlore stopped" in e for e in recorder.emitted))


def test_stop_prefix_matching_several_scripts_refuses(tmp_path):
    (tmp_path / "mecha.py").write_text(LOOPER)
    (tmp_path / "mechb.py").write_text(LOOPER)
    manager, recorder = make_manager(tmp_path)
    manager.start("mecha", [])
    manager.start("mechb", [])
    assert wait_for(lambda: len(manager.running) == 2)
    manager.stop("mech")
    assert any("matches several" in e and "mecha, mechb" in e for e in recorder.emitted)
    assert all("stopped" not in e for e in recorder.emitted)
    manager.stop("all")
    assert wait_for(lambda: not manager.running)


def test_stop_exact_name_beats_the_prefix(tmp_path):
    # A script named exactly "mech" stops alone while "mechlore" runs on.
    (tmp_path / "mech.py").write_text(LOOPER)
    (tmp_path / "mechlore.py").write_text(LOOPER)
    manager, recorder = make_manager(tmp_path)
    manager.start("mech", [])
    manager.start("mechlore", [])
    assert wait_for(lambda: len(manager.running) == 2)
    manager.stop("mech")
    assert wait_for(lambda: any("mech stopped" in e for e in recorder.emitted))
    assert "mechlore" in manager.running
    assert all("mechlore stopped" not in e for e in recorder.emitted)
    manager.stop("all")
    assert wait_for(lambda: not manager.running)


def test_stop_unmatched_prefix_reports_nothing_to_stop(tmp_path):
    manager, recorder = make_manager(tmp_path)
    manager.stop("mech")
    assert "nothing to stop (mech)" in recorder.emitted


def test_dead_reflects_the_death_indicator(tmp_path):
    manager, recorder = make_manager(tmp_path)
    script = Script("t", [], manager)
    assert script.dead is False  # no parser state at all yet
    manager.state = types.SimpleNamespace(indicator={"IconDEAD": "y"})
    assert script.dead is True
    manager.state.indicator["IconDEAD"] = "n"
    assert script.dead is False


# --- helper modules reload on script start (#138) ---


def _write_helper(path, value, stamp):
    path.write_text(f"VALUE = {value}\n")
    # Editors and git may leave mtimes anywhere; the stamp is what the
    # engine compares, so set it explicitly and distinctly.
    import os

    os.utime(path, (stamp, stamp))


def _reload_fixture(tmp_path, monkeypatch):
    """A throwaway helper module on sys.path, a manager that treats it
    as reloadable, and a script that echoes the helper's VALUE."""
    import sys

    monkeypatch.syspath_prepend(str(tmp_path))
    helper = tmp_path / "hot_helper.py"
    _write_helper(helper, 1, 1_000_000)
    sys.modules.pop("hot_helper", None)
    (tmp_path / "probe_it.py").write_text(
        "import hot_helper\n\ndef main(s):\n    s.echo(str(hot_helper.VALUE))\n"
    )
    recorder = Recorder()
    manager = ScriptManager(
        send=recorder.sent.append,
        emit=recorder.emitted.append,
        scripts_dir=tmp_path,
        reloadable=("hot_helper",),
    )
    return manager, recorder, helper


def _run_and_wait(manager, recorder, name="probe_it"):
    before = len(recorder.emitted)
    manager.start(name, [])
    assert wait_for(
        lambda: any(f"{name} exited" in e for e in recorder.emitted[before:])
    )
    return recorder.emitted[before:]


def test_a_helper_edited_since_import_is_reloaded_at_the_next_start(
    tmp_path, monkeypatch
):
    manager, recorder, helper = _reload_fixture(tmp_path, monkeypatch)
    first = _run_and_wait(manager, recorder)
    assert "[probe_it] 1" in first
    assert not any("reloaded" in e for e in first)

    _write_helper(helper, 2, 2_000_000)
    second = _run_and_wait(manager, recorder)
    assert "[probe_it] 2" in second  # the script saw the fresh module
    assert any(e == "reloaded hot_helper (edited since import)" for e in second)


def test_an_unchanged_helper_is_left_alone(tmp_path, monkeypatch):
    manager, recorder, helper = _reload_fixture(tmp_path, monkeypatch)
    _run_and_wait(manager, recorder)
    second = _run_and_wait(manager, recorder)
    assert not any("reloaded" in e for e in second)
    assert "[probe_it] 1" in second


def test_a_helper_not_yet_imported_is_not_touched(tmp_path, monkeypatch):
    import sys

    monkeypatch.syspath_prepend(str(tmp_path))
    sys.modules.pop("never_imported_helper", None)
    (tmp_path / "noop.py").write_text("def main(s):\n    s.echo('ok')\n")
    recorder = Recorder()
    manager = ScriptManager(
        send=recorder.sent.append,
        emit=recorder.emitted.append,
        scripts_dir=tmp_path,
        reloadable=("never_imported_helper",),
    )
    out = _run_and_wait(manager, recorder, "noop")
    assert "[noop] ok" in out
    assert "never_imported_helper" not in sys.modules


def test_a_running_script_keeps_the_helper_it_imported_across_a_reload(
    tmp_path, monkeypatch
):
    # #181 (2026-09-12): ;hunt held the walker's old `walk`, ;circle
    # reloaded the walker in place, and the old walk died unpacking the
    # new three-value helper. A reload is a fresh copy now: the running
    # script's functions keep the globals they were written against.
    import sys

    monkeypatch.syspath_prepend(str(tmp_path))
    helper = tmp_path / "pair_helper.py"
    helper.write_text("def inner():\n    return 1\n\ndef read():\n    return inner()\n")
    import os

    os.utime(helper, (1_000_000, 1_000_000))
    sys.modules.pop("pair_helper", None)
    # longrun reads once, then waits for the test's release file, so
    # its second read comes after the reload by construction: a fixed
    # count of short sleeps ran past the 5 s wait on a slow macOS
    # runner (#366).
    release = tmp_path / "release"
    (tmp_path / "longrun.py").write_text(
        "from pathlib import Path\n"
        "from pair_helper import read\n\n"
        "def main(s):\n"
        "    s.echo(str(read()))\n"
        f"    while not Path({str(release)!r}).exists():\n"
        "        s.sleep(0.02)\n"
        "    s.echo(str(read()))\n"
    )
    (tmp_path / "peek.py").write_text(
        "import pair_helper\n\ndef main(s):\n    s.echo('peek ' + str(pair_helper.read()))\n"
    )
    recorder = Recorder()
    manager = ScriptManager(
        send=recorder.sent.append,
        emit=recorder.emitted.append,
        scripts_dir=tmp_path,
        reloadable=("pair_helper",),
    )
    manager.start("longrun", [])
    assert wait_for(lambda: "[longrun] 1" in recorder.emitted)
    # The edit that changed the helper's shape underneath it.
    helper.write_text(
        "def inner():\n    return 2, 'more'\n\ndef read():\n    a, b = inner()\n    return a\n"
    )
    os.utime(helper, (2_000_000, 2_000_000))
    out = _run_and_wait(manager, recorder, "peek")
    assert "[peek] peek 2" in out  # the new start saw the fresh module
    assert any(
        e.startswith("reloaded pair_helper (edited since import); longrun keeps")
        for e in out
    )
    release.write_text("")
    assert wait_for(
        lambda: any("longrun exited" in e for e in recorder.emitted), timeout=30
    )
    assert not any("longrun crashed" in e for e in recorder.emitted)
    echoes = [e for e in recorder.emitted if e.startswith("[longrun] ")]
    assert echoes == ["[longrun] 1", "[longrun] 1"]  # never the new inner's tuple


def test_a_crash_is_remembered_until_the_next_start(tmp_path):
    manager, recorder = make_manager(tmp_path)
    (tmp_path / "boom.py").write_text(
        "def main(s):\n    raise ValueError('too many values')\n"
    )
    (tmp_path / "fine.py").write_text("def main(s):\n    s.echo('ok')\n")
    manager.start("boom", [])
    assert wait_for(lambda: any("boom crashed" in e for e in recorder.emitted))
    assert wait_for(lambda: not manager.alive("boom"))
    record = manager.crashes["boom"]
    assert record.startswith("ValueError('too many values')") and "boom.py:" in record
    assert Script("driver", [], manager).crashed("boom") == record
    assert Script("driver", [], manager).crashed("fine") is None
    manager.start("boom", [])  # starting again clears the record first
    assert wait_for(lambda: not manager.alive("boom"))
    assert "boom" in manager.crashes  # ... and this run wrote a new one


def test_a_broken_edit_keeps_the_old_helper_and_says_so(tmp_path, monkeypatch):
    manager, recorder, helper = _reload_fixture(tmp_path, monkeypatch)
    _run_and_wait(manager, recorder)
    helper.write_text("VALUE = (\n")  # a half-typed edit
    import os

    os.utime(helper, (3_000_000, 3_000_000))
    second = _run_and_wait(manager, recorder)
    assert any("hot_helper failed to reload, keeping the old code" in e for e in second)
    assert "[probe_it] 1" in second  # last good code still runs


def test_the_reloadable_list_never_names_the_sessions_plumbing():
    from client.engine.scripting import RELOADABLE_MODULES

    for forbidden in (
        "client.engine.session",
        "client.engine.core",
        "client.engine.xml_data",
        "client.engine.scripting",
    ):
        assert forbidden not in RELOADABLE_MODULES
    # Dependency order: walker binds names from mapdb, which must go first.
    assert RELOADABLE_MODULES.index("client.game.mapdb") < RELOADABLE_MODULES.index(
        "client.game.walker"
    )


def test_every_game_module_is_listed_reloadable_or_pinned():
    # outfit and history sat on no list: an edit to either never reached
    # a running session (#462).
    import pathlib

    from client.engine.scripting import PINNED_MODULES, RELOADABLE_MODULES

    game = pathlib.Path(__file__).parents[1] / "client" / "game"
    for path in game.glob("*.py"):
        if path.stem == "__init__":
            continue
        name = f"client.game.{path.stem}"
        assert name in RELOADABLE_MODULES or name in PINNED_MODULES, name


def test_a_package_module_off_the_list_reloads_after_the_listed_ones(
    tmp_path, monkeypatch
):
    # 2026-10-04 (#462): cards joined the list after the session
    # started, so the session never reloaded it; a fresh interlude
    # called the old cards.due, and ;train crashed at its first chore.
    import sys

    monkeypatch.syspath_prepend(str(tmp_path))
    pkg = tmp_path / "hotpkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    listed = pkg / "listed.py"
    newer = pkg / "newer.py"
    pinned = pkg / "pinned.py"
    for path in (listed, newer, pinned):
        _write_helper(path, 1, 1_000_000)
    for name in ("hotpkg", "hotpkg.listed", "hotpkg.newer", "hotpkg.pinned"):
        sys.modules.pop(name, None)
    (tmp_path / "probe_it.py").write_text(
        "from hotpkg import listed, newer, pinned\n\n"
        "def main(s):\n"
        "    s.echo(f'{listed.VALUE} {newer.VALUE} {pinned.VALUE}')\n"
    )
    import client.engine.scripting as scripting

    monkeypatch.setattr(scripting, "PINNED_MODULES", ("hotpkg.pinned",))
    recorder = Recorder()
    manager = ScriptManager(
        send=recorder.sent.append,
        emit=recorder.emitted.append,
        scripts_dir=tmp_path,
        reloadable=("hotpkg.listed",),
        package="hotpkg.",
    )
    assert "[probe_it] 1 1 1" in _run_and_wait(manager, recorder)
    assert manager._reloadable_now() == ("hotpkg.listed", "hotpkg.newer")
    for path in (newer, pinned):
        _write_helper(path, 2, 2_000_000)
    second = _run_and_wait(manager, recorder)
    assert "[probe_it] 1 2 1" in second  # the unlisted one fresh, the pinned kept
    assert any(e.startswith("reloaded hotpkg.newer (edited since") for e in second)
    for name in ("hotpkg", "hotpkg.listed", "hotpkg.newer", "hotpkg.pinned"):
        sys.modules.pop(name, None)


def test_every_pure_game_module_the_scripts_import_is_reloadable():
    # 2026-09-26: a HEALTH wording fix in wounds.py never reached the
    # running session — wounds was not on the list, so ;hunt kept
    # reporting "compounded by" as a wound all afternoon.
    from client.engine.scripting import RELOADABLE_MODULES

    order = RELOADABLE_MODULES.index
    for data, model in (
        ("client.game.wounds_data", "client.game.wounds"),
        ("client.game.herbs_data", "client.game.herbs"),
        ("client.game.arrival", "client.game.climblog"),
        ("client.game.climblog", "client.game.walker"),
        ("client.game.rides", "client.game.walker"),
        ("client.game.shortcuts", "client.game.walker"),
        # profile binds COMMON_METALS from loot (#365): a stale loot
        # would fail profile's import in a running session.
        ("client.game.loot", "client.game.profile"),
        # act is probe's ask with the windows every script shares (#407);
        # the trainer loop binds loop, flight and act; travel the walker.
        ("client.game.probe", "client.game.act"),
        ("client.game.act", "client.game.hands"),
        ("client.game.hands", "client.game.items"),
        ("client.game.possessions", "client.game.items"),
        ("client.game.loop", "client.game.trainer"),
        ("client.game.flight", "client.game.trainer"),
        ("client.game.act", "client.game.trainer"),
        ("client.game.walker", "client.game.travel"),
        ("client.game.bank", "client.game.shop"),
        ("client.game.travel", "client.game.shop"),
        # bank binds currency_for from soul and walks through travel;
        # flight walks to safety through it.
        ("client.game.soul", "client.game.bank"),
        ("client.game.travel", "client.game.bank"),
        ("client.game.travel", "client.game.flight"),
        ("client.game.status", "client.game.flight"),
        # remedies binds quote and BOUGHT from shop (#407, step 4).
        ("client.game.shop", "client.game.remedies"),
        ("client.game.remedies", "client.game.herbstacks"),
    ):
        assert order(data) < order(model)


# --- developer mode: slow script loads are reported ---


def _slow_load_fixture(tmp_path, monkeypatch, dev):
    import client.engine.scripting as scripting

    monkeypatch.setenv("REVENANT_SETTINGS", str(tmp_path / "settings.json"))
    monkeypatch.setenv("REVENANT_DEV", "1" if dev else "0")
    # Every load counts as slow, so the test needs no real delay.
    monkeypatch.setattr(scripting, "SLOW_LOAD_SECONDS", 0.0)
    (tmp_path / "quick.py").write_text("def main(s):\n    s.echo('hi')\n")
    return make_manager(tmp_path)


def test_developer_mode_reports_a_slow_script_load(tmp_path, monkeypatch):
    manager, recorder = _slow_load_fixture(tmp_path, monkeypatch, dev=True)
    out = _run_and_wait(manager, recorder, "quick")
    report = next(e for e in out if e.startswith("quick took "))
    assert report.endswith("s to load")


def test_the_slow_load_report_names_what_reloaded(tmp_path, monkeypatch):
    import client.engine.scripting as scripting

    manager, recorder, helper = _reload_fixture(tmp_path, monkeypatch)
    monkeypatch.setenv("REVENANT_SETTINGS", str(tmp_path / "settings.json"))
    monkeypatch.setenv("REVENANT_DEV", "1")
    monkeypatch.setattr(scripting, "SLOW_LOAD_SECONDS", 0.0)
    _run_and_wait(manager, recorder)
    _write_helper(helper, 2, 2_000_000)
    out = _run_and_wait(manager, recorder)
    report = next(e for e in out if e.startswith("probe_it took "))
    assert report.endswith("s to load (reloaded hot_helper)")


def test_without_developer_mode_a_slow_load_is_silent(tmp_path, monkeypatch):
    manager, recorder = _slow_load_fixture(tmp_path, monkeypatch, dev=False)
    out = _run_and_wait(manager, recorder, "quick")
    assert not any("to load" in e for e in out)
    assert "[quick] hi" in out


def test_a_fast_load_is_silent_even_in_developer_mode(tmp_path, monkeypatch):
    import client.engine.scripting as scripting

    manager, recorder = _slow_load_fixture(tmp_path, monkeypatch, dev=True)
    monkeypatch.setattr(scripting, "SLOW_LOAD_SECONDS", 60.0)
    out = _run_and_wait(manager, recorder, "quick")
    assert not any("to load" in e for e in out)


# --- where scripts are looked for (#142) ---


def test_scripts_default_to_the_repos_own_directory_from_anywhere(
    tmp_path, monkeypatch
):
    # Captured 2026-09-04: a session started outside the repo answered
    # ;go2 with "no script named 'go2'" — the default was ./scripts.
    import client.engine.scripting as scripting

    monkeypatch.delenv("REVENANT_SCRIPTS", raising=False)
    monkeypatch.chdir(tmp_path)
    manager = ScriptManager(send=print, emit=print)
    assert manager.scripts_dir == scripting.REPO_SCRIPTS_DIR
    assert (manager.scripts_dir / "go2.py").is_file()


def test_a_scripts_directory_in_the_working_directory_still_wins(tmp_path, monkeypatch):
    import client.engine.scripting as scripting

    monkeypatch.delenv("REVENANT_SCRIPTS", raising=False)
    (tmp_path / "scripts").mkdir()
    monkeypatch.chdir(tmp_path)
    assert scripting.default_scripts_dir() == pathlib.Path("scripts")


def test_revenant_scripts_overrides_everything(tmp_path, monkeypatch):
    import client.engine.scripting as scripting

    monkeypatch.setenv("REVENANT_SCRIPTS", str(tmp_path / "mine"))
    assert scripting.default_scripts_dir() == tmp_path / "mine"


# -- one script running another (the ;train orchestrator's needs) ---------


def test_a_script_can_run_watch_tell_and_kill_another(tmp_path):
    (tmp_path / "child.py").write_text(
        "def main(s):\n"
        "    s.echo('child args ' + ' '.join(s.args))\n"
        "    while True:\n"
        "        line = s.command(timeout=0.05)\n"
        "        if line:\n"
        "            s.echo('child heard ' + line)\n"
    )
    (tmp_path / "parent.py").write_text(
        "def main(s):\n"
        "    s.echo('started ' + str(s.run('child', ['a', 'b'])))\n"
        "    s.echo('again ' + str(s.run('child')))\n"
        "    s.echo('running ' + str(s.is_running('child')))\n"
        "    s.tell('child', 'stop')\n"
        "    s.sleep(0.3)\n"
        "    s.kill('child')\n"
        "    while s.is_running('child'):\n"
        "        s.sleep(0.05)\n"
        "    s.echo('gone ' + str(s.is_running('child')))\n"
        "    s.echo('tell ' + str(s.tell('child', 'x')))\n"
    )
    manager, recorder = make_manager(tmp_path)
    manager.start("parent", [])
    assert wait_for(lambda: any("parent exited" in e for e in recorder.emitted))
    assert "[parent] started True" in recorder.emitted
    assert "[parent] again False" in recorder.emitted
    assert any("already running" in e for e in recorder.emitted)
    assert "[parent] running True" in recorder.emitted
    assert "[child] child args a b" in recorder.emitted
    assert "[child] child heard stop" in recorder.emitted
    assert "[parent] gone False" in recorder.emitted
    assert "[parent] tell False" in recorder.emitted
    assert "child stopped" in recorder.emitted
    assert not manager.running


def test_run_reports_a_missing_script_and_start_says_whether_it_started(tmp_path):
    (tmp_path / "parent.py").write_text(
        "def main(s):\n    s.echo('started ' + str(s.run('nosuch')))\n"
    )
    manager, recorder = make_manager(tmp_path)
    assert manager.start("parent", []) is True
    assert wait_for(lambda: any("parent exited" in e for e in recorder.emitted))
    assert "[parent] started False" in recorder.emitted
    assert any("no script named 'nosuch'" in e for e in recorder.emitted)
    assert manager.start("nosuch", []) is False
    assert manager.alive("parent") is False


def test_waitrt_after_put_waits_for_the_commands_own_prompt(tmp_path):
    # The roundtime a command opens arrives with the prompt that closes
    # its answer; a waitrt straight after put() read the previous, spent
    # roundtime and sent ;athletics' next climb one second into a fresh
    # one ("...wait 1 seconds.", 2026-09-12). It now waits for a prompt
    # past the one seen at the send before trusting the roundtime.
    script, state = _script_with_state(
        tmp_path, server_time=100, roundtime=90, prompt_count=5
    )
    slept = []

    def fake_sleep(seconds):
        slept.append(seconds)
        if seconds < 1:  # the answer lands during the settle
            state.prompt_count = 6
            state.roundtime = 103
        else:
            state.server_time = 104

    script.sleep = fake_sleep
    script.put("climb tree")
    script.waitrt()
    assert any(3 <= s <= 3.5 for s in slept), slept


def test_waitrt_settle_gives_up_when_no_prompt_comes(tmp_path):
    script, state = _script_with_state(
        tmp_path, server_time=100, roundtime=90, prompt_count=5
    )
    ticks = {"clock": 0.0}
    script._manager.clock = lambda: ticks["clock"]

    def fake_sleep(seconds):
        ticks["clock"] += seconds  # no prompt ever arrives

    script.sleep = fake_sleep
    script.put("look")
    script.waitrt()
    assert ticks["clock"] <= 2.0  # bounded by PROMPT_SETTLE, then a no-op


def test_a_helper_whose_file_moved_says_restart_the_session_once(tmp_path, monkeypatch):
    # 2026-09-11 (#155): a session started before the client/ regroup
    # printed one raw ModuleNotFoundError per helper at every script
    # start. Now: one line naming them, saying to restart, once.
    manager, recorder, helper = _reload_fixture(tmp_path, monkeypatch)
    _run_and_wait(manager, recorder)
    helper.rename(helper.with_name("moved_away.py"))  # the file is gone
    second = _run_and_wait(manager, recorder)
    restart = [e for e in second if "restart the session" in e]
    assert len(restart) == 1 and "hot_helper" in restart[0]
    assert not any("failed to reload" in e for e in second)
    assert "[probe_it] 1" in second  # the old code kept running
    third = _run_and_wait(manager, recorder)
    assert not any("restart the session" in e for e in third)


def test_a_flag_catches_a_line_while_the_script_does_something_else(tmp_path):
    # #279, after lich-5's Flags: set once, checked on every fed line,
    # read when convenient; a stream not watched never trips it.
    (tmp_path / "watcher.py").write_text(
        "def main(s):\n"
        "    s.flag('ended', r'stop playing', r'finish your song')\n"
        "    s.echo('watching')\n"
        "    while (line := s.flagged('ended')) is None:\n"
        "        s.sleep(0.02)\n"
        "    s.echo('saw ' + line.strip())\n"
        "    assert s.flagged('ended') is None\n"
        "    s.unflag('ended')\n"
    )
    manager, recorder = make_manager(tmp_path)
    manager.start("watcher", [])
    assert wait_for(lambda: "[watcher] watching" in recorder.emitted)
    manager.feed("You stop playing your song.\n", "thoughts")  # not watched
    manager.feed("You continue playing.\n", "")
    time.sleep(0.1)
    assert not any("saw" in e for e in recorder.emitted)
    manager.feed("You stop playing your song.\n", "")
    assert wait_for(
        lambda: "[watcher] saw You stop playing your song." in recorder.emitted
    )
    assert wait_for(lambda: any("exited" in e for e in recorder.emitted))


def test_stop_all_keeps_deathwatch_running(tmp_path):
    # #285: an emergency ;stop all took the death watch down with the
    # trainers; it stays up now, and ;stop deathwatch stops it alone.
    for name in ("deathwatch", "perform"):
        (tmp_path / f"{name}.py").write_text(
            "def main(s):\n    while True:\n        s.sleep(0.05)\n"
        )
    manager, recorder = make_manager(tmp_path)
    manager.start("deathwatch", [])
    manager.start("perform", [])
    assert wait_for(lambda: manager.alive("deathwatch") and manager.alive("perform"))
    manager.stop("all")
    assert wait_for(lambda: not manager.alive("perform"))
    assert manager.alive("deathwatch")
    assert any("kept running: deathwatch" in e for e in recorder.emitted)
    manager.stop("deathwatch")
    assert wait_for(lambda: not manager.alive("deathwatch"))


def test_younger_scripts_are_the_ones_started_after_in_start_order(tmp_path):
    # The interludes leave a waiting parent's safe points alone while its
    # child acts (;remedies and its ;forage, 2026-09-28).
    for name in ("parent", "child", "aardvark"):
        (tmp_path / f"{name}.py").write_text(
            "def main(s):\n    while True:\n        s.sleep(0.05)\n"
        )
    manager, recorder = make_manager(tmp_path)
    for name in ("parent", "child", "aardvark"):
        manager.start(name, [])
    try:
        assert manager.started_after("parent") == ["child", "aardvark"]
        assert manager.started_after("aardvark") == []
        assert manager.started_after("gone") == ["parent", "child", "aardvark"]
        manager.stop("child")
        assert wait_for(lambda: manager.started_after("parent") == ["aardvark"])
    finally:
        manager.stop("all")
