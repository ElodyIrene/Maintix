from pathlib import Path
import lizard


def Avg_CCN(repo_path: str) -> float:
    repo = Path(repo_path)
    if not repo.exists():
        raise FileNotFoundError(f"repo_path not found: {repo_path}")

    total_ccn = 0
    total_functions = 0

    for java_file in repo.rglob("*.java"):
        # 跳过常见的构建输出目录
        parts = set(p.lower() for p in java_file.parts)
        if any(x in parts for x in ("target", "build", "out", ".gradle", ".idea")):
            continue

        try:
            result = lizard.analyze_file(str(java_file))
        except Exception:
            # 个别文件解析失败时跳过
            continue

        for func in result.function_list:
            # func.cyclomatic_complexity
            total_ccn += func.cyclomatic_complexity
            total_functions += 1

    return (total_ccn / total_functions) if total_functions else 0.0