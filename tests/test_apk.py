from pathlib import Path
from types import SimpleNamespace

import pytest

from testpilot_ai.android import apk
from testpilot_ai.android.apk import ApkMetadataError, package_name_from_apk


def test_package_name_from_apk_uses_aapt2_argument_list(tmp_path, monkeypatch):
    apk_path = tmp_path / "shopping.apk"
    apk_path.write_bytes(b"apk")
    calls = []
    monkeypatch.setattr(apk, "_find_aapt2", lambda: Path("aapt2.exe"))
    monkeypatch.setattr(
        apk.subprocess,
        "run",
        lambda args, **kwargs: (
            calls.append((args, kwargs))
            or SimpleNamespace(returncode=0, stdout="com.example.shopping\n", stderr="")
        ),
    )

    assert package_name_from_apk(apk_path) == "com.example.shopping"
    assert calls[0][0] == [
        "aapt2.exe",
        "dump",
        "packagename",
        str(apk_path.resolve()),
    ]
    assert "shell" not in calls[0][1]


def test_package_name_from_apk_rejects_unrecognized_output(tmp_path, monkeypatch):
    apk_path = tmp_path / "shopping.apk"
    apk_path.write_bytes(b"apk")
    monkeypatch.setattr(apk, "_find_aapt2", lambda: Path("aapt2.exe"))
    monkeypatch.setattr(
        apk.subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(
            returncode=0, stdout="not a package", stderr=""
        ),
    )

    with pytest.raises(ApkMetadataError, match="invalid package"):
        package_name_from_apk(apk_path)
