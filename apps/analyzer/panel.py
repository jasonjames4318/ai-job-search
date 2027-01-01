"""Synthetic local controls. Tk is loaded only for the explicit panel command."""
import os
from hashlib import sha256
import json
import re
import stat
import sys

from apps.runtime import ROOT, checked, read_config, storage
from apps.transfer.contracts import encode, require
from .dashboard import output_directory, configuration, validate_settings, versioned_profile
from .gaps import candidate
from .ranking import Matcher
from .rank_demo import main as analyze, ranking_fields, report_path

PROFILE_LISTS = ("skills", "missing_skills", "qualifications", "languages", "authorized", "denied")
LISTS = ("city", "prefer", "country", "region", "industry", "role", "experience", "publication", "authorization",
         "work_authorization", "sponsorship", "compensation")
NUMBERS = ("min_score", "min_coverage", "max_days")
SORTS = ("score", "coverage", "published", "country", "region", "title", "company")


class Invalid(ValueError):
    """Fixed messages only. Do not echo invalid file contents."""


def slot_name(slot):
    require(type(slot) is int and 1 <= slot <= 99)
    return f"-{slot:02d}"


def private(path, directory=False):
    info = checked(path).lstat()
    require(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == (0o700 if directory else 0o600)
            and (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)))
    return path


def previous(path):
    if not checked(path).exists():
        return None
    with private(path).open("rb") as stream:
        raw = stream.read(65537)
    require(len(raw) <= 65536)
    return raw


RECOVERY = ("Configuration incomplete or changed. Close the panel, preserve the files, "
            "restore a confirmed pair and archive .panel-pending before reload.")


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace(path, raw, expected):
    """Stage private bytes next to the fixed destination. Reject stale edits."""
    require(len(raw) <= 65536 and previous(path) == expected)
    temp = path.with_name(".panel-" + os.urandom(16).hex())
    fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        private(temp)
        require(previous(path) == expected)
        if expected is None:
            os.link(temp, path)
        else:
            os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    sync_directory(path.parent)


def number(value, name):
    if not re.fullmatch("[0-9]{1,6}", value):
        raise Invalid("Enter a whole number for " + name.replace("_", " ") + ".")
    return int(value)


def split(value):
    return [s.strip() for s in value.split(",")] if value.strip() else []


def fields(profile, options):
    values = {k:", ".join(profile.get(k, [])) for k in PROFILE_LISTS}
    salary = profile.get("salary") or {}
    years = profile.get("years")
    values.update(domain=profile["domain"], years="" if years is None else str(years),
                  currency=salary.get("currency",""), annual=str(salary.get("annual","")),
                  sort=options.get("sort","score"), direction=options.get("direction","desc"))
    for key in (*LISTS,*NUMBERS,"as_of"):
        value = options.get("filters",{}).get(key,"")
        values[key] = ", ".join(value) if isinstance(value,list) else str(value)
    return values


class Session:
    def __init__(self):
        self.base = private(storage("analyzer","analyzer"), True)
        self.config = read_config(ROOT/"config/domains.json")
        self.geo = read_config(ROOT/"config/search/international.json")
        self.active = self.base/"dashboard.json"
        self.slot = None
        self.initial = self.state()[1].get("profile",1)

    def state(self):
        try:
            private(self.base, True)
            raw = previous(self.active)
            suffix, opts, versions, profile = configuration(self.base,self.config,self.geo)
            if profile is not None:
                self.validate_profile(profile)
            require(previous(self.active) == raw)
            return suffix, opts, versions, profile, raw
        except (ValueError,TypeError,KeyError,AttributeError,OSError,RecursionError):
            raise Invalid(RECOVERY) from None

    def validate_profile(self, p):
        try:
            engine = Matcher(self.config, ranking_fields(p), self.geo)
            candidate(engine, self.config["domains"][p["domain"]], p)
        except (ValueError, KeyError, TypeError, AttributeError):
            raise Invalid("Check domain, skill gaps, years (0–80), country codes and salary. Remove duplicates or conflicts.") from None

    def load(self, slot):
        self.slot = None
        suffix = slot_name(slot)
        selected, opts, versions, current, active = self.state()
        try:
            if suffix in versions:
                profile = current if selected == suffix else versioned_profile(self.base,suffix,versions[suffix])
                old = encode(profile)
            else:
                path = self.base/f"profile{suffix}.json"
                old = previous(path)
                profile = read_config(path) if old is not None else {"domain":next(iter(self.config["domains"]))}
            if old is not None:
                self.validate_profile(profile)
        except (ValueError,TypeError,KeyError,OSError,RecursionError):
            raise Invalid(RECOVERY) from None
        if opts.get("profile") != slot:
            opts = {}
        values = fields(profile,opts)
        # Never silently change a comma-containing value while editing.
        if old is not None:
            for k in PROFILE_LISTS:
                require(split(values[k]) == profile.get(k,[]))
        for k in LISTS:
            require(split(values[k]) == opts.get("filters",{}).get(k,[]))
        self.old, self.manifest, self.versions = old, active, versions
        self.levels = profile.get("proficiency")
        self.original_domain = profile["domain"] if old is not None else None
        self.slot = slot
        return values

    def prepare(self, values):
        slot_name(self.slot)
        require(set(values) == {*PROFILE_LISTS,*LISTS,*NUMBERS,"domain","years","currency",
                                "annual","sort","direction","as_of"})
        require(all(type(v) is str and len(v) <= 8192 for v in values.values()))
        v = {k:x.strip() for k,x in values.items()}
        profile = {k:split(v[k]) for k in PROFILE_LISTS}
        for key in ("authorized","denied"):
            profile[key] = [c.upper() for c in profile[key]]
        profile.update(synthetic=True,domain=v["domain"],years=number(v["years"],"years") if v["years"] else None,
                       salary=None)
        if v["currency"] or v["annual"]:
            profile["salary"] = dict(currency=v["currency"].upper(),annual=number(v["annual"],"annual"))
        if self.original_domain and profile["domain"] != self.original_domain:
            raise Invalid("Choose an unused slot for another domain.")
        if self.levels is not None:
            profile["proficiency"] = self.levels
        self.validate_profile(profile)
        filters = {k:split(v[k]) for k in LISTS if v[k]}
        filters.update({k:number(v[k],k) for k in NUMBERS if v[k]})
        if v["as_of"]:
            filters["as_of"] = v["as_of"]
        options = dict(profile=self.slot,domain=v["domain"],filters=filters,sort=v["sort"],direction=v["direction"])
        try:
            validate_settings(options,self.config,self.geo)
        except ValueError:
            raise Invalid("Check filter labels, country codes, percentages (0–100) and the date / days pair.") from None
        return encode(profile), encode(options)

    def save(self, values):
        profile, options = self.prepare(values)
        suffix = slot_name(self.slot)
        require(self.state()[-1] == self.manifest)
        if suffix not in self.versions:
            require(previous(self.base/f"profile{suffix}.json") == self.old)
        digest = sha256(encode([suffix,json.loads(profile)])).hexdigest()
        versions = self.versions | {suffix:digest}
        opts = json.loads(options)
        manifest = encode(dict(versions=versions,options=opts,
                               checksum=sha256(encode([versions,opts])).hexdigest()))
        require(max(len(profile),len(manifest)) <= 65536)
        path = self.base/f"panel-profile{suffix}-{digest}.json"
        try:
            # Durable interruption indicator, including first adoption of legacy files.
            pending = checked(self.base/".panel-pending")
            replace(pending,b"Save incomplete; confirm the committed pair before recovery.",None)
            if previous(path) is None:
                replace(path,profile,None)
            require(previous(path) == profile)
            # Only this atomic publication changes the selected pair.
            if manifest != self.manifest:
                replace(self.active,manifest,self.manifest)
            pending.unlink()
            sync_directory(self.base)
            require(self.state()[-1] == manifest)
        except (OSError,ValueError):
            self.slot = None
            raise Invalid(RECOVERY) from None
        self.old, self.manifest, self.versions = profile, manifest, versions
        self.original_domain = values["domain"]

    def generate(self, values):
        profile, options = self.prepare(values)
        suffix, opts, versions, current, raw = self.state()
        if raw != self.manifest:
            raise Invalid(RECOVERY)
        if suffix != slot_name(self.slot) or current is None or encode(current) != profile or encode(opts) != options:
            raise Invalid("Save the selected profile and filters first.")
        target = report_path(self.base,suffix,versions)
        try:
            output_directory()
        except (ValueError,OSError):
            raise Invalid("Use the designated private analyzer-data folder.") from None
        try:
            if not checked(target).exists():
                analyze(integrated=True,quiet=True)
            return analyze(integrated=True,dashboard=True,quiet=True)
        except SystemExit:
            raise Invalid("Export refused. Check the approved snapshot, profile and output permissions. Archive stale intelligence reports.") from None


def main():
    # Tk opens a local display, unlike the headless CLI. Never accept a remote X endpoint.
    display = os.environ.get("DISPLAY","")
    if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
            and re.fullmatch(r":[0-9]+(?:\.[0-9]+)?",display)
            and not any(k.startswith(("TCL","TK_","XENVIRONMENT","XAPPLRESDIR","XFILESEARCHPATH"))
                        for k in os.environ)):
        raise SystemExit("A clean isolated launch and a dedicated local display are required.")
    # Do not let Tk consult a user's home directory or execute a Tk profile.
    os.environ["HOME"] = "/nonexistent"
    try:
        session = Session()
        import tkinter as tk
        from tkinter import ttk
    except Invalid as exc:
        raise SystemExit(str(exc)) from None
    except (ImportError, ValueError, OSError, KeyError):
        raise SystemExit("Private Analyzer storage or trusted Tk runtime unavailable.") from None
    try:
        root = tk.Tk(screenName=display,baseName="atlas",className="Atlas")
        # No Tk inter-application commands or Tcl shell invocation.
        for command in ("send","exec"):
            if root.tk.call("info","commands",command):
                root.tk.call("rename",command,"")
    except tk.TclError:
        raise SystemExit("Cannot initialize the isolated local display.") from None
    root.title("Career Atlas  /  Offline controls")
    root.geometry("930x700")
    root.minsize(850,650)
    root.configure(background="#f1f5f9")
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".",font=("sans-serif",10),background="#f1f5f9",foreground="#17263d")
    style.configure("TEntry",padding=5)
    style.configure("TCombobox",padding=5)
    style.configure("TButton",padding=(12,8))
    style.configure("TNotebook.Tab",padding=(16,9))
    style.configure("Accent.TButton",background="#006e69",foreground="white")
    style.map("Accent.TButton",background=[("active","#00534f")])
    tk.Label(root,text="Career Atlas     /     Offline analysis",anchor="w",bg="#11243e",
             fg="white",font=("sans-serif",17,"bold"),padx=24,pady=16).pack(fill="x")
    tk.Label(root,text="SYNTHETIC DATA ONLY     •     Production disabled     •     No live collection",
             bg="#fff4db",fg="#724506",padx=24,pady=8,anchor="w").pack(fill="x")
    body = ttk.Frame(root,padding=(24,14))
    body.pack(fill="both",expand=True)
    bar = ttk.Frame(body)
    bar.pack(fill="x",pady=(0,12))
    ttk.Label(bar,text="Profile slot").pack(side="left")
    choice = ttk.Combobox(bar,state="readonly",values=tuple(range(1,100)),width=5)
    choice.current(session.initial-1)
    choice.pack(side="left",padx=10)
    book = ttk.Notebook(body)
    book.pack(fill="both",expand=True)
    status = tk.StringVar()
    hint = tk.StringVar()
    variables = {}
    controls = {}
    choices = {"domain":tuple(session.config["domains"]), "sort":SORTS,"direction":("asc","desc"),
               "experience":("","entry","early","experienced","unknown"),
               "publication":("","dated","unknown"),"work_authorization":("","confirmed","ineligible","unknown"),
               "authorization":("","right to work required","work permit required","work authorization required","unknown"),
               "sponsorship":("","sponsorship available","sponsorship provided","visa sponsorship available",
                              "visa sponsorship provided","no sponsorship","no visa sponsorship","unknown"),
               "compensation":("","usable","upper_bound","lower_bound","conditional","ambiguous","contradictory","missing","unknown")}
    def page(name, description, items):
        tab = ttk.Frame(book,padding=16)
        book.add(tab,text=name)
        tab.columnconfigure((1,3),weight=1)
        ttk.Label(tab,text=description,wraplength=775).grid(row=0,columnspan=4,sticky="w",pady=(0,12))
        for i,(key,label) in enumerate(items):
            col, row = (i%2)*2, 1+i//2
            ttk.Label(tab,text=label).grid(row=row,column=col,sticky="w",padx=(0,8),pady=8)
            var = variables[key] = tk.StringVar()
            if key in choices:
                control = ttk.Combobox(tab,textvariable=var,state="readonly",values=choices[key],width=19)
            else:
                control = ttk.Entry(tab,textvariable=var,width=19)
            controls[key] = control
            control.grid(row=row,column=col+1,sticky="ew",padx=(0,12),pady=6)
        return tab

    first = page("Candidate","Enter synthetic values only. Separate lists with commas. Blank years and pay mean unknown.",[
        ("domain","Professional domain"),("years","Experience (years)"),("skills","Known skills"),
        ("missing_skills","Missing skills"),("qualifications","Qualifications"),("languages","Languages"),
        ("authorized","Authorized countries"),("denied","Denied countries"),
        ("currency","Currency (3 letters)"),("annual","Annual target")])
    ttk.Label(first,textvariable=hint,wraplength=750).grid(row=7,columnspan=4,sticky="w",pady=10)
    second = page("Opportunity filters","Only the opportunity list changes. Use comma-separated labels. Leave fields blank for all. Preference example: city:milano, region:lombardy, country:it.",[
        ("country","Country codes"),("region","Regions"),("industry","Industries"),("role","Roles"),
        ("experience","Experience level"),("publication","Publication date"),
        ("as_of","As of (YYYY-MM-DD)"),("max_days","Maximum age (days)"),
        ("min_score","Minimum score"),("min_coverage","Min. coverage (%)"),
        ("city","Cities"),("prefer","Prefer places")])
    help_text = tk.StringVar()
    ttk.Label(second,textvariable=help_text,wraplength=750).grid(row=7,columnspan=4,sticky="w",pady=10)
    page("Evidence & order","These filters describe evidence in historical imports. Missing evidence does not establish eligibility. Unknown values sort last.",[
        ("authorization","Advertised requirement"),("work_authorization","Profile authorization"),
        ("sponsorship","Sponsorship"),("compensation","Compensation"),
        ("sort","Sort by"),("direction","Direction")])

    def hints(*args):
        domain = session.config["domains"].get(variables["domain"].get())
        if domain:
            hint.set("Domain skills: "+", ".join(domain["skills"]))
            help_text.set("Industries: "+", ".join(domain["industries"])+"\nRoles: "+", ".join(domain["titles"]))
    variables["domain"].trace_add("write",hints)

    def action(kind):
        try:
            slot = int(choice.get())
            if kind == "load":
                hint.set("")
                help_text.set("")
                for var in variables.values():
                    var.set("")
                values = session.load(slot)
                for key,var in variables.items():
                    var.set(values[key])
                status.set(f"Slot {slot} · "+("New synthetic profile" if session.old is None else "Profile loaded"))
                controls["domain"].configure(state="readonly" if session.old is None else "disabled")
                book.select(first)
                return
            if slot != session.slot:
                raise Invalid("Load this slot before saving.")
            values = {k:v.get() for k,v in variables.items()}
            if kind == "save":
                session.save(values)
                controls["domain"].configure(state="disabled")
                status.set(f"Slot {slot} saved. The dashboard has not been generated yet.")
            else:
                status.set("Validating snapshot and generating the dashboard…")
                root.update_idletasks()
                name = session.generate(values)
                status.set(f"Slot {slot} · Saved analyzer-data/{name}. Open manually in an offline viewer.")
        except Invalid as exc:
            status.set(str(exc))
        except (ValueError,TypeError,AttributeError,KeyError,RecursionError,OSError,tk.TclError):
            status.set("Operation refused. Check private files and settings, then reload the slot.")
    ttk.Button(bar,text="Load / new",command=lambda:action("load")).pack(side="left")
    ttk.Label(bar,text="Loading a slot discards unsaved edits.").pack(side="left",padx=12)
    footer = ttk.Frame(body)
    footer.pack(fill="x",pady=(12,0))
    ttk.Button(footer,text="Generate dashboard",style="Accent.TButton",command=lambda:action("generate")).pack(side="right")
    ttk.Button(footer,text="Save profile & filters",command=lambda:action("save")).pack(side="right",padx=8)
    ttk.Label(footer,textvariable=status,wraplength=430).pack(side="left")
    root.report_callback_exception = lambda *args: status.set("Operation failed. Reload the selected profile.")
    action("load")
    root.mainloop()
