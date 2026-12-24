"""Select a JDK for the behavior gate's build step (project source/target → JAVA_HOME).

The behavior gate runs ``mvn``/``gradle`` in a subprocess that inherits the
current ``JAVA_HOME``. When the project targets an older Java (e.g. JUnit 4's
``source/target 1.5``), a modern JDK refuses to compile it; this module detects
the project's required source/target, finds an installed JDK that supports it,
and returns the ``JAVA_HOME`` to inject into the build subprocess.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

_DEFAULT_SCAN_DIRS = {
    "win32": [
        "C:/Program Files/Java",
        "C:/Program Files/Eclipse Adoptium",
        "C:/Program Files/Zulu",
        "C:/Program Files/Amazon Corretto",
        "C:/Program Files/Microsoft",
        "C:/Program Files/BellSoft",
    ],
    "darwin": [
        "/Library/Java/JavaVirtualMachines",
        "/System/Library/Java/JavaVirtualMachines",
    ],
    "linux": ["/usr/lib/jvm", "/opt/java", "/usr/java"],
}


def default_scan_dirs() -> List[str]:
    return list(_DEFAULT_SCAN_DIRS.get(sys.platform, _DEFAULT_SCAN_DIRS["linux"]))


def _major_from_name(name: str) -> Optional[int]:
    # jdk1.8.0_341 -> 8 ; jdk-11 / jdk-17.0.9 / jdk-21 -> 11 / 17 / 21
    m = re.search(r"1\.(\d+)", name)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d+)", name)
    if m:
        return int(m.group(1))
    return None


def _is_jdk(d: Path) -> bool:
    return (d / "bin" / "javac.exe").exists() or (d / "bin" / "javac").exists()


def detect_installed_jdks(scan_dirs: Optional[List[str]] = None) -> Dict[int, Path]:
    """Return {major_version: jdk_path} for JDKs found under the scan directories."""
    dirs = [Path(d) for d in (scan_dirs or default_scan_dirs())]
    found: Dict[int, Path] = {}
    for base in dirs:
        if not base.is_dir():
            continue
        try:
            for child in sorted(base.iterdir()):
                if child.is_dir() and _is_jdk(child):
                    major = _major_from_name(child.name)
                    if major and major not in found:
                        found[major] = child
        except OSError:
            continue
    return found


def _normalize_version(value: str) -> Optional[int]:
    value = value.strip()
    if not value or value.startswith("${"):
        return None
    m = re.search(r"1\.(\d+)", value)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d+)", value)
    if m:
        return int(m.group(1))
    return None


def _from_pom(pom: Path) -> Optional[int]:
    text = pom.read_text(encoding="utf-8", errors="replace")
    # priority: release > jdkVersion > maven.compiler.source/target > bare <source>
    for pat in (
        r"<maven\.compiler\.release>\s*([^<]+)</",
        r"<release>\s*([^<]+)</",
        r"<jdkVersion>\s*([^<]+)</",
        r"<maven\.compiler\.source>\s*([^<]+)</",
        r"<maven\.compiler\.target>\s*([^<]+)</",
        r"<source>\s*([^<]+)</",
    ):
        m = re.search(pat, text)
        if m:
            v = _normalize_version(m.group(1))
            if v is not None:
                return v
    return None


def _from_gradle(gradle: Path) -> Optional[int]:
    text = gradle.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"sourceCompatibility\s*=\s*['\"]?([^'\"\n]+)['\"]?", text)
    if not m:
        return None
    value = m.group(1).strip()
    # JavaVersion.VERSION_1_8 / VERSION_11
    mv = re.search(r"VERSION_(\d+)(?:_(\d+))?", value)
    if mv:
        major = int(mv.group(1))
        return int(mv.group(2)) if (major == 1 and mv.group(2)) else major
    return _normalize_version(value)


def detect_required_java(root: Path) -> Optional[int]:
    """Return the project's required Java major version, or None if unknown."""
    pom = root / "pom.xml"
    if pom.is_file():
        v = _from_pom(pom)
        if v is not None:
            return v
    for name in ("build.gradle", "build.gradle.kts"):
        g = root / name
        if g.is_file():
            v = _from_gradle(g)
            if v is not None:
                return v
    return None


def select_jdk(required: int, installed: Dict[int, Path]) -> Optional[Path]:
    """Pick the smallest installed JDK whose major >= max(required, 8)."""
    if not installed:
        return None
    need = max(required, 8)  # source/target < 8 is only supported by JDK 8
    for major in sorted(installed):
        if major >= need:
            return installed[major]
    return None


def java_home_env(
    root: Path,
    scan_dirs: Optional[List[str]] = None,
    installed: Optional[Dict[int, Path]] = None,
) -> Optional[Dict[str, str]]:
    """Return {'JAVA_HOME': path} to inject for this project, or None to keep default."""
    required = detect_required_java(root)
    if required is None:
        return None
    jdks = installed if installed is not None else detect_installed_jdks(scan_dirs)
    jdk = select_jdk(required, jdks)
    if jdk is None:
        return None
    return {"JAVA_HOME": str(jdk)}
