# Before and after: `dummy_project_2-before`

SonarQube 26.10.0.133078, same profiles for both scans (Python "Sonar way comprehensive", JavaScript "Sonar way comprehensive").

- Issues before: **70**
- Issues after: **0** (100.0% fewer)
- Fixed: 70; newly introduced: 0
- Files: {'no_issues': 1, 'fixed': 10}
- LLM calls: 25, tokens in 50,569, out 137,302
- Tests before: pass; after: pass

## Measures

| metric | before | after |
| --- | --- | --- |
| ncloc | 617 | 633 |
| code_smells | 55 | 0 |
| bugs | 0 | 0 |
| vulnerabilities | 15 | 0 |
| security_hotspots | 0 | 0 |
| complexity | 214 | 224 |
| cognitive_complexity | 220 | 164 |
| duplicated_lines_density | 0.0 | 0.0 |
| sqale_index | 423 | 0 |
| sqale_rating | 1.0 | 1.0 |
| reliability_rating | 1.0 | 1.0 |
| security_rating | 4.0 | 1.0 |

## By rule

| rule | before | after | change |
| --- | --- | --- | --- |
| python:S112 | 6 | 0 | -6 |
| python:S1066 | 5 | 0 | -5 |
| python:S116 | 4 | 0 | -4 |
| python:S117 | 4 | 0 | -4 |
| javascript:S3504 | 3 | 0 | -3 |
| python:S3776 | 3 | 0 | -3 |
| javascript:S3358 | 2 | 0 | -2 |
| javascript:S3696 | 2 | 0 | -2 |
| javascript:S4138 | 2 | 0 | -2 |
| javascript:S6644 | 2 | 0 | -2 |
| javascript:S7773 | 2 | 0 | -2 |
| python:S4830 | 2 | 0 | -2 |
| python:S5527 | 2 | 0 | -2 |
| javascript:S107 | 1 | 0 | -1 |
| javascript:S1125 | 1 | 0 | -1 |
| javascript:S1481 | 1 | 0 | -1 |
| javascript:S1523 | 1 | 0 | -1 |
| javascript:S1854 | 1 | 0 | -1 |
| javascript:S2245 | 1 | 0 | -1 |
| javascript:S3776 | 1 | 0 | -1 |
| javascript:S4624 | 1 | 0 | -1 |
| javascript:S4790 | 1 | 0 | -1 |
| javascript:S5542 | 1 | 0 | -1 |
| javascript:S7719 | 1 | 0 | -1 |
| javascript:S7765 | 1 | 0 | -1 |
| javascript:S8786 | 1 | 0 | -1 |
| python:S100 | 1 | 0 | -1 |
| python:S1135 | 1 | 0 | -1 |
| python:S1172 | 1 | 0 | -1 |
| python:S125 | 1 | 0 | -1 |
| python:S1481 | 1 | 0 | -1 |
| python:S1871 | 1 | 0 | -1 |
| python:S2053 | 1 | 0 | -1 |
| python:S2068 | 1 | 0 | -1 |
| python:S2245 | 1 | 0 | -1 |
| python:S2612 | 1 | 0 | -1 |
| python:S3358 | 1 | 0 | -1 |
| python:S3457 | 1 | 0 | -1 |
| python:S4423 | 1 | 0 | -1 |
| python:S4790 | 1 | 0 | -1 |
| python:S5445 | 1 | 0 | -1 |
| python:S5754 | 1 | 0 | -1 |
| python:S5806 | 1 | 0 | -1 |
| python:S9409 | 1 | 0 | -1 |

## By file

| file | before | after | change |
| --- | --- | --- | --- |
| clinic/patients.py | 12 | 0 | -12 |
| clinic/scheduling.py | 10 | 0 | -10 |
| web/forms.js | 10 | 0 | -10 |
| clinic/billing.py | 9 | 0 | -9 |
| web/calendar.js | 7 | 0 | -7 |
| clinic/reminders.py | 6 | 0 | -6 |
| clinic/accounts.py | 5 | 0 | -5 |
| web/session.js | 5 | 0 | -5 |
| web/api.js | 4 | 0 | -4 |
| clinic/exports.py | 2 | 0 | -2 |

## By type

| type | before | after | change |
| --- | --- | --- | --- |
| CODE_SMELL | 55 | 0 | -55 |
| VULNERABILITY | 15 | 0 | -15 |
