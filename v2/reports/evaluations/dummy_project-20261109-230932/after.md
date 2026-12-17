# SonarQube report: `dummy_project-after` (after)

Scanned 2026-11-09T23:17:46 with SonarQube 26.10.0.133078; profiles: Python "Sonar way comprehensive", JavaScript "Sonar way comprehensive".

**9 issues.**

## Measures

| metric | value |
| --- | --- |
| bugs | 0 |
| complexity | 146 |
| reliability_rating | 1.0 |
| code_smells | 9 |
| duplicated_lines_density | 0.0 |
| cognitive_complexity | 143 |
| security_rating | 1.0 |
| ncloc | 445 |
| vulnerabilities | 0 |
| security_hotspots | 0 |
| sqale_index | 63 |
| sqale_rating | 1.0 |

## Issues per rule

| rule | issues |
| --- | --- |
| javascript:S6660 | 2 |
| python:S117 | 1 |
| javascript:S4138 | 1 |
| javascript:S107 | 1 |
| javascript:S3776 | 1 |
| javascript:S4165 | 1 |
| javascript:S7778 | 1 |
| javascript:S6582 | 1 |

## Issues per file

| file | issues |
| --- | --- |
| web/checkout.js | 6 |
| inventory/catalog.py | 1 |
| web/cart.js | 1 |
| web/format.js | 1 |

## All issues

| file | line | rule | severity | message |
| --- | --- | --- | --- | --- |
| inventory/catalog.py | 50 | python:S117 | MINOR | Rename this parameter "maxPrice" to match the regular expression ^[_a-z][a-z0-9_]*$. |
| web/cart.js | 11 | javascript:S4138 | MINOR | Expected a `for-of` loop instead of a `for` loop with this simple iteration. |
| web/checkout.js | 19 | javascript:S107 | MAJOR | Function 'shippingOption' has too many parameters (8). Maximum allowed is 7. |
| web/checkout.js | 19 | javascript:S3776 | CRITICAL | Refactor this function to reduce its Cognitive Complexity from 21 to the 15 allowed. |
| web/checkout.js | 25 | javascript:S6660 | MAJOR | 'If' statement should not be the only statement in 'else' block |
| web/checkout.js | 32 | javascript:S6660 | MAJOR | 'If' statement should not be the only statement in 'else' block |
| web/checkout.js | 33 | javascript:S4165 | MAJOR | Review this redundant assignment: "cost" already holds the assigned value along all execution paths. |
| web/checkout.js | 72 | javascript:S7778 | MINOR | Do not call `Array#push()` multiple times. |
| web/format.js | 18 | javascript:S6582 | MINOR | Prefer using an optional chain expression instead, as it's more concise and easier to read. |
