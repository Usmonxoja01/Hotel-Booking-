# ADR-001: A modular monolith with four modules
**Status:** accepted (P06)

**Context.** One small hotel, one team, one database. The business has four areas (Rooms, Reservations, Payments, Notifications) that will change at different speeds.

**Decision.** One program, four modules. Each module has a public contract (`__init__.py`) and internal code (`internal.py`). Only `main.py` and the tests may import internal code. Three automatic checks (`test_contracts.py`) fail the build if a module reaches into another module's internal code, if a dependency is not on the context map, or if anyone but the wiring names internal code.

**Alternatives rejected.** Separate services (network calls, deployment cost and failure modes we do not need for 40 rooms). A plain layered app (nothing stops the areas from growing into each other).

**Consequences.** Cheap to run, easy to change one area. The borders are real only as long as the checks run. If one area later needs its own scale or team, its contract is already the API to cut along.

**Proof.** Same 8 behaviour tests pass after the move. Breaking a border on purpose (`from ..notifications.internal import EmailSender` in `booking.py`) turns `test_1_no_module_reaches_into_another_modules_internal_code` red; removing the line turns it green.
