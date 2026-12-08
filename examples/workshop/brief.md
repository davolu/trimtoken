# Project: bike workshop backend (layered, in-memory)

Write a small layered Python backend with these modules (standard library only): `errors.py`, `models.py`, `repo.py`, `services.py`, `handlers.py`. Use exactly the names and signatures below.

## Architecture (same for every entity)
- `errors.py`: `class NotFoundError(Exception)` and `class ValidationError(Exception)`.
- `models.py`: one `@dataclass` per entity with the fields listed below in that order, except that `id: int = 0` is always the LAST field. Fields with a default come after fields without one. Every model has `to_dict(self) -> dict` returning all fields (including id) as a plain dict.
- `repo.py`: a base class `Repository` (in-memory) with `__init__(self)`, `add(self, item)` (assigns the next id: 1, 2, 3 ...; ids are never reused; stores and returns the item), `get(self, item_id)` (raises `NotFoundError` if missing), `list_all(self) -> list` (sorted by id), `update(self, item)` (replaces the stored item with the same id, returns it; `NotFoundError` if missing), `delete(self, item_id) -> None` (`NotFoundError` if missing), `count(self) -> int`. Then one subclass per entity named `<Entity>Repository(Repository)` with one extra method `find_by_<field>(self, value) -> list` returning the items whose field equals value, in id order (the field is given per entity below).
- `services.py`: one class per entity named `<Entity>Service` with `__init__(self, repo)` (keeps it as `self.repo`), `create(self, **data)` (builds the entity from the keyword fields, validates it with the entity's rules, stores it via the repo and returns it; an invalid entity is not stored), `get(self, item_id)`, `list_all(self)`, `update(self, item_id, **changes)` (applies the changes to a copy, validates the result and only then saves it and returns it; an invalid change leaves the stored item untouched), `delete(self, item_id)` (returns None). Invalid data raises `ValidationError` with a short message. Unknown ids raise `NotFoundError`.
- `handlers.py`: for each entity four thin functions that return plain dicts (`service` is the entity's service object, `item_id` an int):
  - `create_<entity>(service, payload: dict) -> dict`: `{"status": 201, "data": item.to_dict()}`, or `{"status": 400, "error": "<message>"}` on `ValidationError`.
  - `get_<entity>(service, item_id: int) -> dict`: `{"status": 200, "data": ...}` or `{"status": 404, "error": "<message>"}`.
  - `list_<plural>(service) -> dict`: `{"status": 200, "data": [item dicts in id order]}`.
  - `delete_<entity>(service, item_id: int) -> dict`: `{"status": 200, "data": {"deleted": item_id}}` or `{"status": 404, "error": "<message>"}`.
  Function names use the lower-case entity name and the plural given below, e.g. `create_customer`, `list_customers`.

## Entities
### Customer (lower-case `customer`, plural `customers`)
- Fields: `name: str`, `phone: str`, then `id: int = 0`
- Validation: name must not be blank (after stripping spaces); phone must contain digits only
- Repository finder: `find_by_phone`

### Bike (lower-case `bike`, plural `bikes`)
- Fields: `owner_id: int`, `model: str`, `mileage: int`, then `id: int = 0`
- Validation: model must not be blank (after stripping spaces); mileage must not be negative
- Repository finder: `find_by_owner_id`

### Mechanic (lower-case `mechanic`, plural `mechanics`)
- Fields: `name: str`, `grade: int`, then `id: int = 0`
- Validation: name must not be blank (after stripping spaces); grade must be between 1 and 5 inclusive
- Repository finder: `find_by_grade`

### Job (lower-case `job`, plural `jobs`)
- Fields: `bike_id: int`, `mechanic_id: int`, `hours: int`, `status: str = 'open'`, then `id: int = 0`
- Validation: hours must be between 1 and 40 inclusive; status must be one of open, done, cancelled
- Repository finder: `find_by_bike_id`

### Invoice (lower-case `invoice`, plural `invoices`)
- Fields: `job_id: int`, `amount: float`, `note: str`, then `id: int = 0`
- Validation: amount must be greater than 0; note must not be blank (after stripping spaces)
- Repository finder: `find_by_job_id`

## Extra rules
- `BikeService.add_mileage(self, item_id: int, km: int) -> Bike`: km must be at least 1 (otherwise `ValidationError`, and nothing changes); adds km to the bike's mileage, saves it and returns it. Unknown id: `NotFoundError`.
- `JobService.complete(self, item_id: int) -> Job`: allowed only when the job's status is `"open"` (otherwise `ValidationError`); sets the status to `"done"`, saves and returns it.
- `JobService.cancel(self, item_id: int) -> Job`: allowed only when the status is `"open"` (otherwise `ValidationError`); sets `"cancelled"`, saves and returns it.
- `JobService.open_jobs_for_bike(self, bike_id: int) -> list`: that bike's jobs whose status is `"open"`, sorted by `hours` ascending (then by id).
- `InvoiceService.total_for_job(self, job_id: int) -> float`: sum of `amount` over that job's invoices, rounded to 2 decimals (`0.0` if none).
- Module-level function in `services.py`: `labour_charge(hours: int, rate: float = 45.0) -> float`: `0.0` if hours is 0 or less; otherwise `hours * rate`, rounded to 2 decimals. Raise `ValueError` if rate is negative.
