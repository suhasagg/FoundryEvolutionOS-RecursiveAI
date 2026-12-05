# Design specification

## Goals and invariants

The goal is measurable improvement of an agent configuration, with human-owned release authority. Configuration identities are hashes over canonical JSON. A candidate never writes the evaluator, policy, credentials or execution code. Each evaluation is bounded by an operator-selected model allowlist, finite search space, and call budget. The live active pointer changes only through a transaction.

## Sequence

~~~mermaid
sequenceDiagram
    participant O as Operator
    participant C as Controller
    participant P as Provider
    participant E as Evaluator
    participant G as Graph ledger
    participant R as Release gate
    O->>C: Dev and sealed holdout
    loop Bounded generations
      C->>P: Candidate configuration + dev task
      P-->>E: Output and token usage
      E->>G: Aggregate development metrics
      G-->>C: Provenance and context
    end
    C->>E: Baseline vs selected candidate on fresh holdout
    E->>R: Paired scores
    R-->>O: Pending or rejected
    O->>R: Explicit promotion
    R->>G: Atomic pointer update + audit
~~~

## Storage schema

~~~mermaid
erDiagram
    CONFIGS ||--o{ EXPERIMENTS : parent
    CONFIGS ||--o{ EXPERIMENTS : candidate
    NODES ||--o{ EDGES : source
    NODES ||--o{ EDGES : destination
    CONFIGS ||--o{ RELEASES : baseline
    CONFIGS ||--o{ RELEASES : candidate
    CONFIGS ||--o| ACTIVE : points_to
~~~

Holdout fingerprints prevent identical text-set reuse in the same ledger. Near-duplicate detection and per-task reuse controls are not yet implemented. The ledger is not intended to resist a malicious database administrator. Graph retrieval is scoped to the database and only stores aggregate metrics.

## Scaling plan

Use immutable blob artifacts and an external database, signed evaluator reports, a transactional outbox and queue. Workers lease candidates and persist progress; on failure retry within a globally enforced token and money budget. Isolate holdout data via separate credentials and a separate service. A release controller should deploy to shadow, then canary, with latency, safety, quality and rollback gates. None of these distributed components are represented as implemented.

## Design trade-offs

Exact-match labels avoid a candidate-controlled LLM judge, at the cost of a narrow reference task. Beam search is reproducible and bounded, not Monte Carlo Tree Search or reinforcement learning. The graph is relational and small, avoiding a separate vector/graph server. The local provider is intentionally synthetic; do not infer real-world quality improvements from it. Model weights and the optimizer itself remain unchanged.
