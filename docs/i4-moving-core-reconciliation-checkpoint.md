# I4 moving-core reconciliation checkpoint

Date: 2026-12-23. This slice supplies a durable queue and one common branch
reconciliation path for push notifications and scheduled fallback. It does not
install a webhook receiver or timer. The orchestrator can call
`reconcile_tracked_core(state_root, core_key, component_pins=...,
trigger="push")` after a push, and `reconcile_all_tracked(state_root,
component_pins=...)` from a periodic command. Push payload SHAs are not
trusted; both paths resolve the current tracked remote branch themselves.

For a tracked branch, the reconciler fetches an exact new tip, checks that the
previous observed commit is present and an ancestor, then uses Git's
topological oldest-first revision list to enqueue **every** newly reachable
commit. It writes `state/reconcile-queue.json` before advancing
`CoreRegistry.observed_history` and `observed_commit`. A crash between those
writes can repeat the scan without duplicating items, because the key is
`(core_key, SHA)`. An existing item keeps its first config digest/path and
component pin snapshot even if a later scan uses newer tool pins. The
admitted config itself is not changed.

The queue records immutable item identity, URL, tracked branch, source SHA,
admitted config digest/path, exact component gitlinks, status, and an
append-only attempt list. `claim_queued_item` atomically changes one queued
item to running and returns a copied immutable snapshot plus attempt ID.
`finish_queued_item` seals the active attempt with its run ID and terminal
status. `interrupt_queued_item` records a missing/crashed worker as an
interrupted attempt and requeues the item. `retry_queued_item` requeues a
terminal nonpass while retaining all prior attempt and run IDs. All queue
mutations use a per-state file lock and atomic fsynced replacement.

If the previous SHA is absent from the local fetched history, the status is
`missing_history`; if it exists but is no longer an ancestor, the status is
`force_push`. Each has a persisted, deduplicated diagnostic in the queue.
Neither condition advances the observed tip, deletes queued work, changes
the admitted config, or touches retained run logs. Remote and history probe
errors are also persisted as diagnostics.

Two focused tests use a real local bare Git remote. One pushes two commits
before reconciliation and proves both SHAs, ordering, deduplication, pin
immutability, interruption and retry attempt retention. The other force
pushes an alternate commit and tests missing old history, with both
diagnostics preserved and no tip/config promotion. The runnable source
check is `python -m pytest -q tests/test_reconcile.py`.

The CLI/webhook or timer entrypoint and the scheduler's job materialization
are integration work outside this isolated slice. The queue snapshots
component pins supplied by the caller; the caller must use ProcessorCI's
checked gitlinks. Queued old SHAs require an exact-SHA source fetch when run.
