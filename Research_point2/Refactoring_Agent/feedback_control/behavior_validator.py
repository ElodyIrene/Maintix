"""Behavior gate: compile + existing tests, environment vs candidate classification."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from . import build_detector
from . import jdk_selector
from .command_runner import CommandRunner
from .schemas import BehaviorResult, CommandResult, Diagnostics

# markers suggesting environment/dependency issues rather than candidate code errors
_ENV_MARKERS = (
    "Could not resolve dependencies",
    "Could not transfer artifact",
    "Could not download",
    "Connection refused",
    "Connection timed out",
    "Failed to resolve",
    "Unsupported class file major version",
    "invalid target release",
    "No such file or directory",
    "command not found",
)


def _is_env_failure(result: CommandResult) -> bool:
    text = (result.stderr or "") + (result.stdout or "")
    return any(m.lower() in text.lower() for m in _ENV_MARKERS)


_NO_TEST_MARKERS = (
    "no tests were executed",
    "no tests to run",
    "no tests found",
    "no tests have been executed",
)


def _is_no_tests(result: CommandResult) -> bool:
    text = (result.stderr or "") + (result.stdout or "")
    return any(m in text.lower() for m in _NO_TEST_MARKERS)


def _summarize(result: CommandResult, limit: int = 20) -> List[str]:
    lines: List[str] = []
    for line in (result.stderr + "\n" + result.stdout).splitlines():
        s = line.strip()
        if not s:
            continue
        if "error:" in s.lower() or "failed" in s.lower() or "FAIL" in s:
            lines.append(s[:200])
        if len(lines) >= limit:
            break
    return lines


def run_behavior(
    candidate_root: Path,
    build_config: Optional[Dict[str, Any]],
    config: Dict[str, Any],
    command_runner: Optional[CommandRunner] = None,
    diag: Optional[Diagnostics] = None,
) -> BehaviorResult:
    runner = command_runner or CommandRunner()
    bcfg = config["behavior"]

    # auto-select a JDK matching the project's source/target (if detectable)
    jdk_cfg = config.get("jdk", {}) or {}
    jdk_env = jdk_selector.java_home_env(candidate_root, jdk_cfg.get("scan_dirs") or None)

    system = None
    compile_argv: List[str] = []
    test_argv: List[str] = []
    if build_config:
        system = build_config.get("build_system")
        compile_argv = (build_config.get("compile") or {}).get("argv", [])
        test_argv = (build_config.get("test") or {}).get("argv", [])
    else:
        system = build_detector.detect_build_system(candidate_root)
        if system:
            cmds = build_detector.default_compile_test_argv(system, candidate_root)
            compile_argv, test_argv = cmds["compile"], cmds["test"]

    if not system or not compile_argv:
        if diag:
            diag.error("BUILD_SYSTEM_UNKNOWN", "无法识别构建系统")
        return BehaviorResult(status="blocked_environment", confidence="reduced")

    # compile
    compile_result = runner.run(compile_argv, candidate_root, float(bcfg["compile_timeout_seconds"]), env=jdk_env)
    compile_ok = compile_result.returncode == 0

    if compile_result.returncode == -2:
        if diag:
            diag.error("BUILD_TOOL_MISSING", "构建工具不存在")
        return BehaviorResult(status="blocked_environment", compile={"argv": compile_argv, "returncode": -2})

    if compile_result.timed_out:
        if diag:
            diag.error("BUILD_TIMEOUT", "编译超时")
        return BehaviorResult(status="blocked_environment", compile={"argv": compile_argv, "timed_out": True})

    if not compile_ok:
        if _is_env_failure(compile_result):
            if diag:
                diag.error("DEPENDENCY_RESOLUTION_FAILED", "依赖解析失败（环境问题）")
            return BehaviorResult(status="blocked_environment", compile={"argv": compile_argv, "returncode": compile_result.returncode})
        if diag:
            diag.error("COMPILE_FAILED", "候选编译失败")
        return BehaviorResult(
            status="failed_candidate",
            compile={"argv": compile_argv, "returncode": compile_result.returncode},
            summaries=_summarize(compile_result),
            confidence="full",
        )

    # compile passed; run tests if configured + present
    if not bcfg.get("run_existing_tests", True) or not test_argv:
        if diag:
            diag.warn("COMPILE_ONLY", "仅编译，未运行测试")
        return BehaviorResult(status="compile_only", compile={"argv": compile_argv, "returncode": 0}, confidence="reduced")

    test_result = runner.run(test_argv, candidate_root, float(bcfg["test_timeout_seconds"]), env=jdk_env)
    if test_result.timed_out:
        if diag:
            diag.error("TEST_TIMEOUT", "测试超时")
        return BehaviorResult(status="blocked_environment", compile={"argv": compile_argv, "returncode": 0}, tests={"timed_out": True})

    if test_result.returncode != 0:
        if _is_no_tests(test_result):
            # project has no test cases (e.g. tests were removed); compile passed
            if diag:
                diag.warn("NO_TESTS", "项目无测试用例，仅编译（compile_only）")
            return BehaviorResult(
                status="compile_only",
                compile={"argv": compile_argv, "returncode": 0},
                tests={"argv": test_argv, "returncode": test_result.returncode},
                confidence="reduced",
            )
        if diag:
            diag.error("TEST_FAILED", "候选测试失败")
        return BehaviorResult(
            status="failed_candidate",
            compile={"argv": compile_argv, "returncode": 0},
            tests={"argv": test_argv, "returncode": test_result.returncode},
            summaries=_summarize(test_result),
            confidence="full",
        )

    return BehaviorResult(status="passed", compile={"argv": compile_argv, "returncode": 0},
                          tests={"argv": test_argv, "returncode": 0}, confidence="full")
