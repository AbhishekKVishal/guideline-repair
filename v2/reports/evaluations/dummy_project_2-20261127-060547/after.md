# SonarQube report: `dummy_project_2-after` (after)

Scanned 2026-11-27T06:29:43 with SonarQube 26.10.0.133078; profiles: Python "Sonar way comprehensive", JavaScript "Sonar way comprehensive".

**18 issues.**

## Measures

| metric | value |
| --- | --- |
| bugs | 0 |
| complexity | 219 |
| reliability_rating | 1.0 |
| code_smells | 14 |
| duplicated_lines_density | 0.0 |
| cognitive_complexity | 169 |
| security_rating | 4.0 |
| ncloc | 609 |
| vulnerabilities | 4 |
| security_hotspots | 0 |
| sqale_index | 45 |
| sqale_rating | 1.0 |

## Issues per rule

| rule | issues |
| --- | --- |
| python:S116 | 4 |
| javascript:S7773 | 2 |
| javascript:S7771 | 2 |
| python:S2068 | 1 |
| python:S2053 | 1 |
| python:S4790 | 1 |
| python:S2245 | 1 |
| python:S3358 | 1 |
| python:S5806 | 1 |
| python:S9409 | 1 |
| python:S100 | 1 |
| javascript:S7765 | 1 |
| javascript:S7719 | 1 |

## Issues per file

| file | issues |
| --- | --- |
| clinic/patients.py | 5 |
| clinic/accounts.py | 4 |
| clinic/billing.py | 3 |
| web/api.js | 3 |
| web/session.js | 2 |
| web/calendar.js | 1 |

## All issues

| file | line | rule | severity | message |
| --- | --- | --- | --- | --- |
| clinic/accounts.py | 7 | python:S2068 | MAJOR | "password" detected here, review this potentially hard-coded credential. |
| clinic/accounts.py | 21 | python:S2053 | CRITICAL | Make this salt unpredictable. |
| clinic/accounts.py | 31 | python:S4790 | CRITICAL | Make sure that hashing data is safe here. |
| clinic/accounts.py | 36 | python:S2245 | MAJOR | Make sure that using this pseudorandom number generator is safe here. |
| clinic/billing.py | 8 | python:S3358 | MAJOR | Extract this nested conditional expression into an independent statement. |
| clinic/billing.py | 12 | python:S5806 | MAJOR | Rename this variable; it shadows a builtin. |
| clinic/billing.py | 69 | python:S9409 | MINOR | Use "list.extend()" instead of consecutive "append()" calls. |
| clinic/patients.py | 12 | python:S116 | MINOR | Rename this field "patientId" to match the regular expression ^[_a-z][_a-z0-9]*$. |
| clinic/patients.py | 13 | python:S116 | MINOR | Rename this field "firstName" to match the regular expression ^[_a-z][_a-z0-9]*$. |
| clinic/patients.py | 14 | python:S116 | MINOR | Rename this field "lastName" to match the regular expression ^[_a-z][_a-z0-9]*$. |
| clinic/patients.py | 15 | python:S116 | MINOR | Rename this field "birthDate" to match the regular expression ^[_a-z][_a-z0-9]*$. |
| clinic/patients.py | 20 | python:S100 | MINOR | Rename method "fullName" to match the regular expression ^[a-z_][a-z0-9_]*$. |
| web/api.js | 34 | javascript:S7773 | MINOR | Prefer `Number.parseInt` over `parseInt`. |
| web/api.js | 35 | javascript:S7773 | MINOR | Prefer `Number.isNaN` over `isNaN`. |
| web/api.js | 42 | javascript:S7765 | MINOR | Use `.includes()`, rather than `.indexOf()`, when checking for existence. |
| web/calendar.js | 18 | javascript:S7719 | MINOR | Unnecessary `.getTime()` call. |
| web/session.js | 36 | javascript:S7771 | MINOR | Prefer negative index over length minus index for `subarray`. |
| web/session.js | 37 | javascript:S7771 | MINOR | Prefer negative index over length minus index for `subarray`. |
