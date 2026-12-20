"""Read-only, bounded UI Automation queries for an owner-selected window."""
import json
import math
import os
from pathlib import Path
import subprocess
import time
from winhost import environment

# Only code shipped with this build is executed. No caller-supplied script,
# selectors or textual arguments. Standard input carries two local integers.
QUERY=r"""
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,WindowsBase
$hw=[long][Console]::ReadLine()
$owner=[int][Console]::ReadLine()
$root=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]::new($hw))
if(!$root -or $root.Current.ProcessId -ne $owner -or $root.Current.NativeWindowHandle -ne $hw){exit 2}
Add-Type -AssemblyName UIAutomationClientSideProviders
[System.Windows.Automation.ClientSettings]::RegisterClientSideProviders([UIAutomationClientsideProviders.UIAutomationClientSideProviders]::ClientSideProviderDescriptionTable)
$walker=[System.Windows.Automation.TreeWalker]::ControlViewWalker
$allowed=@('ControlType.Button','ControlType.TabItem','ControlType.RadioButton','ControlType.CheckBox','ControlType.Hyperlink','ControlType.MenuItem','ControlType.ComboBox')
$todo=[Collections.Queue]::new()
$todo.Enqueue($root)
$rows=[Collections.ArrayList]::new()
$count=0
while($todo.Count -gt 0 -and $count -lt 180 -and $rows.Count -lt 48){
  $node=$walker.GetFirstChild($todo.Dequeue())
  while($null -ne $node -and $count -lt 180 -and $rows.Count -lt 48){
    $count++
    $c=$node.Current
    if($c.ProcessId -eq $owner -and !$c.IsPassword -and !$c.IsOffscreen -and $c.IsEnabled){
      $role=$c.ControlType.ProgrammaticName
      if($role -in $allowed){
        $b=$c.BoundingRectangle
        if(!$b.IsEmpty -and $b.Width -ge 5 -and $b.Height -ge 5){
          $label=[string]$c.Name
          if($label.Length -le 96){
            [void]$rows.Add(@{role=$role.Substring(12);label=$label;rid=($node.GetRuntimeId() -join ',');box=@($b.Left,$b.Top,$b.Right,$b.Bottom)})
          }
        }
      }elseif($role -notin @('ControlType.Edit','ControlType.Window','ControlType.Text')){
        $todo.Enqueue($node)
      }
    }
    $node=$walker.GetNextSibling($node)
  }
}
$result=@{rows=$rows;partial=($count -ge 180 -or $rows.Count -ge 48)}
[Console]::Write((ConvertTo-Json -InputObject $result -Depth 5 -Compress))
"""
ROLES={"Button","TabItem","RadioButton","CheckBox","Hyperlink","MenuItem","ComboBox"}

# Chromium sometimes exposes only a pane until its accessibility tree is warm.
# Inspect metadata only. Never fetch the value of an edit control.
POINT_QUERY=QUERY.split("Add-Type -AssemblyName UIAutomationClientSideProviders")[0]+r"""
$mode=[Console]::ReadLine()
$x=[int][Console]::ReadLine()
$y=[int][Console]::ReadLine()
$point=[Windows.Point]::new($x,$y)
$walk=[System.Windows.Automation.TreeWalker]::RawViewWalker
function Belongs($el){
 for($k=0;$el -and $k -lt 48;$k++){
  if($el.Current.NativeWindowHandle -eq $hw -and $el.Current.ProcessId -eq $owner){return $true}
  $el=$walk.GetParent($el)
 }
 return $false
}
$previous=''
for($attempt=0;$attempt -lt 10;$attempt++){
 if($attempt){Start-Sleep -Milliseconds 65}
 try {
  $hit=[System.Windows.Automation.AutomationElement]::FromPoint($point)
  if(!$hit -or $hit.Current.ProcessId -ne $owner){exit 2}
  if($mode -eq 'edit'){
   $node=[System.Windows.Automation.AutomationElement]::FocusedElement
   if(!$node){continue}
   $c=$node.Current
   if($c.IsPassword -or $c.ProcessId -ne $owner){exit 2}
   if(!$c.HasKeyboardFocus -or $c.ControlType.ProgrammaticName -ne 'ControlType.Edit'){continue}
   if(![System.Windows.Automation.Automation]::Compare($node,$hit)){continue}
   $desc=''
  }else{
   $node=$hit
   for($k=0;$k -lt 5 -and $node;$k++){
    $role=$node.Current.ControlType.ProgrammaticName
    if($role -eq 'ControlType.TabItem'){break}
    if($role -notin @('ControlType.Text','ControlType.Image','ControlType.Custom','ControlType.Pane')){exit 2}
    $node=$walk.GetParent($node)
   }
   if(!$node -or $node.Current.ControlType.ProgrammaticName -ne 'ControlType.TabItem'){exit 2}
   $c=$node.Current
   $desc=[string]$c.Name
   if(!$desc -or $desc.Length -gt 512){exit 2}
  }
  if($c.ProcessId -ne $owner -or $c.IsPassword -or $c.IsOffscreen -or !$c.IsEnabled -or !(Belongs $node)){exit 2}
  $b=$c.BoundingRectangle
  if($b.IsEmpty -or !$b.Contains($point)){exit 2}
  $id=$node.GetRuntimeId() -join ','
  if(!$id){exit 2}
  $row=ConvertTo-Json -Compress -InputObject @{id=$id;box=@($b.Left,$b.Top,$b.Right,$b.Bottom);label=$desc}
  if($row -eq $previous){[Console]::Write($row);exit 0}
  $previous=$row
 }catch{$previous=''}
}
exit 2
"""

# Find visible page edits only, never inspect values or browser chrome.
FIELD_QUERY=POINT_QUERY.split("$previous=''")[0]+r"""
$cond=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Edit)
for($pass=0;$pass -lt 3;$pass++){
 if($pass){Start-Sleep -Milliseconds 80}
 $rows=[Collections.ArrayList]::new()
 $all=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,$cond)
 if($all.Count -gt 96){exit 2}
 foreach($node in $all){
  $c=$node.Current
  if($c.ProcessId -ne $owner -or $c.IsPassword -or $c.IsOffscreen -or !$c.IsEnabled -or !$c.IsKeyboardFocusable){continue}
  $parent=$walk.GetParent($node)
  $doc=$false
  for($k=0;$parent -and $k -lt 48;$k++){
   if($parent.Current.NativeWindowHandle -eq $hw){break}
   if($parent.Current.ControlType.ProgrammaticName -eq 'ControlType.Document'){$doc=$true;break}
   $parent=$walk.GetParent($parent)
  }
  if(!$doc -or !(Belongs $node)){continue}
  $label=[string]$c.Name
  $b=$c.BoundingRectangle
  if(!$label -or $label.Length -gt 96 -or $b.IsEmpty){continue}
  $point=[Windows.Point]::new([Math]::Floor(($b.Left+$b.Right)/2),[Math]::Floor(($b.Top+$b.Bottom)/2))
  $hit=[System.Windows.Automation.AutomationElement]::FromPoint($point)
  $same=($null -ne $hit -and [System.Windows.Automation.Automation]::Compare($node,$hit))
  [void]$rows.Add(@{id=($node.GetRuntimeId() -join ',');label=$label;box=@($b.Left,$b.Top,$b.Right,$b.Bottom);hit=$same})
 }
 if($rows.Count){break}
}
[Console]::Write((ConvertTo-Json -Compress -Depth 5 -InputObject @{rows=$rows}))
"""

def named_edit(target,watch,label):
    tree=read_tree(target,watch,probe=("fields",0,0))
    rows=tree.get("rows") if isinstance(tree,dict) else None
    if not isinstance(rows,list) or len(rows)>96 or not all(isinstance(row,dict) for row in rows):raise ValueError("UIA_UNAVAILABLE")
    matches=[row for row in rows if row.get("label")==label]
    if len(matches)!=1:raise ValueError("FIELD_AMBIGUOUS" if matches else "FIELD_NOT_FOUND")
    row=matches[0]
    rid,box=row.get("id"),row.get("box")
    if row.get("hit") is not True:raise ValueError("CLICK_OCCLUDED")
    if not isinstance(rid,str) or not rid or not isinstance(box,list) or len(box)!=4 or not all(type(v) in (float,int) and math.isfinite(v) for v in box):
        raise ValueError("UIA_UNAVAILABLE")
    return rid,tuple(box),label

def verified_point(target,watch,point,mode):
    row=read_tree(target,watch,probe=(mode,*point))
    box=row.get("box")
    if not row.get("id") or not isinstance(box,list) or len(box)!=4 or not all(type(v) in (float,int) and math.isfinite(v) for v in box):return None
    x,y=point
    if not (box[0]<=x<box[2] and box[1]<=y<box[3]):return None
    return row["id"],tuple(box),row.get("label","")

def focused_edit(target,watch):
    return verified_point(target,watch,watch.expected,"edit")

def tab_at(target,watch,point):
    try:return verified_point(target,watch,point,"tab")
    except ValueError as exc:
        if str(exc) not in ("UIA_UNAVAILABLE","UIA_TIMEOUT"):raise
        return None

from desktop_tools import timed
@timed("uia")
def read_tree(target,watch,timeout=3.0,*,probe=None):
    watch.check()
    base=Path(os.environ["SystemRoot"])/"System32"
    ps=base/"WindowsPowerShell"/"v1.0"
    env=environment()
    env["PSModulePath"]=str(ps/"Modules")
    env["PATH"]=os.pathsep.join(map(str,(base,ps)))
    launch=[str(ps/"powershell.exe"),"-NoLogo","-NoProfile","-NonInteractive","-MTA","-Command",FIELD_QUERY if probe and probe[0]=="fields" else POINT_QUERY if probe else QUERY]
    deadline=time.monotonic()+timeout
    try:
        with subprocess.Popen(launch,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              cwd=base,env=env,creationflags=subprocess.CREATE_NO_WINDOW) as child:
            try:
                payload=("%d\n%d\n"%(target.hwnd,target.pid)).encode("ascii")
                if probe:payload+=("%s\n%d\n%d\n"%probe).encode("ascii")
                while True:
                    watch.check()
                    left=deadline-time.monotonic()
                    if left<=0:raise ValueError("UIA_TIMEOUT")
                    try:
                        data,_=child.communicate(payload,timeout=min(.1,left))
                        break
                    except subprocess.TimeoutExpired:payload=None
            finally:
                if child.poll() is None:
                    child.kill()
                    child.communicate()
            if child.returncode or len(data)>65536:raise ValueError("UIA_UNAVAILABLE")
        watch.check()
        return json.loads(data.decode("utf-8-sig"))
    except (OSError,subprocess.SubprocessError,UnicodeError,json.JSONDecodeError):
        raise ValueError("UIA_UNAVAILABLE") from None

def visible_controls(saved,watch,hit):
    _,target,geometry,size,_,exact=saved
    if not exact:raise ValueError("COORDINATE_MAPPING_UNAVAILABLE")
    tree=read_tree(target,watch)
    if not isinstance(tree,dict) or not isinstance(tree.get("rows"),list) or len(tree["rows"])>48:
        raise ValueError("UIA_UNAVAILABLE")
    left,top,right,bottom=geometry
    sx,sy=size
    entries={}
    for row in tree["rows"]:
        if not isinstance(row,dict):continue
        role,label,rid,box=(row.get(k) for k in ("role","label","rid","box"))
        if type(role) is not str or role not in ROLES:continue
        if not isinstance(label,str) or not label.isprintable() or len(label)>96:continue
        if not isinstance(rid,str) or not rid or len(rid)>256:continue
        if not isinstance(box,list) or len(box)!=4 or not all(type(v) in (float,int) and math.isfinite(v) for v in box):continue
        l,t,r,b=box
        if not (left<=l<r<=right and top<=t<b<=bottom and r-l>=5 and b-t>=5):continue
        x=round(((l+r)/2-left)*sx/(right-left))
        y=round(((t+b)/2-top)*sy/(bottom-top))
        if not (0<=x<sx and 0<=y<sy):continue
        point=(left+int(x*(right-left)/sx),top+int(y*(bottom-top)/sy))
        if not (l<point[0]<r and t<point[1]<b):continue
        child=hit(target.hwnd,point)
        if not child:continue
        if rid in entries:raise ValueError("UIA_AMBIGUOUS")
        entries[rid]=(role,label,tuple(box),child,x,y)
    return entries,bool(tree.get("partial"))
