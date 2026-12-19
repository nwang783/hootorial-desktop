"""Check package boundaries without importing optional models or calling a service."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def imports(folder: str):
    for source in sorted((ROOT / folder).rglob("*.py")):
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    yield source.relative_to(ROOT), alias.name
            elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                yield source.relative_to(ROOT), node.module
                for alias in node.names:
                    yield source.relative_to(ROOT), node.module + "." + alias.name


def test_packaged_engine_does_not_require_backend():
    server_only = {"service", "firebase_admin", "google.cloud", "fastapi", "transformers", "sentence_transformers"}
    assert not [(path, module) for path, module in imports("engine")
                if any(module == name or module.startswith(name + ".") for name in server_only)]


def test_indexing_does_not_depend_on_student_memory_or_lesson_control():
    assert not [(path, module) for path, module in imports("service/search")
                if module.startswith(("engine.study", "engine.session", "engine.speech", "engine.application"))]
