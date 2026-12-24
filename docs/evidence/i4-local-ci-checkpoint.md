# I4 local headless contract tier

Date: 2026-12-23. Run `python scripts/check_orchestrator_contracts.py` from any working
directory. The entrypoint fixes the repository root and runs only the seven
ProcessorCI contract modules for branch reconciliation, the immutable
scheduler, queued exact-revision execution and planning, the moving registry, retained
results, and URL onboarding. It avoids accidental collection of third-party
tests inside Git submodules. It needs no board, simulator, synthesis tool, or
network service; the reconciliation tests create local Git remotes.

On this checkout, the command completed with **30 passed, 13 subtests passed**
in 6.56 seconds. The scheduler tests demonstrate independent overlap,
dependent waiting, serial/parallel identity, resource admission, crash and
interruption receipts, and isolated retries. The branch tests demonstrate
rapid updates, deduplication, force-push and missing-history diagnosis.

This is a local headless tier, not a hosted CI workflow. It does not exercise
the full URL path, installed FPGA or ASIC tools, webhook delivery, a periodic
timer, or a physical board. The full URL rerun has a separate 12 GiB available
memory and 4 GiB scratch launch gate. Those results must be recorded
separately before claiming end-to-end I4 qualification.
