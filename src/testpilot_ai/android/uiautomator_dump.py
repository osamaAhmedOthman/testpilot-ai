"""Build a tiny UIAutomator test that dumps without waiting for UI idle."""

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path


class UiAutomatorDumpError(RuntimeError):
    """The direct UIAutomator hierarchy helper could not be built or run."""


_TEST_CLASS = "testpilot.androiddump.DumpWindowTest"
_DEVICE_JAR = "/data/local/tmp/testpilot-ui-dump.jar"
_BUILD_VERSION = "dex-v6"
_JAVA_SOURCE = """\
package testpilot.androiddump;

import android.os.Environment;
import com.android.uiautomator.testrunner.UiAutomatorTestCase;
import java.io.File;

public class DumpWindowTest extends UiAutomatorTestCase {
    public void testDumpWindowHierarchy() throws Exception {
        Thread.sleep(1000);
        String filename = "testpilot_dump_direct.xml";
        File directory = new File(Environment.getDataDirectory(), "local/tmp");
        if (!directory.isDirectory() && !directory.mkdirs()) {
            throw new IllegalStateException("could not create UI dump directory");
        }
        File dumpFile = new File(directory, filename);
        if (dumpFile.exists() && !dumpFile.delete()) {
            throw new IllegalStateException("could not remove previous UI dump");
        }
        getUiDevice().dumpWindowHierarchy(filename);
        System.out.println("UI_DUMP_PATH=" + dumpFile.getAbsolutePath());
    }
}
"""
_JUNIT_STUB = """\
package junit.framework;

public class TestCase {
    public TestCase() {}
    public TestCase(String name) {}
}
"""
_REPETITIVE_TEST_STUB = """\
package android.test;

import java.lang.annotation.ElementType;
import java.lang.annotation.Retention;
import java.lang.annotation.RetentionPolicy;
import java.lang.annotation.Target;

@Retention(RetentionPolicy.RUNTIME)
@Target(ElementType.METHOD)
public @interface RepetitiveTest {
    int numIterations();
}
"""


def _version_key(path: Path) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", path.name))


def _android_platform() -> tuple[Path, Path]:
    roots: list[Path] = []
    for variable in ("ANDROID_SDK_ROOT", "ANDROID_HOME"):
        value = os.environ.get(variable)
        if value:
            roots.append(Path(value))
    adb = shutil.which("adb")
    if adb:
        roots.append(Path(adb).resolve().parent.parent)

    platforms = [
        platform
        for root in roots
        for platform in (root / "platforms").glob("android-*")
        if (platform / "android.jar").is_file()
        and (platform / "uiautomator.jar").is_file()
    ]
    if not platforms:
        raise UiAutomatorDumpError(
            "could not find Android platform android.jar and uiautomator.jar"
        )
    platform = max(platforms, key=_version_key)
    return platform / "android.jar", platform / "uiautomator.jar"


def _java_tool(name: str) -> str:
    executable = shutil.which(name)
    if executable:
        return executable
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        suffix = ".exe" if os.name == "nt" else ""
        candidate = Path(java_home) / "bin" / f"{name}{suffix}"
        if candidate.is_file():
            return str(candidate)
    raise UiAutomatorDumpError(
        f"could not find {name}; install a JDK or add it to PATH"
    )


def _d8_jar(android_jar: Path) -> Path:
    sdk_root = android_jar.parents[2]
    candidates = [
        build_tools / "lib" / "d8.jar"
        for build_tools in (sdk_root / "build-tools").glob("*")
        if (build_tools / "lib" / "d8.jar").is_file()
    ]
    if not candidates:
        raise UiAutomatorDumpError("could not find Android SDK build-tools d8.jar")
    return max(candidates, key=_version_key)


def build_dump_test_jar() -> Path:
    android_jar, uiautomator_jar = _android_platform()
    source_hash = hashlib.sha256(
        (
            _BUILD_VERSION
            + _JAVA_SOURCE
            + str(android_jar)
            + str(uiautomator_jar)
        ).encode()
    ).hexdigest()[:16]
    jar_path = Path(tempfile.gettempdir()) / f"testpilot-ui-dump-{source_hash}.jar"
    if jar_path.is_file():
        return jar_path

    javac = _java_tool("javac")
    jar_tool = _java_tool("jar")
    java = _java_tool("java")
    d8_jar = _d8_jar(android_jar)
    with tempfile.TemporaryDirectory(prefix="testpilot-ui-dump-") as temporary:
        root = Path(temporary)
        source = root / "DumpWindowTest.java"
        junit_stub = root / "TestCase.java"
        repetitive_test_stub = root / "RepetitiveTest.java"
        classes = root / "classes"
        classes.mkdir()
        source.write_text(_JAVA_SOURCE, encoding="utf-8")
        junit_stub.write_text(_JUNIT_STUB, encoding="utf-8")
        repetitive_test_stub.write_text(_REPETITIVE_TEST_STUB, encoding="utf-8")
        classpath = os.pathsep.join((str(android_jar), str(uiautomator_jar)))
        compiled = subprocess.run(
            [
                javac,
                "-source",
                "8",
                "-target",
                "8",
                "-Xlint:-options",
                "-classpath",
                classpath,
                "-d",
                str(classes),
                str(junit_stub),
                str(repetitive_test_stub),
                str(source),
            ],
            capture_output=True,
            check=False,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        if compiled.returncode != 0:
            raise UiAutomatorDumpError(
                f"could not compile UI dump helper: {compiled.stderr.strip()}"
            )
        dex = root / "dex"
        dex.mkdir()
        dexed = subprocess.run(
            [
                java,
                "-cp",
                str(d8_jar),
                "com.android.tools.r8.D8",
                "--min-api",
                "21",
                "--lib",
                str(android_jar),
                "--lib",
                str(uiautomator_jar),
                "--classpath",
                str(classes),
                "--output",
                str(dex),
                str(classes / "testpilot" / "androiddump" / "DumpWindowTest.class"),
                str(classes / "android" / "test" / "RepetitiveTest.class"),
            ],
            capture_output=True,
            check=False,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        if dexed.returncode != 0:
            raise UiAutomatorDumpError(
                f"could not dex UI dump helper: "
                f"{(dexed.stdout + dexed.stderr).strip()}"
            )
        created = root / "dump-test.jar"
        packaged = subprocess.run(
            [
                jar_tool,
                "cf",
                str(created),
                "-C",
                str(dex),
                "classes.dex",
            ],
            capture_output=True,
            check=False,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        if packaged.returncode != 0:
            raise UiAutomatorDumpError(
                f"could not package UI dump helper: {packaged.stderr.strip()}"
            )
        shutil.copyfile(created, jar_path)
    return jar_path


def dump_without_idle_wait(adb: Callable[..., str]) -> str:
    """Return a fresh XML hierarchy using UiDevice's direct dump method."""
    adb("push", str(build_dump_test_jar()), _DEVICE_JAR)
    output = adb(
        "shell",
        "uiautomator",
        "runtest",
        _DEVICE_JAR,
        "-c",
        _TEST_CLASS,
    )
    if (
        "OK (1 test)" not in output
        or "Test run aborted" in output
    ):
        raise UiAutomatorDumpError(
            f"instrumented UI dump did not pass:\n{output.strip()}"
        )
    path_match = re.search(
        r"^UI_DUMP_PATH=(/data/local/tmp/(?:local/tmp/)?"
        r"testpilot_dump_direct\.xml)$",
        output,
        re.MULTILINE,
    )
    if path_match is None:
        raise UiAutomatorDumpError(
            f"instrumented UI dump returned an invalid output path: {output.strip()}"
        )
    xml = adb("exec-out", "cat", path_match.group(1))
    if "<hierarchy" not in xml:
        raise UiAutomatorDumpError(
            "instrumented UI dump returned no hierarchy XML; "
            f"runner output: {output.strip()}"
        )
    return xml
