"""Detect Maven/Gradle build system (system tool first, project wrapper as fallback)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Optional


def detect_build_system(root: Path) -> Optional[str]:
    if (root / "mvnw").exists() or (root / "mvnw.cmd").exists():
        return "maven"
    if (root / "gradlew").exists() or (root / "gradlew.bat").exists():
        return "gradle"
    if (root / "pom.xml").exists():
        return "maven"
    if (root / "build.gradle").exists() or (root / "build.gradle.kts").exists():
        return "gradle"
    return None


def default_compile_test_argv(build_system: str, root: Optional[Path] = None) -> dict:
    root = root or Path(".")
    if build_system == "maven":
        # Prefer the system Maven: it is a modern version that respects the
        # injected JAVA_HOME (needed for JDK auto-selection). The project's
        # mvnw wrapper is only a fallback — its pinned Maven (e.g. 3.1.1) may
        # be too old to build under a switched JDK or fail to download.
        mvn = shutil.which("mvn")
        if mvn:
            wrapper = [mvn]
        elif (root / "mvnw.cmd").exists():
            wrapper = ["cmd", "/c", str((root / "mvnw.cmd").resolve())]
        elif (root / "mvnw").exists():
            wrapper = [str((root / "mvnw").resolve())]
        else:
            wrapper = ["mvn"]
        return {
            "compile": wrapper + ["-q", "-DskipTests", "compile"],
            "test": wrapper + ["-q", "test"],
        }
    if build_system == "gradle":
        gradle = shutil.which("gradle")
        if gradle:
            wrapper = [gradle]
        elif (root / "gradlew.bat").exists():
            wrapper = ["cmd", "/c", str((root / "gradlew.bat").resolve())]
        elif (root / "gradlew").exists():
            wrapper = [str((root / "gradlew").resolve())]
        else:
            wrapper = ["gradle"]
        return {
            "compile": wrapper + ["classes", "--no-daemon"],
            "test": wrapper + ["test", "--no-daemon"],
        }
    return {}
