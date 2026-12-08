# Project: library lending backend (layered, in-memory)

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
  Function names use the lower-case entity name and the plural given below, e.g. `create_product`, `list_products`.

## Entities
### Member (lower-case `member`, plural `members`)
- Fields: `name: str`, `email: str`, then `id: int = 0`
- Validation: name must not be blank (after stripping spaces); email must contain an '@'
- Repository finder: `find_by_email`

### Book (lower-case `book`, plural `books`)
- Fields: `title: str`, `author: str`, `copies: int`, then `id: int = 0`
- Validation: title must not be blank (after stripping spaces); copies must not be negative
- Repository finder: `find_by_author`

### Branch (lower-case `branch`, plural `branches`)
- Fields: `name: str`, `city: str`, `opening_hour: int`, then `id: int = 0`
- Validation: name must not be blank (after stripping spaces); opening_hour must be between 0 and 23 inclusive
- Repository finder: `find_by_city`

### Loan (lower-case `loan`, plural `loans`)
- Fields: `member_id: int`, `book_id: int`, `days: int`, `status: str = 'open'`, then `id: int = 0`
- Validation: days must be between 1 and 60 inclusive; status must be one of open, returned, lost
- Repository finder: `find_by_member_id`

### Fine (lower-case `fine`, plural `fines`)
- Fields: `member_id: int`, `amount: float`, `reason: str`, then `id: int = 0`
- Validation: amount must be greater than 0; reason must not be blank (after stripping spaces)
- Repository finder: `find_by_member_id`

## Extra rules
- `BookService.add_copies(self, item_id: int, qty: int) -> Book`: qty must be at least 1 (otherwise `ValidationError`); adds qty to the book's copies, saves it and returns it. Unknown id: `NotFoundError`.
- `BookService.remove_copies(self, item_id: int, qty: int) -> Book`: qty must be at least 1 and not more than the book's current copies (otherwise `ValidationError`, and nothing changes); subtracts qty from copies, saves it and returns it. Unknown id: `NotFoundError`.
- `LoanService.return_loan(self, item_id: int) -> Loan`: allowed only when the loan's status is `"open"` (otherwise `ValidationError`); sets the status to `"returned"`, saves and returns it.
- `LoanService.mark_lost(self, item_id: int) -> Loan`: allowed only when the status is `"open"` (otherwise `ValidationError`); sets `"lost"`, saves and returns it.
- `LoanService.open_loans_for_member(self, member_id: int) -> list`: that member's loans whose status is `"open"`, sorted by `days` ascending (then by id).
- `FineService.total_for_member(self, member_id: int) -> float`: sum of `amount` over that member's fines, rounded to 2 decimals (`0.0` if none).
- Module-level function in `services.py`: `late_fee(days_late: int) -> float`: `0.0` if days_late is 0 or less; otherwise 0.25 per day late, but never more than 10.0; rounded to 2 decimals.
