"""The workshop example is large enough to test, and its suite passes a correct build."""

from pathlib import Path

from trimtoken.languages.python.backend import PythonBackend

ROOT = Path(__file__).resolve().parents[1] / "examples" / "workshop"

SPEC = """
architecture: layered
entities:
  - name: Customer
    plural: customers
    fields:
      - name: str
      - phone: str
    finders: [phone]
    rules:
      - name: not_blank
      - phone: digits
  - name: Bike
    plural: bikes
    fields:
      - owner_id: int
      - model: str
      - mileage: int
    finders: [owner_id]
    rules:
      - model: not_blank
      - mileage: ">= 0"
  - name: Mechanic
    plural: mechanics
    fields:
      - name: str
      - grade: int
    finders: [grade]
    rules:
      - name: not_blank
      - grade: between 1 and 5
  - name: Job
    plural: jobs
    fields:
      - bike_id: int
      - mechanic_id: int
      - hours: int
      - status: "str = 'open'"
    finders: [bike_id]
    rules:
      - hours: between 1 and 40
      - status: "in [open, done, cancelled]"
  - name: Invoice
    plural: invoices
    fields:
      - job_id: int
      - amount: float
      - note: str
    finders: [job_id]
    rules:
      - amount: "> 0"
      - note: not_blank
extras:
  - owner: BikeService
    sig: "add_mileage(self, item_id: int, km: int) -> Bike"
    logic: "km at least 1 else ValidationError and no change; add km to mileage; save"
  - owner: JobService
    sig: "complete(self, item_id: int) -> Job"
    transition: {field: status, from: [open], to: done}
  - owner: JobService
    sig: "cancel(self, item_id: int) -> Job"
    transition: {field: status, from: [open], to: cancelled}
  - owner: JobService
    sig: "open_jobs_for_bike(self, bike_id: int) -> list"
    logic: "open jobs for that bike, sorted by hours then id"
  - owner: InvoiceService
    sig: "total_for_job(self, job_id: int) -> float"
    logic: "sum of amount for that job, rounded to 2 decimals, 0.0 if none"
  - owner: "module:services.py"
    sig: "labour_charge(hours: int, rate: float = 45.0) -> float"
    logic: "0.0 if hours <= 0; else hours * rate rounded to 2; ValueError if rate < 0"
"""

LOGIC = {
    "add_mileage": """def add_mileage(self, item_id: int, km: int) -> Bike:
    item = self.repo.get(item_id)
    if isinstance(km, bool) or not isinstance(km, (int, float)) or km < 1:
        raise ValidationError("km must be at least 1")
    item = replace(item, mileage=item.mileage + km)
    _validate_bike(item)
    return self.repo.update(item)
""",
    "open_jobs_for_bike": """def open_jobs_for_bike(self, bike_id: int) -> list:
    rows = [job for job in self.repo.find_by_bike_id(bike_id) if job.status == "open"]
    return sorted(rows, key=lambda job: (job.hours, job.id))
""",
    "total_for_job": """def total_for_job(self, job_id: int) -> float:
    return round(sum(row.amount for row in self.repo.find_by_job_id(job_id)), 2)
""",
    "labour_charge": """def labour_charge(hours: int, rate: float = 45.0) -> float:
    if rate < 0:
        raise ValueError("rate must not be negative")
    if hours <= 0:
        return 0.0
    return round(float(hours) * float(rate), 2)
""",
}


def _load_tests() -> dict[str, str]:
    return {path.name: path.read_text(encoding="utf-8") for path in sorted((ROOT / "tests").glob("test_*.py"))}


def test_workshop_example_has_a_real_suite():
    brief = (ROOT / "brief.md").read_text(encoding="utf-8")
    tests = _load_tests()
    assert "BikeService.add_mileage" in brief
    assert len(brief.splitlines()) >= 45
    assert PythonBackend().count_tests(tests) >= 20


def test_workshop_tests_pass_against_a_correct_build():
    def write(unit):
        name = unit["unit"]["sig"].split("(")[0].strip()
        return LOGIC[name]

    backend = PythonBackend()
    filled = backend.compile_and_fill(SPEC, {}, write)
    assert filled.problems == [], filled.problems
    tests = _load_tests()
    result = backend.run_tests(filled.files, tests, backend.count_tests(tests))
    assert result.passed == result.total, result.output
