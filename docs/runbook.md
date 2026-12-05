# Operational runbook

1. Install Python 3.11+ and run the unit suite.
2. Use a dedicated database per project and restrict file permissions. Use a fresh holdout curated independently of prompt tuning.
3. For Azure, provision approved deployments, assign least-privilege RBAC, verify connectivity and set quotas. Prefer managed identity.
4. Run evolution; record the dataset hashes, configuration IDs, report and call count. Abort on provider failure; do not retry a consumed holdout.
5. Review the report, cohort counts, cost and security tests. A pending release is not authorization to deploy to real users.
6. Promote locally only after review. Check status and audit verification. Roll back if needed.
7. Back up SQLite using its online backup mechanism or a consistent offline snapshot; do not copy only the live main file while WAL writes are pending.

## Failure modes

| Symptom | Action |
|---|---|
| Budget exhausted | Lower search scope or increase approved budget before a new run |
| Azure 401/403 | Verify RBAC, token audience, deployment and endpoint |
| Azure 429 | Check quotas; rerun with a fresh holdout if the prior one was consumed |
| Invalid model output | Abort; evaluate schema compatibility in development |
| Stale baseline | Re-evaluate against current baseline with fresh holdout |
| Audit verification failure | Stop promotion, preserve database and investigate |
| Holdout already consumed | Create new independent evaluation set |

No automatic production deployment or background training occurs.
