from unittest.mock import Mock

import pytest

from testpilot_ai.agent.verify import check_text_evidence
from testpilot_ai.android.controller import AndroidController
from testpilot_ai.android.screen import UIElement

PACKAGE = "com.example.shopping"
EXPECTED = "Pilot7731"


def element(class_name: str) -> UIElement:
    return UIElement(
        index=0,
        text=EXPECTED,
        resource_id="",
        class_name=class_name,
        package=PACKAGE,
        content_desc="",
        bounds=(0, 0, 100, 100),
        clickable=False,
        enabled=True,
        focused=class_name.endswith("EditText"),
        scrollable=False,
    )


@pytest.mark.parametrize(
    ("class_name", "expect_present", "expected_verdict"),
    [
        ("android.widget.EditText", True, "FAIL"),
        ("android.widget.TextView", True, "PASS"),
        ("android.widget.EditText", False, "PASS"),
    ],
)
def test_editable_text_is_not_evidence_of_saved_content(
    class_name, expect_present, expected_verdict
):
    device = Mock(spec=AndroidController)
    device.crashed.return_value = False
    device.wait_for.return_value = [element(class_name)]

    verdict, _, _ = check_text_evidence(
        device, PACKAGE, EXPECTED, expect_present
    )

    assert verdict == expected_verdict
