"""Loopback-only tunnel observations. The journal stores no command or connection text."""
import ctypes
import http.client
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time

LIMIT=100
LOG="tunnel-health.json"
LAG=45
_LOCAL_ERRORS=(OSError,ValueError,TypeError,OverflowError,RecursionError,RuntimeError)
_METRIC=re.compile(r'commands_poll_(last_successful_timestamp_seconds|errors_total)'
                   r'(?:\{.*\})?\s+([^\s]+)(?:\s+\d+)?')


def _route():
    # Windows consults the IPv4 routing table for a documentation-only address.
    # No DNS, sockets or external probes. IPv6 can work without an IPv4 route.
    if os.name!="nt":
        return None
    try:
        index=ctypes.c_ulong()
        target=int.from_bytes(bytes((192,0,2,1)),"little")
        code=ctypes.windll.iphlpapi.GetBestInterface(target,ctypes.byref(index))
        return True if code==0 else False if code==1231 else None
    except (OSError,AttributeError,ctypes.ArgumentError):
        return None


def _read(path,limit):
    if path.resolve(strict=True)!=path or not path.is_file() or path.stat().st_nlink!=1:
        raise ValueError()
    with path.open("rb") as stream:
        raw=stream.read(limit+1)
    if len(raw)>limit:
        raise ValueError()
    return raw.decode("utf8")


def _get(port,path,limit):
    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=.35)
    try:
        conn.request("GET",path)
        resp=conn.getresponse()
        data=resp.read(limit+1)
        if len(data)>limit:
            raise ValueError()
        return resp.status,data.decode("utf8")
    finally:
        conn.close()


def _metrics(text,now):
    last=errors=None
    for line in text.splitlines():
        match=_METRIC.fullmatch(line.strip())
        if not match:
            continue
        try:
            n=float(match[2])
        except ValueError:
            continue
        if not math.isfinite(n) or n<0:
            continue
        if match[1]=="errors_total":
            if n.is_integer() and n<=2**53:
                errors=(errors or 0)+int(n)
        elif 0<n<=now:
            last=max(last or 0,n)
    return (int(now-last) if last else None),errors


def probe(health):
    """Call from a worker. Missing metrics alone never turn a ready link into a failure."""
    row=dict(ready=False,control=None,mcp=None,route=_route(),age=None,errors=None)
    try:
        address=_read(Path(health),128).strip()
        match=re.fullmatch(r"http://127\.0\.0\.1:([0-9]{1,5})/?",address)
        if not match or not 1<=int(match[1])<=65535:
            raise ValueError()
        port=int(match[1])
    except FileNotFoundError:
        return dict(row,state="waiting")
    except _LOCAL_ERRORS:
        return dict(row,state="invalid")
    try:
        status,body=_get(port,"/health?details=true",65536)
    except (OSError,http.client.HTTPException):
        return dict(row,state="local")
    except ValueError:
        return dict(row,state="status")
    try:
        data=json.loads(body)
        components=data["components"]
        plane=components.get("control-plane",{}).get("status")
        child=components.get("mcp",{}).get("details",{}).get("child_state")
        row.update(control=plane=="ok" if isinstance(plane,str) else None,
                   mcp=child=="running" if isinstance(child,str) else None)
        row["ready"]=bool(status==200 and data.get("ready") is True and row["control"] and row["mcp"])
    except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
        return dict(row,state="status")
    try:
        code,text=_get(port,"/metrics",524288)
        if code==200:
            row["age"],row["errors"]=_metrics(text,time.time())
    except (OSError,ValueError,http.client.HTTPException):
        pass
    if row["mcp"] is False:
        state="mcp"
    elif row["control"] is False:
        state="control"
    elif not row["ready"]:
        state="status"
    else:
        state="slow" if (row["age"] or 0)>=LAG else "ok"
    return dict(row,state=state)


_LABEL={
    "idle":("Нет активного туннеля","No active tunnel"),
    "start":("Запуск туннеля","Starting tunnel"),
    "waiting":("Ожидание клиента туннеля","Waiting for tunnel client"),
    "invalid":("Адрес диагностики недоступен","Health address unavailable"),
    "local":("Клиент туннеля не отвечает","Tunnel client not responding"),
    "status":("Клиент не подтвердил готовность","Client has not confirmed readiness"),
    "mcp":("Сервер MCP не запущен","MCP server is not running"),
    "control":("Нет связи с сервисом туннеля","Tunnel service unavailable"),
    "slow":("Опрос задерживается","Polling delayed"),
    "ok":("Туннель готов","Tunnel ready"),
    "exit":("Клиент неожиданно завершился","Client exited unexpectedly"),
    "stop":("Туннель остановлен","Tunnel stopped"),
}
_HINT={
    "waiting":("Дождитесь запуска клиента.","Wait for the client to start."),
    "invalid":("Перезапустите подключение в HelioTail.","Restart the connection in HelioTail."),
    "local":("Проверьте, работает ли клиент на компьютере.","Check that the local tunnel client is running."),
    "status":("Дождитесь запуска обоих компонентов.","Wait for both components to start."),
    "mcp":("Проверьте доступ к проекту и запуск сервера MCP.","Check project access and MCP startup."),
    "control":("Проверьте сеть и настройки подключения.","Check the network and connection settings."),
    "slow":("Проверьте, растёт ли число ошибок опроса. Задержка сама по себе не означает обрыв.",
            "Check whether poll errors are increasing. A delay alone does not imply a disconnect."),
    "exit":("Проверьте предыдущее событие журнала и запустите туннель заново.",
            "Check the previous event and start the tunnel again."),
}


def _event(sample,stamp,recovered=False):
    # Apply the same strict allowlist on input and reload, never show raw exception strings.
    state=sample.get("state")
    if type(state)!=str or state not in _LABEL or type(stamp)!=int or not 0<stamp<2**32:
        raise ValueError()
    row=dict(state=state,time=stamp,recovered=recovered is True)
    for k in ("control","mcp","route"):
        row[k]=sample.get(k) if type(sample.get(k))==bool else None
    for k in ("age","errors"):
        n=sample.get(k)
        row[k]=n if type(n)==int and 0<=n<=2**53 else None
    return row


class Journal:
    """One foreground connection, updated on its UI thread after each worker result."""
    def __init__(self,base=None):
        self.path=Path(base)/LOG if base is not None else None
        self.rows=[]
        self.active=False
        self.current=None
        self.was_ready=False
        self.saved=False
        if self.path:
            try:
                rows=json.loads(_read(self.path,65536))
                if type(rows)==list:
                    self.rows=[_event(r,r.get("time"),r.get("recovered"))
                               for r in rows[-LIMIT:] if type(r)==dict]
                    self.saved=True
            except _LOCAL_ERRORS:
                pass

    def _save(self):
        self.saved=False
        if self.path is None:
            return True
        temp=None
        try:
            parent=self.path.parent
            if parent.resolve()!=parent:
                return False
            parent.mkdir(exist_ok=True)
            if self.path.is_symlink() or self.path.resolve()!=self.path:
                return False
            if self.path.exists() and (not self.path.is_file() or self.path.stat().st_nlink!=1):
                return False
            if not self.rows:
                self.path.unlink(missing_ok=True)
                return True
            with tempfile.NamedTemporaryFile("w",dir=parent,encoding="utf8",delete=False) as out:
                temp=Path(out.name)
                json.dump(self.rows,out,separators=(",",":"))
            os.replace(temp,self.path)
            self.saved=True
            return True
        except _LOCAL_ERRORS:
            return False
        finally:
            if temp is not None:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass

    def _add(self,sample):
        previous=self.current
        ok=sample["state"]=="ok"
        recovered=bool(ok and self.was_ready and previous and previous["state"]!="ok")
        row=self.current=_event(sample,int(time.time()),recovered)
        self.was_ready=self.was_ready or ok
        if previous and all(row[k]==previous[k] for k in ("state","control","mcp","errors","route")):
            return
        self.rows=(self.rows+[row])[-LIMIT:]
        self._save()

    def start(self):
        self.active=True
        self.was_ready=False
        self._add(dict(state="start"))

    def observe(self,sample):
        if self.active:
            self._add(sample)

    def stop(self,unexpected=False):
        if self.active:
            self.active=False
            self._add(dict(self.current,state="exit" if unexpected else "stop"))

    def clear(self):
        self.rows=[]
        if not self.active:
            self.current=None
        return self._save()

    def status(self,lang):
        return _LABEL[self.current["state"] if self.current else "idle"][lang!="ru"]

    def describe(self,lang):
        i=lang!="ru"
        def tr(ru,en):return (ru,en)[i]
        def field(v):return "—" if v is None else str(v)
        def flag(v):return "—" if v is None else tr("да","yes") if v else tr("нет","no")
        def stamp(r):return time.strftime("%d.%m %H:%M:%S",time.localtime(r["time"]))
        row=self.current or (self.rows[-1] if self.rows else None)
        if not row:
            return tr("Пока нет данных о подключении.","No connection samples yet.")
        head=tr("Последняя запись","Last record") if not self.active else tr("Сейчас","Current")
        out=[f'{head} · {stamp(row)} · {_LABEL[row["state"]][i]}']
        if row["state"] in _HINT:
            out.append(_HINT[row["state"]][i])
        out.extend(["",tr("Последние показатели","Last observations"),
                    tr("Сервис доступен","Service reachable")+" · "+flag(row["control"])+
                    "    "+tr("MCP работает","MCP running")+" · "+flag(row["mcp"]),
                    tr("Маршрут IPv4","IPv4 route")+" · "+flag(row["route"]),
                    tr("С успешного опроса, с","Seconds since successful poll")+" · "+field(row["age"])+
                    "    "+tr("Ошибок опроса","Poll errors")+" · "+field(row["errors"]),
                    tr("Прочерк означает отсутствие данных.","A dash means no data."),"",
                    tr("Последние изменения","Recent changes")])
        for r in reversed(self.rows[-12:]):
            label=tr("Связь восстановлена","Connection restored") if r["recovered"] else _LABEL[r["state"]][i]
            extra="" if r["errors"] is None else tr(" · ошибок "," · errors ")+str(r["errors"])
            out.append(f"{stamp(r)} · {label}{extra}")
        if not self.saved and self.rows:
            out.append(tr("Новые события доступны только в этом окне.","New events are only available in this window."))
        return "\n".join(out)
