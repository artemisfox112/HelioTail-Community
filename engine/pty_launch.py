"""Local ConPTY launch specification. Not an MCP tool or permission grant."""
import base64
import os
import subprocess
from pathlib import Path
from pty_protocol import encode,decode,payload,unpayload

CAP=8192

def spec(shell,command):
    if type(shell) is not str or shell not in ("cmd","powershell"):
        raise ValueError("BAD_SHELL")
    if type(command) is not str or not command.strip() or "\0" in command or len(command)>4096:
        raise ValueError("BAD_COMMAND")
    # Reject unpaired UTF-16 surrogates before creating a native process.
    command.encode("utf-16-le",errors="strict")
    result=dict(shell=shell,command=command)
    encode(result,CAP)
    return result

def pack(value):
    if type(value) is not dict or set(value)!={"shell","command"}:
        raise ValueError("BAD_LAUNCH_FIELDS")
    return payload(encode(spec(**value),CAP))

def unpack(value):
    obj=decode(unpayload(value,CAP),CAP)
    if type(obj) is not dict or set(obj)!={"shell","command"}:
        raise ValueError("BAD_LAUNCH_FIELDS")
    return spec(**obj)

def native(value):
    value=spec(**value)
    system=Path(os.environ["SystemRoot"])/"System32"
    command=value["command"]
    if value["shell"]=="cmd":
        exe=str(system/"cmd.exe")
        # Match the existing pipe backend's exact CMD quoting.
        line=f'"{exe}" /d /s /c "{command}"'
    else:
        exe=str(system/"WindowsPowerShell/v1.0/powershell.exe")
        source="[Console]::OutputEncoding=[Console]::InputEncoding=[Text.UTF8Encoding]::new($false); "+command
        encoded=base64.b64encode(source.encode("utf-16-le")).decode("ascii")
        line=subprocess.list2cmdline([exe,"-NoLogo","-NoProfile","-NonInteractive","-EncodedCommand",encoded])
    if len(line.encode("utf-16-le"))//2>=32767:
        raise ValueError("COMMAND_LINE_LIMIT")
    return exe,line
