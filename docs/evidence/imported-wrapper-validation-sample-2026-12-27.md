# Imported Wrapper validation sample, 2026-12-27

This is a bounded comparison of archived RV-Bench correction-5 validation labels
with current executable checks. It does not change the archived wrappers, their
labels, or the frozen qualification gates. The sample was selected because its
real-core source, wrapper bytes, and directed fixtures are pinned and locally
available; it is not a random sample of the 202 imported configs.

## Applicable workload inventory

The current Wrapper selection catalog has one `transaction-v1` adapter
workload for a checked Wishbone route and one common
`rv32i-load-store-completion-v1` processor workload. Source compilation is a
separate prerequisite. The five `synthetic_*` directed workload IDs use their
own synthetic bus-master HDL, so they are not programs that can be loaded onto
these four cores. A second-memory workload is inapplicable because all four
selected configs have `two_memory: false`.

| Config | Legacy catalog label | Selected real-core HDL acceptance | Wishbone transaction replay | RV32I load/store completion | Public imported-bundle suite |
| --- | --- | --- | --- | --- | --- |
| `leaf` | validated (signature test) | pass: GHDL analysis and elaboration | pass: masked write/read, held request, delayed ACK | pass: exact selected-core program and ACK oracle | unsupported before compilation |
| `potato` | unvalidated (no legacy validation record) | pass: GHDL analysis and elaboration | pass: masked write/read, held request, delayed ACK | pass: exact selected-core program and ACK oracle | unsupported before compilation |
| `Grande-Risco-5_complete` | validated | pass: Verilator lint | pass: full-word write/read, held request, delayed ACK | unsupported as a full verdict; ordered event prefix and completion observed | unsupported before compilation |
| `Grande-Risco-5_max` | validated (signature simulation) | pass: Verilator lint | pass: full-word write/read, held request, delayed ACK | unsupported as a full verdict; ordered event prefix and completion observed | unsupported before compilation |

The first current command was `python -m pytest -q -rs
tests/test_imported_real_core_wishbone.py` from the ProcessorCI repository. It
passed **4/4 cases in 27.58 s**. On a second run, each parameterized case was
invoked separately and passed: leaf 0.62 s, potato 0.55 s, Grande Risco
complete 13.90 s, and Grande Risco max 13.76 s. The test checks the exact
archived config and wrapper SHA-256 values and the selected real-core checkout
HEAD before HDL execution. Two cases have an exact directed program verdict;
the two Grande Risco cases have a bus replay pass and narrower program
evidence. Among these four, three have a legacy validated label and one has
an unvalidated label.
“Unvalidated” does not mean the legacy method observed a failure. This sample
contains **no failing original wrapper**.

The public path was separately attempted for each archived HDL bundle using
its neutral draft and exact selected checkout. All four returned `unsupported`
at `inspect-interface`, after `inspect-project` and before compilation, with
`port observer does not consume selected includes, distinct generated sources,
generators or these frontend options`. These are workflow support limits, not
RTL test failures. None has a current `fully_qualified` public receipt. The
passing direct replays do not become admitted `adapter/.../transaction-v1`
receipts just because they exercise comparable transactions.

### Shared frontend-input correction and public retry

Later on 2026-12-27, Wrapper was updated to pass a finite set of selected
GHDL and Verilator options to port observation and candidate compilation.
GHDL routes `--latches` only to synthesis; defaulted top generics use their
source defaults. Verilator accepts one selected `--language` version and pins
all files in selected include directories before observation, staging, and
compilation. A direct synthetic fixture reached candidate compilation with
GHDL options, and another reached it with Verilator language and an included
header. The public imported-bundle workflow was then rerun for all four:

| Config | Interface observation | Next public step | Final public verdict |
| --- | --- | --- | --- |
| `leaf` | pass with selected GHDL options and default generic | `detect-bus` cannot classify its noncanonical Wishbone names | unsupported |
| `potato` | unsupported at record-typed `test_context_out` | none | unsupported |
| `Grande-Risco-5_complete` | pass with selected Verilator language and pinned include files | `detect-bus` cannot classify its noncanonical Wishbone names | unsupported |
| `Grande-Risco-5_max` | pass with the same frontend inputs | same detector boundary | unsupported |

The later result supersedes the initial `inspect-interface` blocker above;
the initial attempts remain retained as the before-correction observation.
No public candidate compile or workload ran on the four archived bundles, so
the direct replay results in the first table remain diagnostic only. Potato's
record output is flattened by GHDL into two generated Verilog ports; treating
it as a scalar without a typed binding would be unsound. The detector and
record-port limits require separate source-backed changes before any of these
bundles can earn a public qualification receipt.

Focused post-change checks passed: 29 port, option, and workload-coverage
tests with 21 subtests; the separate Verilator language/header candidate
compile test passed, as did ProcessorCI's Wrapper adapter test. An earlier
broad workflow-test invocation had nine failures: one assertion encoded the
former unsupported-include boundary and was updated, while eight HDL cases
were stopped by their resource preflight as available memory fell below the
test threshold. That broad invocation was not used as a qualification result.

To test diagnostic sensitivity without changing an original wrapper, a private
copy of potato's VHDL wrapper in
`/tmp/processorci-potato-ack-mutation-20261227` tied the processor's Wishbone
ACK input low. The same checked delayed-ACK fixture compiled and elaborated,
then GHDL failed at 50 ns with `Wishbone request persisted after ACK`. The
unmodified potato case passed above. This is one synthetic fault control, not
another real-wrapper result or a general fault-detection rate.

Two additional attempts produced **no wrapper verdict** and are excluded from
the four-case denominator:

- The archived PicoRV32 wrapper through the current public neutral-config
  workflow stopped at `inspect-interface` with `Only unique Verilator warning
  waivers are supported.` No wrapper compilation or workload ran. This is a
  workflow option-handling boundary for that neutral draft.
- The optional CV32E40S/NEORV32 directed pair stopped at its CV32E40S input
  pin: the current RV-Bench CV32E40S wrapper hash differs from the test's
  frozen hash. It invoked no HDL tool. The pair's result cannot be counted.

The result demonstrates that the current checks can confirm two exact
load/store outcomes, observe narrower bus behavior on two more wrappers, and
reject one disconnected-ACK mutant. It does not establish that all legacy
validated wrappers work, that all unvalidated wrappers fail, or that these
workloads cover every transaction and reset profile. The routine validation
rule is stated in [the handoff guide](../guides/discover-wrapper-handoff.md).

### External-contract imported route

The imported route was subsequently changed to compile the supplied
`processorci_top` with the selected real core and execute the common RV32I
load/store program before any internal core-port inspection. The earlier
detector and record-port failures above remain historical observations of the
old route. All four fresh public attempts used only `inspect-project` and
`validate-imported`:

| Config | Frontend | Public result | Accepted external events |
| --- | --- | --- | ---: |
| `leaf` | GHDL | processor workload passed; adapter workload missing | 8 paired responses |
| `potato` | GHDL | processor workload passed; adapter workload missing | 10 paired responses |
| `Grande-Risco-5_complete` | Verilator | processor workload passed; adapter workload missing | 10 accepted events |
| `Grande-Risco-5_max` | Verilator | processor workload passed; adapter workload missing | 10 accepted events |

Each run checked the ordered read of value 5 at address 256, write of 5 at
260, and single completion write of 5 at 60. The VHDL route used a separate
paired ACK response trace; the SV route used accepted external bus events.
The public verdict is `behavior_only` with `processor_workload_only`, not
`qualified`: the supplied bundles have no admitted bus-profile metadata or
public adapter transaction receipt. These executions do not establish all
protocol, reset, mask, or dual-path behavior. The generated-wrapper route
still uses core-port detection and deterministic binding.

### Imported delayed-response protocol workload

The imported route now performs a second, separate run with a three-cycle
external Wishbone ACK delay. Its external monitor checks that requests retain
cycle, strobe, address, direction, select and write data until the response.
The SV monitor also reconciles each completed response edge with its accepted
transaction record. Both runs require the ordered load, store and single
completion write. A passing pair fills the four-item public suite and admits
only the exact external Wishbone single-port profile; byte masks, reset during
traffic and dual request paths remain outside this workload. The four-bundle
rerun used Wrapper `a6005129dfd0` and ProcessorCI `0718b51` with the exact
selected config, source revision and full archived bundle for each case. Each
public path used `inspect-project` and `validate-imported`, with no internal
core-port detector or generated binding step.

| Config | Baseline accepted events | Delayed accepted events | Checked stalled samples | Public result |
| --- | ---: | ---: | ---: | --- |
| `leaf` | 8 | 8 | 24 | `qualified`, both workloads pass |
| `potato` | 10 | 10 | 30 | `qualified`, both workloads pass |
| `Grande-Risco-5_complete` | 10 | 9 | 27 | `qualified`, both workloads pass |
| `Grande-Risco-5_max` | 10 | 9 | 27 | `qualified`, both workloads pass |

The VHDL runs checked stable external request fields and paired delayed ACKs.
The SV runs sampled 1,995 response-monitor edges per case, checked request stability,
and reconciled all nine delayed completions with accepted events. The distinct
baseline and delayed event counts for Grande Risco are permitted because the
workloads check the ordered load, store and single completion outcome, plus
the protocol properties of each delayed transaction; they do not demand an
identical instruction-fetch trace under changed memory timing. The receipt
summary and full step receipts are retained at
`/tmp/processorci-imported-protocol-2026-12-27/`; the summary SHA-256 is
`eef94db87f5ce438ba1a2b6d419ea13f0a8755632dbe5b7026c2eab1468326ba`.
The `validate-imported` receipt hashes, in table order, are
`94ca13bcf85e010dbd3529ab7b710946dccfcbd5ada58470ee21598e6f8473d2`,
`596108f850b6262cd94bfbe9766c758d6624cb2faadd0db97986891bb6662758`,
`50fe52b45948c63dd0fdac4bfbd808056326b3cee9689ed66df8463b47e1df71`,
and `2552e202318f818395e14a1460f43f92380fd36cd96b8f3f305cd059a7eb569a`.

This qualification is limited to the selected external Wishbone 32-bit
single-port profile and its two executable workloads. It does not assert
byte-mask, dual-port, reset-during-traffic or every internal adapter property.
The archived legacy labels were not used to decide the new verdicts.
