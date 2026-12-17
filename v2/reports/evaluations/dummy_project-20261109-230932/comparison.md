# Before and after: `dummy_project-before`

SonarQube 26.10.0.133078, same profiles for both scans (Python "Sonar way comprehensive", JavaScript "Sonar way comprehensive").

- Issues before: **38**
- Issues after: **9** (76.3% fewer)
- Fixed: 29; newly introduced: 0
- Files: {'no_issues': 1, 'fixed': 8}
- LLM calls: 17, tokens in 19,776, out 60,599
- Tests before: pass; after: pass

## Measures

| metric | before | after |
| --- | --- | --- |
| ncloc | 453 | 445 |
| code_smells | 38 | 9 |
| bugs | 0 | 0 |
| vulnerabilities | 0 | 0 |
| security_hotspots | 0 | 0 |
| complexity | 143 | 146 |
| cognitive_complexity | 168 | 143 |
| duplicated_lines_density | 0.0 | 0.0 |
| sqale_index | 278 | 63 |
| sqale_rating | 1.0 | 1.0 |
| reliability_rating | 1.0 | 1.0 |
| security_rating | 1.0 | 1.0 |

## By rule

| rule | before | after | change |
| --- | --- | --- | --- |
| python:S117 | 9 | 1 | -8 |
| javascript:S1481 | 2 | 0 | -2 |
| python:S1066 | 2 | 0 | -2 |
| python:S1192 | 2 | 0 | -2 |
| python:S1481 | 2 | 0 | -2 |
| javascript:S1126 | 1 | 0 | -1 |
| javascript:S1854 | 1 | 0 | -1 |
| javascript:S2486 | 1 | 0 | -1 |
| javascript:S3358 | 1 | 0 | -1 |
| javascript:S3504 | 1 | 0 | -1 |
| javascript:S3696 | 1 | 0 | -1 |
| python:S112 | 1 | 0 | -1 |
| python:S1135 | 1 | 0 | -1 |
| python:S1172 | 1 | 0 | -1 |
| python:S1871 | 1 | 0 | -1 |
| python:S1940 | 1 | 0 | -1 |
| python:S3776 | 1 | 0 | -1 |
| python:S5754 | 1 | 0 | -1 |
| javascript:S6660 | 2 | 2 | 0 |
| javascript:S107 | 1 | 1 | 0 |
| javascript:S3776 | 1 | 1 | 0 |
| javascript:S4138 | 1 | 1 | 0 |
| javascript:S4165 | 1 | 1 | 0 |
| javascript:S6582 | 1 | 1 | 0 |
| javascript:S7778 | 1 | 1 | 0 |

## By file

| file | before | after | change |
| --- | --- | --- | --- |
| inventory/catalog.py | 8 | 1 | -7 |
| inventory/orders.py | 6 | 0 | -6 |
| web/checkout.js | 9 | 6 | -3 |
| web/cart.js | 4 | 1 | -3 |
| inventory/pricing.py | 3 | 0 | -3 |
| inventory/validation.py | 3 | 0 | -3 |
| web/format.js | 3 | 1 | -2 |
| inventory/reports.py | 2 | 0 | -2 |

## By type

| type | before | after | change |
| --- | --- | --- | --- |
| CODE_SMELL | 38 | 9 | -29 |
