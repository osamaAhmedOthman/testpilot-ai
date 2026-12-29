from pathlib import Path

import pytest

import testpilot_ai.android.controller as controller_module
from testpilot_ai.android.controller import AdbError, AndroidController

SCREEN = (
    '<hierarchy><node text="OK" bounds="[0,0][100,200]" enabled="true" /></hierarchy>'
)
DUMPED = "UI hierchary dumped to: /sdcard/testpilot_dump.xml"


class FakeAdb:
    """Records each call and answers by looking for a word in the command."""

    def __init__(self, **replies: str):
        self.replies = {"uiautomator": DUMPED, "cat": SCREEN, **replies}
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str]) -> str:
        self.calls.append(args[2:])  # drop "-s <serial>"
        return next((out for key, out in self.replies.items() if key in args), "")


def make(**replies):
    adb = FakeAdb(**replies)
    return AndroidController(runner=adb), adb


def test_tap_reads_screen_then_taps_center():
    device, adb = make()
    device.tap(text="OK")
    assert adb.calls[-1] == ["shell", "input", "tap", "50", "100"]


def test_type_text_is_quoted_for_device_shell():
    device, adb = make()
    device.type_text("a b; reboot")
    assert adb.calls == [["shell", "input", "text", "'a%sb;%sreboot'"]]


@pytest.mark.parametrize("text", ["", "مرحبا", "a\nb", "100%s"])
def test_type_text_rejects_unsupported(text):
    device, adb = make()
    with pytest.raises(ValueError):
        device.type_text(text)
    assert adb.calls == []


@pytest.mark.parametrize("action", ["launch", "stop", "reset", "crashed"])
def test_bad_package_never_reaches_adb(action):
    device, adb = make()
    with pytest.raises(ValueError):
        getattr(device, action)("com.x; reboot")
    assert adb.calls == []


def test_launch_starts_resolved_activity():
    device, adb = make(**{"resolve-activity": "priority=0\ncom.a.b/.Main\n"})
    device.launch("com.a.b")
    assert adb.calls[-1] == ["shell", "am", "start", "-W", "-n", "com.a.b/.Main"]


def test_launch_without_activity_fails():
    device, _ = make(**{"resolve-activity": "No activity found"})
    with pytest.raises(AdbError):
        device.launch("com.a.b")


def test_install_and_reset_failures_raise(tmp_path):
    apk = tmp_path / "app.apk"
    apk.write_bytes(b"x")
    device, _ = make(install="Failure [BAD]", pm="Failed")
    with pytest.raises(AdbError):
        device.install(apk)
    with pytest.raises(AdbError):
        device.reset("com.a.b")


def test_failed_dump_raises(monkeypatch):
    device, adb = make(uiautomator="ERROR: could not get idle state.")

    def fail(_adb):
        raise controller_module.UiAutomatorDumpError("runner did not pass")

    monkeypatch.setattr(controller_module, "dump_without_idle_wait", fail)
    with pytest.raises(AdbError):
        device.dump_screen(attempts=1)
    assert not any("cat" in call for call in adb.calls)


def test_capture_screenshot_replaces_stale_file_with_png(tmp_path):
    screenshot = tmp_path / "final.png"
    screenshot.write_bytes(b"stale")
    png = b"\x89PNG\r\n\x1a\nfresh"
    calls = []

    def runner(args):
        command = args[2:]
        calls.append(command)
        if command[0] == "pull":
            Path(command[-1]).write_bytes(png)
            return "1 file pulled"
        return ""

    device = AndroidController(runner=runner)

    assert device.capture_screenshot(screenshot) == screenshot.resolve()
    assert screenshot.read_bytes() == png
    assert calls == [
        ["shell", "rm", "-f", controller_module.DEVICE_SCREENSHOT],
        [
            "shell",
            "screencap",
            "-p",
            controller_module.DEVICE_SCREENSHOT,
        ],
        ["pull", controller_module.DEVICE_SCREENSHOT, str(screenshot.resolve())],
    ]


def test_capture_screenshot_rejects_non_png_data(tmp_path):
    def runner(args):
        command = args[2:]
        if command[0] == "pull":
            Path(command[-1]).write_bytes(b"not a PNG")
        return ""

    device = AndroidController(runner=runner)
    with pytest.raises(AdbError, match="invalid PNG"):
        device.capture_screenshot(tmp_path / "final.png")


def test_idle_state_failure_uses_fresh_instrumented_dump(monkeypatch):
    device, _ = make(uiautomator="ERROR: could not get idle state.")
    monkeypatch.setattr(
        controller_module, "dump_without_idle_wait", lambda _adb: SCREEN
    )

    screen = device.dump_screen(attempts=1)

    assert screen[0].text == "OK"


def test_wait_for_times_out():
    device, _ = make()
    with pytest.raises(TimeoutError, match=r"screen showed: OK"):
        device.wait_for(timeout=0, text="missing")


def test_scroll_down_swipes_upward():
    device, adb = make()
    device.scroll("down")
    assert adb.calls[-1] == [
        "shell",
        "input",
        "swipe",
        "50",
        "140",
        "50",
        "60",
        "300",
    ]


@pytest.mark.parametrize(
    "log, expected",
    [
        ("E AndroidRuntime: Process: com.a.b, PID: 12", True),
        ("F DEBUG: pid: 1, name: x  >>> com.a.b <<<", True),
        ("E AndroidRuntime: Process: com.a.bc, PID: 12", False),
        ("", False),
    ],
)
def test_crash_detection(log, expected):
    device, _ = make(logcat=log)
    assert device.crashed("com.a.b") is expected
