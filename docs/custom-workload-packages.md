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

The serial executor has two checked 32-bit memory projections:

| Qualified Wrapper | Reset PC | Controller memory | ISA ceiling |
| --- | ---: | --- | --- |
| PicoRV32 integrated Wishbone | `0` | One 4096-byte unified bank | `rv32i` |
| VexRiscv direct dual Wishbone | `0x80000000` | 4096-byte instruction bank at `0x80000000` and 4096-byte data bank at `0` | `rv32im_zicsr` |

Both use the same UART command and completion sequence. Sparse LOAD segments
are projected onto the checked Controller bank addresses, including explicit
zero initialization for mapped data words. Each package needs an aligned
eight-byte tohost slot within one bank, a matching reset entry, a cycle limit
that fits the Controller command, and no more than 256 UART word writes. The
selected core, generated Wrapper, support RTL, Controller and Communication
bytes are checked against their qualified pins before execution. A VexRiscv
program can therefore use an instruction segment at its reset PC and a data
segment at the low tohost address; a PicoRV32 program uses one unified range.
Other profiles remain blocked until their source, memory projection and
transport are checked. A preflight pass never counts as an RTL pass. Existing
commands without `--workload-package` keep their compatible Tests selection.
