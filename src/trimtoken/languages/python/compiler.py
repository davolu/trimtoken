"""Deterministic CSPEC to Python compiler for the Python language backend.

Pure templates, no model calls. Architectures: layered, cqrs, hexagonal.
The spec vocabulary is SPEC_FORMAT.md. A `logic` entry becomes a unit spec
for the local code model; a `transition` entry is expanded by the templates.
Generated text is locked by the golden files under tests/golden.
"""
import copy, re, yaml

COMMON = {
    "errors": {"not_found": "NotFoundError", "invalid": "ValidationError"},
    "models": {"id": {"name": "id", "type": "int", "default": 0, "position": "last"}, "to_dict": "to_dict"},
    "repo": {"base": "Repository", "methods": {"add": "add", "get": "get", "list": "list_all", "update": "update", "delete": "delete", "count": "count"},
             "subclass": "{Entity}Repository", "finder": "find_by_{field}"},
}
ARCH = {
    "layered": {
        "modules": {"errors": "errors.py", "models": "models.py", "repo": "repo.py", "services": "services.py", "handlers": "handlers.py"},
        "validator": "_validate_{entity}",
        "service": {"class": "{Entity}Service", "init": ["repo"], "check": None, "events": None,
                    "methods": {"create": "create", "get": "get", "list": "list_all", "update": "update", "delete": "delete"}},
        "handlers": {"ops": {"create": "create_{entity}", "get": "get_{entity}", "list": "list_{plural}", "delete": "delete_{entity}"},
                     "status": {"create": 201, "get": 200, "list": 200, "update": 200, "delete": 200, "invalid": 400, "not_found": 404},
                     "delete_data": {"deleted": "item_id"}},
    },
    "cqrs": {
        "modules": {"errors": "errors.py", "models": "models.py", "repo": "repo.py", "commands": "commands.py", "queries": "queries.py"},
        "validator": "validate_{entity}",
        "cqrs": {"method": "handle", "commands": {"create": "Create{Entity}Handler", "update": "Update{Entity}Handler", "delete": "Delete{Entity}Handler"},
                 "queries": {"get": "Get{Entity}Handler", "list": "List{Plural}Handler"}},
    },
    "hexagonal": {
        "modules": {"errors": "errors.py", "ports": "ports.py", "models": "models.py", "mappers": "mappers.py", "adapters": "adapters.py", "services": "services.py"},
        "validator": "_validate_{entity}",
        "ports": {"repository": "Repository", "extra": []},
        "mappers": {"to_record": "{entity}_to_record", "to_domain": "{entity}_to_domain"},
        "adapters": {"memory": "{Entity}MemoryRepository", "json": "{Entity}JsonRepository", "json_keys": {"next_id": "next_id", "items": "items"},
                     "fake": "Fake{Entity}Repository", "fake_attr": "calls", "fake_records": ["add", "get", "list_all", "update", "delete"], "fakes": []},
        "service": {"class": "{Entity}Service", "init": ["repo"], "check": None, "events": None,
                    "methods": {"create": "create", "get": "get", "list": "list_all", "update": "update", "delete": "delete"}},
    },
}
PURPOSE = {"services": "Service layer: business operations on the domain models.", "commands": "Write side: command handlers.",
           "queries": "Read side: query handlers.", "adapters": "Adapters implementing the ports.", "repo": "In-memory repositories."}
NOMERGE = ("ops", "delete_data", "modules", "events", "init", "extra", "fakes", "fake_records")

def merge(d, o):
    d = copy.deepcopy(d)
    for k, v in (o or {}).items():
        if isinstance(v, dict) and isinstance(d.get(k), dict) and k not in NOMERGE: d[k] = merge(d[k], v)
        else: d[k] = v
    return d

def parse(text):
    m = re.search(r"```(?:ya?ml)?\n(.*?)```", text, re.S)
    raw = yaml.safe_load(m.group(1) if m else text) or {}
    arch = raw.get("architecture", "layered")
    if arch not in ARCH: raise ValueError(f"unknown architecture {arch!r}; use one of {list(ARCH)}")
    base = merge(COMMON, ARCH[arch]); s = merge(base, {k: v for k, v in raw.items() if k in base})
    s["arch"] = arch; s["entities"] = raw.get("entities") or []; s["extras"] = raw.get("extras") or []
    for e in s["entities"]:
        e.setdefault("snake", re.sub(r"(?<!^)(?=[A-Z])", "_", e["name"]).lower()); e.setdefault("plural", e["snake"] + "s")
        e.setdefault("Plural", "".join(p.capitalize() for p in e["plural"].split("_")))
        fl = []
        for f in e.get("fields", []):
            (k, v), = (f.items() if isinstance(f, dict) else [tuple(str(f).split(":", 1))])
            t, _, d = str(v).strip().partition("=")
            fl.append((k.strip(), t.strip(), d.strip() or None))
        e["_fields"] = fl; e.setdefault("finders", []); e.setdefault("rules", [])
        if isinstance(e["finders"], str): e["finders"] = [e["finders"]]
    return s

def fmt(pat, e, field=None):
    return pat.format(Entity=e["name"], entity=e["snake"], plural=e["plural"], Plural=e["Plural"], field=field or "")

# ---------- validation rules ----------
def rule_code(field, rule, inv, var="item"):
    r = str(rule).strip(); a = f"{var}.{field}"
    def fail(cond, msg): return f"    if {cond}:\n        raise {inv}({msg!r})"
    num = f"not isinstance({a}, (int, float)) or isinstance({a}, bool)"
    if r in ("not_blank", "required", "nonblank"): return fail(f"not isinstance({a}, str) or not {a}.strip()", f"{field} must not be blank")
    if r == "digits": return fail(f"not str({a}).isdigit()", f"{field} must contain digits only")
    m = re.fullmatch(r"contains\s+(['\"])(.*)\1", r)
    if m: return fail(f"{m.group(2)!r} not in str({a})", f"{field} must contain {m.group(2)!r}")
    m = re.fullmatch(r"(>=|<=|>|<|==|!=)\s*(-?[\d.]+)", r)
    if m:
        op, n = m.groups(); neg = {">": "<=", ">=": "<", "<": ">=", "<=": ">", "==": "!=", "!=": "=="}[op]
        return fail(f"{num} or {a} {neg} {n}", f"{field} must be {op} {n}")
    m = re.fullmatch(r"between\s+(-?[\d.]+)\s+(?:and\s+)?(-?[\d.]+)", r)
    if m: return fail(f"{num} or not ({m.group(1)} <= {a} <= {m.group(2)})", f"{field} must be between {m.group(1)} and {m.group(2)}")
    m = re.fullmatch(r"(min_len|max_len)\s+(\d+)", r)
    if m:
        op = "<" if m.group(1) == "min_len" else ">"
        return fail(f"len(str({a})) {op} {m.group(2)}", f"{field} must have {'at least' if op == '<' else 'at most'} {m.group(2)} characters")
    m = re.fullmatch(r"in\s*\[(.*)\]", r)
    if m:
        vals = [v.strip().strip("'\"") for v in m.group(1).split(",") if v.strip()]
        return fail(f"{a} not in {tuple(vals)!r}", f"{field} must be one of {', '.join(vals)}")
    m = re.fullmatch(r"matches\s+(['\"])(.*)\1", r)
    if m: return fail(f"not isinstance({a}, str) or not re.fullmatch({m.group(2)!r}, {a})", f"{field} has an invalid format")
    raise ValueError(f"unknown rule for {field}: {r!r}")

def rules_of(e):
    out = []
    for r in e["rules"]:
        if isinstance(r, dict): out += list(r.items())
        else: k, _, v = str(r).partition(":"); out.append((k.strip(), v.strip()))
    return out

def params_of(sig):
    inner = sig.split("(", 1)[1].rsplit(")", 1)[0]
    return [p.strip().split(":")[0].split("=")[0].strip().lstrip("*") for p in inner.split(",") if p.strip()]

# ---------- compiler ----------
def compile_spec(s):
    """Returns (files with '# <<UNIT:id>>' placeholders, units). Units authored 'template' or 'v2' (v2 ones carry a unit spec)."""
    M = s["modules"]; NF, INV = s["errors"]["not_found"], s["errors"]["invalid"]; ents = s["entities"]; names = [e["name"] for e in ents]
    units, files, problems = [], {}, []; s["_problems"] = problems
    I = s["models"]["id"]["name"]; td = s["models"]["to_dict"]; RM = s["repo"]["methods"]
    def mod(f): return f[:-3]
    def T(kind, name, file): units.append({"id": f"{file}::{name}", "kind": kind, "file": file, "name": name, "author": "template"})
    ent_by = {e["name"]: e for e in ents}
    VAL = s["validator"]
    # extras grouping
    extras = s["extras"]
    for x in extras:
        if str(x.get("owner", "")).startswith("module:"): x["_file"] = x["owner"][7:]; x["_where"] = "module"
        elif x.get("new_class"): x["_file"] = x.get("file"); x["_where"] = "new_class"
        else: x["_where"] = "class"
        rt = x["sig"].rsplit("->", 1)[1].strip() if "->" in x["sig"] else ""
        cand = x.get("entity") or (rt if rt in ent_by else None) or next((n for n in sorted(names, key=len, reverse=True) if n in str(x.get("owner") or x.get("new_class") or "")), None)
        x["_entity"] = ent_by.get(cand)
    placed = set()
    def validator_in(file):   # name of the validator function defined in this file (or None)
        return file in val_files
    def extra_code(x, indent, file, repo_attr="repo"):
        nm = x["sig"].split("(")[0].strip(); owner = x.get("new_class") or x.get("owner"); uid = f"{file}::{owner}.{nm}" if indent else f"{file}::{nm}"
        e = x["_entity"]; placed.add(id(x))
        if "transition" in x:
            t = x["transition"]; f = t["field"]; frm = t["from"] if isinstance(t["from"], list) else [t["from"]]
            idp = next((p for p in params_of(x["sig"]) if p != "self"), "item_id")
            body = [f"def {x['sig'].strip()}:", f"    item = self.{repo_attr}.{RM['get']}({idp})",
                    f"    if item.{f} not in {tuple(frm)!r}:", f"        raise {INV}(f\"cannot change {f} from {{item.{f}!r}} to {t['to']!r}\")",
                    f"    item = replace(item, {f}={t['to']!r})"]
            if e and file in val_files: body.append(f"    {fmt(VAL, e)}(item)")
            body.append(f"    return self.{repo_attr}.{RM['update']}(item)")
            units.append({"id": uid, "kind": "method", "file": file, "name": nm, "author": "template"})
            return "\n".join((" " * indent + l) for l in body)
        units.append({"id": uid, "kind": "method" if indent else "function", "file": file, "name": nm, "author": "v2", "logic": (x.get("logic") or "").strip(),
                      "sig": x["sig"].strip(), "owner": owner, "indent": indent, "entity": e["name"] if e else None, "where": x["_where"]})
        return " " * indent + f"# <<UNIT:{uid}>>"
    def class_extras(cn, file, repo_attr="repo"):
        out = []
        for x in extras:
            if x["_where"] == "class" and x.get("owner") == cn: out += ["", extra_code(x, 4, file, repo_attr)]
        return out
    def module_extras(file):
        out = []
        for x in extras:
            if x["_where"] == "new_class" and x["_file"] == file and id(x) not in placed:
                cn = x["new_class"]; grp = [y for y in extras if y["_where"] == "new_class" and y.get("new_class") == cn]
                init = x.get("init", ["repo"]); out += ["", "", f"class {cn}:", f"    def __init__(self, {', '.join(init)}):"] + [f"        self.{a} = {a}" for a in init]
                for y in grp: out += ["", extra_code(y, 4, file, init[0])]
                units.append({"id": f"{file}::{cn}", "kind": "class", "file": file, "name": cn, "author": "template"})
            elif x["_where"] == "module" and x["_file"] == file and id(x) not in placed:
                out += ["", "", extra_code(x, 0, file)]
        return out
    val_files = set()
    # errors / models
    if "errors" in M:
        files[M["errors"]] = "".join(f"class {n}(Exception):\n    pass\n\n\n" for n in (NF, INV)).rstrip() + "\n"
        for n in (NF, INV): T("class", n, M["errors"])
    if "models" in M:
        idc = s["models"]["id"]; src = ["from dataclasses import dataclass, asdict", ""]
        for e in ents:
            fl = [f for f in e["_fields"] if f[0] != I]; idf = (I, idc["type"], repr(idc["default"]))
            fl = ([idf] + fl) if idc["position"] == "first" else (fl + [idf])
            src += ["", "@dataclass", f"class {e['name']}:"] + [f"    {k}: {t}" + (f" = {d}" if d is not None else "") for k, t, d in fl]
            if td: src += ["", f"    def {td}(self) -> dict:", "        return asdict(self)"]
            src.append(""); T("class", e["name"], M["models"])
        files[M["models"]] = "\n".join(src)
    # generic in-memory store body (used by layered/cqrs repo.py and hexagonal adapters)
    def store_methods(record=None):
        def rec(m): return [f"        self.{s['adapters']['fake_attr']}.append({m!r})"] if record and m in record else []
        return ["    def __init__(self):", "        self._items = {}", "        self._next_id = 1", "",
                f"    def {RM['add']}(self, item):", *rec(RM['add']), f"        item.{I} = self._next_id", "        self._next_id += 1", f"        self._items[item.{I}] = item", "        return item", "",
                f"    def {RM['get']}(self, item_id):", *rec(RM['get']), "        if item_id not in self._items:", f"            raise {NF}(f\"{{self._label()}} {{item_id}} not found\")", "        return self._items[item_id]", "",
                f"    def {RM['list']}(self) -> list:", *rec(RM['list']), "        return self._sorted()", "",
                f"    def {RM['update']}(self, item):", *rec(RM['update']), f"        if item.{I} not in self._items:", f"            raise {NF}(f\"{{self._label()}} {{item.{I}}} not found\")", f"        self._items[item.{I}] = item", "        return item", "",
                f"    def {RM['delete']}(self, item_id) -> None:", *rec(RM['delete']), "        if item_id not in self._items:", f"            raise {NF}(f\"{{self._label()}} {{item_id}} not found\")", "        del self._items[item_id]", "",
                f"    def {RM['count']}(self) -> int:", *rec(RM['count']), "        return len(self._items)", "",
                "    def _sorted(self):", "        return [self._items[k] for k in sorted(self._items)]", "",
                "    def _label(self):", "        name = type(self).__name__", "        for suffix in ('MemoryRepository', 'JsonRepository', 'Repository'):",
                "            if name.endswith(suffix) and name != suffix:", "                return name[:-len(suffix)].replace('Fake', '', 1) if name.startswith('Fake') else name[:-len(suffix)]", "        return 'item'", ""]
    def finders(e):
        out = []
        for f in e["finders"]:
            out += [f"    def {fmt(s['repo']['finder'], e, f)}(self, value) -> list:", f"        return [x for x in self._sorted() if x.{f} == value]", ""]
        return out
    if "repo" in M:
        R = s["repo"]; src = [f"from {mod(M['errors'])} import {NF}", "", "", f"class {R['base']}:"] + store_methods()
        T("class", R["base"], M["repo"])
        for e in ents:
            cn = fmt(R["subclass"], e); src += ["", f"class {cn}({R['base']}):"] + (finders(e) or ["    pass", ""]); T("class", cn, M["repo"])
        src += module_extras(M["repo"]); files[M["repo"]] = "\n".join(src)
    # validators (module-level, one per entity) in the write-side module
    def validators(file):
        val_files.add(file); src = []
        for e in ents:
            vf = fmt(VAL, e); src += ["", "", f"def {vf}(item) -> None:"] + [rule_code(f, r, INV) for f, r in rules_of(e)] + ["    return None"]
            T("function", vf, file)
        return src
    def imports(file, extra=()):
        return ["import re", "from dataclasses import replace", f"from {mod(M['errors'])} import {NF}, {INV}", f"from {mod(M['models'])} import {', '.join(names)}", *extra]
    def build(e, data_var):
        return ["        try:", f"            item = {e['name']}(**{data_var})", "        except TypeError as exc:", f"            raise {INV}(str(exc))"]
    # services (layered + hexagonal)
    if "services" in M:
        S = s["service"]; SM = S["methods"]; f = M["services"]; ev = S.get("events") or None; init = S["init"]; ra = init[0]
        src = imports(f) + validators(f)
        for e in ents:
            cn = fmt(S["class"], e); vf = fmt(VAL, e); chk = S.get("check")
            check = (lambda v: f"        self.{chk}({v})") if chk else (lambda v: f"        {vf}({v})")
            def notify(kind, payload):
                if not ev or kind not in ev: return []
                return [f"        self.{ev.get('attr', 'notifier')}.{ev.get('method', 'notify')}({fmt(ev[kind], e)!r}, {payload})"]
            delp = "{" + f"{I!r}: item_id" + "}" if not ev or ev.get("deleted_payload", "id") == "id" else ev["deleted_payload"]
            src += ["", "", f"class {cn}:", f"    def __init__(self, {', '.join(init)}):"] + [f"        self.{a} = {a}" for a in init] + [""]
            if chk: src += [f"    def {chk}(self, e) -> None:", f"        {vf}(e)", ""]
            src += [f"    def {SM['create']}(self, **data):", f"        data.pop({I!r}, None)"] + build(e, "data") + [check("item"), f"        item = self.{ra}.{RM['add']}(item)"] + notify("created", f"item.{td}()") + ["        return item", "",
                    f"    def {SM['get']}(self, item_id):", f"        return self.{ra}.{RM['get']}(item_id)", "",
                    f"    def {SM['list']}(self):", f"        return self.{ra}.{RM['list']}()", "",
                    f"    def {SM['update']}(self, item_id, **changes):", f"        changes.pop({I!r}, None)", f"        current = self.{ra}.{RM['get']}(item_id)",
                    "        try:", "            item = replace(current, **changes)", "        except TypeError as exc:", f"            raise {INV}(str(exc))",
                    check("item"), f"        item = self.{ra}.{RM['update']}(item)"] + notify("updated", f"item.{td}()") + ["        return item", "",
                    f"    def {SM['delete']}(self, item_id):", f"        self.{ra}.{RM['delete']}(item_id)"] + notify("deleted", delp) + ["        return None"]
            src += class_extras(cn, f, ra) + [""]
            T("class", cn, f)
        src += module_extras(f); files[f] = "\n".join(src)
    # cqrs
    if s["arch"] == "cqrs":
        Q = s["cqrs"]; h = Q["method"]; fc, fq = M["commands"], M["queries"]
        src = imports(fc) + validators(fc)
        for e in ents:
            vf = fmt(VAL, e); C = Q["commands"]
            for op, pat in C.items():
                cn = fmt(pat, e); src += ["", "", f"class {cn}:", "    def __init__(self, repo):", "        self.repo = repo", ""]
                if op == "create": src += [f"    def {h}(self, **data):", f"        data.pop({I!r}, None)"] + build(e, "data") + [f"        {vf}(item)", f"        return self.repo.{RM['add']}(item)"]
                elif op == "update": src += [f"    def {h}(self, item_id, **changes):", f"        changes.pop({I!r}, None)", f"        current = self.repo.{RM['get']}(item_id)", "        try:",
                                             "            item = replace(current, **changes)", "        except TypeError as exc:", f"            raise {INV}(str(exc))", f"        {vf}(item)", f"        return self.repo.{RM['update']}(item)"]
                elif op == "delete": src += [f"    def {h}(self, item_id):", f"        self.repo.{RM['delete']}(item_id)", "        return None"]
                src += class_extras(cn, fc); T("class", cn, fc)
        src += module_extras(fc); files[fc] = "\n".join(src) + "\n"
        src = imports(fq)
        for e in ents:
            for op, pat in Q["queries"].items():
                cn = fmt(pat, e); src += ["", "", f"class {cn}:", "    def __init__(self, repo):", "        self.repo = repo", ""]
                if op == "get": src += [f"    def {h}(self, item_id):", f"        return self.repo.{RM['get']}(item_id)"]
                elif op == "list": src += [f"    def {h}(self) -> list:", f"        return self.repo.{RM['list']}()"]
                src += class_extras(cn, fq); T("class", cn, fq)
        src += module_extras(fq); files[fq] = "\n".join(src) + "\n"
    # handlers (layered)
    if "handlers" in M and s.get("handlers", {}).get("ops"):
        H = s["handlers"]; st = H["status"]; SM = s["service"]["methods"]; dd = H.get("delete_data")
        src = [f"from {mod(M['errors'])} import {NF}, {INV}", ""]
        for e in ents:
            o = H["ops"]
            if "create" in o: src += ["", f"def {fmt(o['create'], e)}(service, payload: dict) -> dict:", "    try:", f"        item = service.{SM['create']}(**payload)", f"    except {INV} as exc:",
                                      f"        return {{\"status\": {st['invalid']}, \"error\": str(exc)}}", f"    return {{\"status\": {st['create']}, \"data\": item.{td}()}}", ""]
            if "get" in o: src += ["", f"def {fmt(o['get'], e)}(service, item_id: int) -> dict:", "    try:", f"        item = service.{SM['get']}(item_id)", f"    except {NF} as exc:",
                                   f"        return {{\"status\": {st['not_found']}, \"error\": str(exc)}}", f"    return {{\"status\": {st['get']}, \"data\": item.{td}()}}", ""]
            if "list" in o: src += ["", f"def {fmt(o['list'], e)}(service) -> dict:", f"    return {{\"status\": {st['list']}, \"data\": [x.{td}() for x in service.{SM['list']}()]}}", ""]
            if "update" in o: src += ["", f"def {fmt(o['update'], e)}(service, item_id: int, payload: dict) -> dict:", "    try:", f"        item = service.{SM['update']}(item_id, **payload)",
                                      f"    except {NF} as exc:", f"        return {{\"status\": {st['not_found']}, \"error\": str(exc)}}", f"    except {INV} as exc:",
                                      f"        return {{\"status\": {st['invalid']}, \"error\": str(exc)}}", f"    return {{\"status\": {st['update']}, \"data\": item.{td}()}}", ""]
            if "delete" in o:
                data = "None" if not dd else "{" + ", ".join(f"{k!r}: {v}" for k, v in dd.items()) + "}"
                src += ["", f"def {fmt(o['delete'], e)}(service, item_id: int) -> dict:", "    try:", f"        service.{SM['delete']}(item_id)", f"    except {NF} as exc:",
                        f"        return {{\"status\": {st['not_found']}, \"error\": str(exc)}}", f"    return {{\"status\": {st['delete']}, \"data\": {data}}}", ""]
            for op in o: T("function", fmt(o[op], e), M["handlers"])
        files[M["handlers"]] = "\n".join(src)
    # hexagonal: ports, mappers, adapters
    if s["arch"] == "hexagonal":
        P = s["ports"]; rp = P["repository"]; fp = M["ports"]
        src = ["from abc import ABC, abstractmethod", "", "", f"class {rp}(ABC):"]
        sigs = {"add": "(self, item)", "get": "(self, item_id)", "list": "(self)", "update": "(self, item)", "delete": "(self, item_id)", "count": "(self)"}
        for k, n in RM.items(): src += ["    @abstractmethod", f"    def {n}{sigs[k]}:", "        raise NotImplementedError", ""]
        T("class", rp, fp)
        for p in P.get("extra") or []:
            src += ["", f"class {p['name']}(ABC):"]
            for m in p.get("methods", []): src += ["    @abstractmethod", f"    def {m}:", "        raise NotImplementedError", ""]
            T("class", p["name"], fp)
        files[fp] = "\n".join(src)
        MP = s["mappers"]; fm = M["mappers"]
        src = [f"from {mod(M['models'])} import {', '.join(names)}", "from dataclasses import asdict, fields", ""]
        for e in ents:
            src += ["", f"def {fmt(MP['to_record'], e)}(item) -> dict:", "    return asdict(item)", "", "",
                    f"def {fmt(MP['to_domain'], e)}(record: dict) -> {e['name']}:", f"    names = {{f.name for f in fields({e['name']})}}",
                    f"    return {e['name']}(**{{k: v for k, v in record.items() if k in names}})", ""]
            T("function", fmt(MP["to_record"], e), fm); T("function", fmt(MP["to_domain"], e), fm)
        files[fm] = "\n".join(src)
        A = s["adapters"]; fa = M["adapters"]; port_names = [rp] + [p["name"] for p in P.get("extra") or []]
        src = ["import json", "import os", f"from {mod(M['errors'])} import {NF}", f"from {mod(fp)} import {', '.join(port_names)}",
               f"from {mod(M['models'])} import {', '.join(names)}",
               f"from {mod(fm)} import " + ", ".join(fmt(MP[k], e) for e in ents for k in ("to_record", "to_domain"))]
        for fk in A.get("fakes") or []:   # recording fakes for extra ports: each method appends its arguments tuple to a list
            port = next((p for p in P.get("extra") or [] if p["name"] == fk["implements"]), None)
            attr = fk.get("record", "calls"); src += ["", "", f"class {fk['name']}({fk['implements']}):", "    def __init__(self):", f"        self.{attr} = []", ""]
            for m in (port or {}).get("methods", []):
                ps = [p for p in params_of(m) if p != "self"]; nm = m.split("(")[0]
                src += [f"    def {m}:", f"        self.{attr}.append(({', '.join(ps)}{',' if len(ps) == 1 else ''}))", ""]
            T("class", fk["name"], fa)
        jk = A["json_keys"]
        for e in ents:
            mem = fmt(A["memory"], e); tr, tdm = fmt(MP["to_record"], e), fmt(MP["to_domain"], e)
            src += ["", "", f"class {mem}({rp}):"] + store_methods() + finders(e); T("class", mem, fa)
            if A.get("json"):
                js = fmt(A["json"], e)
                src += ["", "", f"class {js}({rp}):", "    def __init__(self, path):", "        self.path = path", "        self._items = {}", "        self._next_id = 1",
                        "        if os.path.exists(path):", "            with open(path) as fh:", "                data = json.load(fh)",
                        f"            self._next_id = data.get({jk['next_id']!r}, 1)", f"            for rec in data.get({jk['items']!r}, []):",
                        f"                item = {tdm}(rec)", f"                self._items[item.{I}] = item", "",
                        "    def _write(self):", "        with open(self.path, 'w') as fh:",
                        f"            json.dump({{{jk['next_id']!r}: self._next_id, {jk['items']!r}: [{tr}(x) for x in self._sorted()]}}, fh)", ""]
                body = store_methods()[4:]   # skip __init__
                out = []; cur = None
                for l in body:
                    mm = re.match(r"    def (\w+)\(", l)
                    if mm: cur = mm.group(1)
                    if cur in (RM["add"], RM["update"], RM["delete"]) and l.strip().startswith(("return item", "del self._items")):
                        if l.strip() == "return item": out += ["        self._write()", l]; continue
                        out += [l, "        self._write()"]; continue
                    out.append(l)
                src += out + finders(e); T("class", js, fa)
            if A.get("fake"):
                fk = fmt(A["fake"], e); attr = A["fake_attr"]
                src += ["", "", f"class {fk}({mem}):", "    def __init__(self):", "        super().__init__()", f"        self.{attr} = []", ""]
                for k, n in RM.items():
                    if n in A["fake_records"]:
                        sg = sigs[k]; ps = [p for p in params_of("x" + sg) if p != "self"]
                        src += [f"    def {n}{sg}:", f"        self.{attr}.append({n!r})", f"        return super().{n}({', '.join(ps)})", ""]
                T("class", fk, fa)
        src += module_extras(fa); files[fa] = "\n".join(src)
    # unplaced extras
    for x in extras:
        if id(x) not in placed: problems.append(f"extra {x['sig']!r}: owner {x.get('owner') or x.get('new_class')!r} / file {x.get('_file')!r} is not a generated class or module")
    # v2 unit specs for logic lines
    for u in units:
        if u["author"] != "v2": continue
        f = u["file"]; imps = [l for l in files[f].splitlines() if l.startswith(("import ", "from "))]
        e = ent_by.get(u["entity"]); ctx = ""
        if u["kind"] == "method":
            ctx = f" This is a method of class {u['owner']}."
            if e:
                fd = [fmt(s["repo"]["finder"], e, x) + "(value)" for x in e["finders"]]
                ctx += (f" self.repo is the {e['name']} repository with {', '.join(RM.values())}" + (", " + ", ".join(fd) if fd else "") +
                        f"; repo.get raises {NF} for an unknown id." + (f" {fmt(VAL, e)}(item) raises {INV} if the item is invalid; call it before saving with self.repo.{RM['update']}(item)." if f in val_files else "") +
                        " Use dataclasses.replace(item, field=value) to change a field.")
            ctx += f" Raise {INV}(message) for invalid input."
        spec = {"path": f, "module_purpose": next((v for k, v in PURPOSE.items() if M.get(k) == f), ""), "module_imports": imps,
                "unit": {"kind": "function", "sig": u["sig"], "contract": u["logic"] + ctx}}
        u["spec"] = spec
    return files, units

def fill(files, units, codes):
    out = {}
    for f, src in files.items():
        for u in units:
            ph = " " * u.get("indent", 0) + f"# <<UNIT:{u['id']}>>"
            if u["author"] in ("v2", "claude") and ph in src:
                code = codes.get(u["id"]) or f"def {u['sig']}:\n    raise NotImplementedError"
                code = "\n".join((" " * u["indent"] + l) if l.strip() else "" for l in code.rstrip().splitlines())
                src = src.replace(ph, code)
        out[f] = src if src.endswith("\n") else src + "\n"
    return out
