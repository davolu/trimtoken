# Project: event ticketing backend (CQRS-style command and query handlers, in-memory)

Write a small Python backend with these modules (standard library only): `errors.py`, `models.py`, `repo.py`, `commands.py`, `queries.py`. Use exactly the names and signatures below.

## Architecture (same for every entity)
- `errors.py`: `class NotFoundError(Exception)` and `class ValidationError(Exception)`.
- `models.py`: one `@dataclass` per entity with the fields listed below in that order, except that `id: int = 0` is always the LAST field. Fields with a default come after fields without one. Every model has `to_dict(self) -> dict` returning all fields (including id) as a plain dict.
- `repo.py`: a base class `Repository` (in-memory) with `__init__(self)`, `add(self, item)` (assigns the next id: 1, 2, 3 ...; ids are never reused; stores and returns the item), `get(self, item_id)` (raises `NotFoundError` if missing), `list_all(self) -> list` (sorted by id), `update(self, item)` (replaces the stored item with the same id, returns it; `NotFoundError` if missing), `delete(self, item_id) -> None` (`NotFoundError` if missing), `count(self) -> int`. Then one subclass per entity named `<Entity>Repository(Repository)` with one extra method `find_by_<field>(self, value) -> list` returning the items whose field equals value, in id order (the field is given per entity below).
- `commands.py` (write side), for each entity:
  - `validate_<entity>(item) -> None`: checks the entity's validation rules and raises `ValidationError` with a short message on the first broken rule.
  - `Create<Entity>Handler` with `__init__(self, repo)` (keeps `self.repo`) and `handle(self, **data)`: builds the entity from the keyword fields, validates it, stores it with `repo.add` and returns it (an invalid entity is not stored).
  - `Update<Entity>Handler` with `__init__(self, repo)` and `handle(self, item_id, **changes)`: applies the changes to a copy of the stored item, validates the result, and only then saves it with `repo.update` and returns it (an invalid change leaves the stored item untouched).
  - `Delete<Entity>Handler` with `__init__(self, repo)` and `handle(self, item_id)`: deletes the item, returns None.
- `queries.py` (read side), for each entity:
  - `Get<Entity>Handler` with `__init__(self, repo)` and `handle(self, item_id)`: returns the item.
  - `List<Plural>Handler` with `__init__(self, repo)` and `handle(self) -> list`: all items in id order. `<Plural>` is the capitalised plural given below, e.g. `ListProductsHandler`.
- Unknown ids raise `NotFoundError`.

## Entities
### Venue (lower-case `venue`, plural `venues`, handler plural `Venues`)
- Fields: `name: str`, `capacity: int`, then `id: int = 0`
- Validation: name must not be blank (after stripping spaces); capacity must be at least 1
- Repository finder: `find_by_name`

### Performer (lower-case `performer`, plural `performers`, handler plural `Performers`)
- Fields: `name: str`, `genre: str`, then `id: int = 0`
- Validation: name must not be blank (after stripping spaces); genre must not be blank (after stripping spaces)
- Repository finder: `find_by_genre`

### Event (lower-case `event`, plural `events`, handler plural `Events`)
- Fields: `title: str`, `venue_id: int`, `date: str`, `seats_left: int`, then `id: int = 0`
- Validation: title must not be blank (after stripping spaces); date must look like 'YYYY-MM-DD' (four digits, dash, two digits, dash, two digits; only the format is checked); seats_left must not be negative
- Repository finder: `find_by_venue_id`

### Ticket (lower-case `ticket`, plural `tickets`, handler plural `Tickets`)
- Fields: `event_id: int`, `holder: str`, `price: float`, `status: str = 'reserved'`, then `id: int = 0`
- Validation: holder must not be blank (after stripping spaces); price must not be negative; status must be one of reserved, paid, refunded
- Repository finder: `find_by_event_id`

### Promo (lower-case `promo`, plural `promos`, handler plural `Promos`)
- Fields: `code: str`, `percent: int`, then `id: int = 0`
- Validation: code must be 4 to 10 characters long and contain only upper-case letters A-Z and digits; percent must be between 1 and 90 inclusive
- Repository finder: `find_by_code`

## Extra rules
- `commands.py`: `PayTicketHandler(repo)` with `handle(self, item_id: int) -> Ticket`: allowed only when the ticket's status is `"reserved"` (otherwise `ValidationError`); sets `"paid"`, saves and returns it. `RefundTicketHandler(repo)` with `handle(self, item_id: int) -> Ticket`: allowed only when the status is `"paid"` (otherwise `ValidationError`); sets `"refunded"`, saves and returns it.
- `commands.py`: `SellSeatsHandler(repo)` (repo is an `EventRepository`) with `handle(self, item_id: int, qty: int) -> Event`: qty must be at least 1 and not more than the event's current `seats_left` (otherwise `ValidationError`, and nothing changes); subtracts qty from `seats_left`, saves and returns the event. Unknown id: `NotFoundError`.
- `queries.py`: `EventTicketsHandler(repo)` (a `TicketRepository`) with `handle(self, event_id: int) -> list`: that event's tickets whose status is not `"refunded"`, sorted by `price` descending (ties by id ascending).
- `queries.py`: `EventRevenueHandler(repo)` (a `TicketRepository`) with `handle(self, event_id: int) -> float`: sum of `price` over that event's tickets whose status is `"paid"`, rounded to 2 decimals (`0.0` if none).
- `queries.py`: module-level function `apply_discount(price: float, percent: int) -> float`: the price reduced by `percent` per cent, rounded to 2 decimals; raise `ValueError` if percent is below 0 or above 100.
