
# Source rewriting architecture

## Trust model

Model output is untrusted text. The runtime accepts only a closed typed grammar: Label is one of four literals or a conditional expression; Bool is one of six features or an and/or/not combination. Maximum source length 2048, AST nodes 96, grammar depth 18. Calls, attributes, imports, assignments, loops, arbitrary identifiers and comprehensions are rejected. The interpreter never executes generated Python. This is not a sandbox for general-purpose code.

## Search and evaluation

Six precedence permutations and eight hint masks create 48 deterministic source expressions. Optional live Foundry proposals receive the current expression and aggregate development metrics. Candidate expressions are normalized, deduplicated by source hash, exhaustively evaluated over all 64 Boolean vectors and scored on development data. Candidate, generation and model-call budgets bound the run. The optional provider uses the existing 64-token output limit. Invalid syntax is rejected; provider transport errors abort. Model usage is counted even for malformed proposals with valid usage data.

After selection the store claims every holdout task fingerprint in a transaction. This prevents exact normalized text reuse, including partial overlap, within this subsystem and database. It does not detect paraphrases, reuse across databases, or reuse against the separate configuration optimizer. The holdout compares candidate and baseline on identical examples. It requires a correct-count improvement, matched counts and no cohort regression. The included synthetic dataset is not evidence of generalization.

## State machine

~~~mermaid
stateDiagram-v2
 [*] --> Proposed
 Proposed --> Invalid: syntax rejected
 Proposed --> DevScored: grammar accepted
 DevScored --> Holdout: selected
 Holdout --> Rejected: gate fails
 Holdout --> Pending: gate passes
 Pending --> Approved: operator and baseline check
 Approved --> RolledBack: current candidate
~~~

## Storage

source_artifacts stores content-addressed canonical source and expression. source_trials records run, generation, candidate and development metrics. source_holdout_tasks stores individual normalized text hashes. source_releases records baseline, candidate, report and state. source_active is a singleton pointer. Existing immediate transactions guard approval and rollback. Hash-linked local audit events are not external signatures. The CLI assumes a trusted operator and local filesystem.

## Production requirements

The output grammar is deliberately application-specific. A new application requires a separately reviewed grammar, feature contract and task evaluator. Production use requires authenticated approval, signed immutable reports, independent holdout storage, tenancy, global quotas, durable jobs, representative workloads, and live Azure testing. Generated source does not replace the running OS, publish to Git, or deploy itself.
