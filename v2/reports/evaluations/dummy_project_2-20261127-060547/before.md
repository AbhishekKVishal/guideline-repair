# SonarQube report: `dummy_project_2-before` (before)

Scanned 2026-11-27T06:06:31 with SonarQube 26.10.0.133078; profiles: Python "Sonar way comprehensive", JavaScript "Sonar way comprehensive".

**70 issues.**

## Measures

| metric | value |
| --- | --- |
| bugs | 0 |
| complexity | 214 |
| reliability_rating | 1.0 |
| code_smells | 55 |
| duplicated_lines_density | 0.0 |
| cognitive_complexity | 220 |
| security_rating | 4.0 |
| ncloc | 617 |
| vulnerabilities | 15 |
| security_hotspots | 0 |
| sqale_index | 423 |
| sqale_rating | 1.0 |

## Issues per rule

| rule | issues |
| --- | --- |
| python:S112 | 6 |
| python:S1066 | 5 |
| python:S117 | 4 |
| python:S116 | 4 |
| python:S3776 | 3 |
| javascript:S3504 | 3 |
| python:S4830 | 2 |
| python:S5527 | 2 |
| javascript:S7773 | 2 |
| javascript:S3358 | 2 |
| javascript:S4138 | 2 |
| javascript:S3696 | 2 |
| javascript:S6644 | 2 |
| python:S2068 | 1 |
| python:S2053 | 1 |
| python:S4790 | 1 |
| python:S2245 | 1 |
| python:S3358 | 1 |
| python:S5806 | 1 |
| python:S1871 | 1 |
| python:S5754 | 1 |
| python:S3457 | 1 |
| python:S9409 | 1 |
| python:S5445 | 1 |
| python:S2612 | 1 |
| python:S100 | 1 |
| python:S125 | 1 |
| python:S4423 | 1 |
| python:S1172 | 1 |
| python:S1481 | 1 |
| python:S1135 | 1 |
| javascript:S4624 | 1 |
| javascript:S7765 | 1 |
| javascript:S7719 | 1 |
| javascript:S3776 | 1 |
| javascript:S8786 | 1 |
| javascript:S107 | 1 |
| javascript:S1481 | 1 |
| javascript:S1854 | 1 |
| javascript:S1125 | 1 |
| javascript:S2245 | 1 |
| javascript:S4790 | 1 |
| javascript:S5542 | 1 |
| javascript:S1523 | 1 |

## Issues per file

| file | issues |
| --- | --- |
| clinic/patients.py | 12 |
| clinic/scheduling.py | 10 |
| web/forms.js | 10 |
| clinic/billing.py | 9 |
| web/calendar.js | 7 |
| clinic/reminders.py | 6 |
| clinic/accounts.py | 5 |
| web/session.js | 5 |
| web/api.js | 4 |
| clinic/exports.py | 2 |

## All issues

| file | line | rule | severity | message |
| --- | --- | --- | --- | --- |
| clinic/accounts.py | 7 | python:S2068 | MAJOR | "password" detected here, review this potentially hard-coded credential. |
| clinic/accounts.py | 16 | python:S2053 | CRITICAL | Make this salt unpredictable. |
| clinic/accounts.py | 26 | python:S4790 | CRITICAL | Make sure that hashing data is safe here. |
| clinic/accounts.py | 31 | python:S2245 | MAJOR | Make sure that using this pseudorandom number generator is safe here. |
| clinic/accounts.py | 42 | python:S112 | MAJOR | Replace this generic exception class with a more specific one. |
| clinic/billing.py | 10 | python:S3358 | MAJOR | Extract this nested conditional expression into an independent statement. |
| clinic/billing.py | 14 | python:S5806 | MAJOR | Rename this variable; it shadows a builtin. |
| clinic/billing.py | 19 | python:S112 | MAJOR | Replace this generic exception class with a more specific one. |
| clinic/billing.py | 25 | python:S1066 | MAJOR | Merge this if statement with the enclosing one. |
| clinic/billing.py | 30 | python:S1871 | MAJOR | Either merge this branch with the identical one on line "28" or change one of the implementations. |
| clinic/billing.py | 43 | python:S5754 | CRITICAL | Specify an exception class to catch or reraise the exception |
| clinic/billing.py | 70 | python:S112 | MAJOR | Replace this generic exception class with a more specific one. |
| clinic/billing.py | 70 | python:S3457 | MAJOR | Add replacement fields or use a normal string instead of an f-string. |
| clinic/billing.py | 78 | python:S9409 | MINOR | Use "list.extend()" instead of consecutive "append()" calls. |
| clinic/exports.py | 40 | python:S5445 | CRITICAL | 'tempfile.mktemp' is insecure. Use 'tempfile.TemporaryFile' instead |
| clinic/exports.py | 46 | python:S2612 | MAJOR | Make sure this permission is safe. |
| clinic/patients.py | 11 | python:S117 | MINOR | Rename this parameter "firstName" to match the regular expression ^[_a-z][a-z0-9_]*$. |
| clinic/patients.py | 11 | python:S117 | MINOR | Rename this parameter "patientId" to match the regular expression ^[_a-z][a-z0-9_]*$. |
| clinic/patients.py | 11 | python:S117 | MINOR | Rename this parameter "lastName" to match the regular expression ^[_a-z][a-z0-9_]*$. |
| clinic/patients.py | 11 | python:S117 | MINOR | Rename this parameter "birthDate" to match the regular expression ^[_a-z][a-z0-9_]*$. |
| clinic/patients.py | 12 | python:S116 | MINOR | Rename this field "patientId" to match the regular expression ^[_a-z][_a-z0-9]*$. |
| clinic/patients.py | 13 | python:S116 | MINOR | Rename this field "firstName" to match the regular expression ^[_a-z][_a-z0-9]*$. |
| clinic/patients.py | 14 | python:S116 | MINOR | Rename this field "lastName" to match the regular expression ^[_a-z][_a-z0-9]*$. |
| clinic/patients.py | 15 | python:S116 | MINOR | Rename this field "birthDate" to match the regular expression ^[_a-z][_a-z0-9]*$. |
| clinic/patients.py | 20 | python:S100 | MINOR | Rename method "fullName" to match the regular expression ^[a-z_][a-z0-9_]*$. |
| clinic/patients.py | 54 | python:S112 | MAJOR | Replace this generic exception class with a more specific one. |
| clinic/patients.py | 70 | python:S112 | MAJOR | Replace this generic exception class with a more specific one. |
| clinic/patients.py | 87 | python:S125 | MAJOR | Remove this commented out code. |
| clinic/reminders.py | 25 | python:S112 | MAJOR | Replace this generic exception class with a more specific one. |
| clinic/reminders.py | 38 | python:S4423 | CRITICAL | Change this code to use a stronger protocol. |
| clinic/reminders.py | 38 | python:S4830 | CRITICAL | Enable server certificate validation on this SSL/TLS connection. |
| clinic/reminders.py | 38 | python:S5527 | CRITICAL | Enable server hostname verification on this SSL/TLS connection. |
| clinic/reminders.py | 50 | python:S4830 | CRITICAL | Enable server certificate validation on this SSL/TLS connection. |
| clinic/reminders.py | 50 | python:S5527 | CRITICAL | Enable server hostname verification on this SSL/TLS connection. |
| clinic/scheduling.py | 36 | python:S3776 | CRITICAL | Refactor this function to reduce its Cognitive Complexity from 22 to the 15 allowed. |
| clinic/scheduling.py | 44 | python:S1066 | MAJOR | Merge this if statement with the enclosing one. |
| clinic/scheduling.py | 60 | python:S3776 | CRITICAL | Refactor this function to reduce its Cognitive Complexity from 21 to the 15 allowed. |
| clinic/scheduling.py | 69 | python:S1066 | MAJOR | Merge this if statement with the enclosing one. |
| clinic/scheduling.py | 74 | python:S1066 | MAJOR | Merge this if statement with the enclosing one. |
| clinic/scheduling.py | 79 | python:S1172 | MAJOR | Remove the unused function parameter "reason". |
| clinic/scheduling.py | 88 | python:S3776 | CRITICAL | Refactor this function to reduce its Cognitive Complexity from 33 to the 15 allowed. |
| clinic/scheduling.py | 92 | python:S1066 | MAJOR | Merge this if statement with the enclosing one. |
| clinic/scheduling.py | 117 | python:S1481 | MINOR | Remove the unused local variable "count". |
| clinic/scheduling.py | 121 | python:S1135 | INFO | Complete the task associated to this "TODO" comment. |
| web/api.js | 30 | javascript:S4624 | MAJOR | Refactor this code to not use nested template literals. |
| web/api.js | 35 | javascript:S7773 | MINOR | Prefer `Number.parseInt` over `parseInt`. |
| web/api.js | 36 | javascript:S7773 | MINOR | Prefer `Number.isNaN` over `isNaN`. |
| web/api.js | 44 | javascript:S7765 | MINOR | Use `.includes()`, rather than `.indexOf()`, when checking for existence. |
| web/calendar.js | 10 | javascript:S3504 | CRITICAL | Unexpected var, use let or const instead. |
| web/calendar.js | 11 | javascript:S3504 | CRITICAL | Unexpected var, use let or const instead. |
| web/calendar.js | 18 | javascript:S7719 | MINOR | Unnecessary `.getTime()` call. |
| web/calendar.js | 30 | javascript:S3358 | MAJOR | Extract this nested ternary operation into an independent statement. |
| web/calendar.js | 30 | javascript:S3358 | MAJOR | Extract this nested ternary operation into an independent statement. |
| web/calendar.js | 33 | javascript:S3776 | CRITICAL | Refactor this function to reduce its Cognitive Complexity from 22 to the 15 allowed. |
| web/calendar.js | 37 | javascript:S4138 | MINOR | Expected a `for-of` loop instead of a `for` loop with this simple iteration. |
| web/forms.js | 3 | javascript:S8786 | MAJOR | Simplify this regular expression to reduce its runtime, as it has super-linear performance due to backtracking. |
| web/forms.js | 6 | javascript:S3504 | CRITICAL | Unexpected var, use let or const instead. |
| web/forms.js | 8 | javascript:S3696 | MAJOR | Expected an error object to be thrown. |
| web/forms.js | 26 | javascript:S107 | MAJOR | Function 'bookingRequest' has too many parameters (9). Maximum allowed is 7. |
| web/forms.js | 27 | javascript:S1481 | MINOR | Remove the declaration of the unused 'unused' variable. |
| web/forms.js | 27 | javascript:S1854 | MAJOR | Remove this useless assignment to variable "unused". |
| web/forms.js | 34 | javascript:S6644 | MINOR | Unnecessary use of conditional expression for default assignment. |
| web/forms.js | 35 | javascript:S6644 | MINOR | Unnecessary use of boolean literals in conditional expression. |
| web/forms.js | 37 | javascript:S1125 | MINOR | Refactor the code to avoid using this boolean literal. |
| web/forms.js | 43 | javascript:S4138 | MINOR | Expected a `for-of` loop instead of a `for` loop with this simple iteration. |
| web/session.js | 13 | javascript:S2245 | MAJOR | Make sure that using this pseudorandom number generator is safe here. |
| web/session.js | 20 | javascript:S4790 | CRITICAL | Make sure this weak hash algorithm is not used in a sensitive context here. |
| web/session.js | 28 | javascript:S5542 | CRITICAL | Use a secure mode and padding scheme. |
| web/session.js | 38 | javascript:S1523 | CRITICAL | Make sure that this dynamic injection or execution of code is safe. |
| web/session.js | 40 | javascript:S3696 | MAJOR | Expected an error object to be thrown. |
