"""Child process only. Run named unittest modules, returning bounded metadata."""
import ast
import importlib.util
import json
from pathlib import Path
import sys
import unittest


KINDS = (AssertionError, AttributeError, IndexError, KeyError, NameError, TypeError,
         ValueError, ImportError, ModuleNotFoundError, SyntaxError, IndentationError,
         FileNotFoundError, PermissionError, RuntimeError, OverflowError, ZeroDivisionError)


class Sink:
    """Discard text and binary output, including during interpreter shutdown."""
    encoding = "utf-8"

    @property
    def buffer(self):
        return self

    def write(self, data):
        return len(data)

    def flush(self):
        pass

    def isatty(self):
        return False


class Result(unittest.TestResult):
    def __init__(self, path, report):
        super().__init__()
        self.path = path
        self.report = report
        self.methods = {}
        self.passed = self.ignored = 0

    def issue(self, test=None, err=None, *, failure=False, kind="Error"):
        self.report["failures" if failure else "errors"] += 1
        if len(self.report["issues"]) >= 8:
            return
        name = (type(test).__name__, getattr(test, "_testMethodName", None))
        line = self.methods.get(name, 1)
        ident = ".".join(name) if name in self.methods and sum(map(len, name)) <= 100 else "Module.load"
        if err:
            cls, exc, tb = err
            kind = next((t.__name__ for t in KINDS if cls is t), kind)
            while tb:
                if tb.tb_frame.f_code.co_filename == str(self.path):
                    line = tb.tb_lineno
                tb = tb.tb_next
            if isinstance(exc, SyntaxError) and exc.filename == str(self.path):
                line = exc.lineno or 1
        self.report["issues"].append(dict(test=self.path.relative_to(ROOT).as_posix()+":"+ident,
                                          kind=kind, line=max(1, line or 1)))

    def startTest(self, test):
        super().startTest(test)
        self.subpassed = self.subskipped = False

    def stopTest(self, test):
        if self.subpassed:
            self.passed = True
        elif self.subskipped:
            self.ignored += 1
        super().stopTest(test)

    def addError(self, test, err):
        self.issue(test, err)

    def addFailure(self, test, err):
        self.issue(test, err, failure=True, kind="AssertionError")

    def addSubTest(self, test, subtest, err):
        if err is None:
            self.subpassed = True
        else:
            self.issue(test, err, failure=issubclass(err[0], test.failureException))

    def addSkip(self, test, reason):
        self.subskipped = True

    def addSuccess(self, test):
        self.passed = True

    def addExpectedFailure(self, test, err):
        self.ignored += 1

    def addUnexpectedSuccess(self, test):
        self.issue(test, failure=True, kind="UnexpectedSuccess")

    def addDuration(self, test, elapsed):
        pass


def run_file(path, index, report):
    result = Result(path, report)
    before = report["errors"] + report["failures"]
    try:
        # Only report identifiers literally declared in this file. Never use
        # str(test), subtest parameters, error messages or tracebacks as output.
        source = path.read_bytes()
        for cls in ast.parse(source, filename=str(path)).body:
            if isinstance(cls, ast.ClassDef):
                for fn in cls.body:
                    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        result.methods[cls.name, fn.name] = fn.lineno
        spec = importlib.util.spec_from_file_location(f"_ht_test_{index}", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        suite = unittest.TestLoader().loadTestsFromModule(module)
        count = suite.countTestCases()
        suite.run(result)
        if before == report["errors"] + report["failures"]:
            if not count:
                result.issue(kind="NoTests")
            elif result.shouldStop:
                result.issue(kind="IncompleteSuite")
            elif not result.passed:
                result.issue(kind="AllSkipped")
    except (Exception, SystemExit):
        result.issue(err=sys.exc_info())
    report["ran"] += result.testsRun
    report["skipped"] += result.ignored


def main(names):
    out = sys.stdout
    sys.stdout = sys.stderr = Sink()
    if not names:
        return 2
    sys.path.append(str(ROOT))
    report = dict(ran=0, skipped=0, failures=0, errors=0, issues=[])
    for index, name in enumerate(names):
        path = ROOT / name
        if (Path(name).is_absolute() or path.suffix.lower() != ".py" or path.resolve() != path or
                not path.is_relative_to(ROOT) or not path.is_file()):
            return 2
        run_file(path, index, report)
    out.write(json.dumps(report, separators=(",", ":")) + "\n")
    out.flush()
    return 0


if __name__ == "__main__":
    ROOT = Path.cwd()
    sys.exit(main(sys.argv[1:]))
