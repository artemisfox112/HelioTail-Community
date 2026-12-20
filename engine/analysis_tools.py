"""Bounded read-only tools delegated to a fixed trusted worker."""
import json
import sys
from pathlib import Path
from winhost import Job

NAMES=frozenset({"pdf_info","read_pdf","media_info","check_source"})
def register(tool,string,number,path_arg):
    tool("pdf_info","Read page count and encryption state of a local PDF (up to 32 MiB). No OCR or execution of embedded code.","path",path=path_arg)
    tool("read_pdf","Extract text from one PDF page, with character offset and continuation. Text PDFs only, no OCR or rendering. Requires local pypdf 7.4.0.","path page",path=path_arg,page=number(1,5000),offset=number(0,10000000),characters=number(1,4000))
    tool("media_info","Read metadata only from WAV, FLAC, MP4, M4A or MOV headers. Includes MP4 sample entries, estimated mean FPS and moov position when available. No playback, transcoding, or network access.","path",path=path_arg)
    tool("check_source","Check syntax of local Python (.py/.pyw) or strict JSON (.json), up to 512 KiB. Does not execute project code.","path",path=path_arg)

def perform(w,name,args):
    p=w.path(args["path"])
    if not p.is_file():raise ValueError("NOT_FILE")
    worker=Path(__file__).resolve().with_name("analysis_worker.py")
    python=Path(sys.executable).with_name("python.exe")
    options={k:v for k,v in args.items() if k!="path"}
    job=Job([str(python),"-I",str(worker),name,str(p),json.dumps(options)],worker.parent,memory_limit=384*1024*1024)
    if not job.done.wait(10):
        job.stop()
        raise ValueError("ANALYSIS_TIMEOUT")
    out=job.output()
    if out["exit_code"]!=0 or out["skipped"] or out["more"]:raise ValueError("ANALYSIS_WORKER_FAILED")
    try:r=json.loads(out["output"])
    except (ValueError,TypeError):raise ValueError("ANALYSIS_WORKER_FAILED") from None
    if "error" in r:raise ValueError(r["error"])
    return r["result"]
