"""Статическая проверка без запуска сервера: всё ли, что код передаёт в модели базы
и схемы ответов, у них действительно есть.

Ловит ошибки вида «добавил поле не в тот класс»: Message(secret_payload=...),
Message.secret_payload в запросе, MessageOut(secret=...).

    python tools/check_fields.py      (из папки backend)
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_ATTRS = {"__table__", "__tablename__", "metadata", "c"}


def class_fields(path: Path) -> dict[str, set[str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    classes: dict[str, set[str]] = {}
    bases: dict[str, list[str]] = {}
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        names = set()
        for item in node.body:
            if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                names.add(item.target.id)
            elif isinstance(item, ast.Assign):
                names.update(t.id for t in item.targets if isinstance(t, ast.Name))
            elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names.add(item.name)
        classes[node.name] = names
        bases[node.name] = [b.id for b in node.bases if isinstance(b, ast.Name)]
    # Поля родительских классов из того же файла
    def full(name, seen=()):
        out = set(classes.get(name, ()))
        for b in bases.get(name, ()):
            if b in classes and b not in seen:
                out |= full(b, (*seen, name))
        return out
    return {name: full(name) for name in classes}


def main() -> int:
    models = class_fields(ROOT / "app/models.py")
    schemas = class_fields(ROOT / "app/schemas.py")
    db_models = {n for n in models if n not in ("Base",)}
    problems = []
    for file in sorted((ROOT / "app").rglob("*.py")):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                name = node.func.id
                fields = models.get(name) if name in db_models else schemas.get(name)
                if fields is None or name == "Base":
                    continue
                for kw in node.keywords:
                    if kw.arg and kw.arg not in fields:
                        problems.append(f"{file.relative_to(ROOT)}:{node.lineno}: {name}() не знает поля «{kw.arg}»")
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                name = node.value.id
                if name in db_models and node.attr not in models[name] and node.attr not in SKIP_ATTRS:
                    if not node.attr.startswith("_"):
                        problems.append(f"{file.relative_to(ROOT)}:{node.lineno}: у {name} нет поля «{node.attr}»")
    for p in problems:
        print(p)
    print("Поля в порядке" if not problems else f"Проблем: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
