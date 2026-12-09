# Backup and recovery

Status: **targets agreed, procedures not yet exercised** (no production environment exists).

## Targets (proposed in Phase 0)

| Measure | Target |
| --- | --- |
| Recovery point objective (RPO) | 15 minutes |
| Recovery time objective (RTO) | 4 hours |
| Restore drill | Quarterly, results recorded below |

## Backups

1. **RDS automated backups with point-in-time recovery**, retention 35 days.
2. **Daily logical backup** (`pg_dump -Fc`) encrypted with a KMS key and copied to a separate AWS account, retention 90 days, for protection against account compromise.
3. **Redis** holds rate-limit counters and queue messages only; it is not backed up. Durable state lives in PostgreSQL (the outbox survives a Redis loss).
4. **Object storage** (from Phase 2): versioning on, cross-region replication for documents.

## Restore procedure

1. Declare the incident; freeze deployments.
2. Restore RDS to a new instance at the chosen point in time.
3. Run `alembic current` to confirm the schema revision.
4. Run the smoke checks: `/health/ready`, sign-in, list businesses, verify an audit chain (`verify=true`).
5. Point the application at the restored instance (Secrets Manager update), restart services.
6. Re-run outbox messages left `pending`; check `dead` messages manually.
7. Write the incident report.

## Drill log

| Date | Type | Restore time | Data loss | Result |
| --- | --- | --- | --- | --- |
| — | Not yet run | — | — | — |
