"""Standalone child for explicit pytest files in a disposable AppContainer."""
import ast
from importlib import import_module
import json
import os
from pathlib import Path
import sys


KINDS = (AssertionError, AttributeError, IndexError, KeyError, NameError, TypeError,
         ValueError, ImportError, ModuleNotFoundError, SyntaxError, IndentationError,
         FileNotFoundError, PermissionError, RuntimeError, OverflowError, ZeroDivisionError)
PLUGIN_MODULES = {"pytest-asyncio": "pytest_asyncio.plugin", "pytest-mock": "pytest_mock.plugin"}


def selected_plugins():
    # This file is written by the host alongside the harness. Resolve selected
    # plug-ins before adding the project directory to sys.path.
    path = Path(__file__).with_name("pytest-plugins.json")
    names = json.loads(path.read_bytes())
    if (type(names) is not list or any(type(name) is not str or name not in PLUGIN_MODULES
                                       for name in names) or len(set(names)) != len(names)):
        raise ValueError("BAD_TEST_SELECTION")
    return [import_module(PLUGIN_MODULES[name]) for name in names]


def check_plugin_declarations(module):
    # Disabling entry-point autoload alone still lets a test module direct
    # pytest to import other plug-ins through a pytest_plugins declaration.
    if getattr(module, "pytest_plugins", ()):
        raise ValueError("Select plug-ins in Agent Teams")


def declarations(path):
    """Only these identifiers may enter feedback. Never report parameter IDs."""
    methods = {}
    functions = (ast.FunctionDef, ast.AsyncFunctionDef)
    for node in ast.parse(path.read_bytes(), filename=str(path)).body:
        if isinstance(node, functions):
            methods["Module", node.name] = node.lineno
        elif isinstance(node, ast.ClassDef):
            for fn in node.body:
                if isinstance(fn, functions):
                    methods[node.name, fn.name] = fn.lineno
    return methods


class ScratchPath(type(Path())):
    # CPython 3.13's Windows mode 0700 replaces the profile ACL, excluding
    # its own AppContainer SID. Inherit the unique disposable profile ACL.
    def mkdir(self, mode=0o777, parents=False, exist_ok=False):
        super().mkdir(parents=parents, exist_ok=exist_ok)


class Results:
    def __init__(self, names):
        self.names = names
        self.methods = {}
        self.report = dict(ran=0, skipped=0, failures=0, errors=0, issues=[])
        self.remaining = dict.fromkeys(names, 0)
        self.started = set()
        self.passed = set()
        self.failed = set()

    def issue(self, path, kind="Error", *, failure=False, key=None, exc=None):
        self.failed.add(path)
        self.report["failures" if failure else "errors"] += 1
        if len(self.report["issues"]) >= 8:
            return
        methods = self.methods.get(path, {})
        ident = ".".join(key) if key in methods and sum(map(len, key)) <= 100 else "Module.load"
        line = methods.get(key, 1)
        if exc is not None:
            kind = next((t.__name__ for t in KINDS if type(exc) is t), kind)
            tb = exc.__traceback__
            while tb:
                if tb.tb_frame.f_code.co_filename == str(path):
                    line = tb.tb_lineno
                tb = tb.tb_next
            if isinstance(exc, SyntaxError) and exc.filename == str(path):
                line = exc.lineno or 1
        self.report["issues"].append(dict(test=self.names[path]+":"+ident, kind=kind,
                                          line=max(1, min(50000, line or 1))))

    def pytest_configure(self, config):
        config._tmp_path_factory._basetemp = ScratchPath(os.environ["TEMP"])
        config.pluginmanager.consider_module = check_plugin_declarations

    def pytest_collectreport(self, report):
        if report.failed or report.skipped:
            path = Path.cwd() / report.nodeid.partition("::")[0]
            if path not in self.names:
                self.issue(next(iter(self.names)), "IncompleteSuite")
            elif path not in self.failed:
                self.issue(path, "AllSkipped" if report.skipped else "Error")

    def pytest_collection_modifyitems(self, items):
        for item in items:
            if item.path not in self.names:
                raise ValueError("Unexpected test path")
            self.remaining[item.path] += 1

    def pytest_runtest_makereport(self, item, call):
        # Wrap the built-in report so pytest's skip/xfail decisions are final.
        outcome = yield
        report = outcome.get_result()
        path = item.path
        if report.when == "setup":
            self.started.add(path)
            self.report["ran"] += 1
        elif report.when == "teardown":
            self.remaining[path] -= 1
        if report.skipped and report.when != "teardown":
            self.report["skipped"] += 1
        elif report.failed or (report.passed and hasattr(report, "wasxfail")):
            key = (item.cls.__name__ if item.cls else "Module", item.originalname)
            exc = call.excinfo.value if call.excinfo is not None else None
            if report.when == "call" and exc is None:
                self.issue(path, "UnexpectedSuccess", failure=True, key=key)
            else:
                self.issue(path, failure=report.when == "call", key=key, exc=exc)
        elif report.when == "call" and report.passed:
            self.passed.add(path)

    def finish(self, status):
        for path in self.names:
            if path in self.failed:
                continue
            if self.remaining[path]:
                self.issue(path, "IncompleteSuite")
            elif path not in self.passed:
                self.issue(path, "AllSkipped" if path in self.started else "NoTests")
        if status and not self.failed:
            self.issue(next(iter(self.names)), "IncompleteSuite")
        return self.report


def main(args):
    root = Path.cwd()
    names = {root / name: name for name in args}
    if not names or len(names) != len(args):
        return 2
    for path, name in names.items():
        if (Path(name).is_absolute() or path.suffix != ".py" or path.resolve() != path or
                not path.is_relative_to(root) or not path.is_file()):
            return 2

    # Keep even raw writes and shutdown handlers away from the result pipe.
    # The parent attaches stderr to NUL.
    with os.fdopen(os.dup(1), "wb") as out:
        os.dup2(2, 1)
        os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
        os.environ.pop("PYTEST_ADDOPTS", None)
        os.environ.pop("PYTEST_PLUGINS", None)
        # Windows rewrites TEMP during AppContainer startup.
        os.environ["TEMP"] = os.environ["TMP"] = os.environ.pop("HT_TEST_TEMP")
        import pytest
        plugins = selected_plugins()

        pytest.hookimpl(trylast=True)(Results.pytest_configure)

        pytest.hookimpl(hookwrapper=True, tryfirst=True)(Results.pytest_runtest_makereport)
        results = Results(names)
        for path in names:
            try:
                results.methods[path] = declarations(path)
            except SyntaxError as exc:
                results.issue(path, exc=exc)

        # The host provides an empty config next to this child, outside the project.
        sys.path.append(str(root))
        status = 0
        if results.methods:
            status = pytest.main([
                "-c", str(Path(__file__).with_name("pytest.ini")), "--rootdir="+str(root),
                "--noconftest", "--confcutdir="+str(root), "-p", "no:logging",
                "--import-mode=importlib", "--assert=plain", "-p", "no:cacheprovider",
                "--capture=no", "--tb=no", "--color=no", "--continue-on-collection-errors",
                "--", *map(str, results.methods),
            ], plugins=[results, *plugins])
        if status not in (0, 1, 5):
            return 2
        data = json.dumps(results.finish(status), separators=(",", ":"), ensure_ascii=False)
        out.write(data.encode("utf-8") + b"\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
