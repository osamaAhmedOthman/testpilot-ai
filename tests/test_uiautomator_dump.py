from pathlib import Path

import pytest

from testpilot_ai.android import uiautomator_dump
from testpilot_ai.android.uiautomator_dump import (
    UiAutomatorDumpError,
    dump_without_idle_wait,
)


def test_direct_dump_reads_only_reported_fresh_xml(monkeypatch, tmp_path):
    helper_jar = tmp_path / "helper.jar"
    output_path = "/data/local/tmp/testpilot_dump_direct.xml"
    runner_output = (
        "OK (1 test)\n"
        f"UI_DUMP_PATH={output_path}\n"
        "INSTRUMENTATION_STATUS_CODE: -1\n"
    )
    xml = '<hierarchy><node text="Shopping List" /></hierarchy>'
    calls = []
    monkeypatch.setattr(
        uiautomator_dump, "build_dump_test_jar", lambda: helper_jar
    )

    def adb(*args):
        calls.append(args)
        if args[:3] == ("shell", "uiautomator", "runtest"):
            return runner_output
        if args[:2] == ("exec-out", "cat"):
            assert args[2] == output_path
            return xml
        return ""

    assert dump_without_idle_wait(adb) == xml
    assert any(call[0] == "exec-out" for call in calls)


def test_direct_dump_rejects_aborted_runner_even_with_ok_summary(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(
        uiautomator_dump, "build_dump_test_jar", lambda: Path("helper.jar")
    )
    calls = []

    def adb(*args):
        calls.append(args)
        if args[:3] == ("shell", "uiautomator", "runtest"):
            return "Test run aborted\nOK (1 test)\n"
        return ""

    with pytest.raises(UiAutomatorDumpError, match="did not pass"):
        dump_without_idle_wait(adb)

    assert not any(call[0] == "exec-out" for call in calls)


def test_direct_dump_rejects_unexpected_output_path(monkeypatch, tmp_path):
    monkeypatch.setattr(
        uiautomator_dump, "build_dump_test_jar", lambda: tmp_path / "helper.jar"
    )
    calls = []

    def adb(*args):
        calls.append(args)
        if args[:3] == ("shell", "uiautomator", "runtest"):
            return (
                "OK (1 test)\n"
                "UI_DUMP_PATH=/data/local/tmp/../other.xml\n"
            )
        return ""

    with pytest.raises(UiAutomatorDumpError, match="invalid output path"):
        dump_without_idle_wait(adb)

    assert not any(call[0] == "exec-out" for call in calls)
