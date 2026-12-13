"""P06: three checks that guard the borders between the modules (they read the import lines)."""
import ast
import unittest
from pathlib import Path

PKG = Path(__file__).parent / "hotel_booking"
MODULES = ["rooms", "reservations", "payments", "notifications"]
# Which module may depend on which other module's PUBLIC contract.
ALLOWED = {"rooms": set(), "payments": set(), "notifications": set(), "reservations": {"rooms", "notifications"}}


def imports_of(path: Path, module: str):
    """Yield (absolute dotted name) of everything the file imports."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    pkg_parts = ["hotel_booking", module] + ([] if path.name == "__init__.py" else [])
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield a.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:                                           # relative import: resolve it
                base = pkg_parts[: len(pkg_parts) - (node.level - 1)]
                yield ".".join(base + ([node.module] if node.module else []))
                for a in node.names:
                    yield ".".join(base + ([node.module] if node.module else []) + [a.name])
            else:
                yield node.module or ""
                for a in node.names:
                    yield f"{node.module}.{a.name}"


def other_module_imports(module):
    for path in sorted((PKG / module).glob("*.py")):
        for name in imports_of(path, module):
            parts = name.split(".")
            if len(parts) >= 2 and parts[0] == "hotel_booking" and parts[1] in MODULES and parts[1] != module:
                yield path.name, parts[1], parts


class BorderChecks(unittest.TestCase):
    def test_1_no_module_reaches_into_another_modules_internal_code(self):
        bad = [(f, ".".join(p)) for m in MODULES for f, other, p in other_module_imports(m)
               if len(p) > 2 and p[2] != "__init__" and p[2] in ("internal", "catalog", "messages", "gateway",
                                                                "booking", "domain", "vector")]
        # `from ..rooms import Room` resolves to hotel_booking.rooms (+ .Room): allowed. `..rooms.internal`: not.
        bad = [(f, n) for f, n in bad if n.split(".")[2] in ("internal", "catalog", "messages", "gateway", "booking", "domain", "vector")]
        self.assertEqual(bad, [], f"a module imports another module's internal file: {bad}")

    def test_2_dependencies_follow_the_context_map(self):
        bad = [(m, other) for m in MODULES for _, other, _ in other_module_imports(m) if other not in ALLOWED[m]]
        self.assertEqual(bad, [], f"dependency not on the context map: {bad}")

    def test_3_only_wiring_names_internal_code(self):
        offenders = []
        for path in PKG.rglob("*.py"):
            rel = path.relative_to(PKG)
            if rel.parts[0] in MODULES:
                continue                                              # a module may use its own internal code
            if "internal" in "\n".join(imports_of(path, "x")):
                offenders.append(str(rel))
        self.assertEqual(offenders, [], f"outside wiring/tests these files import internal code: {offenders}")


if __name__ == "__main__":
    unittest.main()
