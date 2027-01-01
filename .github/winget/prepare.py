"""Prepare one validated WinGet manifest set for a published HelioTail release."""
from pathlib import Path
import subprocess as sp, json, os, sys, re, hashlib, urllib.request as u, tempfile
api='https://api.github.com/repos/'
src='artemisfox112/HelioTail-Community'
path='manifests/a/ArtemisFox/HelioTail'
def get(url):
    if url.startswith('https://api.github.com/'):
        url=u.Request(url,headers={'Authorization':'Bearer '+os.environ['GH_TOKEN']})
    with u.urlopen(url,timeout=40) as response:
        return json.load(response)
def check(test,msg):
    if not test: raise RuntimeError(msg)
def key(s):
    m=re.fullmatch(r'(\d+)\.(\d+)\.(\d+)(?:-beta\.(\d+)(?:\.(\d+))?)?',s)
    check(m,'Review version format')
    return (*map(int,m.groups()[:3]),int(m[4] is None),int(m[4] or 0),int(m[5] or 0))
def prepare(v):
    key(v)
    release=get(api+src+'/releases/tags/v'+v)
    check(not release['draft'] and release['tag_name']=='v'+v,'Not published')
    base=api+'microsoft/winget-pkgs/contents/'+path
    versions=[x['name'] for x in get(base) if x['type']=='dir']
    old=max(versions,key=key)
    if key(v)<=key(old):return print('Already covered',old)
    title='ArtemisFox.HelioTail'
    own=get(api+'microsoft/winget-pkgs/pulls?state=all&head=artemisfox112:heliotail-'+v)
    if own:print('Existing submission',own[0]['html_url'],own[0]['state'])
    prs=get('https://api.github.com/search/issues?q=repo:microsoft/winget-pkgs+is:pr+is:open+HelioTail+in:title')
    if prs['total_count']:print('Pending',prs['items'][0]['html_url'])
    assets={x['name']:x for x in release['assets']}
    root='https://github.com/'+src+'/releases/download/v'+v+'/'
    with u.urlopen(root+'SHA256SUMS.txt',timeout=30) as f:
        sums=f.read().decode('ascii').splitlines()
    with tempfile.TemporaryDirectory() as work:
        digests={}
        for lang in ['en','ru']:
            name='HelioTail-Community-'+v+'-x64-'+lang+'.msi'
            check(assets[name]['browser_download_url']==root+name,'Unexpected URL')
            dest=Path(work)/name
            with u.urlopen(root+name,timeout=150) as resp:dest.write_bytes(resp.read())
            h=hashlib.sha256(dest.read_bytes()).hexdigest()
            check(h+'  '+name in sums and assets[name]['size']==dest.stat().st_size,'Hash or size mismatch')
            digests[lang]=h.upper()
        script="$ErrorActionPreference='Stop'\n$w=New-Object -ComObject WindowsInstaller.Installer\nGet-ChildItem *.msi | ForEach-Object {\n $db=$w.OpenDatabase($_.FullName,0)\n $query=$db.OpenView('SELECT * FROM Property')\n $query.Execute()\n $m=@{}\n while ($row=$query.Fetch()) {if ($row.StringData(1) -in 'ProductCode','UpgradeCode','ProductVersion','ProductLanguage','ARPDISPLAYVERSION'){$m[$row.StringData(1)]=$row.StringData(2)}}\n $m | ConvertTo-Json -Compress\n}"
        props=[json.loads(line) for line in sp.check_output(['powershell','-NoProfile','-Command',script],cwd=work,encoding='utf8').splitlines()]
        check(len(props)==2 and len({x['ProductCode'] for x in props})==1 and [x['ProductLanguage'] for x in props]==['1033','1049'],'Installer mismatch')
        check(all(x['ARPDISPLAYVERSION']==v and x['UpgradeCode']=='{7C9F3021-6BE7-4474-B482-62E6B132D9BB}' for x in props),'Upgrade path changed')
        folder=Path(__file__).resolve().parent/'prepared'/v
        folder.mkdir(parents=True,exist_ok=True)
        for suffix in ['.installer','.locale.en-US','.locale.ru-RU','']:
            name=title+suffix+'.yaml'
            with u.urlopen('https://raw.githubusercontent.com/microsoft/winget-pkgs/master/'+path+'/'+old+'/'+name,timeout=30) as f:
                s=f.read().decode('utf-8-sig').replace(old,v)
            if suffix=='.installer':
                check(props[0]['ProductCode'] not in s,'Product code reused')
                s,n=re.subn("ProductCode: '.*'","ProductCode: '"+props[0]['ProductCode']+"'",s)
                check(n==1,'ProductCode template changed')
                for lang,h in digests.items():
                    url=root+'HelioTail-Community-'+v+'-x64-'+lang+'.msi'
                    s,n=re.subn('('+re.escape(url)+r'\s+InstallerSha256: )[0-9A-Fa-f]+',lambda m:m[1]+h,s)
                    check(n==1,'Installer template changed')
            (folder/name).write_bytes(s.encode())
        result=sp.run(['winget','validate','--manifest',str(folder)],stdout=sp.PIPE,stderr=sp.STDOUT)
        output=result.stdout.decode('utf8', errors='replace')
        print(output)
        if result.returncode:
            # Older runners do not recognize Microsoft's 1.28 schema comment.
            lines=[line.strip() for line in output.splitlines() if line.strip()]
            check(result.returncode==2316632104 and len(lines)==5 and
                  lines[0]=='Manifest validation succeeded with warnings.' and
                  all(line.startswith('Manifest Warning: The schema header URL does not match the expected pattern. Value: # yaml-language-server: $schema=https://aka.ms/winget-manifest.') and '.1.28.0.schema.json Line: 1,' in line for line in lines[1:]), 'Unexpected validation diagnostic')
            for f in folder.glob('*.yaml'):
                kind=f.read_text(encoding='utf8').split('ManifestType: ')[1].splitlines()[0]
                header='# yaml-language-server: $schema=https://aka.ms/winget-manifest.'+kind+'.1.28.0.schema.json'
                check(f.read_text(encoding='utf8').splitlines()[0]==header,'Unexpected schema')
        print('Validated',folder)
        return not own and not prs['total_count'] and not prs['incomplete_results']
if __name__=='__main__':prepare(sys.argv[1])