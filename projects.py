"""Per-call project routing for one user-selected parent directory."""
import copy
from pathlib import Path
import stat,time

from workspace import Workspace, safe_name, validate_value


class Projects:
    def __init__(self,parent):
        self.parent=Path(parent)
        self.cache={}
        self.roots={}
        for p in self.parent.iterdir():
            if (not safe_name(p.name) or p.name.startswith(".") or not p.name.isprintable()
                    or len(p.name)>128):
                continue
            try:
                info=p.lstat()
                if (not stat.S_ISDIR(info.st_mode) or info.st_file_attributes &
                        (stat.FILE_ATTRIBUTE_REPARSE_POINT|stat.FILE_ATTRIBUTE_HIDDEN|stat.FILE_ATTRIBUTE_SYSTEM)
                        or p.resolve()!=p):
                    continue
            except OSError:
                continue
            key=p.name.casefold()
            if key in self.roots:
                raise ValueError("PROJECT_DUPLICATE")
            self.roots[key]=(p,info.st_dev,info.st_ino)
            if len(self.roots)>300:
                raise ValueError("PROJECT_LIMIT")
        if not self.roots:
            raise ValueError("NO_PROJECTS")

    def catalog(self,tools,screen):
        tools=copy.deepcopy(tools)
        for name,tool in tools.items():
            if name in screen or name.startswith(("desktop_request","credential_")) or name=="project_catalog":
                continue
            schema=tool["inputSchema"]
            schema["properties"]["project"]={"type":"string","minLength":1,"maxLength":128,
                "description":"Project name from project_list or project_find. Use the same name for all session operations."}
            schema["required"]=[*schema.get("required",[]),"project"]
        for name in ("project_list","project_find"):
            find=name=="project_find"
            props={"query":{"type":"string","maxLength":100,"description":"Case-insensitive literal part of a project name. Omit for all accessible names."}} if find else {}
            if find:
                props["assets"]={"type":"string","maxLength":100,"description":"Scan matching projects for this asset path fragment. Empty scans all asset types."}
                props["offset"]={"type":"integer","minimum":0,"maximum":100000,"description":"Resume at next_offset from a partial asset search."}
            tools[name]=dict(name=name,description=(
                    "Find selected child projects by name fragment or search inside them with assets. Check partial scans with workspace_scan. "
                    "Pass an exact returned name as project. Use project_list to browse the whole group."
                    if find else
                    "Discover available projects in the selected group. Takes no arguments and returns names "
                    "and metadata for accessible folders. Use project_find to narrow results by name."),
                annotations=dict(readOnlyHint=True, destructiveHint=False, openWorldHint=False, idempotentHint=True),
                inputSchema=dict(type="object",properties=props,required=[],additionalProperties=False))
        return tools

    def listing(self,schema,args):
        validate_value(schema,args)
        query=args.get("query","").casefold()
        from project_metadata import metadata
        names=[]
        details=[]
        from pro_tools import scan_assets
        end=time.monotonic()+3
        for index,k in enumerate(sorted(self.roots)):
            if "assets" in args and index<args.get("offset",0):continue
            if query not in k:continue
            try:p=self.checked(k)
            except ValueError:continue
            info=dict(project=p.name,**metadata(p))
            if "assets" in args:
                if time.monotonic()>end or len(details)>=10:
                    return dict(projects=names,details=details,partial=True,next_offset=index)
                info["assets"]=scan_assets(self.resolve(k),dict(query=args["assets"],limit=8))
                if not info["assets"]["matches"] and not info["assets"]["partial"]:continue
            names.append(p.name)
            details.append(info)
        return {"projects":names,"details":details}

    def checked(self,name):
        if type(name) is not str or name.casefold() not in self.roots:
            raise ValueError("PROJECT_NOT_REGISTERED")
        key=name.casefold()
        p,dev,ino=self.roots[key]
        try:
            info=p.lstat()
            if (p.resolve()!=p or not stat.S_ISDIR(info.st_mode) or
                    info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or
                    (info.st_dev,info.st_ino)!=(dev,ino)):
                raise ValueError("PROJECT_CHANGED")
        except OSError:
            raise ValueError("PROJECT_CHANGED") from None
        return p

    def resolve(self,name):
        p=self.checked(name)
        key=name.casefold()
        if key not in self.cache:
            self.cache[key]=Workspace(p)
        return self.cache[key]
