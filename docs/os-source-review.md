
# OS source proposal subsystem

## Purpose and trust boundary

The code authoring subsystem extends the application-rule synthesizer by producing full Python module replacement proposals for existing OS modules and explicitly named new modules. It does not autonomously replace the running OS. The operator controls scope, objective, model and output path. Source text and provider output are untrusted; no generated code is executed. The proposal process has no tools or automated commit/deploy capability.

## Request and response contract

The operator selects one to four paths directly under evolution/ or tests/. Each existing path must be a regular UTF-8 Python source file with a final newline, and symlinks are rejected. New paths must not already exist. Each file is limited to 24,000 bytes and the aggregate source to 48,000 bytes. The model sees the current source and its SHA-256, or null for a new path. It returns:

~~~json
{
  "summary": "Explanation for reviewer",
  "changes": [
    {
      "path": "evolution/engine.py",
      "base_sha256": "CURRENT_SOURCE_SHA256",
      "source": "def example():\n    return 1\n"
    }
  ]
}
~~~

This illustrative response is not a real engine replacement. The validator rejects unknown keys, duplicate JSON keys, duplicate paths, stale hashes, paths outside scope, empty/no-op source, control characters, invalid syntax and oversized inputs. AST parsing does not prove behavioral correctness or security. The tool does not automatically repair invalid proposals or keep making requests.

## Evidence lifecycle

~~~mermaid
flowchart TD
 A[Operator selects files and objective] --> B[Read-only snapshot]
 B --> C[Foundry proposal or offline ingest]
 C --> D{Schema, scope, syntax}
 D -->|invalid| E[Reject]
 D -->|valid| F[Hash and diff review bundle]
 F --> G[Reverify against working tree]
 G --> H[External human review]
 H --> I[Independent CI and release process]
~~~

The JSON output is created exclusively, not overwritten. Its digest covers the entire canonical report including source and diff. Verification reconstructs the bundle against current scoped files; changes to original files or the report cause failure. The digest is not an authenticated signature. The local operator and filesystem remain trusted; there is no race-proof security boundary against a malicious process that can edit the workspace.

## Operational runbook

Use a clean checkout in a trusted environment. Review the source selection and remove secrets before sending it to Foundry. The existing model adapter enforces Azure resource hostname restrictions and a request timeout; the proposal-specific token ceiling is 8192. Check model compatibility and Azure quotas. If inference or validation fails, stop; the tool does not deploy or modify files. Use an operator-supplied JSON proposal via ingest if no model is configured.

Inspect every diff, verify the bundle again immediately before external review, and use a separately controlled development and review process. Independent tests, security review, signed approval, authenticated identity, isolated CI, reproducible model/data versions and actual deployment verification are required for production. The proposal tool cannot make those determinations, and never automatically executes candidate code or merges changes. No live Azure test is claimed.

## Differences from the restricted rule rewriter

The rule rewriter uses a closed AST grammar and trusted interpreter, can evaluate all 64 Boolean inputs, and can activate a locally approved rule artifact. The OS source proposal tool accepts general Python syntax for review, including changes to existing OS modules, but cannot execute it or activate it. These are separate capabilities with different trust boundaries.
