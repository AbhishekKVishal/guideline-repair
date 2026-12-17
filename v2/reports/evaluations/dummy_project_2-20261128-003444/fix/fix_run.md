# Hybrid repair of `dummy_project_2-20261128-003444`

Started 2026-11-28T00:35:37; took 1074 s. LLM calls: 25 (0 from cache), tokens in 50,569, out 137,302.

Tests before: pass; after: pass.

| File | Status | Model issues | Review issues | Linter issues | Linter left | Rounds | Attempts |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `clinic/__init__.py` | no_issues | 0 | 0 | 0 | 0 | 0 | 0 |
| `clinic/accounts.py` | fixed | 2 | 7 | 10 | 0 | 1 | 1 |
| `clinic/billing.py` | fixed | 6 | 3 | 17 | 0 | 1 | 1 |
| `clinic/exports.py` | fixed | 0 | 5 | 5 | 0 | 1 | 1 |
| `clinic/patients.py` | fixed | 5 | 4 | 22 | 0 | 1 | 1 |
| `clinic/reminders.py` | fixed | 2 | 3 | 5 | 0 | 1 | 1 |
| `clinic/scheduling.py` | fixed | 6 | 6 | 17 | 0 | 1 | 1 |
| `web/api.js` | fixed | 0 | 5 | 6 | 0 | 1 | 1 |
| `web/calendar.js` | fixed | 0 | 4 | 11 | 0 | 1 | 1 |
| `web/forms.js` | fixed | 0 | 3 | 16 | 0 | 1 | 1 |
| `web/session.js` | fixed | 0 | 5 | 7 | 0 | 1 | 1 |

## `clinic/accounts.py` (fixed)

- [model] `python:S112` lines 40-47, p=0.75: "Exception" and "BaseException" should not be raised
- [model] `python:S5754` lines 66-71, p=0.43: "SystemExit" should be re-raised
- [llm] `python:S2068` line 7: Hard-coded credentials are security-sensitive.
- [llm] `python:S4790` line 25: Weak hashing algorithms such as MD5 should not be used.
- [llm] `python:S2245` line 30: Pseudorandom number generators should not be used for security-sensitive operations.
- [llm] `python:S1192` line 37: Define a constant instead of duplicating this literal 'reception' 3 times.
- [llm] `python:S112` line 39: Generic exceptions such as 'Exception' should not be raised.
- [llm] `python:S5754` line 58: Generic exceptions should not be caught.
- [llm] `python:S1871` line 68: Two branches in a conditional structure should not have exactly the same implementation.
- [linter] `ruff:S105` lines 7-7: Possible hardcoded password assigned to: "DB_PASSWORD"
- [linter] `python:S2053` line 16: a password hash (pbkdf2_hmac, scrypt) with a constant salt; generate a random salt per password with os.urandom or secrets and store it with the hash
- [linter] `ruff:S324` lines 26-26: Probable use of insecure hash functions in `hashlib`: `md5`
- [linter] `ruff:S311` lines 31-31: Standard pseudo-random generators are not suitable for cryptographic purposes
- [linter] `python:S112` line 42: `raise Exception(...)` or `raise BaseException(...)`
- [linter] `ruff:TRY002` lines 42-42: Create your own exception
- [linter] `ruff:BLE001` lines 69-69: Do not catch blind exception: `Exception`
- [linter] `ruff:S110` lines 69-70: `try`-`except`-`pass` detected, consider logging the exception
- [linter] `ruff:SIM116` lines 75-82: Use a dictionary instead of consecutive `if` statements
- [linter] `ruff:SIM114` lines 79-82: Combine `if` branches using logical `or` operator
- Linter issues left after each round: [0]
- Changed signature: `hash_password(password) -> hash_password(password, salt)`

## `clinic/billing.py` (fixed)

- [model] `python:S112` lines 13-32, p=0.62: "Exception" and "BaseException" should not be raised
- [model] `python:S1542` lines 39-44, p=0.89: Function names should comply with a naming convention
- [model] `python:S5754` lines 39-44, p=1.00: "SystemExit" should be re-raised
- [model] `python:S112` lines 68-71, p=0.99: "Exception" and "BaseException" should not be raised
- [model] `python:S1481` lines 73-83, p=0.46: Unused local variables should be removed
- [model] `python:S1763` lines 73-83, p=0.60: All code should be reachable
- [llm] `python:S1128` line 3: Remove unused import 'math'.
- [llm] `python:S1066` line 25: Merge this 'if' statement with the enclosing condition using 'and'.
- [llm] `python:S1871` line 29: Combine this branch with the preceding one as they have the same implementation.
- [linter] `ruff:F401` lines 3-3: `math` imported but unused
- [linter] `python:S3358` line 10: a conditional expression nested inside another; use an if statement
- [linter] `python:S5806` line 14: a local variable named like a builtin (list, id, type, ...)
- [linter] `ruff:A001` lines 14-14: Variable `sum` is shadowing a Python builtin
- [linter] `ruff:A001` lines 17-17: Variable `sum` is shadowing a Python builtin
- [linter] `python:S112` line 19: `raise Exception(...)` or `raise BaseException(...)`
- [linter] `ruff:TRY002` lines 19-19: Create your own exception
- [linter] `ruff:SIM108` lines 20-23: Use ternary operator `patient_share = sum * (1 - coverage) if insured else sum` instead of `if`-`else`-block
- [linter] `ruff:SIM102` lines 24-25: Use a single `if` statement instead of nested `if` statements
- [linter] `ruff:SIM114` lines 27-30: Combine `if` branches using logical `or` operator
- [linter] `ruff:RET504` lines 32-32: Unnecessary assignment to `total` before `return` statement
- [linter] `python:S5754` line 43: a bare `except:` or `except BaseException:` that does not re-raise
- [linter] `ruff:E722` lines 43-43: Do not use bare `except`
- [linter] `python:S112` line 70: `raise Exception(...)` or `raise BaseException(...)`
- [linter] `ruff:F541` lines 70-70: f-string without any placeholders
- [linter] `ruff:TRY002` lines 70-70: Create your own exception
- [linter] `python:S9409` line 78: consecutive append() calls on the same list; use one extend() call
- Linter issues left after each round: [0]

## `clinic/exports.py` (fixed)

- [llm] `python:S1128` line 4: Remove unused import 'io'.
- [llm] `python:S1523` line 11: Dynamic code execution via 'eval' is security-sensitive.
- [llm] `python:S5445` line 40: Use of insecure temporary file creation method 'tempfile.mktemp'.
- [llm] `python:S2612` line 46: File permissions set to 0o777 are overly permissive.
- [llm] `python:S4036` line 52: Executing OS commands with 'shell=True' and string concatenation is vulnerable to command injection.
- [linter] `ruff:F401` lines 4-4: `io` imported but unused
- [linter] `ruff:S307` lines 11-11: Use of possibly insecure function; consider using `ast.literal_eval`
- [linter] `ruff:S306` lines 40-40: Use of insecure and deprecated function (`mktemp`)
- [linter] `ruff:S103` lines 46-46: `os.chmod` setting a permissive mask `0o777` on file or directory
- [linter] `ruff:S602` lines 52-52: `subprocess` call with `shell=True` identified, security issue
- Linter issues left after each round: [0]

## `clinic/patients.py` (fixed)

- [model] `python:S117` lines 11-18, p=0.67: Local variable and function parameter names should comply with a naming convention
- [model] `python:S100` lines 35-43, p=0.53: Method names should comply with a naming convention
- [model] `python:S112` lines 46-55, p=0.89: "Exception" and "BaseException" should not be raised
- [model] `python:S100` lines 68-74, p=0.56: Method names should comply with a naming convention
- [model] `python:S112` lines 68-74, p=0.81: "Exception" and "BaseException" should not be raised
- [llm] `python:S1542` line 20: Method name 'fullName' should comply with snake_case naming conventions.
- [llm] `python:S1066` line 32: Merge this 'if' statement with the enclosing one.
- [llm] `python:S5727` line 59: Comparison to None should use 'is' rather than '=='.
- [llm] `python:S125` line 87: Remove this commented-out code.
- [linter] `python:S117` line 11: a local variable or parameter whose name does not match ^[_a-z][a-z0-9_]*$
- [linter] `ruff:N803` lines 11-11: Argument name `patientId` should be lowercase
- [linter] `ruff:N803` lines 11-11: Argument name `firstName` should be lowercase
- [linter] `ruff:N803` lines 11-11: Argument name `lastName` should be lowercase
- [linter] `ruff:N803` lines 11-11: Argument name `birthDate` should be lowercase
- [linter] `python:S116` line 12: an instance attribute `self.x = ...` whose name does not match ^[_a-z][_a-z0-9]*$
- [linter] `python:S116` line 13: an instance attribute `self.x = ...` whose name does not match ^[_a-z][_a-z0-9]*$
- [linter] `python:S116` line 14: an instance attribute `self.x = ...` whose name does not match ^[_a-z][_a-z0-9]*$
- [linter] `python:S116` line 15: an instance attribute `self.x = ...` whose name does not match ^[_a-z][_a-z0-9]*$
- [linter] `python:S100` line 20: a method whose name does not match ^[a-z_][a-z0-9_]*$ (e.g. camelCase), in a class without a base class
- [linter] `ruff:N802` lines 20-20: Function name `fullName` should be lowercase
- [linter] `ruff:SIM102` lines 31-32: Use a single `if` statement instead of nested `if` statements
- [linter] `python:S112` line 54: `raise Exception(...)` or `raise BaseException(...)`
- [linter] `ruff:TRY002` lines 54-54: Create your own exception
- [linter] `ruff:E711` lines 59-59: Comparison to `None` should be `cond is None`
- [linter] `python:S112` line 70: `raise Exception(...)` or `raise BaseException(...)`
- [linter] `ruff:TRY002` lines 70-70: Create your own exception
- [linter] `python:S1481` line 78: a local variable never read: assigned, unpacked, a loop or comprehension variable, or an `except ... as` name
- [linter] `python:S5806` line 78: a local variable named like a builtin (list, id, type, ...)
- [linter] `ruff:A001` lines 78-78: Variable `id` is shadowing a Python builtin
- [linter] `ruff:B007` lines 78-78: Loop control variable `id` not used within loop body
- [linter] `ruff:ERA001` lines 87-87: Found commented-out code
- Linter issues left after each round: [0]
- Changed signature: `PatientRecord.__init__(self, patientId, firstName, lastName, birthDate, email, phone) -> PatientRecord.__init__(self, patient_id, first_name, last_name, birth_date, email, phone)`
- Changed signature: `PatientRecord.fullName renamed to PatientRecord.full_name`
- Changed signature: `the attribute PatientRecord.birthDate renamed to PatientRecord.birth_date`
- Changed signature: `the attribute PatientRecord.firstName renamed to PatientRecord.first_name`
- Changed signature: `the attribute PatientRecord.lastName renamed to PatientRecord.last_name`
- Changed signature: `the attribute PatientRecord.patientId renamed to PatientRecord.patient_id`
- Updated caller: `tests/test_clinic.py`

## `clinic/reminders.py` (fixed)

- [model] `python:S112` lines 12-25, p=0.78: "Exception" and "BaseException" should not be raised
- [model] `python:S1542` lines 12-25, p=0.60: Function names should comply with a naming convention
- [llm] `python:S1066` line 32: Merge this 'if' statement with the enclosing one.
- [llm] `python:S4423` line 38: Use a secure TLS version instead of deprecated PROTOCOL_TLSv1.
- [llm] `python:S4830` line 50: Enable certificate validation instead of using an unverified SSL context.
- [linter] `python:S112` line 25: `raise Exception(...)` or `raise BaseException(...)`
- [linter] `ruff:TRY002` lines 25-25: Create your own exception
- [linter] `ruff:SIM102` lines 31-32: Use a single `if` statement instead of nested `if` statements
- [linter] `ruff:RET504` lines 39-39: Unnecessary assignment to `context` before `return` statement
- [linter] `ruff:S323` lines 50-50: Python allows using an insecure context via the `_create_unverified_context` that reverts to the previous behavior that does not validate certificates or perform hostname checks.
- Linter issues left after each round: [0]

## `clinic/scheduling.py` (fixed)

- [model] `python:S1172` lines 15-22, p=0.62: Unused function parameters should be removed
- [model] `python:S1172` lines 36-58, p=0.67: Unused function parameters should be removed
- [model] `python:S1172` lines 79-86, p=0.74: Unused function parameters should be removed
- [model] `python:S3776` lines 88-112, p=0.98: Cognitive Complexity of functions should not be too high
- [model] `python:S1134` lines 114-122, p=0.94: Track uses of "FIXME" tags
- [model] `python:S1135` lines 114-122, p=0.99: Track uses of "TODO" tags
- [llm] `python:S1066` line 45: Merge this 'if' statement with the enclosing one.
- [llm] `python:S1192` line 70: Define a constant instead of duplicating this literal '%Y-%m-%d %H:%M' 3 times.
- [llm] `python:S1172` line 74: Remove the unused function parameter 'reason'.
- [llm] `python:S1125` line 76: Remove the redundant boolean literal comparison.
- [llm] `python:S1481` line 107: Remove the unused local variable 'count'.
- [llm] `python:S1135` line 111: Complete the task associated to this 'TODO' comment.
- [linter] `python:S3776` line 36: a function with cognitive complexity above 15
- [linter] `ruff:C901` lines 36-36: `book` is too complex (11 > 10)
- [linter] `ruff:SIM102` lines 43-44: Use a single `if` statement instead of nested `if` statements
- [linter] `python:S3776` line 60: a function with cognitive complexity above 15
- [linter] `ruff:SIM102` lines 68-70: Use a single `if` statement instead of nested `if` statements
- [linter] `ruff:SIM102` lines 69-70: Use a single `if` statement instead of nested `if` statements
- [linter] `ruff:SIM102` lines 73-74: Use a single `if` statement instead of nested `if` statements
- [linter] `python:S1192` line 75: the same string literal of 6+ characters, not a single identifier-like word, written 3 or more times in a file
- [linter] `python:S1172` line 79: a function or method parameter (including *args/**kwargs) never used in the body; not self, not in special or overriding methods, callbacks or test functions
- [linter] `ruff:ARG002` lines 79-79: Unused method argument: `reason`
- [linter] `ruff:E712` lines 82-82: Avoid equality comparisons to `True`; use `appointment.cancelled:` for truth checks
- [linter] `python:S3776` line 88: a function with cognitive complexity above 15
- [linter] `ruff:SIM102` lines 91-92: Use a single `if` statement instead of nested `if` statements
- [linter] `python:S1481` line 117: a local variable never read: assigned, unpacked, a loop or comprehension variable, or an `except ... as` name
- [linter] `ruff:F841` lines 117-117: Local variable `count` is assigned to but never used
- [linter] `python:S1135` line 121: a comment containing TODO
- [linter] `ruff:FIX002` lines 121-121: Line contains TODO, consider resolving the issue
- Linter issues left after each round: [0]
- Changed signature: `Schedule.cancel(self, patient_id, start, reason) -> Schedule.cancel(self, patient_id, start)`
- Updated caller: `tests/test_clinic.py`

## `web/api.js` (fixed)

- [llm] `javascript:S4830` line 14: Disabling TLS certificate verification with 'rejectUnauthorized: false' is security-sensitive.
- [llm] `javascript:S4138` line 21: 'for..in' should not be used to iterate over an Array; use 'for..of' instead.
- [llm] `eslint:radix` line 35: Missing radix parameter in 'parseInt'.
- [llm] `eslint:no-else-return` line 38: Unnecessary 'else' after 'return'.
- [llm] `eslint:prefer-includes` line 44: Use 'includes()' instead of checking 'indexOf() != -1'.
- [linter] `eslint:sonarjs/no-nested-template-literals` lines 30-30: Refactor this code to not use nested template literals.
- [linter] `eslint:eqeqeq` lines 34-34: Expected '===' and instead saw '=='.
- [linter] `eslint:unicorn/prefer-number-properties` lines 35-35: Prefer `Number.parseInt` over `parseInt`.
- [linter] `eslint:unicorn/prefer-number-properties` lines 36-36: Prefer `Number.isNaN` over `isNaN`.
- [linter] `eslint:eqeqeq` lines 44-44: Expected '!==' and instead saw '!='.
- [linter] `eslint:unicorn/prefer-includes` lines 44-44: Use `.includes()`, rather than `.indexOf()`, when checking for existence.
- Linter issues left after each round: [0]

## `web/calendar.js` (fixed)

- [llm] `eslint:prefer-const` line 35: 'slot' is never reassigned. Use 'const' instead.
- [llm] `sonarjs:no-collapsible-if` line 38: Merge this if statement with the nested one.
- [llm] `sonarjs:no-collapsible-if` line 47: Merge this if statement with the nested one.
- [llm] `eslint:default-case` line 59: Expected a default case.
- [linter] `eslint:no-var` lines 10-10: Unexpected var, use let or const instead.
- [linter] `eslint:no-var` lines 11-11: Unexpected var, use let or const instead.
- [linter] `eslint:unicorn/consistent-date-clone` lines 18-18: Unnecessary `.getTime()` call.
- [linter] `eslint:eqeqeq` lines 23-23: Expected '===' and instead saw '=='.
- [linter] `eslint:no-nested-ternary` lines 30-30: Do not nest ternary expressions.
- [linter] `eslint:sonarjs/no-nested-conditional` lines 30-30: Extract this nested ternary operation into an independent statement.
- [linter] `eslint:sonarjs/cognitive-complexity` lines 33-33: Refactor this function to reduce its Cognitive Complexity from 22 to the 15 allowed.
- [linter] `eslint:prefer-const` lines 36-36: 'slot' is never reassigned. Use 'const' instead.
- [linter] `eslint:@typescript-eslint/prefer-for-of` lines 37-47: Expected a `for-of` loop instead of a `for` loop with this simple iteration.
- [linter] `eslint:sonarjs/no-collapsible-if` lines 39-39: Merge this if statement with the nested one.
- [linter] `eslint:sonarjs/no-collapsible-if` lines 48-48: Merge this if statement with the nested one.
- Linter issues left after each round: [0]

## `web/forms.js` (fixed)

- [llm] `javascript:S1066` line 12: Merge this if statement with the nested one.
- [llm] `javascript:S1125` line 36: Remove the redundant boolean literal comparison.
- [llm] `eslint:prefer-rest-params` line 42: Use rest parameters instead of 'arguments'.
- [linter] `eslint:sonarjs/slow-regex` lines 3-3: Make sure the regex used here, which is vulnerable to super-linear runtime due to backtracking, cannot lead to denial of service.
- [linter] `eslint:no-var` lines 6-6: Unexpected var, use let or const instead.
- [linter] `eslint:no-throw-literal` lines 8-8: Expected an error object to be thrown.
- [linter] `eslint:eqeqeq` lines 10-10: Expected '===' and instead saw '=='.
- [linter] `eslint:eqeqeq` lines 11-11: Expected '===' and instead saw '=='.
- [linter] `eslint:sonarjs/no-collapsible-if` lines 12-12: Merge this if statement with the nested one.
- [linter] `eslint:unicorn/prefer-string-replace-all` lines 18-18: Prefer `String#replaceAll()` over `String#replace()`.
- [linter] `eslint:eqeqeq` lines 19-19: Expected '!==' and instead saw '!='.
- [linter] `eslint:max-params` lines 26-26: Function 'bookingRequest' has too many parameters (9). Maximum allowed is 7.
- [linter] `eslint:no-unused-vars` lines 27-27: 'unused' is assigned a value but never used.
- [linter] `eslint:sonarjs/no-dead-store` lines 27-27: Remove this useless assignment to variable "unused".
- [linter] `eslint:no-unneeded-ternary` lines 34-34: Unnecessary use of conditional expression for default assignment.
- [linter] `eslint:no-unneeded-ternary` lines 35-35: Unnecessary use of boolean literals in conditional expression.
- [linter] `eslint:eqeqeq` lines 37-37: Expected '===' and instead saw '=='.
- [linter] `eslint:sonarjs/no-redundant-boolean` lines 37-37: Refactor the code to avoid using this boolean literal.
- [linter] `eslint:@typescript-eslint/prefer-for-of` lines 43-45: Expected a `for-of` loop instead of a `for` loop with this simple iteration.
- Linter issues left after each round: [0]
- Changed signature: `bookingRequest(patientId, doctor, date, time, minutes, room, urgent, notes, followUp) -> bookingRequest(options)`
- Changed signature: `summarise() -> summarise(...args)`
- Updated caller: `tests/web.test.js`

## `web/session.js` (fixed)

- [llm] `sonarjs:S2068` line 5: Hard-coded credentials or secrets should not be stored in source code.
- [llm] `sonarjs:S6437` line 6: Hard-coded cryptographic keys should not be used.
- [llm] `sonarjs:S3329` line 7: Cipher algorithms should not use a static initialization vector (IV).
- [llm] `sonarjs:S2245` line 13: Pseudorandom number generators like Math.random() should not be used in security-sensitive contexts.
- [llm] `sonarjs:S4790` line 20: Weak hashing algorithms like MD5 should not be used.
- [linter] `eslint:sonarjs/pseudo-random` lines 13-13: Make sure that using this pseudorandom number generator is safe here.
- [linter] `eslint:sonarjs/hashing` lines 20-20: Make sure this weak hash algorithm is not used in a sensitive context here.
- [linter] `eslint:eqeqeq` lines 24-24: Expected '===' and instead saw '=='.
- [linter] `eslint:sonarjs/encryption-secure-mode` lines 28-28: Use a secure mode and padding scheme.
- [linter] `eslint:no-eval` lines 38-38: eval can be harmful.
- [linter] `eslint:sonarjs/code-eval` lines 38-38: Make sure that this dynamic injection or execution of code is safe.
- [linter] `eslint:no-throw-literal` lines 40-40: Expected an error object to be thrown.
- Linter issues left after each round: [0]
