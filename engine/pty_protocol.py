"""Bounded local ConPTY lab protocol. No network or MCP registration."""
import base64
import json

VERSION=1
REQUEST_CAP=8192
RESPONSE_CAP=16384
PAGE=8192
OPS={"poll","input","resize","close"}

def encode(obj,cap):
    raw=json.dumps(obj,ensure_ascii=True,separators=(",",":"),allow_nan=False).encode("ascii")+b"\n"
    if len(raw)>cap:raise ValueError("FRAME_LIMIT")
    return raw

def decode(raw,cap):
    if len(raw)>cap or not raw.endswith(b"\n"):raise ValueError("BAD_FRAME")
    def unique(pairs):
        obj={}
        for k,v in pairs:
            if k in obj:raise ValueError("DUPLICATE_FIELD")
            obj[k]=v
        return obj
    obj=json.loads(raw.decode("ascii"),object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ValueError("BAD_CONSTANT")))
    if type(obj) is not dict:raise ValueError("BAD_FRAME")
    return obj

def integer(x,lo,hi):
    return type(x) is int and lo<=x<=hi

def payload(data):
    return base64.b64encode(data).decode("ascii")

def unpayload(value,limit):
    if type(value) is not str or len(value)>4*((limit+2)//3):raise ValueError("BAD_PAYLOAD")
    raw=base64.b64decode(value,validate=True)
    if len(raw)>limit or payload(raw)!=value:raise ValueError("BAD_PAYLOAD")
    return raw

def request(obj,seq):
    if not integer(obj.get("v"),1,1) or not integer(obj.get("id"),seq,seq):raise ValueError("BAD_SEQUENCE")
    op=obj.get("op")
    if type(op) is not str or op not in OPS:raise ValueError("BAD_OP")
    fields={"v","id","op","cursor"}
    if not integer(obj.get("cursor"),0,2**53-1):raise ValueError("BAD_CURSOR")
    if op=="input":
        fields.add("data");unpayload(obj.get("data"),4096)
    if op=="resize":
        fields.update(("cols","rows"))
        if not integer(obj.get("cols"),20,240) or not integer(obj.get("rows"),5,100):raise ValueError("BAD_SIZE")
    if set(obj)!=fields:raise ValueError("BAD_FIELDS")
    return op

def response(obj,seq,cursor):
    fields={"v","id","state","start","end","latest","data","exit_code","reader_error"}
    if set(obj)!=fields or not integer(obj.get("v"),1,1) or not integer(obj.get("id"),seq,seq):raise ValueError("BAD_RESPONSE")
    if obj["state"] not in ("running","finished"):raise ValueError("BAD_STATE")
    if not all(integer(obj[k],0,2**53-1) for k in ("start","end","latest")):raise ValueError("BAD_CURSOR")
    if not cursor<=obj["start"]<=obj["end"]<=obj["latest"]:raise ValueError("BAD_CURSOR")
    data=unpayload(obj["data"],PAGE)
    if len(data)!=obj["end"]-obj["start"]:raise ValueError("BAD_LENGTH")
    if obj["state"]=="running":
        if obj["exit_code"] is not None:raise ValueError("EARLY_EXIT_CODE")
    elif not integer(obj["exit_code"],0,2**32-1):raise ValueError("BAD_EXIT_CODE")
    if obj["reader_error"] is not None and not integer(obj["reader_error"],1,2**32-1):raise ValueError("BAD_READER_ERROR")
    return data
