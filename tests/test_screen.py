from pathlib import Path

import pytest

from testpilot_ai.android.screen import (
    ScreenParseError,
    TargetError,
    find,
    find_one,
    parse_screen,
)

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str):
    return parse_screen((FIXTURES / name).read_bytes())


def node(text: str, bounds: str = "[0,0][10,20]") -> str:
    return f'<node text="{text}" bounds="{bounds}" enabled="true" />'


def test_real_main_screen_keeps_every_node():
    screen = load("settings_main.xml")
    assert len(screen) == 65
    assert sum(1 for element in screen if not element.text) == 49
    assert find_one(screen, text="Network & internet")


def test_real_search_screen_has_input_field():
    assert find(load("settings_search.xml"), class_name="android.widget.EditText")


def test_duplicates_are_kept_and_not_guessed():
    screen = parse_screen(f"<hierarchy>{node('OK')}{node('OK')}</hierarchy>")
    assert len(find(screen, text="OK")) == 2
    with pytest.raises(TargetError):
        find_one(screen, text="OK")


def test_center():
    screen = parse_screen(f"<hierarchy>{node('a')}</hierarchy>")
    assert screen[0].center == (5, 10)


@pytest.mark.parametrize(
    "xml",
    ["", "<hierarchy>", "<other />", f"<hierarchy>{node('a', 'bad')}</hierarchy>"],
)
def test_bad_input_raises(xml):
    with pytest.raises(ScreenParseError):
        parse_screen(xml)


def test_unknown_criterion_raises():
    with pytest.raises(ValueError):
        find([], txt="typo")
