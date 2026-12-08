# CSPEC: compact YAML spec for in-memory CRUD backends

A template compiler writes all the Python from the spec. Write ONLY YAML (plus one-line `logic` sentences).
OMIT every key whose default (shown below) is already right; set only what differs.

```yaml
architecture: layered            # layered | cqrs | hexagonal  (picks the module set and templates below)

# ---- shared by all architectures ----
errors: {not_found: NotFoundError, invalid: ValidationError}
models:                          # one @dataclass per entity
  id: {name: id, type: int, default: 0, position: last}      # position: first | last
  to_dict: to_dict               # method returning all fields (incl. id) as a dict
repo:                            # in-memory store: ids 1,2,3... assigned on add, never reused; get/update/delete raise not_found
  methods: {add: add, get: get, list: list_all, update: update, delete: delete, count: count}   # list is sorted by id
  base: Repository               # layered/cqrs: base class in repo.py
  subclass: "{Entity}Repository" # layered/cqrs: per-entity subclass
  finder: "find_by_{field}"      # finder(self, value) -> list of items whose field == value, id order
validator: "_validate_{entity}"  # module function validating an entity (first broken rule -> invalid error); cqrs default "validate_{entity}"

# ---- layered (modules errors, models, repo, services, handlers) ----
service:                         # also used by hexagonal
  class: "{Entity}Service"
  init: [repo]                   # constructor params, each kept as self.<name>; first one is the repository
  check: null                    # optional method name (self, e) that runs the validator
  methods: {create: create, get: get, list: list_all, update: update, delete: delete}
  # create(self, **data): build, validate, store, return.  update(self, item_id, **changes): copy + changes, validate,
  # save only if valid, return.  delete(self, item_id) -> None.
  events: null                   # optional notifications after a successful create/update/delete, e.g.
  # events: {attr: notifier, method: notify, created: "{entity}.created", updated: "{entity}.updated", deleted: "{entity}.deleted"}
  # payload: item.to_dict() for created/updated, {"id": item_id} for deleted
handlers:                        # thin functions returning {"status": code, "data": ...} or {"status": code, "error": msg}
  ops: {create: "create_{entity}", get: "get_{entity}", list: "list_{plural}", delete: "delete_{entity}"}   # optional update: "update_{entity}"
  status: {create: 201, get: 200, list: 200, update: 200, delete: 200, invalid: 400, not_found: 404}
  delete_data: {deleted: item_id}

# ---- cqrs (modules errors, models, repo, commands, queries) ----
cqrs:                            # every handler class has __init__(self, repo) keeping self.repo
  method: handle
  commands: {create: "Create{Entity}Handler", update: "Update{Entity}Handler", delete: "Delete{Entity}Handler"}   # handle(**data) / handle(item_id, **changes) / handle(item_id) -> None
  queries: {get: "Get{Entity}Handler", list: "List{Plural}Handler"}       # handle(item_id) / handle() -> list

# ---- hexagonal (modules errors, ports, models, mappers, adapters, services) ----
ports:
  repository: Repository         # ABC with abstract repo methods
  extra: []                      # more ABC ports, e.g. [{name: Mailer, methods: ["send(self, to: str, body: str) -> None"]}]
mappers: {to_record: "{entity}_to_record", to_domain: "{entity}_to_domain"}   # dict with all fields incl. id, and back
adapters:
  memory: "{Entity}MemoryRepository"          # in-memory, implements the port, has the finder
  json: "{Entity}JsonRepository"              # __init__(self, path); loads file if present; writes {next_id, items:[records by id]} after add/update/delete
  json_keys: {next_id: next_id, items: items}
  fake: "Fake{Entity}Repository"              # subclass of memory repo; appends method names to self.<fake_attr>
  fake_attr: calls
  fake_records: [add, get, list_all, update, delete]
  fakes: []                                    # recording fakes for extra ports, e.g. [{name: FakeMailer, implements: Mailer, record: sent}]
                                               # (each port method appends the tuple of its arguments to self.<record>)

# ---- all architectures ----
entities:
  - name: Member                 # {Entity}; {entity} = snake case; {plural} default {entity}+"s"; {Plural} = capitalised plural
    plural: members
    fields:                      # ordered; "type" or "type = default"; the id field is added by the compiler
      - name: str
      - level: int = 1
    finders: [name]
    rules:                       # "<field>: <rule>"; rules: not_blank | contains "<text>" | "> N" | ">= N" | "< N" | "<= N"
      - name: not_blank          #   between A and B (inclusive) | in [a, b] | digits | min_len N | max_len N | matches "<regex>"
      - level: between 1 and 5
extras:                          # anything beyond plain CRUD. Placement, one of:
  - owner: MemberService         #   owner: <generated class>          -> method added to that class
    sig: "upgrade(self, item_id: int) -> Member"
    transition: {field: level, from: [1, 2], to: 3}   # template: get via repo, require field in from (else invalid), set to, validate, repo.update, return
  - new_class: MemberReportHandler   # new_class: <Name> + file: <module> -> new class with __init__(self, repo) (or init: [...])
    file: queries.py
    sig: "handle(self, level: int) -> list"
    logic: "members whose level equals level, sorted by name then id"
  - owner: "module:services.py"  #   owner: "module:<file>"            -> module-level function
    sig: "total_levels(members: list) -> int"
    logic: "sum of m.level over members; 0 when empty"
```
`logic`: one short sentence for a small code model: name the exact fields/arguments, every check, the error to raise and what to return.
In methods, self.repo is the entity's repository (with its finders); the validator function is available in the write-side module.
