# Product brief

Prompt Ledger is a local prompt release and evaluation workbench for one operator. The unit of work is an immutable prompt version: template, variables, test cases, output schema, revision note and SHA-256. Publishing or rolling back moves a pointer; it does not rewrite history.

The primary loop is: create prompt → save v1 → run deterministic checks or supply outputs → edit into v2 with a diff → compare cases and check results → publish or roll back → ask a BYOK model to judge release risk, explain failures and propose a revised template with evidence references.

Not included: hosted accounts, tenant isolation, provider-side quality certification, automatic semantic grading, or a claim that publishing proves production behavior.
