"""Bundle selected React sources in AppContainer. Run only explicitly trusted specs."""
import json
from pathlib import Path

from team_clients import ProviderError
from team_container import container, launch, profile_temp
from team_npm import stage, plain

TRUST_RU="Playwright Test запускает выбранные тесты в Node.js с вашими правами, вне AppContainer. Код может читать и менять файлы и обращаться к сети. Только для проверенных тестов."
TRUST_EN="Playwright Test runs selected tests in Node.js with your user rights outside AppContainer. Code can read and modify files and use the network. Only run trusted tests."


def entry_for(paths):
    choices=[n for n in paths if n.endswith((".tsx",".jsx"))]
    for base in ("main","index","App"):
        for name in choices:
            if Path(name).stem==base:
                return name
    if len(choices)==1:
        return choices[0]
    html=[n for n in paths if n.endswith(".html")]
    if "index.html" in html or len(html)==1:
        return "index.html" if "index.html" in html else html[0]
    if not choices and not html:
        return None  # Standalone tests, e.g. page.setContent()
    raise ValueError("AMBIGUOUS_ENTRY")


def compile_app(sources,entry,modules,stop,timeout,node_hash=None):
    with container() as (folder,sid):
        project=folder/"project"
        project.mkdir()
        from team_runtime import stage_runtime
        binary=stage_runtime(folder,"vitest",node_hash)
        runner=folder/"team_bundle.cjs"
        runner.write_bytes(Path(__file__).with_name(runner.name).read_bytes())
        stage(project,modules)
        for name,text in sources.items():
            dest=project/name
            if (not dest.resolve().is_relative_to(project) or dest.resolve()!=dest or ":" in name
                    or "node_modules" in name.lower().split("/")):
                raise ValueError("BAD_TEST_PATH")
            dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open("xb") as f:
                f.write(text.encode())
        # No shell, project plugins, package scripts or owner tsconfig.
        output=Path(profile_temp(sid))
        output.mkdir(parents=True,exist_ok=True)
        wrapper=project/"__ht_mount__.tsx"
        with wrapper.open("x",encoding="utf-8") as f:
            f.write("import * as app from "+json.dumps("./"+entry)+";\n"
                    'import {createRoot} from "react-dom/client";\n'
                    'const App=app.default;if(App)createRoot(document.getElementById("root")).render(<App/>);')
        args=[str(binary),"--no-warnings","--preserve-symlinks","--preserve-symlinks-main",str(runner)]
        if launch(sid,args,project,stop,timeout,use_temp=True)!="ok":
            raise ValueError("BUNDLE_FAILED")
        result={}
        for name in ("app.js","app.css"):
            path=output/name
            if name=="app.css" and not path.exists():
                continue
            plain(path)
            result[name]=path.read_text("utf8")
        return result


def site(sources,entry,modules,stop,timeout,node_hash=None):
    if entry and not entry.endswith(".html"):
        data=compile_app(sources,entry,modules,stop,timeout,node_hash)
        css='<link rel="stylesheet" href="/app.css">' if "app.css" in data else ""
        data["index.html"]=('<!doctype html><meta charset="utf-8"><meta name="viewport" '
                            'content="width=device-width, initial-scale=1">'+css+
                            '<div id="root"></div><script src="/app.js"></script>')
        return data
    data={n:v for n,v in sources.items() if n.endswith((".js",".html",".mjs",".css",".json"))}
    if entry:
        data["index.html"]=sources[entry]
    return data


def run(sources,tests,stop,timeout,node_hash,modules):
    from team_browser import controller,executable
    from team_tests import parse_result
    try:
        try:
            files=site(sources,entry_for(sources),modules,stop,timeout,node_hash)
        except ValueError as exc:
            if str(exc)!="BUNDLE_FAILED":
                raise
            return dict(ran=0,errors=1,skipped=0,failures=0,issues=[
                dict(test=next(iter(tests))+":Playwright.bundle",kind="SyntaxError",line=1)])
        payload=dict(edge=str(executable()),files=files,specs=tests)
        raw=controller(payload,stop,timeout,node_hash,script="team_specs.cjs")
        return parse_result(raw,tests)
    except InterruptedError:
        raise
    except TimeoutError:
        raise ProviderError("TEST_TIMEOUT") from None
    except (OSError,ValueError):
        raise ProviderError("BROWSER_FAILED") from None
