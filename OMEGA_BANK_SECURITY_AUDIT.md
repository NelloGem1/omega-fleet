# OMEGA Bank Security Audit

**Review date:** 2026-12-18  
**Scope:** Initial, evidence-based review of the OMEGA Digital Bank simulation and its Git exposure.  
**Status:** Remediation branch prepared; this document is not a certification or complete security audit.

## Executive summary

The bank code identifies itself as a simulated ledger. It states that balances are non-real, no payment provider is connected, and the server binds to loopback. However, two local bootstrap bearer-token files were committed to this public repository. The current public `main` tree still contains those files. They are removed from the security-fix branch, and ignore rules are added to prevent accidental re-addition.

The historical token contents differ from the current local token files. The current local token files match the two active sessions in the local `bank/bank.db`. This establishes that the historical token contents do not match the two sessions in the inspected local database. It does **not** prove that historical tokens are invalid in every other database, backup, clone, or deployment.

No token values are included in this report.

## Confirmed findings

1. **Simulation scope:** `bank/server.py` describes the ledger as simulated and non-real, says no provider is connected, and labels opening grants as simulated.
2. **Token generation:** the bootstrap code uses `secrets.token_hex(24)` for separate admin and Devin bearer tokens, inserts them into the `sessions` table, and writes local token files.
3. **Expiry mismatch:** the bootstrap code sets these two sessions to expire after 365 days. `FINANCIAL_SECURITY_POLICY.md` describes session tokens as having a 30-day expiry. The implementation and policy therefore disagree.
4. **Public Git exposure:** the public repository's `main` tree at commit `81a603f33c32dbf70c5592cc3866da736c8afdc0` contained `bank/admin_token.txt` and `bank/devin_token.txt`, each 48 bytes. Their blob identifiers match the versions present in commit `148992f`.
5. **Local comparison:** the historical token-file contents differ from the current local token files. A read-only check confirmed that the current local files match the corresponding active admin and Devin sessions in the local database.
6. **Local database:** `bank/server.py` sets the database path to `bank/bank.db`. The inspected local database contained two active sessions (admin and Devin), expiring at 2027-12-16 23:32:37 UTC. The database is covered by the repository's `*.db` ignore rule. The inspected public `main` tree did not contain `bank/bank.db`.
7. **Binding:** the server startup code binds to `127.0.0.1` on port 8911. This is a loopback bind; it does not by itself establish the exposure status of any separate tunnel, proxy, or host configuration.
8. **Other authentication gaps:** the existing policy identifies missing MFA and absent authentication-endpoint rate limiting.

## Remediation included in this branch

- Remove `bank/admin_token.txt` and `bank/devin_token.txt` from the current branch tree.
- Add explicit ignore rules for both local token files.
- Retain the existing database ignore rule and add the local Python virtual-environment ignore rule.
- Keep the unusual untracked SQLite-command-output artifact out of this change.
- Do not include token values, database contents, or local secrets in the repository.

## Required follow-up

1. **Credential invalidation:** identify any database, backup, clone, or deployment that might still accept the historical token values. Revoke or rotate those sessions wherever they could remain valid. Removing files from Git does not revoke bearer tokens.
2. **History cleanup:** the old token blobs remain in earlier public Git commits. If complete history cleanup is required, coordinate a repository-wide history rewrite (for example, with `git filter-repo`), back up the repository first, coordinate with collaborators and forks, and force-push only after explicit approval. History rewriting cannot remove copies already cloned, cached, or forked.
3. **Expiry correction:** decide the intended session lifetime, then align the implementation, policy, tests, and migration behavior. Do not treat the 30-day policy statement as implemented until verified.
4. **Before real integrations:** move bootstrap secrets to an OS-backed secret store, add MFA and rate limiting, review authorization boundaries, and perform an independent security review. This simulation must not be connected to real funds or real payment credentials based solely on this audit.

## Evidence and limitations

The review used source inspection, Git path/history metadata, file hashes, file metadata, and a read-only SQLite query that did not print token values. The historical token values themselves were not displayed or copied into this report.

The review did not inspect all backups, forks, clones, caches, deployments, tunnel settings, or every route in the bank service. Therefore, it cannot establish global invalidation or certify the application as production-safe.

## Change record

- 2026-12-18: Initial security review documented.
- 2026-12-18: Security-fix branch prepared to remove the two tracked bootstrap-token files and add ignore rules.
- Pending: local checkout synchronization, validation, and any separately approved history rewrite or further code changes.
