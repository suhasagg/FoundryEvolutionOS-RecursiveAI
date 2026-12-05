# Foundry Evolution OS
### Governed recursive intelligence improvement for Microsoft Foundry

![Architecture](docs/architecture.svg)

**Independent open-source portfolio project. Not affiliated with or endorsed by Microsoft.**

Foundry Evolution OS investigates how agent configurations can improve across bounded generations while separating experimentation, evaluation and release authority. Its runnable core jointly searches model deployment, prompt strategy, review harness and graph-memory settings. The first reference workload is support-ticket routing. A deterministic local provider permits reproducible smoke tests; the Azure adapter calls actual Microsoft Foundry model deployments.


> **Engineering status:** Runnable, single-node reference implementation of bounded configuration evolution. Enterprise distribution, reinforcement learning, native Copilot integrations and full Microsoft GraphRAG are proposed. A successful GitHub commit does not establish test or deployment readiness.

## Contents

- [Quick start](#quick-start)
- [Architecture and system design](#architecture-and-system-design)
- [Microsoft Foundry integration](#microsoft-foundry-integration)
- [Architecture atlas](#architecture-atlas)
- [System context](#1-system-context-and-architectural-principles)
- [Component contracts](#2-component-contracts-and-agent-responsibilities)
- [Recursive search](#3-recursive-search-and-modelharness-co-evolution)
- [Runtime and live model integration](#4-runtime-and-live-model-integration)
- [Graph research memory](#5-graph-augmented-research-memory)
- [Evaluation](#6-independent-evaluation-and-scientific-validity)
- [Release orchestration](#7-release-orchestration-and-failure-semantics)
- [Data architecture](#8-data-architecture-consistency-and-scalability)
- [Security and governance](#9-security-privacy-and-governance-architecture)
- [Azure enterprise blueprint](#10-microsoft-enterprise-deployment-blueprint)
- [Observability](#11-observability-and-cost-model)
- [Microsoft workload adaptation](#12-microsoft-workload-adaptation-and-research-extensions)
- [Validation checklist](#13-validation-and-reproducibility-checklist)
- [Honest scope](#honest-scope)

## Quick start

~~~bash
python -m pip install -e .
python -m unittest discover -s tests -v
foundry-evolution --db demo.db init
foundry-evolution --db demo.db evolve --dev datasets/dev.json --holdout datasets/holdout.json
foundry-evolution --db demo.db status
foundry-evolution --db demo.db verify
# Inspect the report; only then, if pending_approval:
foundry-evolution --db demo.db promote RELEASE_ID --actor operator
foundry-evolution --db demo.db rollback RELEASE_ID --actor operator
~~~

Use a new independently curated holdout for each subsequent experiment. Never delete the holdout ledger to obtain a passing result. The synthetic dataset and local provider are a demonstration, not evidence of improvement on real customer workloads.

## Architecture and system design

![Evolution lifecycle](docs/lifecycle.svg)

| Component | Implementation | Responsibility |
|---|---|---|
| Provider gateway | evolution/provider.py | Azure OpenAI-compatible v1 or local deterministic provider; fixed endpoint, timeout, token accounting |
| Configuration registry | evolution/domain.py, store.py | Immutable SHA-256 identities, allowlisted settings |
| Harness engine | evolution/engine.py | Direct inference or a bounded second-pass review |
| Evolution controller | evolution/engine.py | Beam search over model, prompt, review and memory settings; limited generations and calls |
| Graph research memory | evolution/store.py | Persistent configuration/experiment nodes, typed relations, two-hop retrieval |
| Independent evaluation | evolution/engine.py | Exact-label scorer, development and single-use holdout splits |
| Governance | evolution/domain.py, store.py | Accuracy delta, cohort regressions, token threshold, minimum evaluation size, manual promotion |
| Release ledger | evolution/store.py | Transactional baseline comparison, explicit rollback and hash-chained audit |
| Operator interface | evolution/cli.py | Init, evolve, graph, status, verify, promote and rollback |

### Data plane versus control plane

The inference data plane accepts a fixed workload and returns a validated classification. It does not accept shell commands, executable patches, arbitrary tools, or model-generated network destinations. The control plane changes only predefined configuration fields. The policy and evaluator are not candidate-controlled. The deployment gate changes a local active pointer; it does not deploy to Azure automatically.

### Agent responsibilities

The controller proposes configurations; the harness executes them; the evaluator scores outputs against operator-provided labels; graph memory stores aggregate development results; governance authorizes eligibility; an operator separately approves promotion. These are explicit software roles rather than a claim of autonomous LLM personas.

### Recursion and search

1. Load the active baseline and immutable development/holdout snapshots.
2. Evaluate the baseline on development tasks.
3. Enumerate single-axis and paired model/prompt mutations; run bounded beam search (width two).
4. Score using accuracy minus a small token penalty. Cache each configuration's score within the run.
5. Select the best development configuration. Reserve calls for a matched holdout comparison.
6. Consume the holdout fingerprint before any holdout evaluation; compare candidate and baseline.
7. Reject on insufficient evidence, cohort regression, token regression or missing minimum accuracy gain.
8. Stage a pending release; only operator promotion changes the active configuration.
9. Start a subsequent cycle with an independently curated holdout and the approved baseline.

![Graph research memory](docs/graph.svg)

### GraphRAG-style research memory

The graph contains configuration and development experiment entities, with proposed, evaluated_by and compares_to edges. A bounded recursive SQL query traverses at most two hops; ranked results return provenance IDs and aggregate metrics. Optional memory context appends numeric development evidence to the agent prompt. It deliberately excludes raw ticket text and holdout outcomes. This is lightweight graph-augmented retrieval, not the Microsoft GraphRAG package, embedding retrieval, or community summarization.

### Evaluation and objective

Utility = accuracy − 0.00001 × mean tokens. Eligibility requires matched holdout tasks, at least eight examples, at least 1 percentage-point accuracy gain, no cohort regression, no candidate execution errors and token consumption no more than 1.5× baseline by default. Latency is recorded, not a release gate. These defaults are examples, not statistically sufficient for enterprise launch. Add confidence intervals, repeated trials, adversarial suites, human review and production shadow evaluation before real deployment. A provider error aborts the run instead of silently treating unknown usage as zero.

### Persistence, consistency, and failure recovery

SQLite uses foreign keys, WAL, a busy timeout and immediate transactions for release state changes. Configurations are content-addressed; experiments are append-only by application convention. A stale baseline prevents promotion. Failed or interrupted evaluations do not promote. The holdout remains consumed after a failed attempt. Rollback restores the recorded baseline if the release is still current. The audit chain detects simple modifications but is not a signature or externally anchored tamper-proof log. Back up the database and retain its WAL consistently.

![Release trust boundary](docs/governance.svg)

### Security and threat model

Treat ticket text and model outputs as untrusted data. The provider validates output labels, uses HTTPS Azure endpoints, disables redirects and never logs credentials. The model cannot alter policy, permissions, tools, or executable code. Dataset files may contain sensitive information; obtain consent, redact and enforce regional data requirements before sending to Azure. The CLI actor is a claimed operator label, not authenticated identity. Restrict database and CLI access to trusted operators. Multi-tenant isolation, Entra authorization at the control plane, signed attestations, secrets rotation, distributed quotas, adversarial evaluation and a production deployment controller remain required for a shared service.

## Microsoft Foundry integration

~~~bash
pip install -e '.[azure]'
az login
export FOUNDRY_BASE_URL=https://YOUR-RESOURCE.openai.azure.com/openai/v1
foundry-evolution --db azure.db init --model YOUR_DEPLOYMENT_A
foundry-evolution --db azure.db evolve --provider foundry \
  --models YOUR_DEPLOYMENT_A YOUR_DEPLOYMENT_B \
  --dev datasets/dev.json --holdout datasets/holdout.json --max-calls 300
~~~

The adapter uses Azure's documented v1 Chat Completions API. Deployment names are supplied by the operator; Azure Identity is used unless FOUNDRY_API_KEY is set. Provision deployments and RBAC first. The endpoint must be a supported Azure resource endpoint. Selected deployments must support Chat Completions and max_completion_tokens. This integration has not been exercised against a live Azure subscription. Call limits are not dollar limits; configure Azure quotas and billing alerts independently.

## Microsoft ecosystem roadmap

| Technology | Status |
|---|---|
| Microsoft Foundry v1 inference | Implemented adapter; requires live credentials and verification |
| Azure Identity | Optional token provider |
| Foundry model router | Operator can supply a compatible deployed router; not tested |
| Agent Lightning v1.0 | Research integration target; no trainer or model weight update implemented |
| Microsoft GraphRAG / Foundry IQ | Integration target; local experiment graph implemented |
| Copilot / Work IQ | Target architecture only; no private API assumptions |
| Microsoft Agent Framework | Possible harness adapter; not implemented |
| AKS / Azure DevOps | Container and CI-oriented design; no cluster provisioning |
| OpenTelemetry / Application Insights | Planned distributed traces; local metrics implemented |

### Production topology (proposed)

![Azure topology](docs/azure.svg)

Use Entra-authenticated control API, durable queue, isolated experiment workers, an Azure-hosted relational ledger with tenant constraints, private model endpoints, Key Vault, a signed immutable registry, independent evaluator and canary controller. Partition by tenant and experiment; use idempotency keys and an outbox for at-least-once job delivery. Apply per-tenant quotas and lease-based workers, checkpoint per candidate, dead-letter failures and prevent unauthorized replay. This repository is a single-node reference implementation, not the distributed topology.

## Container

~~~bash
docker build -t foundry-evolution .
docker volume create evolution-data
docker run --rm -v evolution-data:/data foundry-evolution init
docker run --rm -v evolution-data:/data foundry-evolution evolve --dev datasets/dev.json --holdout datasets/holdout.json
~~~

## Research references

- [Microsoft Foundry v1 REST reference](https://learn.microsoft.com/en-us/azure/foundry/openai/latest)
- [Model router](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/how-to/model-router)
- [Agent Lightning](https://github.com/microsoft/agent-lightning)
- [Microsoft GraphRAG](https://github.com/microsoft/graphrag)

## Architecture atlas

The following diagrams use local SVG assets and do not rely on external image hosts. Blue represents execution and platform interfaces, purple search/research, green evaluation and evidence, amber policy or human decisions, red rejection or untrusted inputs, and gray persistence. Diagrams explicitly marked **PROPOSED** are design targets, not deployed services.

| Diagram | Viewpoint | Status |
|---|---|---|
| [Control and data planes](docs/diagrams/control-data-planes.svg) | Component boundaries | Implemented |
| [Candidate search](docs/diagrams/candidate-search.svg) | Evolution algorithm | Implemented |
| [Harness execution](docs/diagrams/harness-execution.svg) | Runtime request flow | Implemented |
| [Holdout isolation](docs/diagrams/holdout-isolation.svg) | Evaluation and leakage controls | Logical separation implemented |
| [Lineage graph](docs/diagrams/lineage-graph.svg) | Research memory | Implemented |
| [Release state machine](docs/diagrams/release-state-machine.svg) | Governance and rollback | Implemented |
| [Storage consistency](docs/diagrams/storage-consistency.svg) | Data model and transaction boundaries | Implemented |
| [Security boundaries](docs/diagrams/security-boundaries.svg) | Threat model | Local restrictions implemented |
| [Azure distributed architecture](docs/diagrams/azure-distributed.svg) | Enterprise deployment | Proposed |
| [Research roadmap](docs/diagrams/research-roadmap.svg) | Future optimization algorithms | Mixed |
| [Observability](docs/diagrams/observability.svg) | Metrics, budgets and monitoring | Mixed |
| [Copilot and Azure SRE adaptation](docs/diagrams/copilot-workflow.svg) | Microsoft workload extensions | Proposed |

## 1. System context and architectural principles

![Control plane and inference data plane](docs/diagrams/control-data-planes.svg)

### Problem

An enterprise agent may fail because the selected model lacks task competence, the prompt is underspecified, the harness introduces an unnecessary step, or prior experiment evidence is not reused. Optimizing any one of these in isolation can hide trade-offs. An experiment must preserve a known baseline, measure an actual candidate and prevent changes from escaping evaluation into deployment.

Foundry Evolution OS implements a bounded research and release loop over a small reference task. Its purpose is to explore the architecture of cumulative agent improvement, not to claim general recursive intelligence or autonomous model training.

### Goals and non-goals

| Goal | Architectural decision |
|---|---|
| Reproducible configuration identity | Canonical JSON and SHA-256 |
| Joint search | Model deployment, fixed prompt strategy, review flag, memory flag |
| Evidence-based improvement | Exact-match evaluator and held-out comparison |
| Persistent research history | Typed SQL graph and experiment ledger |
| Explicit authority | Local operator promotion; immutable candidate-independent policy during a run |
| Bounded execution | Finite model list, search depth, call budget and completion size |
| Portability | Python standard library for local mode; optional Azure Identity |
| Traceable rollback | Active pointer and stored baseline |

Non-goals for this release: arbitrary self-modifying code, autonomous changes to permissions, real-time production traffic, multi-tenant SaaS, reinforcement learning of model weights, native Microsoft product extensions, and claims of statistical significance from the included synthetic dataset.

### Deployment boundary

The current runtime is a CLI process and SQLite database, not a collection of independently deployed microservices. The named controller, evaluator, graph and release gate are logical components. Operator access and local database permissions define the security boundary. The system is intentionally not exposed as an unauthenticated HTTP API.

## 2. Component contracts and agent responsibilities

| Logical role | Reads | Writes / outputs | Must not control |
|---|---|---|---|
| Evolution controller | Active baseline, dev tasks, allowlist, budget | Candidate configurations and scores | Holdout-based search or deployment |
| Harness executor | Config, task, graph context | Label, tokens, latency | Shell, arbitrary tools, policy |
| Provider adapter | Approved model and text | Completion plus usage | Candidate-selected network destinations |
| Research memory | Development lineage | Ranked two-hop evidence | Raw holdout data |
| Evaluator | Task labels and candidate outputs | Exact-match accuracy, cohort totals | Candidate selection on holdout |
| Governance gate | Matched baseline/candidate metrics | Eligibility reasons | Changing thresholds after seeing results |
| Release registry | Report, expected baseline, actor | Local active pointer and audit | Unapproved promotion |

These are software roles. No claim is made that seven independent LLM agents exist in the current code. Future agent personas must have explicit tool schemas, budgets and independently enforceable boundaries.

### Source-level map

| File | Public implementation surface |
|---|---|
| `evolution/domain.py` | Config, Task, Metrics, Policy, canonical, digest |
| `evolution/provider.py` | Response, Budget, Local, Foundry, from_env |
| `evolution/engine.py` | run_task, evaluate, mutations, evolve |
| `evolution/store.py` | Store, transactional configuration/graph/release operations |
| `evolution/cli.py` | load, main and operator commands |
| `tests/test_engine.py` | Unit and end-to-end test scenarios |

## 3. Recursive search and model–harness co-evolution

![Candidate search and co-evolution](docs/diagrams/candidate-search.svg)

A configuration is the tuple `(model, prompt, review, memory)`. With M approved models, three prompt strategies and two binary flags, the theoretical search space contains 12M configurations. The operator can provide one to four distinct models, yielding at most 48 configurations in a run. Search visits a subset under budget rather than exhaustively enumerating every combination.

The mutation operator yields alternative prompt strategies, model deployments, review and memory toggles, plus paired model/prompt changes. Search uses beam width two, per-run configuration deduplication and utility ranking. Each generation expands candidates from the previous frontier. The search does not tune model weights, change the optimizer code or use MCTS.

### Objective and algorithm

```text
accuracy(c) = correct(c) / count(c)
utility(c) = accuracy(c) - 0.00001 * tokens(c) / max(1, count(c))

baseline := active configuration
score baseline on development set
frontier := [baseline]
best := baseline
for generation in bounded generations:
    enumerate approved mutations for each frontier member
    skip configurations already scored
    reserve 4 * holdout task count calls
    evaluate candidate only if budget permits
    record development metrics and lineage
    retain best candidate by utility
    next frontier := two highest-utility new candidates
    stop if frontier is empty
if no improved development candidate: return no_improvement
claim holdout fingerprint
evaluate baseline and selected candidate on same holdout
apply fixed policy
stage release; do not change active configuration
```

The reserve is conservative: a review-enabled config uses at most two calls per task, so a paired holdout uses at most four calls per task. Baseline evaluation occurs before reservation checks; an insufficient initial budget can abort. A failed run does not automatically resume. The call counter is process-local; concurrent runs do not share a global budget.

### Recursive semantics

Recursion is across bounded search generations and operator-approved subsequent runs. A successful promotion becomes a later run's baseline. The system does not guarantee monotonic improvement on future tasks: a held-out gain can fail to generalize. Distinct, independently curated evaluation sets are necessary for each cycle. Repeated runs on the same holdout are blocked by its exact normalized text-set fingerprint in the same database.

## 4. Runtime and live model integration

![Inference harness execution](docs/diagrams/harness-execution.svg)

A direct harness makes one completion. A review harness makes two, with the original task and a sanitized prior label in the second request. The final label must be exactly one of billing, access, outage or other after trimming and lowercasing. Provider failures, invalid labels or unavailable token usage abort rather than silently imputing a result.

### Provider request contract

```json
{
  "model": "OPERATOR_DEPLOYMENT_NAME",
  "messages": [
    {"role": "system", "content": "Fixed classification prompt"},
    {"role": "user", "content": "Ticket text"}
  ],
  "max_completion_tokens": 64
}
```

The endpoint is the configured Azure resource base ending in /openai/v1 followed by /chat/completions. The adapter requires HTTPS, restricts Azure host suffixes and disables redirects. Authentication is either an API key or an Azure Identity token provider. Exact model availability and supported parameters depend on the deployment. No tool calls, streaming, response caching, retries or model-generated endpoints are used. No live subscription was used to verify inference.

### Local mode

The local provider is deterministic keyword classification with deliberately different behavior for prompt variants. This exercises the control plane, persistence and release workflow without a paid API. It is not a language model, a general intelligence benchmark, or proof that Azure models improve.

## 5. Graph-augmented research memory

![Experiment lineage and graph retrieval](docs/diagrams/lineage-graph.svg)

Each config node contains immutable configuration fields; each development experiment node contains aggregate utility, accuracy and error count. Edges record `proposed`, `evaluated_by` and `compares_to`. Two-hop traversal follows both incoming and outgoing edges. Retrieved experiments are sorted by utility and stable ID, with a default of three selected results after bounded neighbor retrieval. The prompt receives only numeric accuracy values.

Example graph:

```mermaid
graph LR
 A["Config A · baseline"] -->|proposed| B["Config B · candidate"]
 B -->|evaluated_by| E["Dev experiment"]
 E -->|compares_to| A
 E --> M["Aggregate accuracy / utility"]
```

This retrieval supports evidence reuse but is deliberately narrow. There are no embeddings, entity extraction from arbitrary documents, community reports, semantic vector search, cross-agent skill transfer or full Microsoft GraphRAG indexing. The candidate context is cached per config during one run; new experiments can change the context for other configurations encountered later. For stronger reproducibility, a future version should freeze a graph snapshot for the whole run, version provider deployments and record every rendered prompt and response under a privacy policy.

## 6. Independent evaluation and scientific validity

![Development and holdout separation](docs/diagrams/holdout-isolation.svg)

Development examples guide candidate selection. After search, exactly one chosen candidate and its original active baseline are evaluated on identical holdout tasks. The holdout is claimed before evaluation and remains consumed on failure. Duplicate normalized text and duplicate IDs across splits are rejected. The fingerprint prevents identical text-set reuse, not near-duplicate or partial-overlap reuse across separate runs.

### Default acceptance contract

| Measure | Default requirement | Interpretation |
|---|---|---|
| Matched count | At least 8; equal counts | Basic completeness only |
| Accuracy delta | At least 0.01 | Absolute fraction, i.e. one percentage point |
| Cohort outcome | No reduced correct count with equal totals | Detects simple subgroup regressions |
| Token ratio | Candidate ≤ 1.5 × baseline | Token proxy, not spend |
| Execution errors | No candidate errors | Provider failures abort before report |
| Latency | Recorded | Not a gate today |
| Release authority | Explicit promote | Passing does not mean deployed |

The included test set is too small for claims of statistical significance. A credible benchmark should use task-specific unseen data, repeated stochastic trials, paired bootstrap confidence intervals or a suitable paired test, pre-registered success thresholds and adversarial scenarios. Separate design from results: publish dataset versions, model versions, number of trials, costs and failure cases before making comparative claims.

### Suggested experiment matrix (not measured results)

| Experiment | Control | Candidate | Measure |
|---|---|---|---|
| Prompt ablation | Direct strategy | Structured strategy | Accuracy, tokens |
| Harness ablation | One call | Two-pass review | Accuracy, latency, tokens |
| Model ablation | Deployment A | Deployment B | Quality and usage |
| Memory ablation | Memory off | Memory on | Grounded evidence benefit |
| Joint search | Fixed baseline | Best joint config | Paired accuracy and cost |
| Multi-cycle study | Initial baseline | Approved generations | Fresh holdout generalization |

## 7. Release orchestration and failure semantics

![Release state machine](docs/diagrams/release-state-machine.svg)

The report is serialized into a release ID, which includes the baseline and candidate identities. Gate failures create a rejected release. Passing creates pending. Promotion checks pending state, report reasons and current baseline within a write transaction. Rollback is legal only for a promoted release whose candidate remains active.

```mermaid
stateDiagram-v2
 [*] --> Pending: eligible report
 [*] --> Rejected: failed gate
 Pending --> Promoted: operator and matching baseline
 Promoted --> RolledBack: current candidate
 Rejected --> [*]
 RolledBack --> [*]
```

A stale pending release cannot be promoted. There is no automatic canary, live deployment, approval identity verification or rejection CLI for a pending release. The active pointer represents the selected local configuration only.

| Failure mode | Current behavior | Production extension |
|---|---|---|
| Network/429/error | Abort | Bounded retry and global quota |
| Invalid completion | Abort | Provider contract tests |
| Process crash | SQLite preserves committed records | Durable jobs and checkpoints |
| Competing promotion | Transaction and baseline check | Distributed compare-and-swap |
| Replayed holdout | Unique fingerprint prevents same set reuse | Sealed evaluation service |
| Audit mutation | Verification detects simple hash mismatch | Signed external anchor |
| Candidate regression | Rejected report | Shadow and canary rollback |

## 8. Data architecture, consistency and scalability

![Storage and transaction architecture](docs/diagrams/storage-consistency.svg)

| Table | Key | Important fields | Lifecycle |
|---|---|---|---|
| configs | id | canonical body | Insert-or-ignore |
| experiments | id | parent, candidate, generation, split, metrics, created | Append |
| nodes | id | kind, body | Insert-or-ignore |
| edges | src, dst, relation | typed relation | Insert-or-ignore |
| releases | id | baseline, candidate, report, state | Controlled state changes |
| active | singleton slot | config FK | Atomic update |
| audit | sequence | previous hash, body, hash | Append |
| holdouts | id | created | Claim once |

Foreign keys guard relational integrity. Write transactions use BEGIN IMMEDIATE, and SQLite WAL plus a busy timeout supports local concurrency. This does not provide distributed locks, independent tenant isolation, guaranteed append-only storage against administrators, or multi-region consistency. The audit chain has no external trust anchor and could be rewritten by an attacker with database write access.

### Complexity and capacity planning

Let D be development task count, H holdout task count, C evaluated candidate count and r the per-task call count (1 or 2). Provider calls are bounded by the configured maximum, with nominal workload approximately rD(C+1) + (r_baseline + r_candidate)H. Candidate evaluation is sequential. The graph traversal depth is two, but neighbor fan-out can grow and query cost depends on graph connectivity; the result limit is not a hard traversal-work limit.

For scale, partition experiments by tenant/project and enforce project-scoped IDs, indexed graph traversal, quotas, query timeouts, retention and asynchronous artifact storage. Use a durable distributed job queue and outbox rather than sharing SQLite across hosts. These are proposed changes.

## 9. Security, privacy and governance architecture

![Security and trust boundaries](docs/diagrams/security-boundaries.svg)

| Threat | Implemented mitigation | Remaining gap |
|---|---|---|
| Prompt injection | Fixed output schema; no tools or code execution | Adversarial workload tests |
| Credential exfiltration | Restricted HTTPS host, no redirects, process credentials | Private endpoints and secrets lifecycle |
| Candidate policy tampering | Fixed implementation and policy during run | Signed evaluator image and attestations |
| Holdout overfitting | Separate splits and one-use set fingerprint | Independent storage and per-task reuse detection |
| Unauthorized promotion | Explicit operator command | Authenticated approver and separation of duties |
| Audit rewriting | Local hash-chain verification | External immutable audit |
| Cost exhaustion | Local call budget and bounded search | Distributed spend caps, provider quotas |
| Sensitive ticket data | No raw ticket text in graph | Redaction, consent, retention, regional controls |

Treat the local filesystem, process environment and operator as privileged. Do not grant access to untrusted tenants. Only send data to approved Azure deployments. A release report is evidence for a decision, not a certificate of security or compliance. Require threat modeling, access reviews, dependency scanning, privacy review and live integration tests before any enterprise rollout.

## 10. Microsoft enterprise deployment blueprint

![Proposed Azure distributed architecture](docs/diagrams/azure-distributed.svg)

**This section is a proposed system design; the repository does not provision or deploy these resources.**

### Service decomposition

| Service | Proposed technology | Responsibility |
|---|---|---|
| Control API | Azure Container Apps or AKS + Entra | Job submission, project scope, policy versions |
| Job transport | Azure Service Bus | At-least-once messages, dead-letter handling |
| Experiment workers | AKS | Sandboxed harness evaluations and budgets |
| Model endpoint | Microsoft Foundry | Approved model deployments and usage |
| Research store | Azure Database for PostgreSQL | Tenant-scoped lineage and transactional outbox |
| Artifact store | Azure Blob Storage | Dataset versions and signed evidence |
| Evaluation service | Isolated workload identity | Sealed holdout and signed score reports |
| Release controller | Azure DevOps or GitHub Actions | Approval, shadow and canary deployment |
| Identity and secrets | Entra ID, Key Vault | Least privilege and secret rotation |
| Observability | Azure Monitor / Application Insights | Traces, SLOs, costs and audit |

### Distributed workflow and API proposal

```text
POST /v1/projects/{project}/experiments
GET  /v1/projects/{project}/experiments/{id}
GET  /v1/projects/{project}/lineage/{config}
POST /v1/projects/{project}/releases/{id}/approve
POST /v1/projects/{project}/releases/{id}/rollback
```

No endpoints in this proposal exist in the current CLI implementation. A future create-experiment request should carry an idempotency key, immutable dataset and policy IDs, approved model list, budget and expected baseline. The API should return an asynchronous job ID; a worker lease must expire or renew and protect candidate execution from duplicate delivery. Commit state and outbox events transactionally; enforce idempotency on message processing. Evaluation and approval use distinct identities, with immutable signed evidence and explicit state transitions.

### Nonfunctional design targets

These are target requirements to validate, not measured guarantees:

| Dimension | Proposed target |
|---|---|
| Control API availability | 99.9% monthly, excluding provider dependency |
| Recovery | RPO ≤ 5 min, RTO ≤ 1 hour, after tested backups |
| Tenant separation | Row-scoped authorization and isolated credentials |
| Evaluation isolation | Separate holdout identity and data store |
| Release | Audited approval, canary and rollback |
| Cost | Per-project hard spend and token limits |
| Observability | Correlation ID per run, config and provider call |
| Data governance | Defined retention, deletion, region and classification |

## 11. Observability and cost model

![Observability and experiment economics](docs/diagrams/observability.svg)

The implementation records call count, aggregate token usage, latency, accuracy and cohort counts. It does not expose Prometheus, OpenTelemetry, Application Insights or a dollar-cost meter. A production deployment should emit structured traces keyed by run ID, config ID, candidate, generation, split and provider model; never record secrets or raw private task content by default.

Example proposed dashboards: candidate quality by generation; token/correct-answer ratio; provider errors and latency percentiles; cohort drift; holdout usage; release rejection reasons; budget burn; rollback rates. Alert on abnormal error rates, cost spikes, blocked jobs and failed audit verification. Monetary estimates require separate input/output/cached/reasoning token categories and actual deployment pricing; total tokens alone cannot establish price.

## 12. Microsoft workload adaptation and research extensions

![Copilot and SRE adaptation](docs/diagrams/copilot-workflow.svg)

| Use case | Candidate configuration | Independent acceptance evidence |
|---|---|---|
| GitHub Copilot coding workflow | Model, planning, review and test harness | Sandbox unit tests, security scan, reviewer assessment |
| Azure SRE investigation | Model, evidence retrieval, diagnosis steps | Incident replay, diagnosis correctness, prohibited-action tests |
| Microsoft 365 support assistant | Prompt, retrieval, escalation | Grounded answer, ACL enforcement, appropriate escalation |
| Foundry agent fleet | Versioned harness and model selection | Per-agent evaluations and compatibility constraints |
| Enterprise security triage | Classification and investigation workflow | False positives, defensive evidence and restricted actions |

These are portfolio application designs; no Copilot, Work IQ, SRE or Microsoft 365 API integration is present. Real adaptations need approved APIs, permission-aware retrieval, task-specific validators and isolation from live systems.

![Research roadmap](docs/diagrams/research-roadmap.svg)

### Research extension contracts

**HarnessFlow-style MCTS:** define a typed, finite harness grammar and legal mutation actions. Maintain search node visit counts, rewards and exploration scores. Evaluate candidate harnesses in isolated environments and reserve independent holdouts. The current implementation uses beam search instead.

**Agent Lightning:** export permissioned agent trajectories and tool/action outcomes into a trainer-compatible schema; define reward attribution, experiment IDs, model checkpoints and a separate evaluation pipeline. Do not promote learned weights without independent validation. The current project contains no Agent Lightning trainer, actual RL or weight updates.

**Microsoft GraphRAG / Foundry IQ:** establish a permitted corpus and indexing pipeline; record entity and relationship provenance, version indexes and apply tenant/ACL filtering to every retrieval. Compare lexical, vector and graph retrieval with ablations. The existing graph is experiment lineage rather than a document knowledge graph.

**Cross-agent skill transfer:** package validated skills as versioned artifacts with capability contracts, data sensitivity labels and target harness compatibility requirements. Evaluate separately on each receiving agent. Sharing and promotion require policy approval.

**Meta-optimization:** compare pre-approved search algorithms on a distinct development benchmark and budget. Preserve external policy, evaluator and release control. Do not allow self-modification of security enforcement or unbounded resource acquisition.

## 13. Validation and reproducibility checklist

```bash
python -m unittest discover -s tests -v
python -m compileall -q evolution tests
```

The test suite covers the local evolution/release cycle, overlapping tasks, holdout replay, call budgets, endpoint restrictions, gate rejection, audit tampering and graph retrieval. The initial GitHub Actions run reported failure with unavailable job steps/logs; no successful CI run or live Azure test is claimed. Check the [Actions tab](https://github.com/suhasagg/FoundryEvolutionOS-RecursiveAI/actions) for the current result.

Before calling this production-ready, require green CI; independent Azure integration and auth tests; representative benchmark results; privacy and security review; dependency and container scanning; rollback drills; a threat model for malicious data and administrative access; and deployment validation under realistic workload and concurrency. Publish actual findings, not synthetic or estimated gains.


## Bounded autonomous application source rewriting

![Application source rewriting](docs/diagrams/source-rewriting.svg)

The source-rewriting subsystem autonomously synthesizes Python source for a pure application-level ticket-routing function. The artifact changes executable routing logic rather than simply selecting a prompt. It does not modify the evolution OS, its optimizer, policy, evaluator, credentials or infrastructure. Generated source is never executed as arbitrary Python: a trusted interpreter evaluates a restricted expression grammar. Deployment requires explicit operator approval.

~~~bash
foundry-evolution --db rewrite.db rewrite-init
foundry-evolution --db rewrite.db rewrite-evolve --dev datasets/dev.json --holdout datasets/holdout.json
foundry-evolution --db rewrite.db rewrite-inspect ARTIFACT_ID
foundry-evolution --db rewrite.db rewrite-approve RELEASE_ID --actor operator
foundry-evolution --db rewrite.db rewrite-classify "Receipt request"
foundry-evolution --db rewrite.db rewrite-export --directory artifacts
foundry-evolution --db rewrite.db rewrite-rollback RELEASE_ID --actor operator
~~~

Optional live proposals use --provider foundry --model YOUR_DEPLOYMENT with Azure credentials; live inference remains unverified. The existing provider's 64-token completion cap can truncate proposals, which are rejected by syntax validation. Local generation enumerates a finite space of 48 source templates.

| Layer | Implementation |
|---|---|
| Source synthesis | Deterministic templates and optional Foundry expression proposals |
| AST grammar | Six Boolean inputs, four label literals, if/else and Boolean operators |
| Runtime | Trusted AST interpreter, no eval/exec, arbitrary calls or imports |
| Exhaustive totality | All 64 Boolean input combinations |
| Search | Bounded generations, candidates, model calls, hash deduplication |
| Independent evaluation | Matched holdout, exact-label accuracy, cohort gate |
| Holdout ledger | Transactional per-task fingerprints prevent partial reuse within subsystem |
| Registry | SHA-256 of canonical Python module; integrity verification on read |
| Release | Pending/approved/rejected/rolled-back, active-baseline check |
| Export | Approved active artifact written to new file, no overwrite |

The search selects the highest development correct count and compares that single candidate against the original baseline on holdout. Passing requires at least eight matched tasks, a gain in correct answers, and no cohort regression. Proposals receive aggregate development metrics only, never task text or holdout labels. The release changes a local source pointer after explicit approval; the classification command then uses that approved artifact through the interpreter. The exported file is intended for separately reviewed integration.

This feature is bounded application source synthesis, not unrestricted autonomous self-modification. Authenticated approvers, independent evaluation services, distributed quotas, signatures, production benchmarks and live Azure testing remain necessary for enterprise deployment. See [design](docs/source-rewriting.md) and [tests](tests/test_rewrite.py).


## OS source change proposals — general Python modules

![OS source change review architecture](docs/diagrams/os-source-review.svg)

In addition to the bounded application rule synthesizer, a separate source-review tool can generate general Python replacement source for operator-selected Foundry Evolution OS modules, such as evolution/engine.py, evolution/domain.py, or new test modules. This is a review-only code-authoring capability: it never executes, imports, applies, commits or deploys generated changes. It is not unrestricted recursive self-modification.

### Run with Microsoft Foundry

~~~bash
pip install -e '.[azure]'
export FOUNDRY_BASE_URL=https://YOUR-RESOURCE.openai.azure.com/openai/v1
foundry-source-review --root . propose \
  --file evolution/engine.py \
  --new-file tests/test_candidate_search.py \
  --objective "Improve deterministic candidate ordering and propose regression tests" \
  --model YOUR_DEPLOYMENT \
  --output source-review.json
foundry-source-review --root . verify --bundle source-review.json
~~~

The operator must consent to transmitting the selected source to the configured Azure model. Do not include secrets or proprietary source without authorization. The model receives a bounded snapshot and objective, not shell access, credentials, repository write permission or a deployment tool. An offline ingest command accepts the same JSON proposal format for deterministic tests and external review workflows.

### System design

| Component | Behavior |
|---|---|
| Snapshot reader | Explicit direct Python modules in evolution/ or tests/; no symlinks, 1–4 files, bounded size |
| Proposal gateway | One Foundry completion, maximum 8192 output tokens, no tools |
| Schema validator | Strict JSON keys, duplicate-key rejection, path scope, original SHA-256 |
| Syntax validator | Parses Python AST without executing generated source |
| Review artifact | Full source, unified diff, candidate and original hashes, model usage |
| Evidence status | Syntax and scope checks passed; tests, execution and security review not run |
| Re-verification | Rebuilds bundle against current source; rejects stale or altered evidence |
| Release authority | External human-controlled review and existing CI; no automated apply or deploy |

Candidate code can express general Python changes, but syntax validity is not a safety or correctness proof. Review artifacts are untrusted and must not be executed automatically. The model instruction requests preservation of security and approval logic; this is not an enforced semantic guarantee. A separate reviewer must assess the entire change. No candidate is granted authority to rewrite the running system, change its controls or decide its own release. A successful review artifact is not a successful test or production deployment.

See [source-review design](docs/os-source-review.md) and [tests](tests/test_source_proposals.py).

## Honest scope

Implemented: bounded configuration evolution, real inference adapter, graph lineage, deterministic evaluation, budget, governance, audit and rollback. Not implemented: unrestricted source-code rewriting or rewriting the OS itself, reinforcement learning of weights, recursive optimizer rewriting, signed attestations, live canary traffic, Copilot private integration or a distributed production control plane. No claimed benchmark results beyond the synthetic local workload. See [design details](docs/design.md) and [operational runbook](docs/runbook.md).
