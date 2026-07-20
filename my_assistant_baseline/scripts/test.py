from __future__ import annotations
from pathlib import Path
from typing import Iterable, Optional

DEFAULT_IGNORE_DIRS = {
    ".git", ".hg", ".svn",
    "__pycache__", ".mypy_cache", ".pytest_cache",
    ".venv", "venv", "env",
    "node_modules", ".idea", ".vscode",
    "dist", "build", ".ruff_cache",
}

DEFAULT_KEEP_FILES = {
    "pyproject.toml", "poetry.lock", "requirements.txt",
    "setup.cfg", "setup.py",
    "README.md", "README.rst",
}

def build_python_structure(
    root: str | Path,
    *,
    max_depth: Optional[int] = None,   # None = unlimited
    only_packages: bool = False,       # True: 只显示包含 __init__.py 的目录(更“包”)
    keep_extra_files: Iterable[str] = DEFAULT_KEEP_FILES,
    ignore_dirs: Iterable[str] = DEFAULT_IGNORE_DIRS,
) -> str:
    root = Path(root).resolve()
    if not root.exists():
        raise FileNotFoundError(f"Root not found: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Root is not a directory: {root}")

    ignore_dirs = set(ignore_dirs)
    keep_extra_files = set(keep_extra_files)

    lines: list[str] = [str(root)]

    def is_package_dir(d: Path) -> bool:
        return (d / "__init__.py").is_file()

    def eligible_dir(d: Path) -> bool:
        if d.name in ignore_dirs:
            return False
        if only_packages and not is_package_dir(d):
            return False
        return True

    def eligible_file(f: Path) -> bool:
        if f.suffix == ".py":
            return True
        if f.name in keep_extra_files:
            return True
        return False

    def walk(dir_path: Path, depth: int) -> None:
        if max_depth is not None and depth > max_depth:
            return

        # 先收集当前层的“可显示”子项（目录 or 文件）
        entries = sorted(dir_path.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))

        show: list[Path] = []
        for p in entries:
            if p.is_dir():
                if eligible_dir(p):
                    # 目录是否值得展示：自身 eligible + (含 py/包/子目录)
                    # 为了避免空目录噪声，这里做一层浅判断
                    has_interest = any(
                        (c.is_file() and eligible_file(c)) or
                        (c.is_dir() and c.name not in ignore_dirs)
                        for c in p.iterdir()
                    )
                    if has_interest:
                        show.append(p)
            else:
                if eligible_file(p):
                    show.append(p)

        for i, p in enumerate(show):
            last = (i == len(show) - 1)
            branch = "└── " if last else "├── "
            lines.append("  " * depth + branch + p.name)
            if p.is_dir():
                walk(p, depth + 1)

    walk(root, 1)
    return "\n".join(lines)

if __name__ == "__main__":
    # 示例 1：显示“Python结构 + 常见项目文件”
    print(build_python_structure(".", max_depth=8, only_packages=False))

    # 示例 2：只显示真正的 Python packages（目录必须含 __init__.py）
    # print(build_python_structure(".", max_depth=10, only_packages=True))
