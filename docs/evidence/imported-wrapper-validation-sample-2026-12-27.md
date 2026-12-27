# Imported Wrapper validation sample, 2026-12-27

This is a bounded comparison of archived RV-Bench correction-5 validation labels
with current executable checks. It does not change the archived wrappers, their
labels, or the frozen qualification gates. The sample was selected because its
real-core source, wrapper bytes, and directed fixtures are pinned and locally
available; it is not a random sample of the 202 imported configs.

| Config | Legacy catalog label | Current checked result | Current scope |
| --- | --- | --- | --- |
| `leaf` | validated (signature test) | pass | Selected real-core compilation, delayed-ACK masked-write/read replay, and exact RV32I load/store program oracle |
| `potato` | unvalidated (no legacy validation record) | pass | Same three checks on its selected VHDL core and wrapper |
| `Grande-Risco-5_complete` | validated | pass | Selected real-core lint, full-word Wishbone write/read replay, ordered program bus-event prefix and one completion write; program runner remains signature-only |
| `Grande-Risco-5_max` | validated (signature simulation) | pass | Same bounded full-word checks as the complete variant |

The current command was `python -m pytest -q -rs
tests/test_imported_real_core_wishbone.py` from the ProcessorCI repository. It
passed **4/4 cases in 27.58 s**. The test checks the exact archived config and
wrapper SHA-256 values and the selected real-core checkout HEAD before HDL
execution. Two cases have an exact directed program verdict; the two Grande
Risco cases have a bus replay pass and narrower program evidence. Among these
four, three have a legacy validated label and one has an unvalidated label.
“Unvalidated” does not mean the legacy method observed a failure. This sample
contains **no failing original wrapper**.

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
workloads cover every transaction and reset profile.
