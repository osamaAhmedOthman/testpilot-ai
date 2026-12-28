from pathlib import Path

import testpilot_ai
from testpilot_ai.tap_check import parse_screen_xml

FIXTURES = Path(__file__).parent / "fixtures"


def test_package_imports():
    assert testpilot_ai.__name__ == "testpilot_ai"


def test_parse_screen_xml_reads_saved_fixture():
    xml = (FIXTURES / "settings.xml").read_text(encoding="utf-8")
    screen = parse_screen_xml(xml)

    assert screen["Network & internet"] == "[48,312][1032,432]"
    assert screen["Airplane mode"] == "[48,120][1032,240]"
    assert "Missing bounds" not in screen