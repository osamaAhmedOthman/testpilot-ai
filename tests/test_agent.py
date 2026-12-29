import json

import pytest
from pydantic import ValidationError

from testpilot_ai.agent.actions import Action
from testpilot_ai.agent.loop import describe
from testpilot_ai.agent.model import ModelError
from testpilot_ai.android.controller import AndroidController
from testpilot_ai.run_goal import PACKAGE, run

TITLE = "tp-abc123"


def node(text="", cls="android.widget.Button", top=0, focused="false", package=PACKAGE):
    return (
        f'<node text="{text}" class="{cls}" package="{package}" clickable="true" '
        f'enabled="true" focused="{focused}" bounds="[0,{top}][100,{top + 100}]" />'
    )


class FakeApp:
    """Mocked adb for a tiny app: a list with 'Add', and an editor with 'Save'."""

    def __init__(self):
        self.page, self.draft, self.saved = "list", "", []
        self.taps = 0

    def __call__(self, args):
        command = args[2:]
        if "uiautomator" in command:
            return "UI hierchary dumped to: x"
        if "cat" in command:
            if self.page == "welcome":
                nodes = node("Skip")
            elif self.page == "launcher":
                nodes = node("Chrome", package="com.android.launcher")
            elif self.page == "list":
                nodes = node("Add") + "".join(node(t, top=200) for t in self.saved)
            else:
                field = "android.widget.EditText"
                nodes = node(self.draft, field, focused="true") + node("Save", top=200)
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
            return f"{PACKAGE}/.Main"
        elif "force-stop" in command:
            self.page = "list"
        elif "clear" in command:
            return "Success"
        return ""


class FakeModel:
    def __init__(self, *replies):
        self.replies = list(replies)

    def complete(self, system, prompt):
        reply = self.replies.pop(0) if self.replies else {"action": "done"}
        if isinstance(reply, Exception):
            raise reply
        return json.dumps(reply)


def go(tmp_path, *replies):
    app = FakeApp()
    path = tmp_path / "run.jsonl"
    verdict, reason = run(
        AndroidController(runner=app), FakeModel(*replies), TITLE, path, settle=0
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


def test_done_without_doing_anything_fails(tmp_path):
    assert go(tmp_path)[0] == "FAIL"


def test_typed_but_not_saved_fails(tmp_path):
    assert go(tmp_path, *CREATE[:2])[0] == "FAIL"


def test_step_limit(tmp_path):
    verdict, _, _, log = go(tmp_path, *[{"action": "back"}] * 20)
    assert {"stopped": "step_limit"} in log
    assert verdict == "FAIL"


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
    assert go(tmp_path, ModelError("429"))[0] == "INCONCLUSIVE"


@pytest.mark.parametrize(
    "data",
    [{"action": "tap"}, {"action": "back", "index": 1}, {"action": "type", "text": ""}],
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
