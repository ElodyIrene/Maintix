"""Detect Maven/Gradle build system (wrapper first, then config files)."""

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
        if (root / "mvnw.cmd").exists():
            wrapper = ["cmd", "/c", "mvnw.cmd"]
        elif (root / "mvnw").exists():
            wrapper = ["./mvnw"]
        else:
            mvn = shutil.which("mvn")
            wrapper = [mvn] if mvn else ["mvn"]
        return {
            "compile": wrapper + ["-q", "-DskipTests", "compile"],
            "test": wrapper + ["-q", "test"],
        }
    if build_system == "gradle":
        if (root / "gradlew.bat").exists():
            wrapper = ["cmd", "/c", "gradlew.bat"]
        elif (root / "gradlew").exists():
            wrapper = ["./gradlew"]
        else:
            gradle = shutil.which("gradle")
            wrapper = [gradle] if gradle else ["gradle"]
        return {
            "compile": wrapper + ["classes", "--no-daemon"],
            "test": wrapper + ["test", "--no-daemon"],
        }
    return {}
