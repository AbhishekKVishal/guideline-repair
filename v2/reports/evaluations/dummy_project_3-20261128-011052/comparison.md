# Before and after: `dummy_project_3-before`

SonarQube 26.10.0.133078, same profiles for both scans (Python "Sonar way comprehensive", JavaScript "Sonar way comprehensive").

- Issues before: **51**
- Issues after: **0** (100.0% fewer)
- Fixed: 51; newly introduced: 0
- Files: {'no_issues': 1, 'fixed': 9}
- LLM calls: 22, tokens in 37,295, out 150,008
- Tests before: pass; after: pass

## Measures

| metric | before | after |
| --- | --- | --- |
| ncloc | 574 | 619 |
| code_smells | 43 | 0 |
| bugs | 0 | 0 |
| vulnerabilities | 8 | 0 |
| security_hotspots | 0 | 0 |
| complexity | 179 | 188 |
| cognitive_complexity | 141 | 129 |
| duplicated_lines_density | 0.0 | 0.0 |
| sqale_index | 313 | 0 |
| sqale_rating | 1.0 | 1.0 |
| reliability_rating | 1.0 | 1.0 |
| security_rating | 4.0 | 1.0 |

## By rule

| rule | before | after | change |
| --- | --- | --- | --- |
| javascript:S7781 | 8 | 0 | -8 |
| python:S112 | 5 | 0 | -5 |
| javascript:S3504 | 3 | 0 | -3 |
| python:S4790 | 3 | 0 | -3 |
| javascript:S7740 | 2 | 0 | -2 |
| python:S1066 | 2 | 0 | -2 |
| python:S3358 | 2 | 0 | -2 |
| javascript:S1125 | 1 | 0 | -1 |
| javascript:S1874 | 1 | 0 | -1 |
| javascript:S2245 | 1 | 0 | -1 |
| javascript:S2870 | 1 | 0 | -1 |
| javascript:S3358 | 1 | 0 | -1 |
| javascript:S3696 | 1 | 0 | -1 |
| javascript:S3776 | 1 | 0 | -1 |
| javascript:S4138 | 1 | 0 | -1 |
| javascript:S4165 | 1 | 0 | -1 |
| javascript:S4790 | 1 | 0 | -1 |
| javascript:S6661 | 1 | 0 | -1 |
| javascript:S7741 | 1 | 0 | -1 |
| javascript:S7754 | 1 | 0 | -1 |
| javascript:S7758 | 1 | 0 | -1 |
| javascript:S7765 | 1 | 0 | -1 |
| javascript:S7766 | 1 | 0 | -1 |
| javascript:S7772 | 1 | 0 | -1 |
| python:S100 | 1 | 0 | -1 |
| python:S116 | 1 | 0 | -1 |
| python:S1172 | 1 | 0 | -1 |
| python:S1481 | 1 | 0 | -1 |
| python:S2245 | 1 | 0 | -1 |
| python:S2612 | 1 | 0 | -1 |
| python:S3776 | 1 | 0 | -1 |
| python:S5443 | 1 | 0 | -1 |
| python:S8521 | 1 | 0 | -1 |

## By file

| file | before | after | change |
| --- | --- | --- | --- |
| web/auth.js | 12 | 0 | -12 |
| tickets/events.py | 11 | 0 | -11 |
| web/pricing.js | 8 | 0 | -8 |
| web/seatmap.js | 8 | 0 | -8 |
| tickets/accounts.py | 4 | 0 | -4 |
| tickets/orders.py | 4 | 0 | -4 |
| web/dates.js | 2 | 0 | -2 |
| tickets/reports.py | 1 | 0 | -1 |
| tickets/storage.py | 1 | 0 | -1 |

## By type

| type | before | after | change |
| --- | --- | --- | --- |
| CODE_SMELL | 43 | 0 | -43 |
| VULNERABILITY | 8 | 0 | -8 |
