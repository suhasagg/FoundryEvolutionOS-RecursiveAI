# Foundry Evolution OS
### Governed recursive intelligence improvement for Microsoft Foundry

![Architecture](docs/architecture.svg)

**Independent open-source portfolio project. Not affiliated with or endorsed by Microsoft.**

Foundry Evolution OS investigates how agent configurations can improve across bounded generations while separating experimentation, evaluation and release authority. Its runnable core jointly searches model deployment, prompt strategy, review harness and graph-memory settings. The first reference workload is support-ticket routing. A deterministic local provider permits reproducible smoke tests; the Azure adapter calls actual Microsoft Foundry model deployments.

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

## Honest scope

Implemented: bounded configuration evolution, real inference adapter, graph lineage, deterministic evaluation, budget, governance, audit and rollback. Not implemented: autonomous source-code rewriting, reinforcement learning of weights, recursive optimizer rewriting, signed attestations, live canary traffic, Copilot private integration or a distributed production control plane. No claimed benchmark results beyond the synthetic local workload. See [design details](docs/design.md) and [operational runbook](docs/runbook.md).
