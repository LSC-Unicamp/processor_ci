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
package and preflight outcome with the run. A compatible RTL target uses the
Controller and Communication UART contract: stop and reset the core, write
the sparse program words, set the tohost address and timeout, execute, and read
back both status words. The selected generated wrapper connects the core to
that Controller. No workload-specific core RTL is required.

The first executable target is the reviewed PicoRV32 32-bit serial profile:
reset PC 0, unified 4096-byte Controller memory, aligned tohost, and at most
256 nonzero UART word writes. Its source, wrapper and Controller/Communication
pins must match the reviewed profile. Other wrappers and packages outside
those limits remain blocked pending a checked target profile; this does not
imply their RTL is incorrect. A preflight pass never counts as an RTL pass.
Existing commands without `--workload-package` keep their compatible Tests
selection.
