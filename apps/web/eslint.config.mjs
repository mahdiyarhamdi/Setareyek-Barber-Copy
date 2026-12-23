import js from "@eslint/js";
import globals from "globals";
export default [
  js.configs.recommended,
  { files: ["*.mjs"], languageOptions: { globals: globals.node } },
  {
    files: ["public/*.js"],
    languageOptions: { sourceType: "script", globals: globals.browser },
    // The HTML templates reference top-level event handlers by name.
    rules: { "no-unused-vars": ["error", { vars: "local" }] },
  },
];
