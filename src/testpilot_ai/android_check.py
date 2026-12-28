"""Live check on the emulator, using the Settings app. No LLM.

Usage: uv run python -m testpilot_ai.android_check
"""

from testpilot_ai.android.controller import AndroidController

SETTINGS = "com.android.settings"
EDIT_TEXT = "android.widget.EditText"


def texts(screen) -> set[str]:
    return {element.text for element in screen if element.text}


def main() -> None:
    device = AndroidController()
    device.clear_crashes()

    device.stop(SETTINGS)
    device.launch(SETTINGS)
    before = texts(device.wait_for(text="Search settings"))
    print("PASS launch, dump, wait")

    device.scroll("down")
    if texts(device.dump_screen()) == before:
        raise SystemExit("FAIL scroll: the screen did not change")
    print("PASS scroll")

    device.scroll("up")
    device.wait_for(text="Search settings")
    device.tap(text="Search settings")
    device.wait_for(class_name=EDIT_TEXT)
    print("PASS tap")

    device.type_text("wifi")
    device.wait_for(class_name=EDIT_TEXT, text="wifi")
    print("PASS type")

    if device.crashed(SETTINGS):
        raise SystemExit("FAIL: Settings crashed")
    print("PASS no crash recorded")
    device.back()


if __name__ == "__main__":
    main()
