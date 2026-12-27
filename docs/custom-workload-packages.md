# Custom workload packages

Use `--workload-package FILE` with `add`, `run`, or `run-profile` to select one
user supplied sparse Tests package. The package is a JSON file with its program
bytes embedded as hexadecimal LOAD segments. ProcessorCI copies the file into
a content addressed state directory before fetching the core. The submitted
file may then change without changing the selected run; the snapshot and run
receipt retain its SHA-256 digest.

The supported manifest is Tests sparse package schema 1 with:

| Field | Required value |
| --- | --- |
| `schema_version` | `1` |
| `test_source` | `basic` or `advanced` |
| `test_id` | A unique, simple ID, up to 80 characters |
| `isa` | A RISC-V ISA string such as `rv32i`; it must fit the selected core ISA |
| `entry` | Address inside a loaded segment |
| `segments` | 1 to 32 nonoverlapping `{address, file_size, memory_size, hex}` records, at most 16 MiB mapped total |
| `oracle` | `{type: "selfcheck_tohost", address, pass_value: 1, failure_rule: "odd value greater than 1"}` |
| `completion` | `{type: "tohost_write", max_cycles}` with 1 to 10,000,000 cycles |

The oracle address must point to an eight byte mapped status word initialized
to zero. A passing program writes `1` there; odd values greater than one
indicate a self check failure. The package must contain its program and oracle
in the manifest, so an ELF path alone is insufficient.

ProcessorCI checks the exact package bytes, ISA fit, memory map, image loading,
reset PC, clocks, timeouts, and completion observer. It saves the selected
package and preflight outcome with the run. Current RTL executors accept only
their reviewed directed images; a custom package without a matching executor
is reported as blocked. Package validation or preflight never counts as an RTL
pass. Existing commands without `--workload-package` keep their full compatible
Tests selection.
