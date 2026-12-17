// The static checker the hybrid repair runs on each JavaScript file before and after the LLM
// rewrites it. Copied to .tools/eslint-repair/ at run time, next to the packages it imports.
//
// The rules follow the guideline families of SonarQube's "Sonar way comprehensive" JavaScript
// profile. Many SonarJS rules are ESLint rules from these same plugins under a Sonar id
// (for example S6660 is no-lonely-if and S6582 is prefer-optional-chain), so this checker
// overlaps with the SonarQube evaluation; reports should say so. SonarQube itself is never
// called during the repair.
import js from "@eslint/js";
import globals from "globals";
import sonarjs from "eslint-plugin-sonarjs";
import unicorn from "eslint-plugin-unicorn";
import tseslint from "typescript-eslint";

export default [
  js.configs.recommended,
  sonarjs.configs.recommended,
  {
    files: ["**/*.js", "**/*.mjs", "**/*.cjs"],
    plugins: { unicorn, "@typescript-eslint": tseslint.plugin },
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      globals: { ...globals.browser, ...globals.node, ...globals.jest, ...globals.mocha },
      // prefer-optional-chain needs type information, read from tsconfig.json beside this file.
      parser: tseslint.parser,
      parserOptions: { project: "./tsconfig.json", tsconfigRootDir: import.meta.dirname },
    },
    rules: {
      // Every rule in SonarQube's "Sonar way comprehensive" JavaScript profile that SonarJS
      // takes from core ESLint, typescript-eslint or eslint-plugin-unicorn, with SonarJS's
      // options. Generated from the SonarJS 14.0 analyser bundled with the local SonarQube
      // server (each rule's sonarKey and eslintId). Left out: unicorn/prefer-top-level-await
      // (S7785), which would flag CommonJS files, where top-level await is not allowed, and
      // unicorn/no-unnecessary-polyfills (S7742), which needs the project's browser targets.
      // SonarJS's own rules come from sonarjs.configs.recommended above. React, Vue, JSX,
      // accessibility and test-library rules are left out: the projects repaired are plain JS.
      "max-params": ["error", 7], // S107
      "no-empty": ["error", {"allowEmptyCatch": true}], // S108
      "no-sequences": "error", // S878
      "no-unused-expressions": ["error", {"allowShortCircuit": true, "allowTernary": true, "allowTaggedTemplates": true}], // S905
      "no-unused-private-class-members": "error", // S1068
      "no-unsafe-finally": "error", // S1143
      "no-empty-function": ["error", {"allow": ["arrowFunctions", "constructors"]}], // S1186
      "no-lone-blocks": "error", // S1199
      "no-octal": "error", // S1314
      "no-with": "error", // S1321
      "no-multi-str": "error", // S1516
      "no-dupe-keys": "error", // S1534, S9128
      "no-dupe-args": "error", // S1536
      "no-self-assign": "error", // S1656
      "no-unreachable-loop": "error", // S1751
      "no-unreachable": "error", // S1763
      "default-param-last": "error", // S1788
      "new-cap": ["error", {"newIsCap": true, "capIsNew": false, "properties": false}], // S2430
      "no-setter-return": "error", // S2432
      "no-caller": "error", // S2685
      "use-isnan": "error", // S2688
      "no-redeclare": ["error", {"builtinGlobals": false}], // S2814
      "no-var": "error", // S3504
      "no-throw-literal": "error", // S3696
      "no-empty-pattern": ["error", {"allowObjectPatternsAsParameters": true}], // S3799
      "no-unsafe-negation": "error", // S3812
      "no-new-native-nonconstructor": "error", // S3834
      "valid-typeof": "error", // S4125
      "prefer-regex-literals": "error", // S6325
      "no-extra-boolean-cast": "error", // S6509
      "no-import-assign": "error", // S6522
      "no-unsafe-optional-chaining": "error", // S6523
      "no-loss-of-precision": "error", // S6534
      "no-constructor-return": "error", // S6635
      "no-extra-bind": "error", // S6637
      "no-constant-binary-expression": "error", // S6638
      "no-extend-native": "error", // S6643
      "no-unneeded-ternary": ["error", {"defaultAssignment": false}], // S6644
      "no-undef-init": "error", // S6645
      "no-useless-constructor": "error", // S6647
      "no-useless-rename": "error", // S6650
      "prefer-object-has-own": "error", // S6653
      "no-proto": "error", // S6654
      "no-octal-escape": "error", // S6657
      "no-lonely-if": "error", // S6660
      "prefer-object-spread": "error", // S6661
      "prefer-spread": "error", // S6666
      "no-useless-call": "error", // S6676
      "no-self-compare": "error", // S6679
      "no-case-declarations": "error", // S6836
      "no-await-in-loop": "error", // S9382
      "@typescript-eslint/no-extraneous-class": ["error", {"allowConstructorOnly": false, "allowEmpty": false, "allowStaticOnly": true, "allowWithDecorator": true}], // S2094
      "@typescript-eslint/await-thenable": "error", // S4123
      "@typescript-eslint/prefer-for-of": "error", // S4138
      "@typescript-eslint/no-misused-promises": ["error", {"checksVoidReturn": {"attributes": false, "arguments": false, "properties": false}}], // S6544
      "@typescript-eslint/no-base-to-string": "error", // S6551
      "@typescript-eslint/prefer-string-starts-ends-with": "error", // S6557
      "@typescript-eslint/prefer-optional-chain": "error", // S6582
      "@typescript-eslint/prefer-promise-reject-errors": ["error", {"allowThrowingAny": true, "allowThrowingUnknown": true}], // S6671
      "@typescript-eslint/no-floating-promises": "error", // S9383
      "unicorn/catch-error-name": ["error", {"ignore": ["^(e|ex)$", "[eE][xX][cC][eE][pP][tT][iI][oO][nN]$", "[eE][rR][rR]$", "^_", "^\\w\\$\\d+$", "^[cC][aA][uU][sS][eE]$", "^[rR][eE][aA][sS][oO][nN]$"]}], // S7718
      "unicorn/consistent-date-clone": "error", // S7719
      "unicorn/consistent-empty-array-spread": "error", // S7720
      "unicorn/consistent-function-scoping": ["error", {"checkArrowFunctions": false}], // S7721
      "unicorn/error-message": "error", // S7722
      "unicorn/new-for-builtins": "error", // S7723
      "unicorn/no-abusive-eslint-disable": "error", // S7724
      "unicorn/no-accessor-recursion": "error", // S7725
      "unicorn/no-anonymous-default-export": "error", // S7726
      "unicorn/no-array-callback-reference": "error", // S7727
      "unicorn/no-array-method-this-argument": "error", // S7729
      "unicorn/no-instanceof-builtins": "error", // S7732
      "unicorn/no-invalid-fetch-options": "error", // S7733
      "unicorn/no-named-default": "error", // S7734
      "unicorn/no-negation-in-equality-check": "error", // S7736
      "unicorn/no-object-as-default-parameter": "error", // S7737
      "unicorn/no-single-promise-in-promise-methods": "error", // S7738
      "unicorn/no-thenable": "error", // S7739
      "unicorn/no-this-assignment": "error", // S7740
      "unicorn/no-typeof-undefined": "error", // S7741
      "unicorn/no-unreadable-iife": "error", // S7743
      "unicorn/no-useless-fallback-in-spread": "error", // S7744
      "unicorn/no-useless-length-check": "error", // S7745
      "unicorn/no-useless-promise-resolve-reject": "error", // S7746
      "unicorn/no-useless-spread": "error", // S7747
      "unicorn/numeric-separators-style": ["error", {"onlyIfContainsSeparator": true, "number": {"minimumDigits": 0, "groupLength": 3}}], // S7749
      "unicorn/prefer-array-find": "error", // S7750
      "unicorn/prefer-array-flat": "error", // S7751
      "unicorn/prefer-array-flat-map": "error", // S7752
      "unicorn/prefer-array-index-of": "error", // S7753
      "unicorn/prefer-array-some": "error", // S7754
      "unicorn/prefer-at": "error", // S7755
      "unicorn/prefer-blob-reading-methods": "error", // S7756
      "unicorn/prefer-class-fields": "error", // S7757
      "unicorn/prefer-code-point": "error", // S7758
      "unicorn/prefer-date-now": "error", // S7759
      "unicorn/prefer-default-parameters": "error", // S7760
      "unicorn/dom-node-dataset": "error", // S7761
      "unicorn/prefer-dom-node-remove": "error", // S7762
      "unicorn/prefer-export-from": "error", // S7763
      "unicorn/prefer-includes": "error", // S7765
      "unicorn/prefer-math-min-max": "error", // S7766
      "unicorn/prefer-math-trunc": "error", // S7767
      "unicorn/prefer-modern-dom-apis": "error", // S7768
      "unicorn/prefer-modern-math-apis": "error", // S7769
      "unicorn/prefer-native-coercion-functions": "error", // S7770
      "unicorn/prefer-negative-index": "error", // S7771
      "unicorn/prefer-node-protocol": "error", // S7772
      "unicorn/prefer-number-properties": "error", // S7773
      "unicorn/prefer-prototype-methods": "error", // S7774
      "unicorn/prefer-set-has": "error", // S7776
      "unicorn/prefer-set-size": "error", // S7777
      "unicorn/prefer-single-call": "error", // S7778
      "unicorn/prefer-string-raw": "error", // S7780
      "unicorn/prefer-string-replace-all": "error", // S7781
      "unicorn/prefer-string-trim-start-end": "error", // S7783
      "unicorn/prefer-structured-clone": "error", // S7784
      "unicorn/prefer-type-error": "error", // S7786
      "unicorn/require-module-specifiers": "error", // S7787
      // Rules outside that profile, kept because they catch the same kinds of problem.
      "eqeqeq": "error", // S1440
      "prefer-const": "error", // S3353
      "no-nested-ternary": "error", // S3358
      "no-eval": "error", // S1523
      "no-implied-eval": "error", // S1523
      // SonarJS rules that its recommended set leaves off.
      "sonarjs/cognitive-complexity": ["error", 15], // S3776
      "sonarjs/no-duplicate-string": "error", // S1192
      "sonarjs/no-collapsible-if": "error", // S1066
      "sonarjs/variable-name": "error", // S117
      "sonarjs/prefer-immediate-return": "error", // S1488
    },
  },
];
