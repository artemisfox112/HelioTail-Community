"""Small, explicit tool registry. File paths are relative to one local project root."""
import hashlib
import difflib
import json
import os
from pathlib import Path
import platform
import re
import secrets
import stat
import time
from winhost import Job
import extended_tools
import project_tools
import credential_vault
import desktop_tools
import batch_tools
import project_recycle
import analysis_tools
import file_pages
import search_pages

MAX_FILE = 1024 * 1024
TOOLS = {}
SCHEMAS = {}


def string(limit, **more):
    return dict(type="string", maxLength=limit, **more)


def number(low, high):
    return dict(type="integer", minimum=low, maximum=high)


def tool(name, description, required="", *, write=False, **fields):
    schema = dict(type="object", properties=fields, required=required.split(), additionalProperties=False)
    SCHEMAS[name] = schema
    TOOLS[name] = dict(name=name, description=description, inputSchema=schema,
                       annotations=dict(readOnlyHint=not write,
                                        destructiveHint=write and name not in ("create_file","create_directory","copy_file","desktop_request"),
                                        openWorldHint=name in ("start_process","start_command_batch","send_input",
                                                               "desktop_click","desktop_type","desktop_key","credential_query"),
                                        idempotentHint=not write))


path_arg = string(500)
session = string(32, pattern="^[0-9a-f]{32}$")
revision = string(64, pattern="^[0-9a-f]{64}$")
wait = number(0, 5000)
wait_mode = string(10,enum=["completion","output"])
tool("system_info", "Show Windows version and workspace. diagnostics=true adds a bounded, redacted application health report without arguments or output. Local approval or file-access grant required.",diagnostics=dict(type="boolean"))
tool("list_directory", "List a relative folder, default root. Continue using offset.", path=path_arg, offset=number(0, 1000000))
tool("create_directory", "Create a relative directory including missing parents.", "path", write=True, path=path_arg)
tool("read_file", "Read UTF-8 text up to 1 MiB with SHA-256 and character offset, or use byte_offset=0 for bounded byte pages of larger files. Continue byte pages with next_byte_offset and expected_revision. Page revision is metadata, not content SHA-256.", "path",
     path=path_arg, offset=number(0, MAX_FILE), byte_offset=number(0,2**53-1),
     byte_count=number(4,65536),expected_revision=revision)
tool("create_file", "Create a new UTF-8 file. Never overwrites. Parent directory must exist.", "path text",
     write=True, path=path_arg, text=string(65536))
tool("edit_file", "Replace a unique exact text fragment. Pass sha256 from read_file or create_file. Keep original newlines.",
     "path sha256 old new", write=True, path=path_arg, sha256=revision, old=string(65536,minLength=1), new=string(65536))
tool("search_files", "Literal case-insensitive search in file names or UTF-8 lines. Use paged=true for resumable search; repeat query, path, mode with next_cursor as cursor. Bounded to 3000 entries and 50 matches by default per page; limit up to 200 names or 100 content matches. Not a filesystem snapshot.",
     "query", query=string(256,minLength=1), path=path_arg, mode=string(7,enum=["name","content"]),
     paged=dict(type="boolean"),cursor=session,max_matches=number(1,200))
tool("start_process", "Run one Windows PowerShell or CMD command as the Windows user, including Git, builds or tests. "
     "Working directory is relative. Not sandboxed. Returns session and output. For verbose builds/tests, summary=true returns diagnostics and a short tail instead of raw output. Combined pipe only, omit max_bytes. Use read_output from cursor 0 for retained raw text. Optional wait_mode=output returns on new output or completion. Supply exactly one of command (CMD/ConPTY max 8000 characters, PowerShell pipe commands over 8000 automatically use script mode) or script (PowerShell pipe only, up to 96000 UTF-16 units, separate positional string script_args). Script mode uses terminating errors and exit/LASTEXITCODE. No temporary script file. Optional output_mode=separate for pipe sessions returns stdout initially and independent stderr pages via read_output. Optional operation_id: unique 32 lowercase hex digits, reserved per project in the local receipt database. Check list_processes after response loss. Never send secrets.",
     "shell", write=True, summary=dict(type="boolean"), operation_id=session, shell=string(10,enum=["powershell","cmd"]), command=string(96000,minLength=1),
     script=string(96000,minLength=1),script_args=dict(type="array",items=string(2048),minItems=0,maxItems=32),
     cwd=path_arg, wait_ms=wait, max_bytes=number(4,65536),wait_mode=wait_mode,terminal_mode=string(6,enum=["pipe","conpty"]),output_mode=string(8,enum=["combined","separate"]))
tool("list_processes", "List only sessions started in this workspace, including recently finished processes. include_details=true adds process_info metadata for every session, without reading output. Pass operation_id to look up a durable receipt or recent=true for up to 24. A receipt is metadata only. Unknown outcomes must not be replayed.",operation_id=session,recent=dict(type="boolean"),include_details=dict(type="boolean"))
tool("read_output", "Read combined stdout/stderr by default. For separate pipe sessions specify stream=stdout or stderr with its own cursor; no combined stream is retained.  Pass previous cursor to continue, or 0 to replay retained buffer. max_bytes optionally increases page size up to 65536 (default 16384). wait_mode=output returns on new decodable output, gap, exit or timeout; default completion waits for exit or timeout. scan=true returns last 20 diagnostic lines and test summaries from retained output. contains selects a case-insensitive literal search. Omit wait and max_bytes for scans. Check skipped bytes, more and scan.complete_retained_range. Page continuously or use a project log for large output. plain_tail=true reads a bounded plain transcript with ANSI formatting removed, up to 80 lines of 512 characters. Use with session and optional stream only. It is not a full terminal emulator.",
     "session", plain_tail=dict(type="boolean"),scan=dict(type="boolean"),contains=string(128,minLength=1), session=session, cursor=number(0,2**53-1), wait_ms=wait,max_bytes=number(4,65536),wait_mode=wait_mode,stream=string(8,enum=["combined","stdout","stderr"]))
tool("send_input", "Send literal UTF-8 input to this process. Include newline if needed. Optionally close stdin. Automatic control applies only to sessions launched under the current Windows trust grant. Never send secrets.",
     "session text", write=True, session=session, text=string(8192), eof=dict(type="boolean"),
     resize=dict(type="object",required=["cols","rows"],additionalProperties=False,
                 properties=dict(cols=number(20,240),rows=number(5,100))))
tool("stop_process", "Terminate this session's Windows Job including descendants.", "session", write=True, session=session)


tool("file_info","Get metadata for a permitted relative file or directory.", "path", path=path_arg)
tool("file_hash","SHA-256 of a regular file, up to 256 MiB, including binary files.", "path", path=path_arg)
tool("read_file_lines","Read UTF-8 by 1-based line number. Long lines are explicitly marked truncated; use read_file for character offsets.", "path", path=path_arg, start_line=number(1,MAX_FILE+1), lines=number(1,200))
tool("read_multiple_files","Read up to eight UTF-8 files in one call. Each result includes SHA-256 and a continuation offset.", "paths", paths=dict(type="array",items=path_arg,minItems=1,maxItems=8))
tool("directory_tree","Bounded directory tree, up to 300 results and four levels. Reports truncation.", path=path_arg, depth=number(1,4), limit=number(1,300))
tool("compare_files","Unified diff of two small UTF-8 files. Reports truncation.", "path other", path=path_arg, other=path_arg)
tool("replace_file","Replace a UTF-8 file with exact expected SHA-256. No creation.", "path sha256 text", write=True,path=path_arg,sha256=revision,text=string(65536))
tool("copy_file","Copy a small UTF-8 file to a new relative destination. Source SHA-256 required; never overwrites.", "path destination sha256", write=True,path=path_arg,destination=path_arg,sha256=revision)


extended_tools.register(tool,string,number,path_arg,revision)
project_tools.register(tool,string,number,path_arg,session)
credential_vault.register(tool,string)
desktop_tools.register(tool,string,number)
batch_tools.register(tool,string,number,path_arg)
analysis_tools.register(tool,string,number,path_arg)
tool("recycle_file","Move one ordinary workspace file to local reversible project trash. Requires exact SHA-256 and local approval or explicit Windows trust. Never permanently deletes.", "path sha256",write=True,path=path_arg,sha256=revision)
tool("recycle_directory","Move one non-root ordinary workspace directory to local reversible project trash after checking its descendants. Up to 3000 entries; protected paths and links refused. Requires local approval or explicit Windows trust.", "path",write=True,path=path_arg)

import pro_tools as professional
professional.register_pro(tool,string,number)
plan_step=dict(type="object",required=["shell","command","cwd"],additionalProperties=False,
               properties=dict(shell=string(10,enum=["powershell","cmd"]),command=string(2000,minLength=1),
                               cwd=string(500,minLength=1),output_mode=string(8,enum=["combined","separate"])))
guard=dict(type="object",required=["path","sha256"],additionalProperties=False,properties=dict(path=path_arg,sha256=revision))
tool("start_command_batch","Either commands (1-6 simple CMD commands in one job) OR steps plus required operation_id (background ordered jobs, local approval or Windows trust, list_processes by operation_id). Steps stop on nonzero process exit. Explicitly propagate native failures in PowerShell. Optional guards check file hashes before each step. timeout_s applies to whole plan, default 1800. Not sandboxed. Never send secrets.",write=True,operation_id=session,
     steps=dict(type="array",items=plan_step,minItems=1,maxItems=12),guards=dict(type="array",items=guard,minItems=1,maxItems=8),timeout_s=number(1,14400),commands=dict(type="array",items=string(1200,minLength=1),minItems=1,maxItems=6),cwd=path_arg,wait_ms=wait,max_bytes=number(4,65536),wait_mode=wait_mode)
def validate_value(field,value):
    kind=field["type"]
    if kind=="object":
        if type(value) is not dict:
            raise ValueError("BAD_TYPE")
        if set(value)-field["properties"].keys() or set(field["required"])-value.keys():
            raise ValueError("BAD_FIELDS")
        for key,item in value.items():
            validate_value(field["properties"][key],item)
    elif kind=="array":
        if type(value) is not list or not field["minItems"]<=len(value)<=field["maxItems"]:
            raise ValueError("BAD_ARRAY")
        for item in value:
            validate_value(field["items"],item)
    else:
        if type(value) is not {"string":str,"integer":int,"boolean":bool}[kind]:
            raise ValueError("BAD_TYPE")
        if kind=="integer" and not field["minimum"]<=value<=field["maximum"]:
            raise ValueError("BAD_RANGE")
        if kind=="string":
            value.encode("utf-8")
            if chr(0) in value or not field.get("minLength",0)<=len(value)<=field["maxLength"]:
                raise ValueError("BAD_TEXT")
            if "enum" in field and value not in field["enum"]:
                raise ValueError("BAD_OPTION")
            if "pattern" in field and not re.fullmatch(field["pattern"],value):
                raise ValueError("BAD_FORMAT")


def validate(name,args):
    if type(name) is not str or name not in SCHEMAS or type(args) is not dict:
        raise ValueError("BAD_CALL")
    if name=="start_process":
        from script_launch import normalize
        args=normalize(args)
    validate_value(SCHEMAS[name],args)
    if name in desktop_tools.NAMES:desktop_tools.validate_options(name,args)
    if name=="send_input" and "resize" in args and (args["text"]!="" or "eof" in args):
        raise ValueError("RESIZE_ONLY")
    if name=="read_output" and args.get("plain_tail") and set(args)-{"session","project","plain_tail","stream"}:
        raise ValueError("PLAIN_TAIL_NO_PAGING")
    if name=="start_command_batch":
        from task_runner import validate_plan
        validate_plan(args)
    if name=="start_process":
        if args.get("summary") and ("max_bytes" in args or args.get("terminal_mode")=="conpty" or args.get("output_mode")=="separate"):
            raise ValueError("SUMMARY_REQUIRES_COMBINED_PIPE_NO_SIZE")
        from script_launch import validate_script
        validate_script(args)
        if "command" in args and (len(args["command"])>8000 or not args["command"].strip()):
            raise ValueError("BAD_TEXT")
        if args.get("terminal_mode")=="conpty":
            if args.get("output_mode")=="separate":raise ValueError("SEPARATE_REQUIRES_PIPE")
            from pty_launch import spec
            spec(args["shell"],args["command"])


def safe_name(part):
    lower = part.casefold()
    return (part not in ("", ".", "..") and not os.path.isreserved(part)
            and not part.endswith((".", " ")) and ":" not in part and "~" not in part
            and lower not in {".git",".ssh",".aws",".local",".codex",".gnupg",".npmrc","config.json","desktop.ini",".lc-trash"}
            and not lower.startswith((".env",".lc-transfer-")) and not lower.endswith((".key",".pem",".dpapi",".pfx",".kdbx")))


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Workspace:
    def __init__(self, path):
        self.root = Path(path).absolute()
        if not self.root.is_dir() or self.root.resolve() != self.root or self.root.parent == self.root:
            raise ValueError("INVALID_ROOT")
        self.sessions = {}
        self.output_pins = {}
        self.vault=credential_vault.Vault()
        self.desktop=desktop_tools.Desktop()

    def path(self, rel=".", create=False):
        target = self.root
        if target.resolve() != target or not target.is_dir():
            raise ValueError("ROOT_CHANGED")
        if rel in (".",""):
            return target
        parts=rel.replace("\\","/").split("/")
        if not all(safe_name(part) for part in parts):
            raise ValueError("BLOCKED_PATH")
        for part in parts:
            target /= part
            try:
                meta = target.lstat()
            except FileNotFoundError:
                if create:
                    target.mkdir()
                continue
            if (meta.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or
                (not stat.S_ISDIR(meta.st_mode) and (meta.st_nlink != 1 or not stat.S_ISREG(meta.st_mode)))):
                raise ValueError("LINK_OR_SPECIAL_FILE")
        if not target.resolve().is_relative_to(self.root):
            raise ValueError("OUTSIDE_ROOT")
        return target

    def read(self, target):
        # Validate the opened object as well as the resolved path. The
        # directory is trusted against concurrent hostile substitution.
        def revision(file):
            return file_pages.fingerprint(file)
        with target.open("rb") as f:
            before=revision(f)
            # The opened handle already supplied the byte size. Avoid a
            # 1 MiB allocation per small file; keep a guard byte for growth.
            size=before[1]
            data=f.read(min(size,MAX_FILE)+1)
            if revision(f)!=before or len(data)!=min(size,MAX_FILE+1):
                raise ValueError("STALE_REVISION")
        if len(data)>MAX_FILE or b"\0" in data:
            raise ValueError("LARGE_OR_BINARY")
        return data, data.decode("utf-8")

    def directory_page(self,path,offset,limit):
        entries = []
        for item in path.iterdir():
            try:
                self.path(str(item.relative_to(self.root)))
            except (ValueError,OSError):
                continue
            entries.append(dict(name=item.name,directory=item.is_dir()))
            if len(entries)>offset+limit:
                break
        return dict(entries=entries[offset:offset+limit],next_offset=offset+limit if len(entries)>offset+limit else None)

    def search(self, folder, query, mode):
        todo, matches = [folder], []
        count = size = 0
        deadline = time.monotonic()+3
        while todo:
            with os.scandir(todo.pop()) as items:
                for item in items:
                    count += 1
                    if count>3000 or size>16*MAX_FILE or time.monotonic()>deadline:
                        return dict(matches=matches, truncated=True)
                    try:
                        # Non-paged searches do not report skipped entries.
                        # Always resolve directories and every returned path.
                        if (mode=="name" and query not in item.name.casefold()
                                and not item.is_dir(follow_symlinks=False)):
                            continue
                        rel = str(Path(item.path).relative_to(self.root))
                        path = self.path(rel)
                        meta=path.stat()
                        if stat.S_ISDIR(meta.st_mode):
                            if item.name != "node_modules":
                                todo.append(path)
                        elif mode == "name":
                            if query in item.name.casefold():
                                matches.append(dict(path=rel))
                        elif meta.st_size <= MAX_FILE:
                            size += meta.st_size
                            for n,line in search_pages.matching_lines(self.read(path)[1],query):
                                matches.append(dict(path=rel,line=n,text=line[:300]))
                                if len(matches)>=50:break
                    except (OSError,ValueError):
                        continue
                    if len(matches)>=50:
                        return dict(matches=matches,truncated=True)
        return dict(matches=matches,truncated=False)

    def tree(self, folder, depth, limit):
        rows=[]
        scanned=0
        deadline=time.monotonic()+3
        todo=[(folder,0)]
        truncated=False
        while todo:
            parent,level=todo.pop()
            with os.scandir(parent) as entries:
                for entry in entries:
                    scanned+=1
                    if scanned>3000 or time.monotonic()>deadline or len(rows)>=limit:
                        return dict(entries=rows,truncated=True)
                    rel=str(Path(entry.path).relative_to(self.root))
                    try:
                        p=self.path(rel)
                        directory=p.is_dir()
                        rows.append(dict(path=rel,directory=directory,depth=level+1))
                        if directory and level+1<depth and entry.name.casefold()!="node_modules":
                            todo.append((p,level+1))
                        elif directory:
                            truncated=True
                    except (OSError,ValueError):
                        continue
        return dict(entries=rows,truncated=truncated)

    def _start_managed_session(self,factory):
        # Local implementation seam only. Remote requests cannot choose a factory.
        if sum(not j.done.is_set() for j in self.sessions.values())>=6:
            raise ValueError("SIX_PROCESSES_RUNNING")
        if len(self.sessions)>=24:
            evict=next((k for k,v in self.sessions.items() if v.done.is_set() and not self.output_pins.get(k)),None)
            if evict is None:raise ValueError("SESSION_REGISTRY_BUSY")
            self.sessions.pop(evict).discard_output()
        key=secrets.token_hex(16)
        job=factory()
        self.sessions[key]=job
        return key,job

    def pin_output(self,key):
        # Caller holds service results_lock and project lane.
        job=self.sessions.get(key)
        if job is None:raise ValueError("UNKNOWN_SESSION")
        self.output_pins[key]=self.output_pins.get(key,0)+1
        return job

    def unpin_output(self,key,job):
        # Caller holds service results_lock. Identity must remain stable.
        if self.sessions.get(key) is not job or not self.output_pins.get(key):
            raise RuntimeError("OUTPUT_PIN_LOST")
        count=self.output_pins[key]-1
        if count:self.output_pins[key]=count
        else:del self.output_pins[key]

    def launch_command(self,name,args,*,allow_conpty=False):
        if args.get("terminal_mode")=="conpty" or args.get("output_mode")=="separate":
            return self._launch_command(name,args,allow_conpty=allow_conpty)
        from terminal_spool import combined_capture
        with combined_capture():
            return self._launch_command(name,args,allow_conpty=allow_conpty)

    def _launch_command(self,name,args,*,allow_conpty=False):
        if name=="start_process":
            from script_launch import normalize
            args=normalize(args)
        validate(name,args)
        if name not in ("start_process","start_command_batch"):
            raise ValueError("NOT_COMMAND")
        if name=="start_command_batch":
            if "steps" in args:raise ValueError("TASK_SERVICE_REQUIRED")
            commands=args["commands"]
            # Commands are displayed together for one owner decision.
            if any(not all(ch.isprintable() for ch in cmd) or cmd.count('"')%2 or any(ch in cmd for ch in ('&','|','<','>','^','%','!','(',')')) for cmd in commands):
                raise ValueError("BATCH_SIMPLE_COMMANDS_ONLY")
            args=dict(shell="cmd",command=" && ".join(commands),cwd=args.get("cwd","."),wait_ms=args.get("wait_ms",900),max_bytes=args.get("max_bytes",16384),wait_mode=args.get("wait_mode","completion"))
        validate("start_process",args)
        if args.get("terminal_mode")=="conpty":
            if allow_conpty is not True:raise ValueError("CONPTY_DISABLED")
            from pty_launch import spec
            from pty_session_fixture import Session
            command=spec(args["shell"],args["command"])
            cwd=self.path(args.get("cwd","."))
            return self._start_managed_session(lambda:Session(cwd,command=command))
        if "script" in args:
            from script_launch import launch
            argv,env=launch(args)
            cwd=self.path(args.get("cwd","."))
            return self._start_managed_session(lambda:Job(argv,cwd,env,separate_output=True) if args.get("output_mode")=="separate" else Job(argv,cwd,env))
        system = Path(os.environ["SystemRoot"])/"System32"
        if args["shell"]=="powershell":
            argv = [str(system/"WindowsPowerShell/v1.0/powershell.exe"), "-NoLogo","-NoProfile","-Command",
                    "[Console]::OutputEncoding=[Console]::InputEncoding=[Text.UTF8Encoding]::new($false); " + args["command"]]
        else:
            argv = f'"{system / "cmd.exe"}" /d /s /c "{args["command"]}"'
        key,job=self._start_managed_session(lambda:Job(argv,self.path(args.get("cwd",".")),separate_output=True) if args.get("output_mode")=="separate" else Job(argv,self.path(args.get("cwd","."))))
        return key,job

    @staticmethod
    def output_page(job,args,*,initial=False,stopping=False):
        stream=args.get("stream")
        opts={}
        if getattr(job,"separate_output",False) is True:
            opts["stream"]="stdout" if initial or stopping else stream
        elif stream not in (None,"combined"):
            raise ValueError("OUTPUT_STREAM_UNAVAILABLE")
        return job.output(args.get("cursor",0),args.get("wait_ms",900 if initial else 0),args.get("max_bytes",16384),args.get("wait_mode","completion"),**opts)

    @staticmethod
    def initial_output(key,job,args):
        page=Workspace.output_page(job,args,initial=True)
        if args.get("summary"):
            from output_digest import scan
            try:
                compact=scan(Workspace,job,{},with_tail=True)
            except (ValueError,RuntimeError,OSError):
                # The launch already happened. Preserve its handle even if diagnostics expire.
                return dict(session=key,summary_unavailable=True,**page)
            if "wait_reason" in page:compact["wait_reason"]=page["wait_reason"]
            return dict(session=key,raw_from_cursor=0,**compact)
        return dict(session=key,**page)

    def perform(self, name, args):
        validate(name,args)
        if name in ("start_process","start_command_batch"):
            key,job=self.launch_command(name,args)
            return self.initial_output(key,job,args)
        if name in professional.PRO_NAMES:return professional.pro_perform(self,name,args)
        if name in analysis_tools.NAMES:
            return analysis_tools.perform(self,name,args)
        if name in project_recycle.NAMES:
            return project_recycle.perform(self,name,args)
        if name in batch_tools.NAMES:
            return batch_tools.perform(self,name,args)
        if name in credential_vault.NAMES:
            return credential_vault.perform(self,name,args)
        if name in desktop_tools.NAMES:
            return desktop_tools.perform(self,name,args)
        if name in project_tools.NAMES:
            return project_tools.perform(self,name,args)
        if name in extended_tools.NAMES:
            return extended_tools.perform(self,name,args)
        path = self.path(args.get("path","."), name=="create_directory")
        offset = args.get("offset",0)
        if name=="system_info":
            return dict(system=platform.system(),version=platform.version(),cpus=os.cpu_count(),workspace=str(self.root))
        if name=="create_directory":
            return dict(directory=str(path.relative_to(self.root)),exists=path.is_dir())
        if name=="list_directory":
            return self.directory_page(path,offset,150)
        if name=="search_files":
            if args.get("paged") or "cursor" in args:
                return search_pages.search(self,path,args["query"].casefold(),args.get("mode","name"),args.get("cursor"),args.get("max_matches",50))
            if "max_matches" in args:raise ValueError("PAGED_SEARCH_REQUIRED")
            return self.search(path,args["query"].casefold(),args.get("mode","name"))
        if name=="file_info":
            info=path.stat()
            return dict(path=str(path.relative_to(self.root)),directory=path.is_dir(),
                        bytes=info.st_size if path.is_file() else None,modified_unix=info.st_mtime)
        if name=="file_hash":
            if not path.is_file():
                raise ValueError("NOT_FILE")
            from binary_transfer import Export,MAX_BYTES
            if path.stat().st_size>MAX_BYTES:raise ValueError("TOO_LARGE")
            with Export(self,args["path"]) as stream:
                return dict(bytes=stream.size,sha256=stream.sha256)
        if name=="read_file_lines":
            data,text=self.read(path)
            lines=text.splitlines(keepends=True)
            start=args.get("start_line",1)-1
            count=args.get("lines",100)
            result=[]
            used=0
            for line in lines[start:start+count]:
                clipped=line[:4096]
                if used+len(clipped)>16000:
                    break
                result.append(dict(line=start+len(result)+1,text=clipped,truncated=len(clipped)<len(line)))
                used+=len(clipped)
            end=start+len(result)
            return dict(lines=result,total_lines=len(lines),sha256=digest(data),next_line=end+1 if end<len(lines) else None)
        if name=="read_multiple_files":
            result=[]
            for rel in args["paths"]:
                try:
                    data,text=self.read(self.path(rel))
                    result.append(dict(path=rel,text=text[:8000],sha256=digest(data),next_offset=8000 if len(text)>8000 else None))
                except (OSError,ValueError) as e:
                    result.append(dict(path=rel,error=type(e).__name__))
            return dict(files=result)
        if name=="directory_tree":
            return self.tree(path,args.get("depth",3),args.get("limit",150))
        if name=="compare_files":
            a,at=self.read(path)
            b,bt=self.read(self.path(args["other"]))
            al,bl=at.splitlines(keepends=True),bt.splitlines(keepends=True)
            if max(len(a),len(b))>65536 or max(len(al),len(bl))>1000:
                raise ValueError("DIFF_TOO_LARGE")
            delta="".join(difflib.unified_diff(al,bl,fromfile=args["path"],tofile=args["other"]))
            return dict(diff=delta[:16000],truncated=len(delta)>16000,identical=a==b)
        if name=="copy_file":
            data,text=self.read(path)
            if digest(data)!=args["sha256"]:
                raise ValueError("STALE_REVISION")
            return self.perform("create_file",dict(path=args["destination"],text=text))
        if name=="read_file":
            if "byte_offset" in args:
                if "offset" in args:raise ValueError("MIXED_OFFSETS")
                return file_pages.read_page(self,args["path"],args)
            if "byte_count" in args or "expected_revision" in args:raise ValueError("BYTE_OFFSET_REQUIRED")
            data,text = self.read(path)
            return dict(text=text[offset:offset+16000],sha256=digest(data),
                        next_offset=offset+16000 if len(text)>offset+16000 else None)
        if name in {"create_file","edit_file","replace_file"}:
            if name!="create_file":
                original,text = self.read(path)
                if digest(original)!=args["sha256"]:
                    raise ValueError("STALE_REVISION")
                if name=="replace_file":
                    data=args["text"].encode()
                else:
                    if text.count(args["old"])!=1:
                        raise ValueError("MATCH_MUST_BE_UNIQUE")
                    data = text.replace(args["old"],args["new"],1).encode()
            else:
                data = args["text"].encode()
            return self.commit_text(args["path"],data,None if name=="create_file" else original)
        if name=="list_processes":
            if args.get("include_details"):
                rows=[project_tools.perform(self,"process_info",dict(session=k)) for k in self.sessions]
            else:
                rows=[project_tools.session_summary(k,v) for k,v in self.sessions.items()]
            for row in rows:
                marker=getattr(self.sessions[row["session"]],"operation_id",None)
                if isinstance(marker,str):row["operation_id"]=marker
            return dict(sessions=rows)
        job = self.sessions.get(args["session"])
        if job is None:
            raise ValueError("UNKNOWN_SESSION")
        if name=="send_input":
            if "resize" in args:
                if getattr(type(job),"terminal_mode",None)!="conpty":raise ValueError("RESIZE_REQUIRES_CONPTY")
                return dict(job.resize(**args["resize"]),requested_size=args["resize"])
            result=job.send(args["text"],args.get("eof",False))
            return result if isinstance(result,dict) else dict(queued=True)
        if name=="stop_process":
            job.stop()
        return self.output_page(job,args,stopping=name=="stop_process")

    def commit_text(self,rel,data,original=None):
        path=self.path(rel)
        if len(data)>MAX_FILE:
            raise ValueError("TOO_LARGE")
        tmp=path.with_name(".lc-"+secrets.token_hex(16)+".tmp")
        with tmp.open("xb") as f:
            try:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            except OSError:
                f.close()
                tmp.unlink(missing_ok=True)
                raise
        try:
            path=self.path(rel)
            if original is None:
                tmp.rename(path)
            else:
                if self.read(path)[0]!=original:
                    raise ValueError("STALE_REVISION")
                tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
        return dict(bytes=len(data),sha256=digest(data))

    def expire_output(self,now=None,ttl=1800):
        now=time.monotonic() if now is None else now
        for key,job in self.sessions.items():
            if self.output_pins.get(key):continue
            ended=getattr(job,"end_time",None)
            if job.done.is_set() and isinstance(ended,(float,int)) and now>=ended+ttl:
                job.discard_output()

    def close(self):
        uncertain=False
        try:search_pages.close(self)
        except (OSError,ValueError,RuntimeError):uncertain=True
        for job in self.sessions.values():
            try:
                if not job.done.is_set():job.stop()
                if job.done.is_set():job.discard_output()
                else:uncertain=True
            except (OSError,ValueError,RuntimeError):
                uncertain=True
        if uncertain:raise RuntimeError("WORKSPACE_CLOSE_UNCONFIRMED")
