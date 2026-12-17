# SonarQube report: `dummy_project-before` (before)

Scanned 2026-11-27T02:30:44 with SonarQube 26.10.0.133078; profiles: Python "Sonar way comprehensive", JavaScript "Sonar way comprehensive".

**38 issues.**

## Measures

| metric | value |
| --- | --- |
| bugs | 0 |
| complexity | 143 |
| reliability_rating | 1.0 |
| code_smells | 38 |
| duplicated_lines_density | 0.0 |
| cognitive_complexity | 168 |
| security_rating | 1.0 |
| ncloc | 453 |
| vulnerabilities | 0 |
| security_hotspots | 0 |
| sqale_index | 278 |
| sqale_rating | 1.0 |

## Issues per rule

| rule | issues |
| --- | --- |
| python:S117 | 9 |
| python:S1192 | 2 |
| python:S1481 | 2 |
| python:S1066 | 2 |
| javascript:S1481 | 2 |
| javascript:S6660 | 2 |
| python:S1940 | 1 |
| python:S1172 | 1 |
| python:S3776 | 1 |
| python:S112 | 1 |
| python:S5754 | 1 |
| python:S1135 | 1 |
| python:S1871 | 1 |
| javascript:S4138 | 1 |
| javascript:S3358 | 1 |
| javascript:S1126 | 1 |
| javascript:S3696 | 1 |
| javascript:S107 | 1 |
| javascript:S3776 | 1 |
| javascript:S4165 | 1 |
| javascript:S2486 | 1 |
| javascript:S3504 | 1 |
| javascript:S7778 | 1 |
| javascript:S1854 | 1 |
| javascript:S6582 | 1 |

## Issues per file

| file | issues |
| --- | --- |
| web/checkout.js | 9 |
| inventory/catalog.py | 8 |
| inventory/orders.py | 6 |
| web/cart.js | 4 |
| inventory/pricing.py | 3 |
| inventory/validation.py | 3 |
| web/format.js | 3 |
| inventory/reports.py | 2 |

## All issues

| file | line | rule | severity | message |
| --- | --- | --- | --- | --- |
| inventory/catalog.py | 25 | python:S117 | MINOR | Rename this local variable "newProduct" to match the regular expression ^[_a-z][a-z0-9_]*$. |
| inventory/catalog.py | 31 | python:S1192 | CRITICAL | Define a constant instead of duplicating this literal "unknown product: " 3 times. |
| inventory/catalog.py | 44 | python:S117 | MINOR | Rename this local variable "productItem" to match the regular expression ^[_a-z][a-z0-9_]*$. |
| inventory/catalog.py | 48 | python:S117 | MINOR | Rename this parameter "maxPrice" to match the regular expression ^[_a-z][a-z0-9_]*$. |
| inventory/catalog.py | 50 | python:S117 | MINOR | Rename this local variable "lowerText" to match the regular expression ^[_a-z][a-z0-9_]*$. |
| inventory/catalog.py | 60 | python:S1481 | MINOR | Remove the unused local variable "count". |
| inventory/catalog.py | 61 | python:S117 | MINOR | Rename this local variable "lowItems" to match the regular expression ^[_a-z][a-z0-9_]*$. |
| inventory/catalog.py | 70 | python:S1940 | MINOR | Use the opposite operator ("not in") instead. |
| inventory/orders.py | 22 | python:S1172 | MAJOR | Remove the unused function parameter "notes". |
| inventory/orders.py | 22 | python:S3776 | CRITICAL | Refactor this function to reduce its Cognitive Complexity from 30 to the 15 allowed. |
| inventory/orders.py | 24 | python:S112 | MAJOR | Replace this generic exception class with a more specific one. |
| inventory/orders.py | 67 | python:S5754 | CRITICAL | Specify an exception class to catch or reraise the exception |
| inventory/orders.py | 82 | python:S1066 | MAJOR | Merge this if statement with the enclosing one. |
| inventory/orders.py | 88 | python:S117 | MINOR | Rename this local variable "Result" to match the regular expression ^[_a-z][a-z0-9_]*$. |
| inventory/pricing.py | 10 | python:S117 | MINOR | Rename this local variable "taxRate" to match the regular expression ^[_a-z][a-z0-9_]*$. |
| inventory/pricing.py | 17 | python:S1135 | INFO | Complete the task associated to this "TODO" comment. |
| inventory/pricing.py | 24 | python:S1871 | MAJOR | Either merge this branch with the identical one on line "19" or change one of the implementations. |
| inventory/reports.py | 11 | python:S117 | MINOR | Rename this local variable "byCustomer" to match the regular expression ^[_a-z][a-z0-9_]*$. |
| inventory/reports.py | 76 | python:S1192 | CRITICAL | Define a constant instead of duplicating this literal "Order " 4 times. |
| inventory/validation.py | 18 | python:S1066 | MAJOR | Merge this if statement with the enclosing one. |
| inventory/validation.py | 34 | python:S117 | MINOR | Rename this local variable "Sku" to match the regular expression ^[_a-z][a-z0-9_]*$. |
| inventory/validation.py | 44 | python:S1481 | MINOR | Remove the unused local variable "unused_length". |
| web/cart.js | 11 | javascript:S4138 | MINOR | Expected a `for-of` loop instead of a `for` loop with this simple iteration. |
| web/cart.js | 26 | javascript:S1481 | MINOR | Remove the declaration of the unused 'removed' variable. |
| web/cart.js | 44 | javascript:S3358 | MAJOR | Extract this nested ternary operation into an independent statement. |
| web/cart.js | 50 | javascript:S1126 | MINOR | Replace this if-then-else flow by a single return statement. |
| web/checkout.js | 6 | javascript:S3696 | MAJOR | Expected an error object to be thrown. |
| web/checkout.js | 19 | javascript:S107 | MAJOR | Function 'shippingOption' has too many parameters (8). Maximum allowed is 7. |
| web/checkout.js | 19 | javascript:S3776 | CRITICAL | Refactor this function to reduce its Cognitive Complexity from 21 to the 15 allowed. |
| web/checkout.js | 25 | javascript:S6660 | MAJOR | 'If' statement should not be the only statement in 'else' block |
| web/checkout.js | 32 | javascript:S6660 | MAJOR | 'If' statement should not be the only statement in 'else' block |
| web/checkout.js | 33 | javascript:S4165 | MAJOR | Review this redundant assignment: "cost" already holds the assigned value along all execution paths. |
| web/checkout.js | 63 | javascript:S2486 | MINOR | Handle this exception, don't catch it at all, or explain in a comment why it is ignored. |
| web/checkout.js | 69 | javascript:S3504 | CRITICAL | Unexpected var, use let or const instead. |
| web/checkout.js | 71 | javascript:S7778 | MINOR | Do not call `Array#push()` multiple times. |
| web/format.js | 14 | javascript:S1481 | MINOR | Remove the declaration of the unused 'weekday' variable. |
| web/format.js | 14 | javascript:S1854 | MAJOR | Remove this useless assignment to variable "weekday". |
| web/format.js | 19 | javascript:S6582 | MINOR | Prefer using an optional chain expression instead, as it's more concise and easier to read. |
