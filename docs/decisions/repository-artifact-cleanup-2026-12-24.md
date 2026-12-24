# Repository artifact cleanup — 2026-12-24

This first cleanup decision is superseded by the later
[refactored repository layout decision](refactored-repository-layout-2026-12-24.md).
Its account of the first cleanup commit is retained as historical evidence.

The URL workflow now stores exact run receipts, logs and prepared sources in
its state root. The root `logs/` JSON snapshots and `archive/logs.tar.xz`
belonged to the earlier flat-config workflow; no production reader or test
consumed them. They were removed from the working tree and remain recoverable
from Git history before this cleanup. Generated `jenkins_pipeline/` files were
also removed: `jenkins_generator.py` can create them in its default output
directory when a user explicitly runs that compatibility command. The root
output directories are ignored so another run does not accidentally commit
generated artifacts.

The `utils/` batch and text-rewrite scripts were development utilities with
no supported URL command or tests. Several depended on ignored local input
lists or modified all local RTL files in place. They were removed rather than
carried into the installable orchestrator package. The local contract runner
was retained under the role-based name
`scripts/check_orchestrator_contracts.py`.

The 91 flat `config/` entries, 94 `rtl/` files, root legacy entrypoints and their
board assets remain in the checkout because the historical manual FPGA/Jenkins
commands do not have exact caller and output parity with `processorci add`.
Their usage was grouped in a compatibility guide, which was removed in the
later cleanup.
The historical `config_generator.py` is retained as a reference, but its
missing top-level runner imports prevent it from starting in this checkout;
this pre-existing limitation is documented rather than counted as a working
compatibility path. The generator and output assets were not used to qualify
the URL workflow.
The new package, submodules, focused tests and all pinned implementation
evidence remain in place. The pre-existing untracked
`config/regfile_interfaces/` directory was not touched.
