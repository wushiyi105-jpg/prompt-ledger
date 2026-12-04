# AI capabilities

Four capabilities run only after an explicit confirmation of subject revision, evidence scope, goal and model-config fingerprint.

- Judge: release risk and check failures, with references to selected evidence.
- Explain: why cases failed or passed, separating deterministic checks from semantic judgement.
- Generate: a concrete revised prompt template and release notes.
- Plan: choose among `inspect_version`, `read_evaluations`, `read_version_diff`; tool errors become observations and the planner may choose another action or finish.

BYOK: the endpoint, model name and Fernet-encrypted key stay local. Saving does not call the model. A connection test only verifies the protocol. Evaluation requests use the actual rendered template and case input; at most two cases per task, with larger selections rejected rather than silently skipped.

Boundary: deterministic checks do not prove semantic quality. References only point to evidence that was actually read. The reports must not claim runtime verification that did not occur.
