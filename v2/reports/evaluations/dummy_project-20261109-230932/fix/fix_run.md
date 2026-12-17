# Hybrid repair of `dummy_project-20261109-230932`

Started 2026-11-09T23:10:06; took 434 s. LLM calls: 17 (0 from cache), tokens in 19,776, out 60,599.

Tests before: pass; after: pass.

| File | Status | Model issues | Review issues | Attempts |
| --- | --- | --- | --- | --- |
| `inventory/__init__.py` | no_issues | 0 | 0 | 0 |
| `inventory/catalog.py` | fixed | 8 | 8 | 1 |
| `inventory/orders.py` | fixed | 5 | 4 | 1 |
| `inventory/pricing.py` | fixed | 6 | 3 | 1 |
| `inventory/reports.py` | fixed | 5 | 7 | 1 |
| `inventory/validation.py` | fixed | 1 | 3 | 1 |
| `web/cart.js` | fixed | 0 | 8 | 1 |
| `web/checkout.js` | fixed | 0 | 7 | 1 |
| `web/format.js` | fixed | 0 | 2 | 1 |

## `inventory/catalog.py` (fixed)

- [model] `python:S1172` lines 20-27, p=0.81: Unused function parameters should be removed
- [model] `python:S100` lines 29-32, p=0.65: Method names should comply with a naming convention
- [model] `python:S100` lines 34-37, p=0.50: Method names should comply with a naming convention
- [model] `python:S100` lines 39-46, p=0.76: Method names should comply with a naming convention
- [model] `python:S100` lines 48-57, p=0.61: Method names should comply with a naming convention
- [model] `python:S117` lines 48-57, p=0.62: Local variable and function parameter names should comply with a naming convention
- [model] `python:S1763` lines 48-57, p=0.57: All code should be reachable
- [model] `python:S100` lines 59-65, p=0.58: Method names should comply with a naming convention
- [llm] `python:S117` line 25: Local variable 'newProduct' should follow snake_case naming convention.
- [llm] `python:S1192` line 31: Define a constant instead of duplicating the literal 'unknown product: ' 3 times.
- [llm] `python:S117` line 44: Local variable 'productItem' should follow snake_case naming convention.
- [llm] `python:S1066` line 53: Merge collapsible 'if' statements.
- [llm] `python:S125` line 56: Remove this commented out code.
- [llm] `python:S1481` line 60: Remove the unused local variable 'count'.
- [llm] `python:S117` line 61: Local variable 'lowItems' should follow snake_case naming convention.
- [llm] `E713` line 70: Test for membership should be 'not in'.

## `inventory/orders.py` (fixed)

- [model] `python:S112` lines 22-62, p=0.57: "Exception" and "BaseException" should not be raised
- [model] `python:S1172` lines 22-62, p=0.58: Unused function parameters should be removed
- [model] `python:S3776` lines 22-62, p=0.99: Cognitive Complexity of functions should not be too high
- [model] `python:S1542` lines 64-77, p=0.68: Function names should comply with a naming convention
- [model] `python:S5754` lines 64-77, p=1.00: "SystemExit" should be re-raised
- [llm] `python:S1172` line 20: Remove the unused function parameter 'notes'.
- [llm] `python:S5706` line 60: Do not use bare 'except'; specify the exception type to catch.
- [llm] `python:S1066` line 74: Merge this 'if' statement with the enclosing one.
- [llm] `python:S117` line 80: Rename variable 'Result' to comply with the snake_case naming convention.

## `inventory/pricing.py` (fixed)

- [model] `python:S905` lines 6-13, p=0.80: Non-empty statements should change control flow or have at least one side-effect
- [model] `python:S1134` lines 16-31, p=0.96: Track uses of "FIXME" tags
- [model] `python:S1135` lines 16-31, p=1.00: Track uses of "TODO" tags
- [model] `python:S1172` lines 16-31, p=0.61: Unused function parameters should be removed
- [model] `python:S1244` lines 16-31, p=0.55: Floating point numbers should not be tested for equality
- [model] `python:S905` lines 43-51, p=0.68: Non-empty statements should change control flow or have at least one side-effect
- [llm] `python:S117` line 10: Rename variable 'taxRate' to match the snake_case naming convention.
- [llm] `python:S1871` line 23: This branch has the same implementation as the branch on line 19.
- [llm] `python:S1871` line 56: This branch has the same implementation as the branch on line 54.

## `inventory/reports.py` (fixed)

- [model] `python:S5806` lines 8-28, p=0.42: Builtins should not be shadowed by local variables
- [model] `python:S108` lines 31-46, p=0.99: Nested blocks of code should not be left empty
- [model] `python:S1481` lines 31-46, p=0.58: Unused local variables should be removed
- [model] `python:S5754` lines 31-46, p=0.17: "SystemExit" should be re-raised
- [model] `python:S5799` lines 74-81, p=0.63: Implicit string and byte concatenations should not be confusing
- [llm] `python:S1128` line 4: Remove the unused import 'os'.
- [llm] `python:S1128` line 5: Remove the unused import 'sys'.
- [llm] `python:S117` line 11: Rename variable 'byCustomer' to match the snake_case naming convention.
- [llm] `python:S2486` line 44: Generic exceptions should not be ignored.
- [llm] `python:S125` line 62: Remove this commented-out code.
- [llm] `python:S1125` line 67: Remove the redundant comparison to 'True'.
- [llm] `python:S1192` line 76: Define a constant instead of duplicating this literal 'Order ' 4 times.

## `inventory/validation.py` (fixed)

- [model] `python:S1763` lines 23-30, p=0.61: All code should be reachable
- [llm] `python:S1066` line 18: Merge this if statement with the enclosing one.
- [llm] `python:S117` line 34: Rename variable 'Sku' to match the naming convention for local variables.
- [llm] `python:S1481` line 44: Remove the unused local variable 'unused_length'.

## `web/cart.js` (fixed)

- [llm] `eslint:no-var` line 3: Unexpected var, use let or const instead.
- [llm] `eslint:eqeqeq` line 12: Expected '===' and instead saw '=='.
- [llm] `eslint:eqeqeq` line 16: Expected '!==' and instead saw '!='.
- [llm] `eslint:no-unused-vars` line 26: 'removed' is defined but never used.
- [llm] `eslint:eqeqeq` line 44: Expected '===' and instead saw '=='.
- [llm] `eslint:no-nested-ternary` line 44: Do not nest ternary expressions.
- [llm] `javascript:S1126` line 50: Return of boolean literal should be simplified by returning the condition directly.
- [llm] `javascript:S1488` line 62: Immediately return this expression instead of assigning it to the temporary variable 'result'.

## `web/checkout.js` (fixed)

- [llm] `eslint:no-throw-literal` line 6: Throw an Error object instead of a string literal.
- [llm] `sonarjs:S1066` line 11: Merge this if statement with the nested one.
- [llm] `eslint:max-params` line 18: Function 'shippingOption' has 8 parameters, which exceeds the default limit.
- [llm] `sonarjs:S1192` line 59: Define a constant instead of duplicating this literal 'payment pending' 3 times.
- [llm] `eslint:no-empty` line 61: Empty catch block statement.
- [llm] `eslint:no-var` line 67: Unexpected var, use let or const instead.
- [llm] `eslint:eqeqeq` line 70: Expected '!==' and instead saw '!='.

## `web/format.js` (fixed)

- [llm] `eslint:no-unused-vars` line 14: 'weekday' is assigned a value but never used.
- [llm] `javascript:S125` line 26: Remove this commented out code.
