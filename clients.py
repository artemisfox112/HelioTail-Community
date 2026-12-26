"""Client adapters for a local Windows user. No network or registry writes."""
from dataclasses import dataclass
import json
from decimal import Decimal
import os
from pathlib import Path
import stat
import subprocess
import tempfile

CLIENTS=("chatgpt","claude","gemini","cursor","other")
NAMES=("ChatGPT","Claude Desktop","Gemini CLI","Cursor","MCP")
KEY="localcommander-community"
MAX=2*1024*1024


def locations(home=None, roaming=None):
    home=Path.home() if home is None else Path(home)
    roaming=Path(os.environ["APPDATA"]) if roaming is None else Path(roaming)
    return dict(claude=roaming/"Claude"/"claude_desktop_config.json",
                cursor=home/".cursor"/"mcp.json",
                gemini=home/".gemini"/"settings.json")


def preferred(paths):
    for test in (Path.is_file,lambda p:p.parent.is_dir()):
        for client,path in paths.items():
            if test(path):
                return client
    return "chatgpt"


def _number(value):
    parsed=float(value)
    if not Decimal(value).is_finite() or Decimal(str(parsed))!=Decimal(value):
        raise ValueError("unsupported number")
    return parsed


def _pairs(items):
    result={}
    for k,v in items:
        if k in result:
            raise ValueError("duplicate")
        result[k]=v
    return result


def _check(p):
    if not p.is_absolute() or p.drive.startswith("\\") or ".." in p.parts or p.resolve()!=p:
        raise ValueError("unsafe path")
    for item in (p,*p.parents):
        try:
            st=item.lstat()
        except FileNotFoundError:
            continue
        if st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("link")
        if item==p:
            if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_size>MAX:
                raise ValueError("unsafe file")
        elif not stat.S_ISDIR(st.st_mode):
            raise ValueError("unsafe parent")


def read(p):
    _check(p)
    try:
        with p.open("rb") as f:
            data=f.read(MAX+1)
    except FileNotFoundError:
        return None
    if len(data)>MAX:
        raise ValueError("too large")
    return data


@dataclass(frozen=True,repr=False)
class Change:
    path: Path
    old: bytes | None
    new: bytes
    conflict: bool

    def apply(self, replace=False):
        if self.conflict and not replace:
            raise ValueError("confirm")
        if self.old!=self.new:
            swap(self.path,self.old,self.new)
        elif read(self.path)!=self.old:
            raise ValueError("changed")

    def undo(self):
        if self.old!=self.new:
            swap(self.path,self.new,self.old)


def swap(path,expected,data):
    if read(path)!=expected:
        raise ValueError("changed")
    if data is None:
        path.unlink()
        return
    path.parent.mkdir(exist_ok=True)
    _check(path)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
            tmp=Path(f.name)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if read(path)!=expected:
            raise ValueError("changed")
        if expected is None:
            tmp.rename(path)  # On Windows rename refuses an existing destination.
        else:
            os.replace(tmp,path)
        tmp=None
        if read(path)!=data:
            raise ValueError("changed")
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def _configuration(path):
    original=read(path)
    obj={} if original is None else json.loads(original.decode("utf-8-sig"),object_pairs_hook=_pairs,
        parse_float=_number,parse_constant=_number)
    if type(obj) is not dict:
        raise ValueError("invalid root")
    servers=obj.setdefault("mcpServers",{})
    if type(servers) is not dict:
        raise ValueError("invalid servers")
    return original,obj,servers


def _change(path,original,obj,conflict=False):
    data=(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2)+"\n").encode()
    if len(data)>MAX:
        raise ValueError("too large")
    return Change(path,original,data,conflict)


def plan(path,entry):
    original,obj,servers=_configuration(path)
    if any(n.lower().startswith("localcommander-") and n!=KEY for n in servers):
        raise ValueError("legacy")
    if KEY in servers and servers[KEY]==entry:
        return Change(path,original,original,False)
    conflict=KEY in servers
    servers[KEY]=entry
    return _change(path,original,obj,conflict)


def plan_desktop(path,entry,disconnect=False):
    """Plan a separate Claude Desktop tool. Leave all other MCP servers untouched."""
    key="heliotail-desktop"
    if (type(entry) is not dict or set(entry)!={"command","args"}
            or type(entry["command"]) is not str or type(entry["args"]) is not list
            or len(entry["args"])!=9 or entry["args"][:4]!=["-I","-B","-X","utf8"]
            or entry["args"][5]!="--root" or entry["args"][-2:]!=["--team-role","desktop"]):
        raise ValueError("invalid entry")
    original,obj,servers=_configuration(path)
    if disconnect:
        if servers.get(key)!=entry:
            raise ValueError("changed")
        del servers[key]
        return _change(path,original,obj)
    if servers.get(key)==entry:
        return Change(path,original,original,False)
    conflict=key in servers
    servers[key]=entry
    return _change(path,original,obj,conflict)


def probe(entry,profile):
    # Run only the local server invocation generated by the configurator.
    messages=[
        dict(id=1,method="initialize",params=dict(protocolVersion="2025-11-25",
             capabilities={},clientInfo={"name":"Community Setup","version":"1"})),
        dict(method="notifications/initialized"),dict(id=2,method="tools/list")]
    data="".join(json.dumps(dict(jsonrpc="2.0",**msg))+"\n" for msg in messages).encode()
    proc=subprocess.run([entry["command"],*entry["args"]],input=data,
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=12,
        creationflags=subprocess.CREATE_NO_WINDOW,cwd=Path(__file__).parent)
    rows=[json.loads(line) for line in proc.stdout.splitlines()]
    if proc.returncode or len(rows)!=2 or rows[0].get("result",{}).get("serverInfo",{}).get("name")!="localcommander-community":
        raise RuntimeError("probe")
    tools=rows[1].get("result",{}).get("tools",[])
    group="--all-projects" in entry["args"] and profile!="desktop"
    if group and not {"project_list","project_find"}<={tool["name"] for tool in tools}:
        raise RuntimeError("group")
    compact="--compact-catalog" in entry["args"]
    if len(tools)!={"read":13 if compact else 27,"edit":38,"develop":55,"desktop":6,"full":61}[profile]+2*group:
        raise RuntimeError("profile")
    return len(tools)
