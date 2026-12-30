"""Build offline per-user Windows x64 packages in a new disposable directory."""
from pathlib import Path
import base64
import csv
import hashlib
import io
import importlib.metadata as meta
import os
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET
import zipfile



ROOT=Path(__file__).resolve().parents[1]
OUT=Path(sys.argv[1]).resolve()
WIX=Path(sys.argv[2]).resolve()
PY=Path(sys.base_prefix)
VERSION="1.0.0-beta.18.1"
if not __debug__:raise RuntimeError("Run without optimization")
assert sys.platform=="win32" and sys.version_info[:3]==(3,13,15) and sys.maxsize>2**32
assert not OUT.is_relative_to(ROOT)
assert hashlib.sha256(WIX.read_bytes()).hexdigest()=="6ac824e1642d6f7277d0ed7ea09411a508f6116ba6fae0aa5f2c7daa2ff43d31"
OUT.mkdir()
os.environ.update(TEMP=str(OUT),TMP=str(OUT))
os.chdir(OUT)
with zipfile.ZipFile(WIX) as z:
    z.extractall("tools")
stage=OUT/"files"
stage.mkdir()


def add(name,source):
    p=stage/name
    assert p.resolve()==p and p.is_relative_to(stage) and not p.exists()
    p.parent.mkdir(parents=True,exist_ok=True)
    data=source if isinstance(source,bytes) else source.read_bytes()
    p.write_bytes(data)


runtime=WIX.parent/"tunnel-client-runtime-v0.0.23-windows-amd64.zip"
if hashlib.sha256(runtime.read_bytes()).hexdigest()!="8e3ec48552c29c9c5fe030c6217afbbf0c92550821ff56b06e1aa89157e983ad":
    raise ValueError("Unexpected tunnel runtime archive")
with zipfile.ZipFile(runtime) as bundle:
    for member in bundle.namelist():
        add("tunnel/"+member,bundle.read(member))

for name in ["community.py","usage_stats.py","privacy_view.py","configure.py","controls.py","clients.py","setup_view.py","chatgpt_link.py","projects.py","saved_connection.py","execution.py","management.py","updates.py","subsets.py",
             "LICENSE","THIRD_PARTY.md","CHANGELOG.md",
             "README.md","README.ru.md","CONTRIBUTING.md","docs/RELEASE.md","docs/TESTING.md","docs/QUICKSTART_TEAMS.md","docs/setup.png","SECURITY.md","locales/en.json","locales/ru.json"]:
    add(name,ROOT/name)
assert VERSION in (ROOT/"community.py").read_text("utf8")
for name in [
    'engine/pro_tools.py',
    'engine/agent_teams.py',
    'engine/team_view.py',
    'engine/team_connections.py',
    'engine/team_theme.py',
    'engine/team_room.py',
    'engine/team_avatar.py',
    'engine/team_room_view.py',
    'engine/team_clients.py',
    'engine/team_claude.py',
    'engine/team_desktop.py',
    'engine/team_presence.py',
    'engine/team_chat.py',
    'engine/team_auto.py',
    'engine/team_batch.py',
    'engine/team_backlog.py',
    'engine/team_backlog_view.py',
    'engine/team_schedule.py',
    'engine/team_handoff.py',
    'engine/team_failover.py',
    'engine/team_memory_guard.py',
    'engine/team_recovery.py',
    'engine/team_monitor.py',
    'engine/team_load.py',
    'engine/team_alerts.py',
    'engine/team_switch.py',
    'engine/team_checkpoint.py',
    'engine/team_parts.py',
    'engine/team_budget.py',
    'engine/team_local.py',
    'engine/team_budget_view.py',
    'engine/team_run_view.py',
    'engine/team_files.py',
    'engine/team_panel.py',
    'engine/team_discovery.py',
    'engine/team_planner.py',
    'engine/team_container.py',
    'engine/team_runtime.py',
    'engine/team_unittest.py',
    'engine/team_node.cjs',
    'engine/team_framework.cjs',
    'engine/team_changes.py',
    'engine/team_types.cjs',
    'engine/team_browser.py',
    'engine/team_npm.py',
    'engine/team_bundle.cjs',
    'engine/team_specs.py',
    'engine/team_specs.cjs',
    'engine/team_browser.cjs',
    'engine/test-plugins.lock',
    'engine/team_line.cjs',
    'engine/team_pytest.py',
    'engine/team_dependencies.py',
    'engine/test-wheels.lock',
    'docs/AGENT_TEAMS.md',
    'docs/assets/catalog.js',
    'docs/assets/catalog.test.cjs',
    'engine/team_tests.py',
    'engine/team_plan_view.py',
    'engine/team_summary.py',
    'engine/team_metrics.py',
    'engine/team_status.py',
    'engine/owner_report.py',
    'engine/link_health.py',
    'engine/team_terms.py',
    'engine/team_usage.py',
    'engine/analysis_tools.py',
    'engine/analysis_worker.py',
    'engine/batch_tools.py',
    'engine/binary_transfer.py',
    'engine/conpty_fixture.py',
    'engine/credential_vault.py',
    'engine/desktop_tools.py',
    'engine/extended_tools.py',
    'engine/file_pages.py',
    'engine/group_presets.py',
    'engine/input_watch.py',
    'engine/native_tray.py',
    'engine/output_digest.py',
    'engine/project_metadata.py',
    'engine/project_recycle.py',
    'engine/project_tools.py',
    'engine/protocol_host_fixture.py',
    'engine/protocol_worker_fixture.py',
    'engine/pty_integrity.py',
    'engine/pty_launch.py',
    'engine/pty_protocol.py',
    'engine/pty_session_fixture.py',
    'engine/script_launch.py',
    'engine/search_pages.py',
    'engine/task_runner.py',
    'engine/tool_help.py',
    'engine/compact_catalog.py',
    'engine/terminal_spool.py',
    'engine/terminal_text.py',
    'engine/window_elements.py',
    'engine/winhost.py',
    'engine/workspace.py'
]:
    add(name,ROOT/name)
for name in ["python.exe","pythonw.exe","python313.dll","python3.dll","vcruntime140.dll",
             "vcruntime140_1.dll","LICENSE.txt"]:
    add(name,PY/name)
add("python313._pth",b"python313.zip\r\nDLLs\r\nLib\r\n")
for p in (PY/"DLLs").iterdir():
    if p.suffix in (".dll",".pyd") and not ("test" in p.name or p.name.startswith("_ctypes_test")):
        add("DLLs/"+p.name,p)
for folder in ("tcl8","tcl8.6","tk8.6"):
    for p in (PY/"tcl"/folder).rglob("*"):
        if p.is_file() and "demos" not in p.parts:
            add(p.relative_to(PY),p)
with zipfile.ZipFile(stage/"python313.zip","w",zipfile.ZIP_DEFLATED) as z:
    for p in sorted(f for item in (PY/"Lib").iterdir() if item.name!="site-packages" for f in (item.rglob("*.py") if item.is_dir() else [item]) if f.suffix==".py"):
        rel=p.relative_to(PY/"Lib")
        if rel.parts[0] in ("site-packages","test","idlelib","venv","ensurepip","turtledemo","lib2to3"):
            continue
        if "test" not in rel.parts and "tests" not in rel.parts:
            z.write(p,rel.as_posix())
for req in (ROOT/"requirements.txt").read_text().splitlines():
    package,version=req.split("==")
    assert meta.version(package)==version
    for p in meta.files(package):
        if p.parts[0] in ("PIL","pypdf") and p.suffix in (".py",".pyd",".typed",".json"):
            path=Path(p.locate())
            assert p.hash and p.hash.mode=="sha256"
            assert base64.urlsafe_b64encode(hashlib.sha256(path.read_bytes()).digest()).decode().rstrip("=")==p.hash.value
            add("Lib/"+p.as_posix(),path)
        elif "licenses" in p.parts:
            add("notices/"+package+"/"+p.name,Path(p.locate()))
    assert (stage/"notices"/package/"LICENSE").is_file()
# Fail closed when the pinned runtime gains new dependencies or loses notices.
extra=(ROOT/"SUPPLEMENTAL-NOTICES.txt").read_bytes()
assert hashlib.sha256(extra).hexdigest()=="b54a24bf9258952b6bf430c7ca946f913007509a6c50cdf6cfa69b43a60ca263"
report=next((stage/"tunnel").glob("*licenses.txt"))
rows=[line.split("|") for line in report.read_text("utf8").splitlines() if line.endswith("|windows/amd64")]
assert len(rows)==69 and all(len(r)==6 and "\n"+r[4]+"\n" in extra.decode("utf8") for r in rows)
notices=[stage/n for n in ("LICENSE","THIRD_PARTY.md","LICENSE.txt","notices/Pillow/LICENSE","notices/pypdf/LICENSE",
                            "tcl/tk8.6/license.terms","tunnel/LICENSE","tunnel/NOTICE")]
notices.append(report)
# Ship wheel bytes outside the host import path. They are only unpacked into
# a disposable pytest runtime and are verified both at build and use time.
sys.path.insert(0,str(ROOT/"engine"))
from team_dependencies import PLUGINS, archives, js_archive, plugin_archives
add("test-js.zip",js_archive())
with zipfile.ZipFile(stage/"test-js.zip") as bundle:
    add("notices/TEST-JS-NOTICES.txt",bundle.read("TEST-JS-NOTICES.txt"))
notices.append(stage/"notices/TEST-JS-NOTICES.txt")
for wheel,data in (*archives(), *plugin_archives(PLUGINS)):
    add("test-wheels/"+wheel,data)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        # Older wheel metadata can keep a license directly in .dist-info.
        licenses=[n for n in archive.namelist() if not n.endswith("/") and
                  (".dist-info/licenses/" in n or
                   n.rpartition("/")[0].endswith(".dist-info") and
                   Path(n).name.upper().startswith(("LICENSE","LICENCE","COPYING","NOTICE")))]
        assert licenses,wheel
        for member in licenses:
            name="notices/"+wheel.split("-")[0]+"/"+Path(member).name
            add(name,archive.read(member))
            notices.append(stage/name)
combined=bytearray()
for p in notices:
    assert p.stat().st_size>100
    combined.extend(("\n\n===== "+p.relative_to(stage).as_posix()+" =====\n\n").encode())
    combined.extend(p.read_bytes().decode("utf-8-sig").encode())
combined.extend(b"\n\n"+extra)
add("THIRD-PARTY-NOTICES.txt",bytes(combined))
add("SUPPLEMENTAL-NOTICES.txt",extra)
for asset in ("App.ico","Tray.ico","App-256.png","Mark.png"):
    add("branding/"+asset,ROOT/"branding"/asset)
Path("LC.ico").write_bytes((ROOT/"branding"/"App.ico").read_bytes())
for lang,lcid,cp,culture in [("ru","1049","1251","ru-ru"),("en","1033","1252","en-us")]:
    ru=lang=="ru"
    product="HelioTail Community"
    doc=ET.Element("Wix",xmlns="http://schemas.microsoft.com/wix/2006/wi")
    sub=ET.SubElement
    app=sub(doc,"Product",Id="44F33E9A-173C-4814-90C3-5783FDBBD8D1",Name=product,Language=lcid,Codepage=cp,
            Version="0.10.19",Manufacturer="HelioTail Community",
            UpgradeCode="7C9F3021-6BE7-4474-B482-62E6B132D9BB")
    sub(app,"Package",InstallerVersion="500",Compressed="yes",InstallScope="perUser",
        InstallPrivileges="limited",Platform="x64",SummaryCodepage=cp)
    sub(app,"MajorUpgrade",DowngradeErrorMessage="Уже установлена более новая версия." if ru else "A newer version is installed.",
        Schedule="afterInstallInitialize")
    sub(app,"Media",Id="1",Cabinet="community.cab",EmbedCab="yes",CompressionLevel="high")
    sub(app,"Binary",Id="LC.ico",SourceFile="LC.ico")
    sub(app,"Icon",Id="LC.ico",SourceFile="LC.ico")
    for k,v in [("ARPPRODUCTICON","LC.ico"),("ARPNOMODIFY","1"),("ARPDISPLAYVERSION",VERSION),
                ("WIXUI_EXITDIALOGOPTIONALCHECKBOXTEXT","Открыть мастер подключения" if ru else "Open agent setup"),
                ("WIXUI_EXITDIALOGOPTIONALCHECKBOX","1")]:
        sub(app,"Property",Id=k,Value=v)
    target=sub(app,"Directory",Id="TARGETDIR",Name="SourceDir")
    local=sub(target,"Directory",Id="LocalAppDataFolder")
    base=sub(local,"Directory",Id="INSTALLDIR",Name="LocalCommander Community")
    menu=sub(target,"Directory",Id="ProgramMenuFolder")
    feature=sub(app,"Feature",Id="Main",Title=product,Level="1",Absent="disallow")
    dirs={stage:base}
    def ident(p):
        return hashlib.sha256(p.relative_to(stage).as_posix().encode()).hexdigest()[:26]
    def component(parent,key):
        c=sub(parent,"Component",Id="C"+key,Guid=str(uuid.uuid5(uuid.NAMESPACE_URL,"localcommander.community/windows/"+key)),Win64="yes")
        sub(c,"RegistryValue",Root="HKCU",Key=r"Software\LocalCommanderCommunity\Installer",Name=key,Type="integer",Value="1",KeyPath="yes")
        sub(feature,"ComponentRef",Id="C"+key)
        return c
    entries=[]
    for p in sorted(stage.rglob("*")):
        k=ident(p)
        if p.is_dir():
            dirs[p]=sub(dirs[p.parent],"Directory",Id="D"+k,Name=p.name)
            continue
        c=component(dirs[p.parent],k)
        fid="GuiPython" if p==stage/"pythonw.exe" else "F"+k
        sub(c,"File",Id=fid,Name=p.name,Source=str(p),Checksum="yes" if p.suffix in (".exe",".dll",".pyd") else "no")
        entries.append((fid,p.relative_to(stage).as_posix(),hashlib.sha256(p.read_bytes()).hexdigest()))
    for p,folder in dirs.items():
        sub(component(folder,"Dir"+ident(p)),"RemoveFolder",Id="R"+ident(p),On="uninstall")
    shortcut=component(menu,"StartMenu")
    args='-I -B "[INSTALLDIR]configure.py"'
    sub(shortcut,"Shortcut",Id="OpenLC",Name=product,Target="[INSTALLDIR]pythonw.exe",
        Arguments=args,WorkingDirectory="INSTALLDIR",Icon="LC.ico")
    sub(app,"CustomAction",Id="LaunchSetup",FileKey="GuiPython",ExeCommand=args,Execute="immediate",Return="asyncNoWait",Impersonate="yes")
    sub(app,"UIRef",Id="WixUI_Common")
    ui=sub(app,"UI")
    for style,size in [("Normal","9"),("Bigger","12"),("Title","10")]:
        sub(ui,"TextStyle",Id="WixUI_Font_"+style,FaceName="Segoe UI",Size=size,Bold="yes" if style=="Title" else "no")
    sub(ui,"Property",Id="DefaultUIFont",Value="WixUI_Font_Normal")
    for dlg in "ErrorDlg FatalError FilesInUse MsiRMFilesInUse PrepareDlg ProgressDlg ResumeDlg UserExit".split():
        sub(ui,"DialogRef",Id=dlg)
    def event(dialog,control,action,value,order="1",condition="1"):
        sub(ui,"Publish",Dialog=dialog,Control=control,Event=action,Value=value,Order=order).text=condition
    event("ExitDialog","Finish","DoAction","LaunchSetup","1",'WIXUI_EXITDIALOGOPTIONALCHECKBOX = 1 AND NOT Installed AND NOT REMOVE')
    event("ExitDialog","Finish","EndDialog","Return","999")
    event("MaintenanceWelcomeDlg","Next","NewDialog","MaintenanceTypeDlg")
    for b in ("RepairButton","RemoveButton"):
        event("MaintenanceTypeDlg",b,"NewDialog","VerifyReadyDlg")
    event("MaintenanceTypeDlg","Back","NewDialog","MaintenanceWelcomeDlg")
    event("VerifyReadyDlg","Back","NewDialog","MaintenanceTypeDlg")
    welcome=sub(ui,"Dialog",Id="FirstRun",Width="370",Height="279",Title=product)
    def control(key,kind,x,y,w,h,txt,**kw):
        return sub(welcome,"Control",Id=key,Type=kind,X=str(x),Y=str(y),Width=str(w),Height=str(h),Text=txt,**kw)
    control("Logo","Icon",20,20,36,36,"LC.ico",IconSize="32",FixedSize="yes")
    control("Title","Text",62,21,298,23,"{\\WixUI_Font_Bigger}HelioTail Community")
    control("Version","Text",62,46,285,17,"Windows x64   /   "+VERSION)
    control("Info","Text",22,77,328,52,
        "Программа установится для вашей учётной записи Windows. Python и библиотеки уже в комплекте. После установки выберите агента и папку проекта в мастере подключения." if ru else
        "Install for your Windows account. Python and the required libraries are included. After installation, choose your agent and project folder in the setup wizard.")
    control("RuntimeTerms","Text",22,134,328,94,
        "Устанавливая программу, вы соглашаетесь соблюдать условия Microsoft для компонентов Visual C++. Сохраняйте уведомления об авторстве. Не используйте компоненты вне платформ Microsoft, во вредоносных, обманных или незаконных программах. Не создавайте впечатление, что Microsoft одобряет продукт. Условия для распространителей см. в THIRD_PARTY.md." if ru else
        "By installing, you agree to the Microsoft runtime terms. Keep all notices intact. Use Microsoft components only on Microsoft platforms. Do not include them in malicious, deceptive or unlawful programs or imply Microsoft endorsement. See THIRD_PARTY.md for redistribution conditions.")
    control("Install","PushButton",175,237,89,25,"Установить" if ru else "Install",Default="yes")
    control("Cancel","PushButton",272,237,78,25,"Отмена" if ru else "Cancel",Cancel="yes")
    event("FirstRun","Install","EndDialog","Return")
    event("FirstRun","Cancel","EndDialog","Exit")
    sub(sub(ui,"InstallUISequence"),"Show",Dialog="FirstRun",Before="ProgressDlg").text="NOT Installed"
    ET.ElementTree(doc).write(lang+".wxs",encoding="utf-8",xml_declaration=True)
    with open("files.csv","w",encoding="utf-8",newline="") as f:
        csv.writer(f).writerows(entries)
    subprocess.run(["tools/candle.exe","-nologo","-arch","x64",lang+".wxs"],check=True)
    subprocess.run(["tools/light.exe","-nologo","-sval","-spdb","-ext","WixUIExtension",
                    "-cultures:"+culture,"-out",f"HelioTail-Community-{VERSION}-x64-{lang}.msi",lang+".wixobj"],check=True)
