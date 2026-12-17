# Hybrid repair of `dummy_project_3-20261128-011052`

Started 2026-11-28T01:11:31; took 1128 s. LLM calls: 22 (0 from cache), tokens in 37,295, out 150,008.

Tests before: pass; after: pass.

| File | Status | Model issues | Review issues | Linter issues | Linter left | Rounds | Attempts |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `tickets/__init__.py` | no_issues | 0 | 0 | 0 | 0 | 0 | 0 |
| `tickets/accounts.py` | fixed | 3 | 5 | 5 | 0 | 1 | 1 |
| `tickets/events.py` | fixed | 1 | 3 | 19 | 0 | 1 | 1 |
| `tickets/orders.py` | fixed | 6 | 6 | 11 | 0 | 1 | 1 |
| `tickets/reports.py` | fixed | 1 | 5 | 4 | 0 | 1 | 1 |
| `tickets/storage.py` | fixed | 0 | 11 | 10 | 0 | 1 | 1 |
| `web/auth.js` | fixed | 0 | 5 | 12 | 0 | 1 | 1 |
| `web/dates.js` | fixed | 0 | 0 | 5 | 0 | 1 | 1 |
| `web/pricing.js` | fixed | 0 | 4 | 11 | 0 | 1 | 1 |
| `web/seatmap.js` | fixed | 0 | 4 | 12 | 0 | 2 | 2 |

## `tickets/accounts.py` (fixed)

- [model] `python:S1172` lines 22-35, p=0.56: Unused function parameters should be removed
- [model] `python:S1172` lines 37-43, p=0.83: Unused function parameters should be removed
- [model] `python:S1172` lines 61-66, p=0.65: Unused function parameters should be removed
- [llm] `python:S2068` line 9: Hard-coded credentials should not be stored in source code.
- [llm] `python:S4790` line 27: SHA-1 is a weak cryptographic hash function and should not be used for hashing passwords.
- [llm] `python:S4790` line 33: SHA-1 is a weak cryptographic hash function and should not be used for hashing passwords.
- [llm] `python:S2245` line 49: Pseudorandom number generators should not be used to generate security-sensitive tokens such as reset codes.
- [llm] `python:S4790` line 56: SHA-1 is a weak cryptographic hash function and should not be used for hashing passwords.
- [linter] `ruff:S105` lines 9-9: Possible hardcoded password assigned to: "SMTP_PASSWORD"
- [linter] `ruff:S324` lines 32-32: Probable use of insecure hash functions in `hashlib`: `sha1`
- [linter] `ruff:S324` lines 39-39: Probable use of insecure hash functions in `hashlib`: `sha1`
- [linter] `ruff:S311` lines 57-57: Standard pseudo-random generators are not suitable for cryptographic purposes
- [linter] `ruff:S324` lines 64-64: Probable use of insecure hash functions in `hashlib`: `sha1`
- Linter issues left after each round: [0]

## `tickets/events.py` (fixed)

- [model] `python:S112` lines 56-60, p=0.99: "Exception" and "BaseException" should not be raised
- [llm] `python:S1542` line 23: Rename function 'isWeekend' to follow snake_case naming convention.
- [llm] `python:S1066` line 40: Merge this 'if' statement with the nested 'if' statement.
- [llm] `python:S1066` line 66: Merge this 'if' statement with the nested 'if' statement.
- [linter] `ruff:A002` lines 9-9: Function argument `id` is shadowing a Python builtin
- [linter] `python:S116` line 15: an instance attribute `self.x = ...` whose name does not match ^[_a-z][_a-z0-9]*$
- [linter] `python:S100` line 23: a method whose name does not match ^[a-z_][a-z0-9_]*$ (e.g. camelCase), in a class without a base class
- [linter] `ruff:N802` lines 23-23: Function name `isWeekend` should be lowercase
- [linter] `python:S3776` line 26: a function with cognitive complexity above 15
- [linter] `ruff:C901` lines 26-26: `price_for` is too complex (12 > 10)
- [linter] `python:S112` line 28: `raise Exception(...)` or `raise BaseException(...)`
- [linter] `ruff:TRY002` lines 28-28: Create your own exception
- [linter] `ruff:SIM114` lines 34-37: Combine `if` branches using logical `or` operator
- [linter] `ruff:SIM102` lines 40-41: Use a single `if` statement instead of nested `if` statements
- [linter] `python:S1481` line 59: a local variable never read: assigned, unpacked, a loop or comprehension variable, or an `except ... as` name
- [linter] `ruff:BLE001` lines 59-59: Do not catch blind exception: `Exception`
- [linter] `ruff:F841` lines 59-59: Local variable `e` is assigned to but never used
- [linter] `python:S112` line 60: `raise Exception(...)` or `raise BaseException(...)`
- [linter] `ruff:B904` lines 60-60: Within an `except` clause, raise exceptions with `raise ... from err` or `raise ... from None` to distinguish them from errors in exception handling
- [linter] `ruff:TRY002` lines 60-60: Create your own exception
- [linter] `ruff:SIM102` lines 66-67: Use a single `if` statement instead of nested `if` statements
- [linter] `ruff:SIM118` lines 75-75: Use `key in dict` instead of `key in dict.keys()`
- [linter] `python:S3358` line 85: a conditional expression nested inside another; use an if statement
- Linter issues left after each round: [0]
- Changed signature: `Event.__init__(self, id, name, venue, day, capacity, price) -> Event.__init__(self, event_id, name, venue, day, capacity, price)`
- Changed signature: `Event.isWeekend renamed to Event.is_weekend`
- Changed signature: `the attribute Event.basePrice renamed to Event.base_price`
- Updated caller: `tests/test_tickets.py`

## `tickets/orders.py` (fixed)

- [model] `python:S112` lines 18-22, p=0.81: "Exception" and "BaseException" should not be raised
- [model] `python:S1481` lines 30-41, p=0.48: Unused local variables should be removed
- [model] `python:S1763` lines 30-41, p=0.51: All code should be reachable
- [model] `python:S1172` lines 43-62, p=0.86: Unused function parameters should be removed
- [model] `python:S112` lines 64-74, p=0.72: "Exception" and "BaseException" should not be raised
- [model] `python:S117` lines 76-96, p=0.52: Local variable and function parameter names should comply with a naming convention
- [llm] `python:S6974` line 34: Iterate directly over 'ROWS' instead of using 'range(len(...))'.
- [llm] `python:S1066` line 38: Merge this 'if' statement with the enclosing one.
- [llm] `python:S112` line 56: Raise a specific exception instead of the generic 'Exception'.
- [llm] `python:S1172` line 63: Remove the unused function parameter 'reason'.
- [llm] `python:S2115` line 65: Use identity comparison 'is None' instead of equality operator '== None'.
- [llm] `python:S125` line 84: Remove this commented-out code.
- [linter] `python:S112` line 21: `raise Exception(...)` or `raise BaseException(...)`
- [linter] `ruff:TRY002` lines 21-21: Create your own exception
- [linter] `ruff:SIM102` lines 38-39: Use a single `if` statement instead of nested `if` statements
- [linter] `python:S112` line 57: `raise Exception(...)` or `raise BaseException(...)`
- [linter] `ruff:TRY002` lines 57-57: Create your own exception
- [linter] `python:S1172` line 64: a function or method parameter (including *args/**kwargs) never used in the body; not self, not in special or overriding methods, callbacks or test functions
- [linter] `ruff:ARG002` lines 64-64: Unused method argument: `reason`
- [linter] `ruff:E711` lines 66-66: Comparison to `None` should be `cond is None`
- [linter] `python:S112` line 67: `raise Exception(...)` or `raise BaseException(...)`
- [linter] `ruff:TRY002` lines 67-67: Create your own exception
- [linter] `ruff:ERA001` lines 89-89: Found commented-out code
- Linter issues left after each round: [0]
- Changed signature: `BoxOffice.refund(self, ticket_id, reason) -> BoxOffice.refund(self, ticket_id)`

## `tickets/reports.py` (fixed)

- [model] `python:S1763` lines 61-68, p=0.77: All code should be reachable
- [llm] `python:S5443` line 7: Using '/tmp' or other shared temporary directories is security-sensitive.
- [llm] `python:S5727` line 19: Comparison to None should use 'is' rather than '=='.
- [llm] `python:S2095` line 22: Use a 'with' statement when opening files to ensure resources are properly closed.
- [llm] `python:S2076` line 54: Executing OS commands constructed from string concatenation is vulnerable to command injection.
- [llm] `python:S1643` line 59: Strings should not be concatenated using '+' in a loop; consider using 'str.join'.
- [linter] `ruff:S108` lines 7-7: Probable insecure usage of temporary file or directory: "/tmp/ticket-reports"
- [linter] `ruff:E711` lines 19-19: Comparison to `None` should be `cond is None`
- [linter] `ruff:SIM115` lines 22-22: Use a context manager for opening files
- [linter] `ruff:S605` lines 58-58: Starting a process with a shell, possible injection detected
- Linter issues left after each round: [0]

## `tickets/storage.py` (fixed)

- [llm] `python:S2068` line 7: Hard-coded credentials and tokens should not be stored in source code.
- [llm] `python:S2077` line 26: Use parameterized queries instead of formatting SQL queries with f-strings.
- [llm] `python:S2077` line 34: Use parameterized queries instead of string concatenation to format SQL queries.
- [llm] `python:S5727` line 35: Comparison to 'None' should be performed using 'is' instead of '=='.
- [llm] `python:S2077` line 44: Use parameterized queries instead of string concatenation to format SQL queries.
- [llm] `python:S2077` line 49: Use parameterized queries instead of '%' formatting in SQL queries.
- [llm] `python:S2077` line 59: Use parameterized queries instead of f-strings to format SQL queries.
- [llm] `python:S2077` line 62: Use parameterized queries instead of f-strings to format SQL queries.
- [llm] `python:S2077` line 66: Use parameterized queries instead of '%' formatting in SQL queries.
- [llm] `python:S2612` line 75: Setting loose file permissions (0o666) is security-sensitive.
- [llm] `python:S5720` line 79: Deserializing untrusted data with pickle is security-sensitive.
- [linter] `ruff:S105` lines 7-7: Possible hardcoded password assigned to: "ADMIN_TOKEN"
- [linter] `ruff:S608` lines 29-30: Possible SQL injection vector through string-based query construction
- [linter] `ruff:S608` lines 36-36: Possible SQL injection vector through string-based query construction
- [linter] `ruff:E711` lines 37-37: Comparison to `None` should be `cond is None`
- [linter] `ruff:S608` lines 52-53: Possible SQL injection vector through string-based query construction
- [linter] `ruff:S608` lines 59-59: Possible SQL injection vector through string-based query construction
- [linter] `ruff:S608` lines 65-65: Possible SQL injection vector through string-based query construction
- [linter] `ruff:S608` lines 69-69: Possible SQL injection vector through string-based query construction
- [linter] `ruff:S103` lines 79-79: `os.chmod` setting a permissive mask `0o666` on file or directory
- [linter] `ruff:S301` lines 83-83: `pickle` and modules that wrap it can be unsafe when used to deserialize untrusted data, possible security issue
- Linter issues left after each round: [0]

## `web/auth.js` (fixed)

- [llm] `sonarjs:S6437` line 5: Hard-coded credentials or secrets should not be used.
- [llm] `sonarjs:S5804` line 34: Comparing cryptographic signatures with standard equality operators is vulnerable to timing attacks; use 'crypto.timingSafeEqual' instead.
- [llm] `sonarjs:S2245` line 38: Using pseudorandom number generator 'Math.random' for security-sensitive tokens is not safe.
- [llm] `sonarjs:S4790` line 42: Weak cryptographic hashing algorithm 'sha1' should not be used.
- [llm] `eslint:no-param-reassign` line 50: Assignment to function parameter 'now'.
- [linter] `eslint:unicorn/prefer-node-protocol` lines 3-3: Prefer `node:crypto` over `crypto`.
- [linter] `eslint:unicorn/prefer-string-replace-all` lines 8-8: Prefer `String#replaceAll()` over `String#replace()`.
- [linter] `eslint:sonarjs/hardcoded-secret-signatures` lines 14-15: Revoke and change this password, as it is compromised.
- [linter] `eslint:unicorn/prefer-string-replace-all` lines 18-18: Prefer `String#replaceAll()` over `String#replace()`.
- [linter] `eslint:unicorn/prefer-string-replace-all` lines 19-19: Prefer `String#replaceAll()` over `String#replace()`.
- [linter] `eslint:unicorn/prefer-string-replace-all` lines 20-20: Prefer `String#replaceAll()` over `String#replace()`.
- [linter] `eslint:eqeqeq` lines 26-26: Expected '!==' and instead saw '!='.
- [linter] `eslint:unicorn/prefer-string-replace-all` lines 27-27: Prefer `String#replaceAll()` over `String#replace()`.
- [linter] `eslint:eqeqeq` lines 32-32: Expected '!==' and instead saw '!='.
- [linter] `eslint:eqeqeq` lines 34-34: Expected '===' and instead saw '=='.
- [linter] `eslint:sonarjs/pseudo-random` lines 38-38: Make sure that using this pseudorandom number generator is safe here.
- [linter] `eslint:sonarjs/hashing` lines 42-42: Make sure this weak hash algorithm is not used in a sensitive context here.
- Linter issues left after each round: [0]

## `web/dates.js` (fixed)

- [linter] `eslint:no-var` lines 15-15: Unexpected var, use let or const instead.
- [linter] `eslint:eqeqeq` lines 17-17: Expected '===' and instead saw '=='.
- [linter] `eslint:eqeqeq` lines 18-18: Expected '===' and instead saw '=='.
- [linter] `eslint:unicorn/no-this-assignment` lines 27-27: Do not assign `this` to `context`.
- [linter] `eslint:eqeqeq` lines 38-38: Expected '===' and instead saw '=='.
- Linter issues left after each round: [0]

## `web/pricing.js` (fixed)

- [llm] `eslint:eqeqeq` line 37: Expected '===' and instead saw '=='.
- [llm] `eslint:no-throw-literal` line 42: Expected an Error object to be thrown.
- [llm] `eslint:no-nested-ternary` line 52: Do not nest ternary expressions.
- [llm] `eslint:eqeqeq` line 52: Expected '===' and instead saw '=='.
- [linter] `eslint:sonarjs/no-redundant-assignments` lines 23-23: Review this redundant assignment: "discount" already holds the assigned value along all execution paths.
- [linter] `eslint:unicorn/prefer-math-min-max` lines 25-25: Prefer `Math.min()` to simplify ternary expressions.
- [linter] `eslint:unicorn/prefer-array-some` lines 33-33: Prefer `.some(…)` over non-zero length check from `.filter(…)`.
- [linter] `eslint:eqeqeq` lines 39-39: Expected '===' and instead saw '=='.
- [linter] `eslint:sonarjs/no-redundant-boolean` lines 39-39: Refactor the code to avoid using this boolean literal.
- [linter] `eslint:no-throw-literal` lines 44-44: Expected an error object to be thrown.
- [linter] `eslint:unicorn/no-typeof-undefined` lines 52-52: Compare with `undefined` directly instead of using `typeof`.
- [linter] `eslint:eqeqeq` lines 54-54: Expected '===' and instead saw '=='.
- [linter] `eslint:no-nested-ternary` lines 54-54: Do not nest ternary expressions.
- [linter] `eslint:sonarjs/no-nested-conditional` lines 54-54: Extract this nested ternary operation into an independent statement.
- [linter] `eslint:prefer-object-spread` lines 58-58: Use an object spread instead of `Object.assign` eg: `{ ...foo }`.
- Linter issues left after each round: [0]

## `web/seatmap.js` (fixed)

- [llm] `eslint:no-array-constructor` line 7: The array literal notation '[]' is preferable.
- [llm] `eslint:no-var` line 31: Unexpected var, use let or const instead.
- [llm] `sonarjs:S3046` line 41: The 'delete' operator should not be used on arrays as it leaves empty slots.
- [llm] `eslint:no-prototype-builtins` line 83: Do not access Object.prototype method 'hasOwnProperty' from target object.
- [linter] `eslint:unicorn/prefer-code-point` lines 11-11: Prefer `String.fromCodePoint()` over `String.fromCharCode()`.
- [linter] `eslint:eqeqeq` lines 15-15: Expected '===' and instead saw '=='.
- [linter] `eslint:unicorn/prefer-includes` lines 15-15: Use `.includes()`, rather than `.indexOf()`, when checking for existence.
- [linter] `eslint:no-var` lines 19-19: Unexpected var, use let or const instead.
- [linter] `eslint:unicorn/no-this-assignment` lines 19-19: Do not assign `this` to `self`.
- [linter] `eslint:@typescript-eslint/prefer-for-of` lines 32-34: Expected a `for-of` loop instead of a `for` loop with this simple iteration.
- [linter] `eslint:no-var` lines 32-32: Unexpected var, use let or const instead.
- [linter] `eslint:sonarjs/no-array-delete` lines 41-41: Remove this use of "delete".
- [linter] `eslint:sonarjs/cognitive-complexity` lines 62-62: Refactor this function to reduce its Cognitive Complexity from 22 to the 15 allowed.
- [linter] `eslint:eqeqeq` lines 75-75: Expected '===' and instead saw '=='.
- [linter] `eslint:eqeqeq` lines 80-80: Expected '!==' and instead saw '!='.
- [linter] `eslint:no-prototype-builtins` lines 92-92: Do not access Object.prototype method 'hasOwnProperty' from target object.
- Linter issues left after each round: [1, 0]
