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


def check_text_evidence(
    device: AndroidController,
    package: str,
    expected_text: str,
    expect_present: bool = True,
) -> tuple[Verdict, str, FailureCategory]:
    """Verify exact text outside editable fields on the relaunched app screen."""
    if device.crashed(package):
        return "FAIL", "the app crashed", "app"
    device.stop(package)
    device.launch(package)
    screen = device.wait_for(package=package, timeout=20)
    if device.crashed(package):
        return "FAIL", "the app crashed on restart", "app"

    app = [element for element in screen if element.package == package]
    if not app:
        return "INCONCLUSIVE", "no target-app UI was observed", "inconclusive"
    # A draft in an input field does not prove that the app saved it.
    visible_text = {
        value
        for element in app
        if not element.class_name.endswith("EditText")
        for value in (element.text, element.content_desc)
        if value
    }
    found = expected_text in visible_text
    if found != expect_present:
        observed = "present" if found else "absent"
        expected = "present" if expect_present else "absent"
        return (
            "FAIL",
            f"expected exact text {expected_text!r} to be {expected}; it was {observed}",
            "app",
        )
    state = "present" if expect_present else "absent"
    return (
        "PASS",
        f"target app screen confirmed; exact text {expected_text!r} is {state}",
        "app",
    )
