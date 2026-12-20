"""Fixed-purpose Git queries and process inspection. Manual approval retained.

Git is invoked by absolute path in a Windows Job, with no arbitrary command,
revision, options, or pathspec magic supplied by the remote caller. The local
Git installation and repository are trusted inputs, not an OS sandbox.
"""
import os
from pathlib import Path
import stat
import secrets
from winhost import Job, environment

NAMES=frozenset({"git_status","git_diff","git_log","git_branches","process_info"})
GIT=Path(os.environ["ProgramFiles"])/"Git"/"cmd"/"git.exe"

def register(tool,string,number,path_arg,session):
    tool("git_status","Inspect a local Git repository at its root. Includes staged, unstaged and untracked paths. Requires local approval or explicit Windows trust.",path=path_arg)
    tool("git_diff","Inspect staged or unstaged textual Git diff. No external diff or text conversion. Requires local approval or explicit Windows trust.",path=path_arg,staged=dict(type="boolean"))
    tool("git_log","Inspect recent commits on HEAD. Requires local approval or explicit Windows trust.",path=path_arg,count=number(1,50))
    tool("git_branches","List local branches and their commit IDs. Requires local approval or explicit Windows trust.",path=path_arg)
    tool("process_info","Inspect one managed session without reading output. Pipe mode includes observed timing, stdin state and Windows Job CPU/peak memory samples. Silence does not prove a hang; target input wait is unknown.","session",session=session)

def session_summary(key,job):
    if getattr(type(job),"terminal_mode",None)=="conpty":
        info=job.metadata()
        return dict(session=key,running=info["running"],exit_code=info["exit_code"],
                    terminal_mode=info["terminal_mode"],failure=info["failure"])
    running=not job.done.is_set()
    return dict(session=key,running=running,exit_code=None if running else job.proc.returncode,**({"output_mode":"separate"} if getattr(job,"separate_output",False) is True else {}))


def assess(info):
    info["long_silence"]=bool(info["running"] and (info.get("output_quiet_ms") or 0)>=120000)
    if info["long_silence"]:
        info["next_check"]="Inspect tail and CPU changes or prompt. Silence alone is not a hang. Do not restart or stop automatically."
    return info

def perform(w,name,args):
    if name=="process_info":
        j=w.sessions.get(args["session"])
        if j is None:raise ValueError("UNKNOWN_SESSION")
        if getattr(type(j),"terminal_mode",None)=="conpty":
            return assess(dict(session=args["session"],**j.metadata()))
        with j.lock:
            return assess(dict(session=args["session"],running=not j.done.is_set(),exit_code=j.proc.returncode if j.done.is_set() else None,
                        retained_bytes=j.spool.retained,first_cursor=j.spool.begin,last_cursor=j.spool.end,
                        input_error=getattr(j,"input_error",False),
                        storage_error=j.spool.storage_error,
                        storage_mode="expired" if j.spool.expired else "disk" if j.spool.file is not None else "memory" if j.spool.capacity else "unavailable",
                        output_expired=j.spool.expired,
                        storage_capacity_bytes=j.spool.capacity,**j.diagnostics(),**j.stream_metadata()))
    root=w.path(args.get("path","."))
    meta=root/".git"
    if not root.is_dir() or not meta.is_dir() or meta.resolve()!=meta or meta.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("GIT_ROOT_REQUIRED")
    # Refuse gitfile/worktree and linked .git layouts until independently reviewed.
    if not GIT.is_file():raise ValueError("GIT_NOT_INSTALLED")
    opts={
        "git_status":["status","--porcelain=v1","--branch","--untracked-files=normal","--ignore-submodules=all"],
        "git_diff":["diff","--no-ext-diff","--no-textconv","--no-color","--ignore-submodules=all"]+(["--cached"] if args.get("staged",False) else [])+["--"],
        "git_log":["log","-n",str(args.get("count",20)),"--no-decorate","--format=%h %ad %s","--date=iso-strict","HEAD","--"],
        "git_branches":["for-each-ref","--count=200","--format=%(refname:short) %(objectname:short)","refs/heads/"]
    }[name]
    env=environment()
    env.update(GIT_OPTIONAL_LOCKS="0",GIT_TERMINAL_PROMPT="0",GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL="NUL",GIT_NO_REPLACE_OBJECTS="1",GIT_PAGER="cat",GIT_ALLOW_PROTOCOL="")
    argv=[str(GIT),"--no-pager","-c","core.fsmonitor=false","-c","core.untrackedCache=false",
          "-c","core.hooksPath=NUL","-c","core.quotePath=false","-c","core.attributesFile=NUL",
          "-c","diff.external=","-c","log.showSignature=false",*opts]
    # Keep custody in the same registry used by ordinary process sessions.
    if sum(not j.done.is_set() for j in w.sessions.values())>=6:
        raise ValueError("SIX_PROCESSES_RUNNING")
    if len(w.sessions)>=24:
        finished=next((k for k,j in w.sessions.items() if j.done.is_set()),None)
        if finished is None:raise ValueError("SESSION_CAPACITY")
        w.sessions.pop(finished).discard_output()
    key=secrets.token_hex(16)
    job=Job(argv,root,env)
    w.sessions[key]=job
    job.done.wait(7)
    if not job.done.is_set():
        # Report uncertain terminal state with a retained session, never retry.
        try:
            job.stop()
        except OSError:
            pass
        return dict(session=key,running=not job.done.is_set(),timed_out=True,
                    exit_code=job.proc.returncode if job.done.is_set() else None,
                    repository=str(root.relative_to(w.root)))
    r=job.output(0,0)
    return dict(session=key,running=False,output=r["output"],exit_code=r["exit_code"],
                cursor=r["cursor"],truncated=r["more"] or r["skipped"]>0,
                repository=str(root.relative_to(w.root)))
