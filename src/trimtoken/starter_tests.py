"""Starter pytest files for the standard CRUD behaviour of a generated brief.

``trimtoken new`` asks Claude for the brief, a few lines of test data per entity
and a test file for the extra rules. The repetitive per-entity tests (model,
repository, CRUD, validation, handlers or command/query handlers or adapters)
are written here by a template, so Claude does not spend output tokens on them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import yaml

from trimtoken.expand import detect_architecture


@dataclass
class BriefEntity:
    name: str
    snake: str
    plural: str
    fields: list[tuple[str, str, str | None]] = field(default_factory=list)
    finders: list[str] = field(default_factory=list)

    @property
    def Plural(self) -> str:
        return "".join(part.capitalize() for part in self.plural.split("_"))


_ENTITY_RE = re.compile(r"^###\s+(?P<name>[A-Za-z_]\w*)\s*\((?P<info>[^)]*)\)\s*$", re.M)
_TICKED_RE = re.compile(r"`([^`]+)`")


def _snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def _split_fields(text: str) -> list[str]:
    parts, depth, current = [], 0, ""
    for char in text:
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        if char == "," and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += char
    if current.strip():
        parts.append(current)
    return [p.strip() for p in parts if p.strip()]


def parse_brief_entities(brief: str) -> list[BriefEntity]:
    entities: list[BriefEntity] = []
    matches = list(_ENTITY_RE.finditer(brief))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(brief)
        block = brief[match.end():end]
        extras = block.find("## Extra")
        if extras != -1:
            block = block[:extras]
        info = match.group("info")
        name = match.group("name")
        snake_match = re.search(r"lower-case\s+`([^`]+)`", info)
        plural_match = re.search(r"(?<!handler )plural\s+`([^`]+)`", info)
        snake = snake_match.group(1).strip() if snake_match else _snake(name)
        plural = plural_match.group(1).strip() if plural_match else snake + "s"
        entity = BriefEntity(name=name, snake=snake, plural=plural)
        for line in block.splitlines():
            stripped = line.strip()
            if stripped.lower().startswith("- fields:"):
                for item in _split_fields(stripped.split(":", 1)[1]):
                    item = item.replace("`", "").strip()
                    item = re.sub(r"^then\s+", "", item)
                    if ":" not in item:
                        continue
                    fname, _, ftype = item.partition(":")
                    ftype, _, default = ftype.partition("=")
                    fname = fname.strip()
                    if fname == "id":
                        continue
                    entity.fields.append((fname, ftype.strip(), default.strip() or None))
            elif stripped.lower().startswith("- repository finder"):
                for finder in _TICKED_RE.findall(stripped):
                    m = re.match(r"find_by_(.+)$", finder.strip())
                    if m:
                        entity.finders.append(m.group(1))
        entities.append(entity)
    return entities


def parse_test_data(text: str) -> dict[str, dict]:
    text = text.strip()
    fence = re.search(r"```(?:ya?ml)?\n(.*?)```", text, re.S)
    if fence:
        text = fence.group(1)
    try:
        data = yaml.safe_load(text) or {}
    except yaml.YAMLError:
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): v for k, v in data.items() if isinstance(v, dict)}


def _literal(value) -> str:
    return repr(value)


def _dict_literal(values: dict, fields: list[tuple[str, str, str | None]]) -> str:
    ordered = [name for name, _t, _d in fields if name in values] + [k for k in values if k not in [f[0] for f in fields]]
    return "{" + ", ".join(f"{name!r}: {_literal(values[name])}" for name in ordered) + "}"


def _full_dict(sample: dict, fields: list[tuple[str, str, str | None]], id_value=None) -> dict | None:
    """Sample plus defaults for omitted defaulted fields. None when a required field is missing."""
    out = {}
    for name, _type, default in fields:
        if name in sample:
            out[name] = sample[name]
        elif default is not None:
            try:
                out[name] = ast_literal(default)
            except Exception:
                return None
        else:
            return None
    if id_value is not None:
        out["id"] = id_value
    return out


def ast_literal(text: str):
    import ast

    return ast.literal_eval(text)


def _expected_dict(sample: dict, fields, id_value: int) -> str | None:
    full = _full_dict(sample, fields, id_value)
    return None if full is None else _dict_literal(full, fields + [("id", "int", None)])


BASE_ERRORS = '''

def test_errors():
    assert issubclass(NotFoundError, Exception) and issubclass(ValidationError, Exception)
    assert not issubclass(NotFoundError, ValidationError)
'''

BASE_REPO = '''import pytest
from errors import NotFoundError, ValidationError
from repo import Repository


class Dummy:
    def __init__(self, **kw):
        self.id = 0
        self.__dict__.update(kw)


def test_repository_base():
    store = Repository()
    first = store.add(Dummy(x=1))
    second = store.add(Dummy(x=2))
    assert (first.id, second.id) == (1, 2) and store.count() == 2
    assert store.get(1) is first and store.list_all() == [first, second]
    second.x = 5
    assert store.update(second) is second and store.get(2).x == 5
    store.delete(1)
    assert store.count() == 1 and store.list_all() == [second]
    third = store.add(Dummy(x=3))
    assert third.id == 3
    for call in (lambda: store.get(1), lambda: store.delete(1), lambda: store.update(Dummy(id=77))):
        with pytest.raises(NotFoundError):
            call()
''' + BASE_ERRORS

BASE_HEX = '''import json, pytest
from errors import NotFoundError, ValidationError
from ports import Repository, Notifier
from adapters import FakeNotifier


def test_ports_are_abstract():
    with pytest.raises(TypeError):
        Repository()
    with pytest.raises(TypeError):
        Notifier()


def test_fake_notifier():
    n = FakeNotifier()
    assert isinstance(n, Notifier) and n.events == []
    n.notify("x.y", {"a": 1})
    assert n.events == [("x.y", {"a": 1})]
''' + BASE_ERRORS


def _samples(entity: BriefEntity, data: dict) -> tuple[dict, dict, list, dict] | None:
    a = data.get("sample_a")
    b = data.get("sample_b")
    if not isinstance(a, dict) or not isinstance(b, dict):
        return None
    invalid = data.get("invalid") or []
    if not isinstance(invalid, list):
        invalid = []
    invalid = [item for item in invalid if isinstance(item, dict) and item]
    change = data.get("change") if isinstance(data.get("change"), dict) else {}
    names = {f[0] for f in entity.fields}
    if not set(a) <= names or not set(b) <= names:
        return None
    invalid = [item for item in invalid if set(item) <= names]
    change = {k: v for k, v in change.items() if k in names}
    return a, b, invalid, change


def _finder_checks(entity: BriefEntity, a: dict, repo_var: str) -> list[str]:
    lines = []
    for finder in entity.finders:
        if finder in a:
            lines.append(f"    assert {repo_var}.find_by_{finder}({_literal(a[finder])}) == [a]")
            missing = "'zzz-none'" if isinstance(a[finder], str) else "-987654"
            lines.append(f"    assert {repo_var}.find_by_{finder}({missing}) == []")
    return lines


def entity_tests(architecture: str, entity: BriefEntity, data: dict) -> str | None:
    parsed = _samples(entity, data)
    if parsed is None:
        return None
    a, b, invalid, change = parsed
    E, e, p, P = entity.name, entity.snake, entity.plural, entity.Plural
    A = _dict_literal(a, entity.fields)
    B = _dict_literal(b, entity.fields)
    exp_a0 = _expected_dict(a, entity.fields, 0)
    exp_a1 = _expected_dict(a, entity.fields, 1)
    exp_a1_changed = None
    if change:
        merged = dict(a)
        merged.update(change)
        exp_a1_changed = _expected_dict(merged, entity.fields, 1)
    CHANGE = _dict_literal(change, entity.fields) if change else ""
    BAD = "[" + ", ".join(_dict_literal(item, entity.fields) for item in invalid) + "]"

    if architecture == "hexagonal":
        head = (
            f"import json\nimport pytest\nfrom errors import NotFoundError, ValidationError\n"
            f"from ports import Repository, Notifier\nfrom models import {E}\n"
            f"from mappers import {e}_to_record, {e}_to_domain\n"
            f"from adapters import {E}MemoryRepository, {E}JsonRepository, Fake{E}Repository, FakeNotifier\n"
            f"from services import {E}Service\n"
        )
    elif architecture == "cqrs":
        head = (
            f"import pytest\nfrom errors import NotFoundError, ValidationError\nfrom models import {E}\n"
            f"from repo import {E}Repository\n"
            f"from commands import validate_{e}, Create{E}Handler, Update{E}Handler, Delete{E}Handler\n"
            f"from queries import Get{E}Handler, List{P}Handler\n"
        )
    else:
        head = (
            f"import pytest\nfrom errors import NotFoundError, ValidationError\nfrom models import {E}\n"
            f"from repo import {E}Repository\nfrom services import {E}Service\n"
            f"from handlers import create_{e}, get_{e}, list_{p}, delete_{e}\n"
        )
    out = [head, "", f"A = {A}", f"B = {B}", f"BAD = {BAD}", "", ""]

    # model
    out.append(f"def test_{e}_model():")
    out.append(f"    m = {E}(**A)")
    out.append("    assert m.id == 0")
    if exp_a0:
        out.append(f"    assert m.to_dict() == {exp_a0}")
    if architecture == "hexagonal":
        out.append(f"    rec = {e}_to_record({E}(**A, id=5))")
        exp_a5 = _expected_dict(a, entity.fields, 5)
        if exp_a5:
            out.append(f"    assert rec == {exp_a5}")
        out.append(f"    back = {e}_to_domain(rec)")
        out.append(f"    assert isinstance(back, {E}) and back == {E}(**A, id=5)")
    out.append("")
    out.append("")

    if architecture == "hexagonal":
        out.append("def exercise(r):")
        out.append(f"    a = r.add({E}(**A)); b = r.add({E}(**B))")
        out.append("    assert (a.id, b.id) == (1, 2) and r.count() == 2")
        if exp_a1:
            out.append(f"    assert r.get(1).to_dict() == {exp_a1}")
        out.append("    assert [i.id for i in r.list_all()] == [1, 2]")
        out.extend(_finder_checks(entity, a, "r"))
        out.append("    assert r.update(a) is a")
        out.append("    r.delete(1)")
        out.append("    assert r.count() == 1 and [i.id for i in r.list_all()] == [2]")
        out.append(f"    assert r.add({E}(**A)).id == 3")
        out.append(f"    for call in (lambda: r.get(1), lambda: r.delete(1), lambda: r.update({E}(**A, id=77))):")
        out.append("        with pytest.raises(NotFoundError):")
        out.append("            call()")
        out.append("")
        out.append("")
        out.append(f"def test_{e}_memory_repo():")
        out.append(f"    r = {E}MemoryRepository()")
        out.append("    assert isinstance(r, Repository)")
        out.append("    exercise(r)")
        out.append("")
        out.append("")
        out.append(f"def test_{e}_json_repo(tmp_path):")
        out.append(f"    path = str(tmp_path / '{e}.json')")
        out.append(f"    r = {E}JsonRepository(path)")
        out.append("    assert isinstance(r, Repository)")
        out.append("    exercise(r)")
        out.append("    with open(path) as fh:")
        out.append("        data = json.load(fh)")
        out.append("    assert data['next_id'] == 4 and [x['id'] for x in data['items']] == [2, 3]")
        out.append(f"    assert [i.to_dict() for i in {E}JsonRepository(path).list_all()] == [i.to_dict() for i in r.list_all()]")
        out.append(f"    assert {E}JsonRepository(str(tmp_path / 'none.json')).count() == 0")
        out.append("")
        out.append("")
        out.append(f"def test_{e}_fake_repo():")
        out.append(f"    r = Fake{E}Repository()")
        out.append(f"    assert isinstance(r, {E}MemoryRepository) and r.calls == []")
        out.append(f"    a = r.add({E}(**A))")
        out.append("    r.get(1); r.list_all(); r.update(a); r.delete(1)")
        out.append("    assert r.calls == ['add', 'get', 'list_all', 'update', 'delete']")
        out.append("")
        out.append("")
    else:
        out.append(f"def test_{e}_repo():")
        out.append(f"    r = {E}Repository()")
        out.append(f"    a = r.add({E}(**A)); b = r.add({E}(**B))")
        out.append("    assert (a.id, b.id) == (1, 2)")
        out.extend(_finder_checks(entity, a, "r"))
        out.append("")
        out.append("")

    if architecture == "cqrs":
        out.append(f"def test_{e}_commands_queries():")
        out.append(f"    repo = {E}Repository()")
        out.append(f"    create, update, delete = Create{E}Handler(repo), Update{E}Handler(repo), Delete{E}Handler(repo)")
        out.append(f"    get, lst = Get{E}Handler(repo), List{P}Handler(repo)")
        out.append("    a = create.handle(**A); b = create.handle(**B)")
        out.append("    assert (a.id, b.id) == (1, 2)")
        if exp_a1:
            out.append(f"    assert get.handle(1).to_dict() == {exp_a1}")
        out.append("    assert [i.id for i in lst.handle()] == [1, 2]")
        if change:
            key = next(iter(change))
            out.append(f"    u = update.handle(1, **{CHANGE})")
            out.append(f"    assert u.{key} == {change[key]!r} and get.handle(1).{key} == {change[key]!r} and u.id == 1")
        out.append("    assert delete.handle(1) is None")
        out.append("    for call in (lambda: get.handle(1), lambda: delete.handle(1), lambda: update.handle(1)):")
        out.append("        with pytest.raises(NotFoundError):")
        out.append("            call()")
        out.append("    assert [i.id for i in lst.handle()] == [2]")
        out.append("    assert create.handle(**A).id == 3")
        out.append("")
        out.append("")
        out.append(f"def test_{e}_validation():")
        out.append(f"    assert validate_{e}({E}(**A)) is None")
        out.append(f"    repo = {E}Repository()")
        out.append(f"    create, update = Create{E}Handler(repo), Update{E}Handler(repo)")
        out.append("    for over in BAD:")
        out.append("        with pytest.raises(ValidationError):")
        out.append(f"            validate_{e}({E}(**{{**A, **over}}))")
        out.append("        with pytest.raises(ValidationError):")
        out.append("            create.handle(**{**A, **over})")
        out.append("    assert repo.count() == 0")
        out.append("    create.handle(**A)")
        out.append("    for over in BAD:")
        out.append("        with pytest.raises(ValidationError):")
        out.append("            update.handle(1, **over)")
        if exp_a1:
            out.append(f"    assert repo.get(1).to_dict() == {exp_a1}")
        out.append("")
        return "\n".join(out).rstrip() + "\n"

    if architecture == "hexagonal":
        out.append(f"def test_{e}_service():")
        out.append(f"    repo, nt = {E}MemoryRepository(), FakeNotifier()")
        out.append(f"    s = {E}Service(repo, nt)")
    else:
        out.append(f"def test_{e}_service():")
        out.append(f"    s = {E}Service({E}Repository())")
    out.append("    a = s.create(**A); b = s.create(**B)")
    out.append("    assert (a.id, b.id) == (1, 2)")
    if architecture == "hexagonal" and exp_a1:
        out.append(f"    assert nt.events[0][0] == '{e}.created'")
    if exp_a1:
        out.append(f"    assert s.get(1).to_dict() == {exp_a1}")
    out.append("    assert [i.id for i in s.list_all()] == [1, 2]")
    if change:
        key = next(iter(change))
        out.append(f"    u = s.update(1, **{CHANGE})")
        out.append(f"    assert u.{key} == {change[key]!r} and s.get(1).{key} == {change[key]!r} and u.id == 1")
        if architecture == "hexagonal":
            out.append(f"    assert nt.events[-1][0] == '{e}.updated'")
    out.append("    s.delete(1)")
    out.append("    with pytest.raises(NotFoundError):")
    out.append("        s.get(1)")
    out.append("    assert [i.id for i in s.list_all()] == [2]")
    out.append("    assert s.create(**A).id == 3")
    out.append("")
    out.append("")
    out.append(f"def test_{e}_validation():")
    if architecture == "hexagonal":
        out.append(f"    repo, nt = {E}MemoryRepository(), FakeNotifier()")
        out.append(f"    s = {E}Service(repo, nt)")
    else:
        out.append(f"    s = {E}Service({E}Repository())")
    out.append("    for over in BAD:")
    out.append("        with pytest.raises(ValidationError):")
    out.append("            s.create(**{**A, **over})")
    out.append("    assert s.list_all() == []")
    out.append("    saved = s.create(**A)")
    out.append("    for over in BAD:")
    out.append("        with pytest.raises(ValidationError):")
    out.append("            s.update(saved.id, **over)")
    if exp_a1:
        out.append(f"    assert s.get(saved.id).to_dict() == {exp_a1}")
    out.append("    with pytest.raises(NotFoundError):")
    out.append("        s.update(99, **A)")
    out.append("")
    if architecture == "layered":
        out.append("")
        out.append(f"def test_{e}_handlers():")
        out.append(f"    s = {E}Service({E}Repository())")
        out.append(f"    r = create_{e}(s, A)")
        if exp_a1:
            out.append(f"    assert r == {{'status': 201, 'data': {exp_a1}}}")
        else:
            out.append("    assert r['status'] == 201")
        out.append("    if BAD:")
        out.append(f"        bad = create_{e}(s, {{**A, **BAD[0]}})")
        out.append("        assert bad['status'] == 400 and 'data' not in bad")
        out.append(f"    assert get_{e}(s, 1)['status'] == 200")
        out.append(f"    assert get_{e}(s, 99)['status'] == 404")
        out.append(f"    assert list_{p}(s)['status'] == 200")
        out.append(f"    assert delete_{e}(s, 1) == {{'status': 200, 'data': {{'deleted': 1}}}}")
        out.append(f"    assert delete_{e}(s, 1)['status'] == 404")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def generate_starter_tests(brief: str, test_data: dict[str, dict]) -> tuple[dict[str, str], list[str]]:
    """Return {file name: source} for test_base.py and one file per entity, plus notes."""
    architecture = detect_architecture(brief)
    entities = parse_brief_entities(brief)
    notes: list[str] = []
    tests: dict[str, str] = {"test_base.py": BASE_HEX if architecture == "hexagonal" else BASE_REPO}
    lookup = {k.lower(): v for k, v in test_data.items()}
    for entity in entities:
        data = lookup.get(entity.name.lower()) or lookup.get(entity.snake.lower()) or {}
        source = entity_tests(architecture, entity, data)
        if source is None:
            notes.append(
                f"no usable test data for {entity.name}, so no standard tests were generated for it"
            )
            continue
        try:
            compile(source, f"test_{entity.snake}.py", "exec")
        except SyntaxError as exc:
            notes.append(f"generated tests for {entity.name} did not compile (line {exc.lineno})")
            continue
        tests[f"test_{entity.snake}.py"] = source
    if not entities:
        notes.append("no entities found in the brief, so only tests/test_base.py was generated")
    return tests, notes
