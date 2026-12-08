# Project: fleet maintenance backend (hexagonal: ports and adapters)

Write a small Python backend with these modules (standard library only): `errors.py`, `ports.py`, `models.py`, `mappers.py`, `adapters.py`, `services.py`. Use exactly the names and signatures below.

## Architecture (same for every entity)
- `errors.py`: `class NotFoundError(Exception)` and `class ValidationError(Exception)`.
- `ports.py` (the interfaces): `class Repository(ABC)` with abstract methods `add(self, item)`, `get(self, item_id)`, `list_all(self)`, `update(self, item)`, `delete(self, item_id)`, `count(self)`; and `class Notifier(ABC)` with abstract method `notify(self, event: str, payload: dict) -> None`. Both use `abc.ABC` and `abc.abstractmethod`, so they cannot be instantiated.
- `models.py`: one `@dataclass` per entity with the fields listed below in that order, except that `id: int = 0` is always the LAST field. Fields with a default come after fields without one. Every model has `to_dict(self) -> dict` returning all fields (including id) as a plain dict.
- `mappers.py` (boundary mapping), for each entity: `<entity>_to_record(item) -> dict` (the stored record: all fields including id) and `<entity>_to_domain(record: dict) -> <Entity>` (builds the entity back from such a record, including its id).
- `adapters.py`:
  - `class FakeNotifier(Notifier)`: `__init__(self)` creates `self.events = []`; `notify(self, event, payload)` appends the tuple `(event, payload)` to it.
  - For each entity three repository adapters implementing the `Repository` port:
    - `<Entity>MemoryRepository(Repository)`: in-memory. `__init__(self)`, `add` (assigns the next id 1, 2, 3 ...; ids are never reused; stores and returns the item), `get` (raises `NotFoundError` if missing), `list_all` (sorted by id), `update` (replaces the stored item with the same id and returns it; `NotFoundError` if missing), `delete` (`NotFoundError` if missing, returns None), `count`, plus `find_by_<field>(self, value) -> list` returning the items whose field equals value, in id order (the field is given per entity below).
    - `<Entity>JsonRepository(Repository)`: same behaviour and the same `find_by_<field>`, but persistent: `__init__(self, path)` loads the file if it exists; after every `add`, `update` and `delete` it writes the whole store to `path` as JSON `{"next_id": <int>, "items": [<records from the mapper, sorted by id>]}`. A new instance on the same path sees the same items and continues the id sequence. It uses the entity's two mapper functions.
    - `Fake<Entity>Repository(<Entity>MemoryRepository)`: for tests; behaves like the memory repository but also appends the method name (`"add"`, `"get"`, `"list_all"`, `"update"`, `"delete"`) to `self.calls` (a list created in `__init__`) every time that method is called.
- `services.py` (the application core): one class per entity named `<Entity>Service` with `__init__(self, repo, notifier)` (keeps `self.repo` and `self.notifier`), `_check(self, e) -> None` (validates an entity against its rules and raises `ValidationError` with a short message), `create(self, **data)` (builds the entity, validates it, stores it with `repo.add`, calls `notifier.notify("<entity>.created", item.to_dict())` and returns the stored item; an invalid entity is not stored and not notified), `get(self, item_id)`, `list_all(self)`, `update(self, item_id, **changes)` (applies the changes to a copy of the stored item, validates, saves with `repo.update`, calls `notifier.notify("<entity>.updated", item.to_dict())` and returns the item; an invalid change leaves the stored item untouched), `delete(self, item_id)` (deletes, then calls `notifier.notify("<entity>.deleted", {"id": item_id})`, returns None). Unknown ids raise `NotFoundError` (and nothing is notified).
  The event names use the lower-case entity name given below, e.g. `"student.created"`.

## Entities
### Driver (lower-case `driver`)
- Fields: `name: str`, `license_no: str`, then `id: int = 0`
- Validation: name must not be blank (after stripping spaces); license_no must be exactly 8 characters long
- Repository finder: `find_by_license_no`

### Vehicle (lower-case `vehicle`)
- Fields: `plate: str`, `model: str`, `mileage: int`, `status: str = 'active'`, then `id: int = 0`
- Validation: plate must not be blank (after stripping spaces); mileage must not be negative; status must be one of active, in_service, retired
- Repository finder: `find_by_model`

### Depot (lower-case `depot`)
- Fields: `name: str`, `city: str`, `bays: int`, then `id: int = 0`
- Validation: name must not be blank (after stripping spaces); bays must be at least 1
- Repository finder: `find_by_city`

### Repair (lower-case `repair`)
- Fields: `vehicle_id: int`, `description: str`, `cost: float`, `done: bool = False`, then `id: int = 0`
- Validation: description must not be blank (after stripping spaces); cost must not be negative
- Repository finder: `find_by_vehicle_id`

### Refuel (lower-case `refuel`)
- Fields: `vehicle_id: int`, `litres: float`, `price_per_litre: float`, then `id: int = 0`
- Validation: litres must be greater than 0; price_per_litre must be greater than 0
- Repository finder: `find_by_vehicle_id`

## Extra rules
- `VehicleService.add_mileage(self, item_id: int, km: int) -> Vehicle`: km must be at least 1 (otherwise `ValidationError`, and nothing changes); adds km to the vehicle's mileage, saves it with `repo.update` and returns it. (No notification.)
- `VehicleService.send_to_service(self, item_id: int) -> Vehicle`: allowed only when the status is `"active"` (otherwise `ValidationError`); sets `"in_service"`, saves and returns it. `VehicleService.release(self, item_id: int) -> Vehicle`: allowed only when the status is `"in_service"` (otherwise `ValidationError`); sets `"active"`, saves and returns it. `VehicleService.retire(self, item_id: int) -> Vehicle`: allowed unless the status is already `"retired"` (then `ValidationError`); sets `"retired"`, saves and returns it. (No notifications.)
- `RepairService.open_repairs(self, vehicle_id: int) -> list`: that vehicle's repairs whose `done` is False, sorted by `cost` descending (ties by id ascending).
- `RefuelService.total_fuel_cost(self, vehicle_id: int) -> float`: sum of `litres * price_per_litre` over that vehicle's refuels, rounded to 2 decimals (`0.0` if none).
- Module-level function in `services.py`: `service_due(mileage: int, last_service_mileage: int, interval: int = 10000) -> bool`: True when `mileage - last_service_mileage` is at least `interval`, else False; raise `ValueError` if mileage is less than last_service_mileage.
