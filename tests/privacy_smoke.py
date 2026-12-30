"""Real Windows file/tool and process checks. Disposable profile, no network."""
from contextlib import closing
from pathlib import Path
import tempfile, datetime, os, sys, subprocess, json, time, sqlite3
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

with tempfile.TemporaryDirectory() as work:
    os.environ['LOCALAPPDATA']=work
    import community, usage_stats as u
    u._schedule=lambda:None
    assert u._path().resolve().is_relative_to(Path(work).resolve())
    project=Path(work)/'PRIVATE-project'
    project.mkdir()
    name='PRIVATE.md'
    (project/name).write_bytes((ROOT/'ROADMAP.md').read_bytes()+b'\nPRIVATE@example.invalid\n')
    class Owner:
        def review(self,action,args):
            return action=='start_process' and args.get('command')==cmd
    cmd='findstr /c:"beta.18.1" PRIVATE.md'
    service=community.Local(project,'develop',owner=Owner(),persistent=True)
    try:
        read=lambda:service.call('read_file',{'path':name})
        assert 'beta.18.1' in str(read())
        assert not u._path().exists()
        u.choose(False)
        read()
        assert not u.preview()
        u.choose(True)
        read()
        result=service.call('start_process',dict(command=cmd,shell='cmd'))
        for job in list(service.ws.sessions.values()):assert job.done.wait(10)
        for i in range(60):
            with closing(sqlite3.connect(u._path())) as conn:
                if conn.execute("SELECT n FROM counts WHERE metric='commands'").fetchone()==(1,):break
            time.sleep(.1)
        else:raise AssertionError(str(result)[:140])
        child='import sys;sys.path.insert(0,'+repr(str(ROOT))+');import community, usage_stats as u;u.record("commands")'
        jobs=[subprocess.Popen([sys.executable,'-I','-B','-c',child]) for _ in range(4)]
        assert all(j.wait(timeout=15)==0 for j in jobs)
        tomorrow=u.today()+datetime.timedelta(days=1)
        with patch.object(u,'today',return_value=tomorrow):
            rows=u.preview()
            print(rows,flush=True)
            assert {r['metric']:r['count'] for r in rows}==dict(first=1,week=1,day=1,month=1,commands=5)
            assert len(rows)==5
            with patch.object(u.http.client,'HTTPSConnection') as transport:
                for row in rows:u._post(row)
                for call,row in zip(transport.return_value.request.call_args_list,rows,strict=True):
                    method,path,data,h=call.args
                    assert (method,path,h)==('POST','/v1/count',{'Content-Type':'application/json'})
                    assert json.loads(data)==row and set(row)=={'version','metric','count','day'}
                    assert b'PRIVATE' not in data and b'findstr' not in data
        assert b'PRIVATE' not in u._path().read_bytes()
        u.choose(False)
        assert not u.preview()
        with patch.object(u,'_path',side_effect=OSError('offline')):
            assert 'beta.18.1' in str(read())
        print('PRIVACY_SMOKE_OK')
    finally:service.close()
