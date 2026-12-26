"""Opt-in Playwright scenarios. Never load a project script in the host Node process."""
from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes as w
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import zipfile

from team_clients import ProviderError
from team_dependencies import js_archive
from team_runtime import node_runtime
from team_container import api, kernel, create_job, set_job, require, close, HANDLE, Limits


def executable():
    for key in ("ProgramFiles(x86)","ProgramFiles"):
        base=os.environ.get(key)
        if base:
            p=Path(base)/"Microsoft/Edge/Application/msedge.exe"
            if p.is_absolute() and p.is_file() and p.resolve()==p:
                return p
    raise ValueError("EDGE_UNAVAILABLE")


def scenario(text,paths):
    try:
        from team_auto import response
        item=response(text.lstrip("\ufeff"))
        if (type(item) is not dict or set(item)!={"entry","steps"} or type(item["entry"]) is not str
                or item["entry"] not in paths or not item["entry"].endswith((".html",".tsx",".jsx"))
                or type(item["steps"]) is not list or not 1<=len(item["steps"])<=24):
            raise ValueError()
        for row in item["steps"]:
            if (type(row) is not list or not row or not all(type(v) is str and len(v)<=300 and "\0" not in v for v in row)
                    or len(row)!={"click":2,"fill":3,"visible":2,"text":3}.get(row[0]) or not row[1].strip()):
                raise ValueError()
        if not any(row[0] in ("visible","text") for row in item["steps"]):
            raise ValueError()
        return item
    except (ValueError,RecursionError,ProviderError):
        raise ValueError("BAD_BROWSER_TEST") from None


@contextmanager
def scratch():
    folder=tempfile.TemporaryDirectory(prefix="ht-browser-")
    try:
        yield folder.name
    finally:
        # Windows can hold Edge cache files briefly after its job exits.
        for delay in (0,.05,.15,.3,.5,1,2):
            if delay:
                time.sleep(delay)
            try:
                folder.cleanup()
                break
            except PermissionError:
                if delay==2:
                    raise


def browser_check(sources,tests,stop,timeout,node_hash,modules=None):
    specs={k:scenario(v,sources) for k,v in tests.items()}
    selected={k:v for k,v in sources.items() if k.endswith((".html",".js",".css",".mjs",".cjs",".ts",".tsx",".jsx",".json"))}
    apps={}
    if modules:
        from team_specs import compile_app
        for entry in {s["entry"] for s in specs.values()}:
            if not entry.endswith(".html"):
                apps[entry]=compile_app(sources,entry,modules,stop,timeout,node_hash)
    return controller(dict(specs=specs,files=selected,edge=str(executable()),apps=apps),stop,timeout,node_hash)


def controller(data,stop,timeout,node_hash,script="team_browser.cjs"):
    node,actual=node_runtime()
    if node_hash and actual!=node_hash:
        raise ProviderError("NODE_CHANGED")
    payload=json.dumps(data).encode()
    if stop.is_set():
        raise InterruptedError()
    try:
        with scratch() as tmp:
            root=Path(tmp).resolve()
            keep=("node_modules/playwright-core/","node_modules/react/","node_modules/react-dom/",
                  "node_modules/scheduler/","node_modules/typescript/lib/typescript.js")
            if script=="team_specs.cjs":
                keep=("node_modules/@playwright/test/","node_modules/playwright/","node_modules/playwright-core/")
            with zipfile.ZipFile(io.BytesIO(js_archive())) as bundle:
                bundle.extractall(root,[n for n in bundle.namelist() if n.startswith(keep)])
            runner=root/script
            runner.write_bytes(Path(__file__).with_name(script).read_bytes())
            (root/"node.exe").write_bytes(node)
            env={k:os.environ[k] for k in ("SystemRoot","WINDIR","ProgramFiles","ProgramFiles(x86)") if k in os.environ}
            env.update(TEMP=tmp,TMP=tmp,LOCALAPPDATA=tmp,APPDATA=tmp,USERPROFILE=tmp)
            job=require(create_job(None,None))
            try:
                limits=Limits()
                limits.flags=0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                require(set_job(job,9,c.byref(limits),c.sizeof(limits)))
                # Wait for the controller itself, not EOF from every browser descendant.
                with tempfile.TemporaryFile(dir=root) as report, subprocess.Popen([str(root/"node.exe"),"--no-global-search-paths",str(runner)],
                        stdin=subprocess.PIPE,stdout=report,stderr=subprocess.DEVNULL,
                        cwd=root,env=env,creationflags=subprocess.CREATE_NO_WINDOW) as child:
                    try:
                        # The trusted controller waits for stdin before starting a browser.
                        require(api(kernel,"AssignProcessToJobObject",w.BOOL,HANDLE,HANDLE)(job,int(child._handle)))
                        end=time.monotonic()+timeout
                        child.stdin.write(payload)
                        child.stdin.close()
                        while True:
                            if stop.is_set():
                                raise InterruptedError()
                            if time.monotonic()>=end:
                                raise ProviderError("TEST_TIMEOUT")
                            try:
                                child.wait(timeout=.12)
                                break
                            except subprocess.TimeoutExpired:
                                continue
                        report.seek(0)
                        out=report.read(16385)
                        if child.returncode or not 0<len(out)<=16384:
                            raise ProviderError("BROWSER_FAILED")
                        return out.decode("utf8")
                    finally:
                        if child.poll() is None:
                            api(kernel,"TerminateJobObject",w.BOOL,HANDLE,w.UINT)(job,1)
                            child.kill()
            finally:
                close(job)
    except InterruptedError:
        raise
    except (OSError,ValueError,subprocess.SubprocessError) as e:
        raise ProviderError("BROWSER_FAILED") from e
