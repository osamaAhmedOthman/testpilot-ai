import json
import threading
from pathlib import Path

import pytest
from pydantic import ValidationError

from testpilot_ai.agent.actions import Action
from testpilot_ai.agent.loop import describe, run_loop
from testpilot_ai.agent.model import ModelError
from testpilot_ai.agent.verify import check_note_saved
from testpilot_ai.android.controller import AdbError, AndroidController
from testpilot_ai.android.screen import TargetError, parse_screen
from testpilot_ai.run_goal import PACKAGE, category_for_error, run

TITLE = "tp-abc123"


def node(
    text="",
    cls="android.widget.Button",
    top=0,
    focused="false",
    package=PACKAGE,
    resource_id="",
):
    return (
        f'<node text="{text}" class="{cls}" package="{package}" clickable="true" '
        f'resource-id="{resource_id}" enabled="true" focused="{focused}" '
        f'bounds="[0,{top}][100,{top + 100}]" />'
    )


class FakeApp:
    """Mocked adb for a tiny app: a list with 'Add', and an editor with 'Save'."""

    def __init__(self, package=PACKAGE, generic_text=None):
        self.package = package
        self.generic_text = generic_text
        self.page, self.draft, self.saved = "list", "", []
        self.taps = 0
        self.commands = []

    def __call__(self, args):
        command = args[2:]
        self.commands.append(command)
        if "uiautomator" in command:
            return "UI hierchary dumped to: x"
        if "cat" in command:
            if self.page == "welcome":
                nodes = (
                    node("Welcome", cls="android.widget.TextView", package=self.package)
                    + node("Skip", package=self.package)
                    + node("Next", package=self.package)
                )
            elif self.page == "launcher":
                nodes = node("Chrome", package="com.android.launcher")
            elif self.page == "list":
                if self.generic_text is not None:
                    nodes = node(self.generic_text, package=self.package)
                else:
                    nodes = (
                        node("Notes", package=self.package)
                        + node(
                            cls="androidx.recyclerview.widget.RecyclerView",
                            resource_id=f"{self.package}:id/recycler_view",
                            package=self.package,
                        )
                        + "".join(
                            node(
                                title,
                                top=200,
                                resource_id=f"{self.package}:id/text_view_title",
                                package=self.package,
                            )
                            for title in self.saved
                        )
                    )
            else:
                field = "android.widget.EditText"
                nodes = node(
                    self.draft, field, focused="true", package=self.package
                ) + node("Save", top=200, package=self.package)
            return f"<hierarchy>{nodes}</hierarchy>"
        if "tap" in command:
            self.taps += 1
            if self.page == "welcome":
                self.page = "list"
            elif self.page == "list":
                self.page = "editor"
            elif int(command[-1]) > 200:
                self.saved.append(self.draft)
                self.page = "list"
        elif "keyevent" in command:
            self.page = "launcher"
        elif "start" in command:
            if self.page == "launcher":
                self.page = "list"
        elif "text" in command:
            self.draft = command[-1].strip("'")
        elif "resolve-activity" in command:
            return f"{self.package}/.Main"
        elif "force-stop" in command:
            self.page = "list"
        elif "clear" in command:
            return "Success"
        elif "pull" in command:
            Path(command[-1]).write_bytes(b"\x89PNG\r\n\x1a\nfake")
            return "1 file pulled"
        return ""


class FakeModel:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.reset_usage()

    def reset_usage(self):
        self.usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    def complete(self, system, prompt):
        reply = self.replies.pop(0) if self.replies else {"action": "done"}
        if isinstance(reply, Exception):
            raise reply
        return json.dumps(reply)


def go(tmp_path, *replies, expect_saved=True):
    app = FakeApp()
    path = tmp_path / "run.jsonl"
    verdict, reason = run(
        AndroidController(runner=app),
        FakeModel(*replies),
        TITLE,
        path,
        settle=0,
        expect_saved=expect_saved,
    )
    log = [json.loads(line) for line in path.read_text().splitlines()]
    return verdict, reason, app, log


CREATE = [
    {"action": "tap", "index": 0},
    {"action": "type", "text": TITLE},
    {"action": "tap", "index": 1},
]


def test_saved_note_passes(tmp_path):
    verdict, _, _, log = go(tmp_path, *CREATE)
    assert verdict == "PASS"
    assert [entry["step"] for entry in log if "step" in entry] == [1, 2, 3, 4]
    assert log[-1]["category"] == "app"
    assert log[-1]["steps"] == 4
    assert log[-1]["elapsed_seconds"] >= 0
    assert log[-1]["tokens"] == {
        "prompt": 0,
        "completion": 0,
        "total": 0,
    }
    screenshot = Path(log[-1]["screenshot_path"])
    assert screenshot == tmp_path / "run.png"
    assert screenshot.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


@pytest.mark.parametrize(
    ("expected_text", "expect_present", "expected_verdict"),
    [
        ("Task saved", True, "PASS"),
        ("Task missing", True, "FAIL"),
        ("Task saved", False, "FAIL"),
        ("Draft", False, "PASS"),
    ],
)
def test_generic_app_uses_explicit_text_evidence(
    tmp_path, expected_text, expect_present, expected_verdict
):
    package = "com.example.tasks"
    app = FakeApp(package=package, generic_text="Task saved")
    path = tmp_path / "generic-run.jsonl"

    verdict, reason = run(
        AndroidController(runner=app),
        FakeModel({"action": "done"}),
        expected_text,
        path,
        settle=0,
        goal="Save a task and return to its list.",
        expected_text=expected_text,
        expect_text_present=expect_present,
        package=package,
    )

    assert verdict == expected_verdict
    if expected_verdict == "PASS":
        assert "target app screen confirmed" in reason
    else:
        assert "expected exact text" in reason
    entries = [json.loads(line) for line in path.read_text().splitlines()]
    assert entries[0]["package"] == package
    assert entries[-1]["verdict"] == expected_verdict


def test_pass_check_requires_notes_list_and_exact_title(monkeypatch):
    app = FakeApp()
    app.page = "list"
    app.saved = [TITLE]
    verdict, reason, category = check_note_saved(
        AndroidController(runner=app), PACKAGE, TITLE
    )
    assert verdict == "PASS"
    assert "notes list confirmed" in reason
    assert category == "app"

    app.saved = []
    verdict, reason, category = check_note_saved(
        AndroidController(runner=app), PACKAGE, TITLE
    )
    assert verdict == "FAIL"
    assert "title found 0 times on the notes list" in reason
    assert category == "app"

    app.saved = [TITLE]
    verdict, reason, category = check_note_saved(
        AndroidController(runner=app), PACKAGE, TITLE, expect_saved=False
    )
    assert verdict == "FAIL"
    assert "expected 0" in reason
    assert category == "app"

    app.saved = []
    verdict, reason, category = check_note_saved(
        AndroidController(runner=app), PACKAGE, TITLE, expect_saved=False
    )
    assert verdict == "PASS"
    assert "title found 0 times" in reason
    assert category == "app"

    verdict, reason, category = check_note_saved(
        AndroidController(runner=app), PACKAGE, TITLE, expect_saved=None
    )
    assert verdict == "INCONCLUSIVE"
    assert reason == "goal condition cannot be verified from the Notes list"
    assert category == "inconclusive"

    editor_app = FakeApp()
    editor_app.page = "editor"
    device = AndroidController(runner=editor_app)
    monkeypatch.setattr(device, "stop", lambda package: None)
    monkeypatch.setattr(device, "launch", lambda package: None)
    verdict, reason, category = check_note_saved(device, PACKAGE, TITLE)
    assert verdict == "INCONCLUSIVE"
    assert reason == "restart did not open the notes list"
    assert category == "inconclusive"


def test_saved_notes_fixture_is_real_list_with_title():
    fixture = Path(__file__).parent / "fixtures" / "notes_list_after_pass.xml"
    screen = parse_screen(fixture.read_text(encoding="utf-8"))
    app = [element for element in screen if element.package == PACKAGE]

    assert any(element.text == "Notes" for element in app)
    assert any(element.resource_id.endswith(":id/recycler_view") for element in app)
    assert sum(
        element.resource_id.endswith(":id/text_view_title")
        and element.text == "tp-fcdb40"
        for element in app
    ) == 1


def test_done_without_doing_anything_fails(tmp_path):
    assert go(tmp_path)[0] == "FAIL"


def test_run_clears_app_data_before_launch(tmp_path):
    _, _, app, _ = go(tmp_path, {"action": "done"})

    cleared = app.commands.index(["shell", "pm", "clear", PACKAGE])
    launched = next(
        index
        for index, command in enumerate(app.commands)
        if command[:3] == ["shell", "cmd", "package"]
    )
    assert cleared < launched


def test_typed_but_not_saved_fails(tmp_path):
    assert go(tmp_path, *CREATE[:2])[0] == "FAIL"


def test_run_verifies_negative_saved_title_expectation(tmp_path):
    verdict, reason, _, log = go(
        tmp_path, {"action": "done"}, expect_saved=False
    )
    assert verdict == "PASS"
    assert "title found 0 times" in reason
    assert log[-1]["category"] == "app"

    verdict, reason, _, _ = go(
        tmp_path, *CREATE, expect_saved=False
    )
    assert verdict == "FAIL"
    assert "expected 0" in reason


def test_loop_failure_is_categorized_as_agent(tmp_path):
    verdict, _, _, log = go(tmp_path, *([{"action": "back"}] * 6))
    assert verdict == "FAIL"
    assert log[-1]["category"] == "agent"


def drive(*replies, **options):
    """Run only the loop, without the setup and the PASS check."""
    app, log = FakeApp(), []
    stopped = run_loop(
        AndroidController(runner=app),
        FakeModel(*replies),
        "goal",
        PACKAGE,
        log.append,
        settle=0,
        **options,
    )
    return stopped, app, log


def test_step_limit():
    stopped, _, _ = drive(*[{"action": "back"}] * 20, max_steps=4)
    assert stopped == "step_limit"


def test_repeated_action_stops_before_the_third_run():
    stopped, app, log = drive(*[{"action": "tap", "index": 0}, {"action": "back"}] * 6)
    # list -> editor -> launcher -> relaunched list, so the screens alternate.
    assert stopped == "loop"
    assert app.taps == 2
    assert log[-1]["result"].startswith("loop")


def test_repeated_refused_action_is_a_loop():
    stopped, app, log = drive(*[{"action": "tap", "index": 99}] * 6)
    assert stopped == "loop"
    assert app.taps == 0
    assert log[-1]["step"] == 3


def test_repeated_invalid_replies_are_a_loop():
    bad = [{"action": "shell", "text": str(n)} for n in range(6)]
    stopped, _, log = drive(*bad)
    assert stopped == "loop"
    assert log[-1]["step"] == 3


def test_non_ascii_type_action_is_rejected_before_device_input():
    stopped, app, log = drive(
        *[{"action": "type", "text": "مرحبا"}] * 3
    )
    assert stopped == "loop"
    assert app.draft == ""
    assert all(entry.get("result", "").startswith("invalid") for entry in log[:-1])


def test_type_action_accepts_the_focused_field_index():
    stopped, app, log = drive(
        {"action": "tap", "index": 0},
        {"action": "type", "index": 0, "text": TITLE},
        {"action": "tap", "index": 1},
        {"action": "done"},
    )

    assert stopped == "done"
    assert app.saved == [TITLE]
    assert log[1]["result"] == "executed"


def test_type_action_rejects_an_index_that_is_not_a_focused_text_field():
    stopped, app, log = drive(
        {"action": "tap", "index": 0},
        *[{"action": "type", "index": 1, "text": TITLE}] * 3,
    )

    assert stopped == "loop"
    assert app.draft == ""
    assert log[1]["result"].startswith("refused: index")


def test_normal_run_is_not_a_loop():
    stopped, app, _ = drive(*CREATE)
    assert stopped == "done"
    assert app.saved == [TITLE]


def test_bad_replies_never_reach_the_device(tmp_path):
    bad = [
        {"action": "shell", "text": "reboot"},
        {"action": "tap", "index": 99},
        {"action": "type", "text": "no focused field"},
    ]
    _, _, app, log = go(tmp_path, *bad)
    assert app.taps == 0 and app.draft == ""
    assert log[1]["result"].startswith("invalid")
    assert log[2]["result"].startswith("refused")


def test_model_failure_is_inconclusive(tmp_path):
    verdict, _, _, log = go(tmp_path, ModelError("429"))
    assert verdict == "INCONCLUSIVE"
    assert log[-1]["category"] == "agent"


def test_exception_categories():
    assert category_for_error(ModelError("429")) == "agent"
    assert category_for_error(TargetError("stale")) == "agent"
    assert category_for_error(AdbError("adb failed")) == "environment"
    assert category_for_error(TimeoutError("screen timeout")) == "environment"


@pytest.mark.parametrize(
    "data",
    [
        {"action": "tap"},
        {"action": "back", "index": 1},
        {"action": "type", "text": ""},
        {"action": "type", "text": "مرحبا"},
        {"action": "type", "text": "100%s"},
    ],
)
def test_action_fields_are_checked(data):
    with pytest.raises(ValidationError):
        Action(**data)


def test_tap_element_refuses_a_changed_screen():
    app = FakeApp()
    device = AndroidController(runner=app)
    add = device.dump_screen()[0]
    app.page = "editor"
    with pytest.raises(LookupError):
        device.tap_element(add)
    assert app.taps == 0


def test_first_element_keeps_its_index():
    element = AndroidController(runner=FakeApp()).dump_screen()[0]
    assert describe(element)["index"] == 0


def test_leaving_the_app_is_recovered(tmp_path):
    verdict, _, _, log = go(tmp_path, {"action": "back"}, *CREATE)
    assert verdict == "PASS"
    assert any(e.get("result") == "left the app, relaunched" for e in log)


def test_tutorial_is_skipped_before_the_model_starts(tmp_path):
    app = FakeApp()
    app.page = "welcome"
    path = tmp_path / "run.jsonl"
    verdict, _ = run(
        AndroidController(runner=app), FakeModel(*CREATE), TITLE, path, settle=0
    )
    assert verdict == "PASS"
    assert "skipped the tutorial" in path.read_text()


def test_generic_first_run_tutorial_is_skipped_before_the_model_starts(tmp_path):
    package = "com.example.tasks"
    app = FakeApp(package=package, generic_text="Task saved")
    app.page = "welcome"
    path = tmp_path / "generic-tutorial.jsonl"

    verdict, _ = run(
        AndroidController(runner=app),
        FakeModel({"action": "done"}),
        "Task saved",
        path,
        settle=0,
        goal='Create a task named "Task saved".',
        expected_text="Task saved",
        package=package,
    )

    assert verdict == "PASS"
    entries = [json.loads(line) for line in path.read_text().splitlines()]
    assert {"setup": "skipped the tutorial"} in entries
    assert entries[2]["step"] == 1
    assert entries[2]["action"] == {"action": "done"}


def test_cancellation_during_model_call_stops_before_action(tmp_path):
    app = FakeApp()
    cancel_event = threading.Event()
    path = tmp_path / "cancelled.jsonl"

    class CancellingModel(FakeModel):
        def complete(self, system, prompt):
            cancel_event.set()
            return json.dumps({"action": "tap", "index": 0})

    verdict, reason = run(
        AndroidController(runner=app),
        CancellingModel(),
        TITLE,
        path,
        settle=0,
        cancel_event=cancel_event,
    )

    assert verdict == "INCONCLUSIVE"
    assert reason == "run cancelled before verification"
    assert app.taps == 0
    assert json.loads(path.read_text().splitlines()[-1])["category"] == "inconclusive"
