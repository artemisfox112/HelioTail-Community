"""Bounded PowerShell script mode: payload is data, never CLI interpolation."""
import json
from pathlib import Path
import os
from winhost import environment

SCRIPT_LIMIT=96000
ARG_LIMIT=4096
SOURCE_ENV="LC_SCRIPT_SOURCE"
ARGS_ENV="LC_SCRIPT_ARGS"
RUNNER=(
    "[Console]::OutputEncoding=[Console]::InputEncoding=[Text.UTF8Encoding]::new($false); "
    "$ErrorActionPreference='Stop'; "
    "$lcSource=[Environment]::GetEnvironmentVariable('LC_SCRIPT_SOURCE','Process'); "
    "for($lcPart=1;$lcPart -lt 8;$lcPart++){"
    "$lcName='LC_SCRIPT_SOURCE_'+$lcPart; "
    "$lcValue=[Environment]::GetEnvironmentVariable($lcName,'Process'); "
    "if($null -eq $lcValue){break}; $lcSource+=$lcValue; "
    "[Environment]::SetEnvironmentVariable($lcName,$null,'Process') }; "
    "Remove-Variable lcValue,lcName,lcPart -ErrorAction SilentlyContinue; "
    "$lcJson=[Environment]::GetEnvironmentVariable('LC_SCRIPT_ARGS','Process'); "
    "[Environment]::SetEnvironmentVariable('LC_SCRIPT_SOURCE',$null,'Process'); "
    "[Environment]::SetEnvironmentVariable('LC_SCRIPT_ARGS',$null,'Process'); "
    "[object[]]$lcArguments=ConvertFrom-Json -InputObject $lcJson; "
    "$global:LASTEXITCODE=0; "
    "& ([ScriptBlock]::Create($lcSource)) @lcArguments; "
    "if (-not $?) { exit 1 }; exit $LASTEXITCODE"
)

def units(value):
    return len(value.encode("utf-16-le"))//2

def validate_script(args):
    if "script" not in args:
        if "command" not in args or "script_args" in args:raise ValueError("BAD_COMMAND_FIELDS")
        return
    if "command" in args or args["shell"]!="powershell" or args.get("terminal_mode","pipe")!="pipe":
        raise ValueError("SCRIPT_REQUIRES_POWERSHELL_PIPE")
    source=args["script"]
    if not source.strip() or units(source)>SCRIPT_LIMIT:raise ValueError("SCRIPT_LIMIT")
    raw=json.dumps(args.get("script_args",[]),ensure_ascii=False,separators=(",",":"))
    if units(raw)>ARG_LIMIT:raise ValueError("SCRIPT_ARGUMENT_LIMIT")

def launch(args):
    validate_script(args)
    if "script" not in args:raise ValueError("SCRIPT_REQUIRED")
    env=environment()
    # A Unicode environment block can hold multiple short entries. Keep each
    # below the per-variable limit even for non-BMP text. One child, one script.
    source=args["script"]
    for i,offset in enumerate(range(0,len(source),12000)):
        env[SOURCE_ENV if not i else SOURCE_ENV+"_"+str(i)]=source[offset:offset+12000]
    env[ARGS_ENV]=json.dumps(args.get("script_args",[]),ensure_ascii=False,separators=(",",":"))
    exe=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    return [str(exe),"-NoLogo","-NoProfile","-Command",RUNNER],env

def normalize(args):
    # Normalize before authorization, deduplication and dispatch. No retry.
    if (type(args) is dict and args.get("shell")=="powershell" and args.get("terminal_mode","pipe")=="pipe"
            and "script" not in args and "script_args" not in args and type(args.get("command")) is str
            and len(args["command"])>8000):
        args=args.copy()
        args["script"]=args.pop("command")
    return args

def field_issue(args):
    # Only fixed schema names and counts can leave this function.
    if type(args) is not dict:return
    fields=[("command",1,8000),("script",1,SCRIPT_LIMIT),("operation_id",0,32),
            ("cwd",0,500),("project",1,128),("shell",0,10),("terminal_mode",0,6),
            ("output_mode",0,8),("wait_mode",0,10)]
    for key,lo,hi in fields:
        value=args.get(key)
        if type(value) is not str:continue
        size=units(value) if key=="script" else len(value)
        if chr(0) in value:return key,"nul",size,hi
        if size<lo or key in ("command","script") and not value.strip():return key,"empty",size,hi
        if size>hi:return key,"long",size,hi
    values=args.get("script_args")
    if type(values) is list and all(type(v) is str for v in values):
        for v in values:
            if chr(0) in v:return "script_args","nul",len(v),2048
            if len(v)>2048:return "script_args","long",len(v),2048
        size=units(json.dumps(values,ensure_ascii=False,separators=(",",":")))
        if size>ARG_LIMIT:return "script_args","long",size,ARG_LIMIT
