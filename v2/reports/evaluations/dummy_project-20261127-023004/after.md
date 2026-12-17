# SonarQube report: `dummy_project-after` (after)

Scanned 2026-11-27T02:39:08 with SonarQube 26.10.0.133078; profiles: Python "Sonar way comprehensive", JavaScript "Sonar way comprehensive".

**1 issues.**

## Measures

| metric | value |
| --- | --- |
| bugs | 0 |
| complexity | 151 |
| reliability_rating | 1.0 |
| code_smells | 1 |
| duplicated_lines_density | 0.0 |
| cognitive_complexity | 137 |
| security_rating | 1.0 |
| ncloc | 464 |
| vulnerabilities | 0 |
| security_hotspots | 0 |
| sqale_index | 2 |
| sqale_rating | 1.0 |

## Issues per rule

| rule | issues |
| --- | --- |
| python:S9154 | 1 |

## Issues per file

| file | issues |
| --- | --- |
| inventory/reports.py | 1 |

## All issues

| file | line | rule | severity | message |
| --- | --- | --- | --- | --- |
| inventory/reports.py | 42 | python:S9154 | MINOR | Combine these nested "with" statements into a single "with" with multiple contexts. |
