# SonarQube report: `dummy_project_3-before` (before)

Scanned 2026-11-28T01:11:31 with SonarQube 26.10.0.133078; profiles: Python "Sonar way comprehensive", JavaScript "Sonar way comprehensive".

**51 issues.**

## Measures

| metric | value |
| --- | --- |
| bugs | 0 |
| complexity | 179 |
| reliability_rating | 1.0 |
| code_smells | 43 |
| duplicated_lines_density | 0.0 |
| cognitive_complexity | 141 |
| security_rating | 4.0 |
| ncloc | 574 |
| vulnerabilities | 8 |
| security_hotspots | 0 |
| sqale_index | 313 |
| sqale_rating | 1.0 |

## Issues per rule

| rule | issues |
| --- | --- |
| javascript:S7781 | 8 |
| python:S112 | 5 |
| python:S4790 | 3 |
| javascript:S3504 | 3 |
| python:S1066 | 2 |
| python:S3358 | 2 |
| javascript:S7740 | 2 |
| python:S2245 | 1 |
| python:S116 | 1 |
| python:S100 | 1 |
| python:S3776 | 1 |
| python:S1481 | 1 |
| python:S8521 | 1 |
| python:S1172 | 1 |
| python:S5443 | 1 |
| python:S2612 | 1 |
| javascript:S7772 | 1 |
| javascript:S1874 | 1 |
| javascript:S2245 | 1 |
| javascript:S4790 | 1 |
| javascript:S4165 | 1 |
| javascript:S7766 | 1 |
| javascript:S7754 | 1 |
| javascript:S1125 | 1 |
| javascript:S3696 | 1 |
| javascript:S7741 | 1 |
| javascript:S3358 | 1 |
| javascript:S6661 | 1 |
| javascript:S7758 | 1 |
| javascript:S7765 | 1 |
| javascript:S4138 | 1 |
| javascript:S2870 | 1 |
| javascript:S3776 | 1 |

## Issues per file

| file | issues |
| --- | --- |
| web/auth.js | 12 |
| tickets/events.py | 11 |
| web/pricing.js | 8 |
| web/seatmap.js | 8 |
| tickets/accounts.py | 4 |
| tickets/orders.py | 4 |
| web/dates.js | 2 |
| tickets/reports.py | 1 |
| tickets/storage.py | 1 |

## All issues

| file | line | rule | severity | message |
| --- | --- | --- | --- | --- |
| tickets/accounts.py | 32 | python:S4790 | CRITICAL | Make sure that hashing data is safe here. |
| tickets/accounts.py | 39 | python:S4790 | CRITICAL | Make sure that hashing data is safe here. |
| tickets/accounts.py | 57 | python:S2245 | MAJOR | Make sure that using this pseudorandom number generator is safe here. |
| tickets/accounts.py | 64 | python:S4790 | CRITICAL | Make sure that hashing data is safe here. |
| tickets/events.py | 15 | python:S116 | MINOR | Rename this field "basePrice" to match the regular expression ^[_a-z][_a-z0-9]*$. |
| tickets/events.py | 23 | python:S100 | MINOR | Rename method "isWeekend" to match the regular expression ^[a-z_][a-z0-9_]*$. |
| tickets/events.py | 26 | python:S3776 | CRITICAL | Refactor this function to reduce its Cognitive Complexity from 16 to the 15 allowed. |
| tickets/events.py | 28 | python:S112 | MAJOR | Replace this generic exception class with a more specific one. |
| tickets/events.py | 41 | python:S1066 | MAJOR | Merge this if statement with the enclosing one. |
| tickets/events.py | 59 | python:S1481 | MINOR | Remove the unused local variable "e". |
| tickets/events.py | 60 | python:S112 | MAJOR | Replace this generic exception class with a more specific one. |
| tickets/events.py | 67 | python:S1066 | MAJOR | Merge this if statement with the enclosing one. |
| tickets/events.py | 75 | python:S8521 | MINOR | Remove this unnecessary "keys()" call. |
| tickets/events.py | 87 | python:S3358 | MAJOR | Extract this nested conditional expression into an independent statement. |
| tickets/events.py | 87 | python:S3358 | MAJOR | Extract this nested conditional expression into an independent statement. |
| tickets/orders.py | 21 | python:S112 | MAJOR | Replace this generic exception class with a more specific one. |
| tickets/orders.py | 57 | python:S112 | MAJOR | Replace this generic exception class with a more specific one. |
| tickets/orders.py | 64 | python:S1172 | MAJOR | Remove the unused function parameter "reason". |
| tickets/orders.py | 67 | python:S112 | MAJOR | Replace this generic exception class with a more specific one. |
| tickets/reports.py | 7 | python:S5443 | CRITICAL | Make sure publicly writable directories are used safely here. |
| tickets/storage.py | 79 | python:S2612 | MAJOR | Make sure this permission is safe. |
| web/auth.js | 3 | javascript:S7772 | MINOR | Prefer `node:crypto` over `crypto`. |
| web/auth.js | 8 | javascript:S7781 | MINOR | Prefer `String#replaceAll()` over `String#replace()`. |
| web/auth.js | 8 | javascript:S7781 | MINOR | Prefer `String#replaceAll()` over `String#replace()`. |
| web/auth.js | 8 | javascript:S7781 | MINOR | Prefer `String#replaceAll()` over `String#replace()`. |
| web/auth.js | 18 | javascript:S7781 | MINOR | Prefer `String#replaceAll()` over `String#replace()`. |
| web/auth.js | 19 | javascript:S7781 | MINOR | Prefer `String#replaceAll()` over `String#replace()`. |
| web/auth.js | 20 | javascript:S7781 | MINOR | Prefer `String#replaceAll()` over `String#replace()`. |
| web/auth.js | 27 | javascript:S7781 | MINOR | Prefer `String#replaceAll()` over `String#replace()`. |
| web/auth.js | 27 | javascript:S7781 | MINOR | Prefer `String#replaceAll()` over `String#replace()`. |
| web/auth.js | 38 | javascript:S1874 | MINOR | '(from: number, length?: number): string' is deprecated. |
| web/auth.js | 38 | javascript:S2245 | MAJOR | Make sure that using this pseudorandom number generator is safe here. |
| web/auth.js | 42 | javascript:S4790 | CRITICAL | Make sure this weak hash algorithm is not used in a sensitive context here. |
| web/dates.js | 15 | javascript:S3504 | CRITICAL | Unexpected var, use let or const instead. |
| web/dates.js | 27 | javascript:S7740 | MAJOR | Do not assign `this` to `context`. |
| web/pricing.js | 23 | javascript:S4165 | MAJOR | Review this redundant assignment: "discount" already holds the assigned value along all execution paths. |
| web/pricing.js | 25 | javascript:S7766 | MINOR | Prefer `Math.min()` to simplify ternary expressions. |
| web/pricing.js | 33 | javascript:S7754 | MINOR | Prefer `.some(…)` over non-zero length check from `.filter(…)`. |
| web/pricing.js | 39 | javascript:S1125 | MINOR | Refactor the code to avoid using this boolean literal. |
| web/pricing.js | 44 | javascript:S3696 | MAJOR | Expected an error object to be thrown. |
| web/pricing.js | 52 | javascript:S7741 | MINOR | Compare with `undefined` directly instead of using `typeof`. |
| web/pricing.js | 54 | javascript:S3358 | MAJOR | Extract this nested ternary operation into an independent statement. |
| web/pricing.js | 58 | javascript:S6661 | MAJOR | Use an object spread instead of `Object.assign` eg: `{ ...foo }`. |
| web/seatmap.js | 11 | javascript:S7758 | MINOR | Prefer `String.fromCodePoint()` over `String.fromCharCode()`. |
| web/seatmap.js | 15 | javascript:S7765 | MINOR | Use `.includes()`, rather than `.indexOf()`, when checking for existence. |
| web/seatmap.js | 19 | javascript:S3504 | CRITICAL | Unexpected var, use let or const instead. |
| web/seatmap.js | 19 | javascript:S7740 | MAJOR | Do not assign `this` to `self`. |
| web/seatmap.js | 32 | javascript:S3504 | CRITICAL | Unexpected var, use let or const instead. |
| web/seatmap.js | 32 | javascript:S4138 | MINOR | Expected a `for-of` loop instead of a `for` loop with this simple iteration. |
| web/seatmap.js | 41 | javascript:S2870 | MAJOR | Remove this use of "delete". |
| web/seatmap.js | 62 | javascript:S3776 | CRITICAL | Refactor this function to reduce its Cognitive Complexity from 22 to the 15 allowed. |
