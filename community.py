"""HelioTail Community. Local stdio only, one explicitly selected root."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time

os.environ.pop("LC_TUNNEL_RUNTIME_KEY",None)
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent / "engine")]
from workspace import Workspace, TOOLS, SCHEMAS, validate
from extended_tools import ImageResult
import desktop_tools as screen
from execution import Execution, data_file
from tool_help import describe
from credential_vault import NAMES as CREDENTIALS

VERSION = "1.0.0-beta.18.1"
PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
LIMIT = 2 * 1024 * 1024
READ = set("""system_info list_directory read_file search_files file_info file_hash
 read_file_lines read_multiple_files directory_tree compare_files search_file directory_size
 disk_usage read_image read_docx spreadsheet_info read_spreadsheet file_info_batch read_ranges
 workspace_scan agent_inbox project_overview pdf_info read_pdf media_info check_source""".split())
EDIT = set("agent_post recycle_file recycle_directory create_directory create_file edit_file replace_file copy_file edit_file_batch edit_file_lines move_file".split())
COMMANDS = set("transfer_file media_preview media_software start_command_batch start_process send_input stop_process list_processes read_output process_info git_status git_diff git_log git_branches".split())
REVIEW = EDIT | (COMMANDS - {"read_output", "list_processes", "process_info"})
assert READ | EDIT | COMMANDS | CREDENTIALS | screen.NAMES == set(TOOLS)
for name in screen.NAMES:
    schema = SCHEMAS[name]
    if "control" not in schema["required"]:
        schema["required"].append("control")


def catalog(profile):
    names = READ.copy()
    if profile == "edit":
        names |= EDIT
    elif profile in ("develop","full"):
        names |= COMMANDS | EDIT | CREDENTIALS
    elif profile == "desktop":
        names = set(screen.NAMES)
    if profile=="full":
        names |= screen.NAMES
    result = {k: TOOLS[k] for k in sorted(names)}
    empty=dict(type="object",properties={},required=[],additionalProperties=False)
    if profile!="desktop":
        result["project_catalog"]=dict(name="project_catalog",description="List currently selected projects.",inputSchema=empty)
    if profile in ("desktop","full"):
        result["desktop_request_status"]=dict(name="desktop_request_status",description="Inspect desktop consent status without requesting control.",inputSchema=empty)
        result["desktop_request"] = {
            "name": "desktop_request",
            "description": "Request local desktop or window access. Optional application and title_hint only suggest a local window. Keep control private. Finish with reason=finished and control.",
            "inputSchema": {"type":"object","properties":{
                "reason":{"type":"string","minLength":1,"maxLength":300},
                "application":{"type":"string","minLength":1,"maxLength":100},
                "title_hint":{"type":"string","minLength":1,"maxLength":100},
                "control":{"type":"string","maxLength":32,"pattern":"^[0-9a-f]{32}$"}},"required":["reason"],"additionalProperties":False}}
    return describe(result, profile, REVIEW)


def pack(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def text(value):
    return {"type":"text", "text":pack(value)}


def content(result):
    if isinstance(result, ImageResult):
        if result.metadata.get("delta") == "unchanged":
            return [text({"delta":"unchanged", "needs_fresh_screenshot":True})]
        return [text(result.metadata), {"type":"image","mimeType":result.mime,
                 "data":base64.b64encode(result.data).decode("ascii")}]
    return [text(result)]


class Local:
    def __init__(self, path, profile, owner=None, group=False,persistent=False,compact=False,team_role=None):
        self.team_role=team_role
        self.team_presence=None
        if team_role is not None and (team_role not in ("writer","reviewer","desktop")
                or profile!="read" or group or compact):
            raise ValueError("BAD_TEAM_SCOPE")
        self.execution=None
        self.persistent=persistent
        self.tools = catalog(profile)
        self.projects=None
        if group and profile!="desktop":
            from projects import Projects
            self.projects=Projects(path)
            self.tools=self.projects.catalog(self.tools,screen.NAMES)
        self.compact_tools = None
        if compact:
            import compact_catalog
            self.compact_tools = compact_catalog.build(self.tools)
        self.owner = owner
        self.ws = Workspace(path)
        if team_role:
            import agent_teams
            if team_role=="desktop":
                import team_desktop
                self.tools={team_desktop.TOOL["name"]:team_desktop.TOOL}
            else:
                self.tools={"delegate_task":agent_teams.TOOL}
            self.team_queue=agent_teams.Queue(self.ws)
        self.phase = "new"
        self.full=profile=="full"
        self.granted=False
        if owner and self.full:
            owner.on_revoke=self.stop_jobs
        if owner and profile in ("desktop","full"):
            self.ws.desktop.on_end = lambda reason: owner.stop()

    def workspaces(self):
        return [self.ws]+(list(self.projects.cache.values()) if self.projects else [])

    def stop_jobs(self):
        if self.execution:self.execution.tasks.cancel()
        for job in [j for ws in self.workspaces() for j in list(ws.sessions.values())]:
            if not job.done.is_set():
                try:job.stop()
                except Exception:pass

    def permit(self,name,args):
        if not self.owner:
            raise ValueError("OWNER_DENIED")
        if not self.granted:
            if not self.owner.review("full_request",{"first_tool":name,"request":args}):
                raise ValueError("OWNER_DENIED")
            self.granted=True
        if not self.owner.active():
            raise ValueError("CONTROL_REVOKED")

    def close(self):
        try:
            if self.team_presence is not None:
                import team_presence
                team_presence.release(self.team_presence)
                self.team_presence=None
            if self.execution:self.execution.close()
            self.ws.desktop.clear()
        finally:
            errors=[]
            for ws in self.workspaces():
                try:ws.close()
                except Exception as exc:errors.append(exc)
            if errors:raise errors[0]

    def desktop_request(self, args):
        from workspace import validate_value
        validate_value(self.tools["desktop_request"]["inputSchema"], args)
        desk = self.ws.desktop
        if args["reason"] == "finished":
            if not desk.authorized(args.get("control")):
                raise ValueError("CONTROL_REQUIRED")
            self.owner.stop()
            desk.clear()
            return {"state":"released"}
        if "control" in args or not args["reason"].strip() or not args["reason"].isprintable():
            raise ValueError("BAD_REQUEST")
        if self.full:
            self.permit("desktop_request",args)
        if self.owner.active() and (not self.full or desk.watch):
            if desk.watch and not desk.watch.closed.is_set():
                raise ValueError("CONTROL_BUSY")
            self.owner.stop()
        desk.clear()
        choice=True if self.full else self.owner.review("desktop_request",args)
        if not choice:
            raise ValueError("OWNER_DENIED")
        token = secrets.token_hex(16)
        try:
            if choice is True:
                desk.grant_desktop(token,self.owner.active)
            else:
                desk.grant(choice,token,self.owner.active,minutes=15)
        except Exception:
            self.owner.stop()
            raise
        return {"control":token, "state":"accepted", "scope":"desktop" if choice is True else "window"}

    def call(self,name,args):
        if type(name) is not str or name not in self.tools or type(args) is not dict:
            raise ValueError("TOOL_UNAVAILABLE")
        if self.team_role:
            if self.team_role=="desktop":
                import team_desktop
                result=content(team_desktop.call(self.team_queue,args))
            else:
                result=content(self.team_queue.call(self.team_role,args))
            if self.persistent:
                import usage_stats
                usage_stats.record("teams")
            return result
        if not self.execution:
            self.execution=Execution(self,data_file() if self.persistent else None)
        try:
            result=self._call(name,args)
        except Exception as exc:
            self.execution.audit(name,str(exc) if type(exc)==ValueError and re.fullmatch("[A-Z_0-9]{2,52}",str(exc)) else "FAILED")
            raise
        self.execution.audit(name,"OK")
        return result

    def _call(self, name, args):
        if type(name) is not str or name not in self.tools or type(args) is not dict:
            raise ValueError("TOOL_UNAVAILABLE")
        if name == "desktop_request":
            return content(self.desktop_request(args))
        if name=="desktop_request_status":
            if args:raise ValueError("BAD_FIELDS")
            desk=self.ws.desktop
            active=bool(self.owner and self.owner.active() and desk.watch and not desk.watch.closed.is_set())
            return content(dict(state="accepted" if active else "idle",window_selected=active,
                control_state=desk.control_state() if active else "none",requires_control=True))
        if name in CREDENTIALS:
            validate(name,args)
            if not self.owner or self.owner.active():raise ValueError("END_CONTROL_FIRST")
            vault=self.ws.vault
            record=vault.prepare(args["alias"]) if "alias" in args else None
            review=dict(args,provider=record[0]) if record else args
            if not self.owner.review(name,review):raise ValueError("OWNER_DENIED")
            if name=="credential_check":return content(vault.check(args["alias"],record))
            if name=="credential_query":return content(vault.query(args["alias"],args["operation"],args.get("resource",""),record))
            return content(self.ws.perform(name,args))
        if name=="project_catalog":
            if args:raise ValueError("BAD_FIELDS")
            if self.full:self.permit(name,args)
            roots=self.projects.roots.values() if self.projects else [(self.ws.root,0,0)]
            return content(dict(projects=[dict(name=p.name,folder=p.name) for p,_,_ in roots]))
        request=args
        ws=self.ws
        if self.projects and name not in screen.NAMES:
            if name in ("project_list","project_find"):
                if self.full:self.permit(name,args)
                info=self.projects.listing(self.tools[name]["inputSchema"],args)
                return content(info)
            args=dict(args)
            ws=self.projects.resolve(args.pop("project",None))
        validate(name, args)
        if name in screen.NAMES:
            if not self.owner.active() or not self.ws.desktop.authorized(args.get("control")):
                raise ValueError("CONTROL_REQUIRED")
            start = time.perf_counter()
            screen.metrics.data = {}
            try:
                result = self.ws.perform(name, args)
                if not self.owner.active():
                    raise ValueError("CONTROL_REVOKED")
                meta = result.metadata if isinstance(result, ImageResult) else result
                meta["timing_ms"] = {k:round(v,2) for k,v in screen.metrics.data.items()}
                meta["timing_ms"]["server"] = round((time.perf_counter()-start)*1000,2)
                return content(result)
            finally:
                screen.metrics.data = None
        if self.full:
            if not self.granted and len(pack(args))>120000:
                raise ValueError("REVIEW_TOO_LARGE")
            self.permit(name,request)
            try:
                if self.projects:ws=self.projects.resolve(request["project"])
                result=self.execution.perform(ws,name,args)
            finally:
                if not self.owner.active():
                    self.stop_jobs()
                    raise ValueError("CONTROL_REVOKED")
            return content(result)
        if name in REVIEW and len(pack(args))>120000:
            raise ValueError("REVIEW_TOO_LARGE")
        if name in REVIEW and (not self.owner or not self.owner.review(name, request)):
            raise ValueError("OWNER_DENIED")
        if self.projects:ws=self.projects.resolve(request['project'])
        return content(self.execution.perform(ws,name,args))

    def rpc(self, msg):
        def error(code, label):
            return dict(jsonrpc="2.0", id=ident, error=dict(code=code,message=label))
        ident = None
        if type(msg) is not dict or msg.get("jsonrpc")!="2.0" or type(msg.get("method")) is not str:
            return error(-32600,"Invalid request")
        method = msg["method"]
        if "id" not in msg:
            if method == "notifications/initialized" and self.phase == "waiting":
                self.phase = "ready"
                if self.team_role=="desktop":
                    import team_presence
                    self.team_presence=team_presence.advertise(self.team_queue)
            return None
        if type(msg["id"]) not in (str,int):
            return error(-32600,"Invalid id")
        ident = msg["id"]
        params = msg.get("params", {})
        if type(params) is not dict:
            return error(-32602,"Invalid params")
        if method=="initialize" and self.phase=="new":
            v=params.get("protocolVersion")
            if not isinstance(v,str):
                return error(-32602,"Missing protocol version")
            self.phase="waiting"
            result=dict(protocolVersion=v if v in PROTOCOLS else PROTOCOLS[0],
                        capabilities={"tools":{"listChanged":False}},
                        serverInfo={"name":"localcommander-community","title":"HelioTail Community","version":VERSION})
        elif method=="ping":
            result={}
        elif self.phase!="ready":
            return error(-32002,"Not initialized")
        elif method=="tools/list":
            result={"tools":list((self.compact_tools or self.tools).values())}
        elif method=="tools/call":
            if not isinstance(params.get("name"),str) or params["name"] not in (self.compact_tools or self.tools):
                return error(-32602,"Unknown tool")
            try:
                name, arguments = params["name"], params.get("arguments", {})
                if self.compact_tools is not None:
                    import compact_catalog
                    name, arguments = compact_catalog.resolve(name, arguments)
                result={"content":self.call(name, arguments)}
            except Exception as exc:
                code=str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z0-9_]{2,64}",str(exc)) else "LOCAL_OPERATION_FAILED"
                result={"content":[text({"error":code})],"isError":True}
        else:
            return error(-32601,"Method not found")
        return dict(jsonrpc="2.0",id=ident,result=result)


def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out:
            raise ValueError("duplicate key")
        out[k]=v
    return out


def serve(service, reader, writer):
    while True:
        line=reader.readline(LIMIT+1)
        if not line or len(line)>LIMIT:
            return
        try:
            msg=json.loads(line.decode("utf-8"), object_pairs_hook=unique,
                           parse_constant=lambda x: (_ for _ in ()).throw(ValueError()))
            pack(msg).encode("utf-8")
            reply=service.rpc(msg)
            if reply is None:
                continue
            data=pack(reply).encode("utf-8")
        except (ValueError, RecursionError, OverflowError):
            data=b'{"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"Parse error"}}'
        writer.write(data+b"\n")
        writer.flush()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--root",required=True,type=Path)
    parser.add_argument("--profile",choices=["read","edit","develop","desktop","full"],default="read")
    parser.add_argument("--lang",choices=["en","ru"],default="en")
    parser.add_argument("--all-projects",action="store_true")
    parser.add_argument("--selection")
    parser.add_argument("--compact-catalog", action="store_true",
                        help="Group all single-project read operations into 13 tools")
    parser.add_argument("--team-role", choices=["writer","reviewer","desktop"],
                        help="Expose only the Agent Teams queue for one project")
    args=parser.parse_args()
    if args.team_role and (args.profile!="read" or args.all_projects or args.selection is not None or args.compact_catalog):
        parser.error("--team-role requires a single project and no other tools")
    if args.compact_catalog and (args.profile != "read" or args.all_projects or args.selection is not None):
        parser.error("--compact-catalog requires one project and --profile read")
    root=args.root
    if ".." in root.parts or not root.is_absolute() or root.drive.startswith("\\") or root.resolve()!=root or root.parent==root:
        parser.error("Select an absolute local project folder")
    code=Path(__file__).resolve().parent
    if root.is_relative_to(code) or code.is_relative_to(root):
        parser.error("Keep the server outside the selected project")
    owner=None
    if args.profile!="read":
        from controls import Owner
        owner=Owner(args.lang,(str(root)+" / *") if args.all_projects else root,args.profile)
    from terminal_spool import configure_disk
    from credential_vault import BASE
    from clients import read
    configure_disk(read(BASE/"disk-buffer")==b"yes")
    service=Local(root,args.profile,owner,args.all_projects,persistent=True,compact=args.compact_catalog,team_role=args.team_role)
    try:
        if args.selection is not None:
            if service.projects is None:raise ValueError("BAD_SCOPE")
            from subsets import restrict
            restrict(service.projects,args.selection)
        serve(service,sys.stdin.buffer,sys.stdout.buffer)
    finally:
        if owner:
            owner.close()
        service.close()


if __name__=="__main__":
    main()
