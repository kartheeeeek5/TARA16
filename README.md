# TARA-16 Processor in Logisim-Evolution

CS2300 (Foundations of Computer Systems Design) take-home lab, TH1 to TH6.
**Group G12**: CS25B022 and CS25B074.

A 16-bit, byte-addressed, multi-cycle processor implementing the TARA ISA,
built in Logisim-Evolution 4.1.0 with a microprogrammed control unit.

Course page: https://cse.iitm.ac.in/~ayon/courses/CS2300/lab/

## Highlights

- One shared 16-bit tri-state bus, eight registers R0 to R7 (R6 = link register, R7 = stack pointer, grows down).
- Microprogrammed control: 4-bit step counter plus a 2K x 20 control ROM addressed by `{Z, N, OPCODE[4:0], STEP[3:0]}`.
- Every instruction is 3 fetch states (T0 to T2) plus its own execute states.
- Memory: 32K x 16 RAM, address = `MAR[15:1]`, big-endian bytes.
- Implemented: NOP, HLT, MOV, LIL, LIH, LDW, STW, LDB, STB, ADD, SUB, ADDI, AND, OR, XOR, NOT, SHL, SHR, SLT, BZ, BN, JMP, CALL, RET, PUSH, POP.
- `MUL` (opcode 12) is not implemented and behaves as NOP.

Design decisions (seventh bus source `RF2_OUT`, format-driven register-index muxes,
PC with built-in `PC + 2*offset` adder, dedicated `R7 +/- 2` unit, halt latch, byte lanes
around the MDR) are explained in [`docs/TARA16_documentation.pdf`](docs/TARA16_documentation.pdf).

## Repository layout

```
circuit/TARA.circ                  Complete processor (open this in Logisim-Evolution)
docs/TARA16_documentation.pdf      Final report: datapath, ALU, control unit, every instruction state by state
microcode/generate_control_rom.py  Generates the control ROM image (pure Python 3, no packages)
microcode/control_rom.hex          Generated ROM image (already embedded in TARA.circ)
programs/G12_*.hex                 Sample programs, Logisim RAM images (`v2.0 raw`)
programs/G12_*.lst                 Disassembly listing of each program
tools/disasm.py                    Small disassembler for the .hex images
```

## Requirements

- [Logisim-Evolution 4.1.0](https://github.com/logisim-evolution/logisim-evolution/releases) (Java required)
- Python 3 (only to regenerate the ROM or disassemble programs)

## Running a program

1. Open `circuit/TARA.circ`. The top-level circuit is `tara_datapath`. Switch to simulation mode.
2. **Simulate > Reset Simulation** (Ctrl+R). This also brings the PC back to 0 and clears the RAM.
3. Right-click the RAM, **Load Image...**, and choose a file from `programs/`. RAM contents are not saved in the `.circ`, so repeat this after every reset.
4. Set `RESET = 1`, advance the clock two full cycles, then set `RESET = 0`.
5. Enable ticks (**Simulate > Ticks Enabled**, Ctrl+K) or step the clock by hand.
6. The program is done when the halt latch is 1 and the PC stops changing. Read results from the register boxes, the flags and **Edit Contents** on the RAM (the view shows word indices, so byte address `0100` appears as word `0080`).

Clock edges per instruction (including 3 fetch edges): NOP/MOV/LIL/LIH/ALU ops 4; JMP, RET 5;
LDW, STW, LDB 6; STB 7; BZ/BN not taken 5, taken 6; CALL 6; PUSH 7; POP 8.

## Sample programs and expected results

Final register values (registers not listed are `0000`):

| Program | Description | Expected result |
|---|---|---|
| `G12_prog1` | Register addition | R1=1234 R2=0321 R3=1555 |
| `G12_prog2` | Memory subtraction | R1=0100 R2=012C R3=0064 R4=012C R5=0064 R6=00C8; mem[0100]=012C, [0102]=0064, [0104]=00C8 |
| `G12_prog3` | Parity of 01B7 (odd) | R1=01B7 R2=0001 R3=00E3 R4=0001 R5=0001 |
| `G12_prog4` | 6 x 7 by repeated addition | R1=0006 R2=0000 R3=002A |
| `G12_prog5` | Sum of array {1234, 0BCD, 0005, FFFF} | R1=0108 R2=FFFF R3=0000 R4=1E05 R5=FFFF |
| `G12_prog6` | Signed maximum of the same array | R1=0108 R2=FFFF R3=0000 R4=1234 R5=FFFF R6=0000 |
| `G12_testA` | Byte load/store | R1=0100 R2=00A5 R3=00A5 R4=0034 R5=A534; mem[0100]=A534 |
| `G12_testB` | CALL and RET | R1=000A R6=0004 |
| `G12_testC` | PUSH and POP | R1=0000 R2=2211 R7=0200; mem[01FE]=2211 |

These match TARA Studio for the same programs.

## Writing your own program

Create a text file whose first line is `v2.0 raw`, followed by 16-bit hex words:

```
v2.0 raw
1934 2112 1A21 2203 4B28 0800
```

Programs start at address 0 and should end with `HLT`. Conventions:

- Branches and jumps (BZ, BN, JMP, CALL) are relative to the **next** instruction: `target = next_addr + 2*rel`.
- `BZ Rt` branches if Rt = 0, `BN Rt` if Rt < 0 (signed).
- `CALL` stores the return address in R6, `RET` jumps to R6.
- Load an even, writable address into R7 before `PUSH`/`POP`.
- Even byte address = high byte of a word. `LDB` zero-extends, `STB` changes only the addressed byte.
- Undefined opcodes (12, 27 to 31) act as NOP.

Disassemble an image:

```
python3 tools/disasm.py programs/G12_prog1.hex
```

## Regenerating the control ROM

Only needed if you change the microcode.

```
cd microcode
python3 generate_control_rom.py     # writes control_rom.hex
```

Then in Logisim open `tara_control`, right-click the ROM, **Load Image...**, pick `control_rom.hex`, and save.
Sanity check: address 000 = 49200, 001 = 48590, 002 = 4A040, 003 = 48001.

## Troubleshooting

- **Nothing changes on a tick**: ticks are disabled, or the ROM is empty. Reload `control_rom.hex`.
- **`Bus_out` shows UUUU**: normal in states where nothing drives the bus.
- **Machine will not restart after HLT**: Reset Simulation, reload the RAM image, pulse RESET.
- **Old values after reset**: Reset Simulation clears the RAM, so reload the program image.

## Authors

Group G12: CS25B022, CS25B074. Course CS2300, IIT Madras.
