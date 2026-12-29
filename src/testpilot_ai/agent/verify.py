"""Decide PASS or FAIL from the device, never from the model."""

from typing import Literal

from testpilot_ai.android.controller import AndroidController

Verdict = Literal["PASS", "FAIL", "INCONCLUSIVE"]
FailureCategory = Literal["app", "agent", "environment", "inconclusive"]


def check_note_saved(
    device: AndroidController,
    package: str,
    title: str,
    expect_saved: bool | None = True,
) -> tuple[Verdict, str, FailureCategory]:
    """Restart the app and verify whether the title is on the Notes list."""
    if device.crashed(package):
        return "FAIL", "the app crashed", "app"
    device.stop(package)
    device.launch(package)
    screen = device.wait_for(package=package, timeout=20)
    if device.crashed(package):
        return "FAIL", "the app crashed on restart", "app"
    app = [e for e in screen if e.package == package]
    if any(e.class_name.endswith("EditText") for e in app):
        return "INCONCLUSIVE", "restart did not open the notes list", "inconclusive"
    has_notes_toolbar = any(
        e.text == "Notes" and e.resource_id == "" for e in app
    )
    has_notes_recycler = any(
        e.resource_id.endswith(":id/recycler_view")
        and e.class_name.endswith("RecyclerView")
        for e in app
    )
    if not (has_notes_toolbar and has_notes_recycler):
        return "INCONCLUSIVE", "restart did not open the notes list", "inconclusive"
    if expect_saved is None:
        return (
            "INCONCLUSIVE",
            "goal condition cannot be verified from the Notes list",
            "inconclusive",
        )
    matches = sum(
        e.resource_id.endswith(":id/text_view_title") and e.text == title
        for e in app
    )
    if expect_saved and matches != 1:
        return "FAIL", (
            f"title found {matches} times on the notes list after restart, expected 1"
        ), "app"
    if not expect_saved and matches != 0:
        return "FAIL", (
            f"title found {matches} times on the notes list after restart, expected 0"
        ), "app"
    expected = 1 if expect_saved else 0
    return "PASS", f"notes list confirmed; title found {expected} times", "app"
