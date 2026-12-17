# Before and after: `dummy_project-before`

SonarQube 26.10.0.133078, same profiles for both scans (Python "Sonar way comprehensive", JavaScript "Sonar way comprehensive").

- Issues before: **38**
- Issues after: **1** (97.4% fewer)
- Fixed: 38; newly introduced: 1
- Files: {'no_issues': 1, 'fixed': 8}
- LLM calls: 19, tokens in 26,944, out 77,826
- Tests before: pass; after: pass

## Measures

| metric | before | after |
| --- | --- | --- |
| ncloc | 453 | 464 |
| code_smells | 38 | 1 |
| bugs | 0 | 0 |
| vulnerabilities | 0 | 0 |
| security_hotspots | 0 | 0 |
| complexity | 143 | 151 |
| cognitive_complexity | 168 | 137 |
| duplicated_lines_density | 0.0 | 0.0 |
| sqale_index | 278 | 2 |
| sqale_rating | 1.0 | 1.0 |
| reliability_rating | 1.0 | 1.0 |
| security_rating | 1.0 | 1.0 |

## By rule

| rule | before | after | change |
| --- | --- | --- | --- |
| python:S117 | 9 | 0 | -9 |
| javascript:S1481 | 2 | 0 | -2 |
| javascript:S6660 | 2 | 0 | -2 |
| python:S1066 | 2 | 0 | -2 |
| python:S1192 | 2 | 0 | -2 |
| python:S1481 | 2 | 0 | -2 |
| javascript:S107 | 1 | 0 | -1 |
| javascript:S1126 | 1 | 0 | -1 |
| javascript:S1854 | 1 | 0 | -1 |
| javascript:S2486 | 1 | 0 | -1 |
| javascript:S3358 | 1 | 0 | -1 |
| javascript:S3504 | 1 | 0 | -1 |
| javascript:S3696 | 1 | 0 | -1 |
| javascript:S3776 | 1 | 0 | -1 |
| javascript:S4138 | 1 | 0 | -1 |
| javascript:S4165 | 1 | 0 | -1 |
| javascript:S6582 | 1 | 0 | -1 |
| javascript:S7778 | 1 | 0 | -1 |
| python:S112 | 1 | 0 | -1 |
| python:S1135 | 1 | 0 | -1 |
| python:S1172 | 1 | 0 | -1 |
| python:S1871 | 1 | 0 | -1 |
| python:S1940 | 1 | 0 | -1 |
| python:S3776 | 1 | 0 | -1 |
| python:S5754 | 1 | 0 | -1 |
| python:S9154 | 0 | 1 | 1 |

## By file

| file | before | after | change |
| --- | --- | --- | --- |
| web/checkout.js | 9 | 0 | -9 |
| inventory/catalog.py | 8 | 0 | -8 |
| inventory/orders.py | 6 | 0 | -6 |
| web/cart.js | 4 | 0 | -4 |
| inventory/pricing.py | 3 | 0 | -3 |
| inventory/validation.py | 3 | 0 | -3 |
| web/format.js | 3 | 0 | -3 |
| inventory/reports.py | 2 | 1 | -1 |

## By type

| type | before | after | change |
| --- | --- | --- | --- |
| CODE_SMELL | 38 | 1 | -37 |
