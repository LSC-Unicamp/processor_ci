# I1 PicoRV32 Controller and UART execution target

Date: 2026-12-23. This is one exact, opt-in target for the unchanged committed
`RV32I/basic/000-addi` package. It is not a general PicoRV32 executor or an
Inspector ISA verdict.

## Selected inputs

| Input | Revision or SHA-256 |
| --- | --- |
| PicoRV32 URL | `https://github.com/YosysHQ/picorv32` |
| PicoRV32 Git revision | `ef203c2b0a3fb793280f5114941416c425c5b461` |
| `picorv32.v` | `0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622` |
| Wrapper Git revision | `418d772d13147cdb8ac28eb300db12a8a8dfcbeb` |
| Fully qualified generated Wrapper | `ca6e1c13c2d981184f3708aaa09d7ccac533aec52c53c8b2621a212da86942b7` |
| Controller Git revision | `e9a53aa55e4d00678d40b27f58345426510bf967` |
| Communication Git revision | `ba3f163a9d1c30888f2fa508c44b3cf3b6b234fd` |
| Communication `core/serial.py` | `2fb6b98e4cdc8b4de4b6bc7961a329394a3eef44802df9d477f444a51b125156` |
| Controller nested UART Git revision | `5fd2db850a41b65aa34f3a31c663fc8704c7abd8` |
| Tests Git revision | `e03aa577e36dfb1b441f32a608553561eeff8e84` |
| Image `RV32I/basic/memory/000-addi.hex` | `1728bb265474fd75d29061ef71f8f22573b7f624e1200f9d44cbc7024200d463` |
| Reference | `9294ef4a2f92785dd933c51b99f2aabd0f8da54a2536349b46c708039eff4c9b` (`00000005`) |
| Basic source | `1bf78f16ca177b7b158b04778c8db205e8ae288d0cd88b7199a611abbd1d4436` |

The direct pilot used neutral Wrapper config SHA-256
`1f2103078db821976b51b1920b1222e2da6b37143d31e71061f2c48cc6cb63de`.
The public selector permits a different Discover-published config digest only
when it exactly matches the `fully_qualified` Wrapper handoff and the generated
candidate bytes above. The actual digest enters the ISA profile receipt.

The selected `picorv32_wb` source and generated instance both select
`COMPRESSED_ISA=0`, `ENABLE_PCPI=0`, `ENABLE_MUL=0`, `ENABLE_FAST_MUL=0`,
`ENABLE_DIV=0`, and reset PC zero. Thus `rv32i` is a finite, source-backed test
selection assumption. It does not assert that the whole ISA was proved.

Wrapper revision `f25f4c46b315caba33afc8d761f1b509ed696d22` subsequently
qualified the exact Discover-published config SHA-256
`557596f21da4f1fb7488a59e0564b138457ed2e415ade09cead8bcee7b8920ae`
with the same source, top, options and generated candidate. The original
Wrapper revision and config above remain the pins for the initial isolated
target run. The [public URL checkpoint](i1-url-target-checkpoint.md) records
the later end-to-end run and its separate receipt.

## Executable result

I ran the actual ProcessorCI Wrapper workflow against the exact source and
config. It returned `status=qualified`, `qualification=fully_qualified` and the
candidate digest above. The target then compiled the unchanged candidate and
Pico source with exact Controller and UART modules. The non-SIMULATION Wrapper
branch instantiated Controller; the harness drove its public `rx` pin and read
its public `tx` pin. It did not force private Controller signals or patch the
Wrapper. The UART command bytes followed Communication's `core/serial.py`
`_send_command` order; its `execute_until_stop` expects an eight-byte response.

The final API run used `verilator --binary --timing -j 1 -Wno-fatal --top-module
tb` with an isolated `--Mdir`, all selected source paths, and GNU Time. The
exact argument vector is in `/tmp/processorci-i1-pico-target/api-result.json`.
The compile passed in 8.89 seconds at 396,836 KiB peak RSS. The short run
passed at 4,420 KiB peak RSS; the isolated root occupied 1,525,071 bytes.
Preflight had over 12 GiB MemAvailable and 4 GiB free scratch.

The observed first fetch was address zero and instruction `00500593`. There
was one Wishbone write of `00000005` to byte address `0000003c`. UART returned
`6c 75 63 6b 00 00 00 45`: `luck` plus a stopped completion word with 34
Controller execution cycles, below the programmed 3000-cycle bound. A public
serial memory-read command for word address `00000f` returned
`00 00 00 05`, exactly the committed case reference. The final run log SHA-256
is `5ad1dac374c443a71a7a6dd9d30acf08e3dda8a2f8c2631b6f48f68f342a9df7`.
The testbench and header digests are
`744f71e94ac7d62f045d3bfd1e6001e0d532b022f4cef6e3caae255712b68841`
and `9ebc8035892e4d9653a6caf36876c27c4dd061e8d615cc0eb09666754717b61d`.

The earlier attempts remain in the same temporary root: the first used ten
clocks per UART bit rather than the module's eleven, the second receiver missed
the next byte start, and the third testbench incorrectly treated an early
`finish_execution` indication as a failure. These were harness mistakes. The
final oracle uses the serial completion and readback, not that early signal.
The separate final API call passed after these corrections.

## Integration boundary

`select_pico_rv32i_pilot` admits only the exact source and generated Wrapper
profile. `materialize_pico_basic_harness` prepares a checked target before
test preflight; `pico_basic_fact_claims` attributes ten target facts to the
source, generated candidate, Communication decoder and harness artifacts.
`run_pico_controller_basic` independently checks the selected package and
component pins, runs one isolated compile and execution, and retains exact
commands and output logs. A later URL run must still obtain a fully qualified
Wrapper handoff and select this case. Other revisions, cases, ISA profiles and
physical serial boards remain outside this finite target.
