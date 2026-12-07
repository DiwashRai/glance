"""An advisory report on the package. It has no thresholds and never fails.

The numbers point at code worth a second look; they are not scores to lower. `health.py main`
also shows what changed since `main`.
"""

import ast
import io
import json
import re
import subprocess
import sys
import tempfile
import tokenize
from collections import Counter
from pathlib import Path

from layout import PACKAGE, ROOT, SRC, Source, project_imports, read_sources

TOP = 5
COHESION_MIN_LINES = 40
TARGET = SRC.relative_to(ROOT).as_posix()
# The files that hold the checks.
CHECKS = (
    "pyproject.toml",
    "justfile",
    ".pre-commit-config.yaml",
    "scripts/layout.py",
    "scripts/health.py",
)
# A comment that switches a check off, like "type: ignore".
SUPPRESSION = re.compile(r"#\s*(noqa|type:\s*ignore|pyright:\s*ignore|fmt:\s*(skip|off))")
MEASURES = ("lines", "suppressions", "try", "isinstance", "is None")

type Complexity = dict[tuple[str, str], tuple[int, int]]  # (file, function): (score, line)


def code_lines(text: str) -> int:
    return sum(1 for line in text.splitlines() if line.strip())


def read(source: Source) -> str:
    return source.path.read_text(encoding="utf-8")


def longest_files(sources: list[Source]) -> list[str]:
    sizes = {s.file: code_lines(read(s)) for s in sources}
    ranked = sorted(sizes.items(), key=lambda item: item[1], reverse=True)[:TOP]
    return [f"- {file}: {size} lines" for file, size in ranked]


def shown(path: str, root: Path) -> str:
    """A path from complexipy, relative to `root` when it lies inside it."""
    resolved = (root / path.removeprefix("//?/").removeprefix("\\\\?\\")).resolve()
    base = root.resolve()
    return resolved.relative_to(base).as_posix() if resolved.is_relative_to(base) else path


def complexity_rows(root: Path) -> Complexity:
    """Every function under `root`; empty when complexipy can't be read."""
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / "complexipy.json"
        flags = ["--isolated", "--no-ignore", "--ignore-complexity", "--quiet"]
        flags += ["--output-format", "json", "--output", str(output), "--cache-dir", tmp]
        try:
            subprocess.run(
                ["complexipy", TARGET, *flags], cwd=root, capture_output=True, check=False
            )
            rows = json.loads(output.read_text(encoding="utf-8"))
            return {
                (shown(row["path"], root), row["function_name"]): (
                    row["complexity"],
                    row["line_start"],
                )
                for row in rows
            }
        except (OSError, ValueError, KeyError, TypeError):
            return {}


def complexity(rows: Complexity) -> list[str]:
    if not rows:
        return ["- unavailable: could not read complexipy's output"]
    ranked = sorted(rows.items(), key=lambda item: item[1][0], reverse=True)[:TOP]
    return [f"- {file}:{line} {name}: {score}" for (file, name), (score, line) in ranked]


def project_names(source: Source) -> set[str]:
    """Names this module imports from the project, as written in the module."""
    names: set[str] = set()
    for node in ast.walk(source.tree):
        if isinstance(node, ast.ImportFrom) and (
            node.level or (node.module or "").startswith(PACKAGE)
        ):
            names |= {alias.asname or alias.name for alias in node.names}
        elif isinstance(node, ast.Import):
            names |= {
                alias.asname or alias.name.split(".")[0]
                for alias in node.names
                if alias.name.split(".")[0] == PACKAGE
            }
    return names


def module_level_names(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Assign):
            names |= {
                t.id for target in node.targets for t in ast.walk(target) if isinstance(t, ast.Name)
            }
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, ast.TypeAlias):
            names.add(node.name.id)
    return names


def references(node: ast.AST, project: set[str]) -> set[str]:
    """Names a definition uses; `module.Type` counts as one name when `module` is imported."""
    found: set[str] = set()
    qualified: set[int] = set()
    for child in ast.walk(node):
        match child:
            case ast.Attribute(value=ast.Name(id=base) as value, attr=attr) if base in project:
                found.add(f"{base}.{attr}")
                qualified.add(id(value))
            case ast.Name(id=name) if id(child) not in qualified:
                found.add(name)
            case _:
                pass
    return found


def groups(source: Source) -> list[list[str]]:
    """Connected groups of two or more top-level definitions."""
    members = [
        n
        for n in source.tree.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    names = [m.name for m in members]
    project = project_names(source)
    shared = module_level_names(source.tree) | project
    refs = [references(m, project) for m in members]
    parent = list(range(len(members)))

    def root(i: int) -> int:
        while parent[i] != i:
            i = parent[i]
        return i

    for i in range(len(members)):
        for j in range(i + 1, len(members)):
            linked = names[j] in refs[i] or names[i] in refs[j]
            common = {r for r in refs[i] & refs[j] if r.split(".")[0] in shared}
            if linked or common:
                parent[root(i)] = root(j)
    by_root: dict[int, list[str]] = {}
    for i, name in enumerate(names):
        by_root.setdefault(root(i), []).append(name)
    return [g for g in by_root.values() if len(g) >= 2]


def cohesion(sources: list[Source]) -> list[str]:
    lines: list[str] = []
    for source in sources:
        if source.path.name == "__init__.py" or len(read(source).splitlines()) < COHESION_MIN_LINES:
            continue
        found = groups(source)
        if len(found) >= 2:
            lines.append(f"- {source.file}: {len(found)} unrelated groups")
            lines += [f"  - {', '.join(group)}" for group in found]
    if not lines:
        return ["- no module splits into unrelated groups"]
    hint = (
        "The groups in each module below share no names with each other, so the module may "
        "hold more than one thing. This is a hint: look, and split only if it reads better."
    )
    return [hint, "", *lines]


def fan_out(sources: list[Source], modules: set[str]) -> list[str]:
    counts = {
        s.file: len({name for _, name in project_imports(s, modules)} - {s.module}) for s in sources
    }
    ranked = sorted(counts.items(), key=lambda item: item[1], reverse=True)[:TOP]
    return [f"- {file}: {count} project modules" for file, count in ranked if count]


def comment_strings(text: str) -> list[tuple[int, str]]:
    tokens = tokenize.generate_tokens(io.StringIO(text).readline)
    return [(t.start[0], t.string) for t in tokens if t.type == tokenize.COMMENT]


def comments(sources: list[Source]) -> list[str]:
    counts = Counter({s.file: len({line for line, _ in comment_strings(read(s))}) for s in sources})
    top = [f"- {file}: {count}" for file, count in counts.most_common(3) if count]
    return [f"- total: {counts.total()}", *top]


def is_none_test(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Compare)
        and any(isinstance(op, (ast.Is, ast.IsNot)) for op in node.ops)
        and any(isinstance(c, ast.Constant) and c.value is None for c in node.comparators)
    )


def measures(text: str) -> Counter[str]:
    """Size, switched-off checks and defensive code."""
    nodes = list(ast.walk(ast.parse(text)))
    calls = [n.func.id for n in nodes if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    return Counter(
        {
            "lines": code_lines(text),
            "suppressions": sum(1 for _, c in comment_strings(text) if SUPPRESSION.search(c)),
            "try": sum(1 for n in nodes if isinstance(n, ast.Try)),
            "isinstance": calls.count("isinstance"),
            "is None": sum(1 for n in nodes if is_none_test(n)),
        }
    )


def git(*args: str) -> str:
    """A git command's output; empty when it fails."""
    done = subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False
    )
    return done.stdout if done.returncode == 0 else ""


def moved(file: str, before: Counter[str], after: Counter[str]) -> list[str]:
    parts = [f"{m} {before[m]} -> {after[m]}" for m in MEASURES if before[m] != after[m]]
    return [f"- {file}: {', '.join(parts)}"] if parts else []


def rises(old: Complexity, new: Complexity, files: list[str]) -> list[str]:
    """Functions in `files` that got more complex, largest rise first."""
    risen = [
        (score - old.get(key, (0, 0))[0], key, score, line)
        for key, (score, line) in new.items()
        if key[0] in files and score > old.get(key, (0, 0))[0]
    ]
    return [
        f"- {file}:{line} {name}: complexity {score - rise} -> {score}"
        for rise, (file, name), score, line in sorted(risen, reverse=True)[:TOP]
    ]


def changes(base: str, now: Complexity) -> list[str]:
    """What the working tree changed since `base`."""
    if not git("rev-parse", "--verify", "--quiet", f"{base}^{{commit}}"):
        return [f"- unavailable: {base} is not a commit git knows"]
    tracked = git("diff", "--name-only", "--relative", base, "--").splitlines()
    changed = sorted({*tracked, *git("ls-files", "--others", "--exclude-standard").splitlines()})
    files = [f for f in changed if f.startswith(f"{TARGET}/") and f.endswith(".py")]
    checks = [f for f in changed if f in CHECKS]
    note = f"- the checks themselves changed, so read their diff: {', '.join(checks)}"
    lines = [note] if checks else []
    with tempfile.TemporaryDirectory() as tmp:
        for file in files:
            before = git("show", f"{base}:./{file}")
            current = ROOT / file
            after = current.read_text(encoding="utf-8") if current.is_file() else ""
            lines += moved(file, measures(before), measures(after))
            (Path(tmp) / file).parent.mkdir(parents=True, exist_ok=True)
            (Path(tmp) / file).write_text(before, encoding="utf-8")
        lines += rises(complexity_rows(Path(tmp)) if files else {}, now, files)
    return lines


def main() -> int:
    try:
        report(sys.argv[1] if len(sys.argv) > 1 else "")
    except (OSError, SyntaxError, ValueError) as error:
        print(f"health: the report stopped early ({type(error).__name__}: {error})")
    return 0


def report(base: str) -> None:
    sources = read_sources()
    modules = {s.module for s in sources}
    rows = complexity_rows(ROOT)
    sections = [
        ("Longest files (non-blank lines)", longest_files(sources)),
        ("Highest cognitive complexity (complexipy)", complexity(rows)),
        ("Cohesion (a hint, not a verdict)", cohesion(sources)),
        ("Fan-out (project modules imported)", fan_out(sources, modules)),
        ("Comment lines", comments(sources)),
    ]
    if base:
        sections.insert(0, (f"Changed since {base}", changes(base, rows)))
    print(f"# Health report for {TARGET} (advisory; read it, don't chase the numbers)")
    for title, lines in sections:
        print(f"\n## {title}\n")
        print("\n".join(lines or ["- nothing to report"]))


if __name__ == "__main__":
    sys.exit(main())
