#!/usr/bin/env python3
"""
TARA TH6 - Control ROM Generator with Full Multi-State Microcode (G12).
Run:  python3 generate_control_rom.py
Out:  control_rom.hex   (Logisim "v3.0 hex words addressed", 2048 words x 20 bits)
"""

import sys

# ----------------------------------------------------------------------------
# 1. CONTROL WORD LAYOUT (LSB to MSB)
# ----------------------------------------------------------------------------
FIELDS = [
    ("STEP_RESET", 1),   # bit 0
    ("HALT", 1),         # bit 1
    ("STATUS_WE", 1),    # bit 2
    ("MEM_WRITE", 1),    # bit 3
    ("MEM_READ", 1),     # bit 4
    ("RF_WRITE", 1),     # bit 5
    ("IR_LOAD", 1),      # bit 6
    ("MDR_SRC", 1),      # bit 7: 0=BUS, 1=MEM
    ("MDR_LOAD", 1),     # bit 8
    ("MAR_LOAD", 1),     # bit 9
    ("PC_CTRL", 2),      # bits 11:10: 0=HOLD, 1=INC2, 2=LOAD_REG, 3=LOAD_IMM
    ("BUS_SOURCE", 3),   # bits 14:12: 0=NONE, 1=PC, 2=MDR, 3=IR, 4=IMM, 5=RF, 6=ALU, 7=RF2
    ("ALU_SELECT", 5),   # bits 19:15
]

OFFSET, WIDTH, pos = {}, {}, 0
for name, w in FIELDS:
    OFFSET[name], WIDTH[name] = pos, w
    pos += w
W = pos  # Total 20 bits
HEXDIGITS = (W + 3) // 4

# ----------------------------------------------------------------------------
# 2. SYMBOLIC VALUE MAPS
# ----------------------------------------------------------------------------
BUS = dict(NONE=0, PC=1, MDR=2, IR=3, IMM=4, RF=5, ALU=6, RF2=7)
PCC = dict(HOLD=0, INC2=1, LOAD_REG=2, LOAD_IMM=3)
MDRSRC = dict(BUS=0, MEM=1)
ALUOP = dict(
    NOP=0,
    ADD=9,
    SUB=10,
    ADDI=11,
    AND=13,
    OR=14,
    XOR=15,
    NOT=16,
    SHL=17,
    SHR=18,
    SLT=19,
)
SYM = {"BUS_SOURCE": BUS, "PC_CTRL": PCC, "MDR_SRC": MDRSRC, "ALU_SELECT": ALUOP}


def word(**kw):
    """Build a control word from symbolic fields."""
    vals = {n: 0 for n, _ in FIELDS}
    vals["BUS_SOURCE"] = BUS["NONE"]
    vals["ALU_SELECT"] = ALUOP["ADD"]
    for k, v in kw.items():
        if k not in vals:
            raise KeyError("Unknown field " + k)
        if isinstance(v, str):
            v = SYM[k][v]
        if v >= (1 << WIDTH[k]):
            raise ValueError("%s=%d exceeds bit width %d" % (k, v, WIDTH[k]))
        vals[k] = v
    w = 0
    for n, _ in FIELDS:
        w |= vals[n] << OFFSET[n]
    return w


def field(w, name):
    return (w >> OFFSET[name]) & ((1 << WIDTH[name]) - 1)


# ----------------------------------------------------------------------------
# 3. MICROCODE INSTRUCTION T-STATES
# ----------------------------------------------------------------------------
FETCH = [
    word(BUS_SOURCE="PC", MAR_LOAD=1),                          # T0: 0x49200 (MAR <- PC)
    word(MEM_READ=1, MDR_LOAD=1, MDR_SRC="MEM", PC_CTRL="INC2"),# T1: 0x48590 (MDR <- M[MAR]; PC <- PC + 2)
    word(BUS_SOURCE="MDR", IR_LOAD=1),                          # T2: 0x4a040 (IR <- MDR)
]

SAFE = word(STEP_RESET=1)  # NOP / Idle word (0x48001)

def alu_rr(op):
    """Generic R-type / Immediate ALU instruction (T3 completion)."""
    return [
        word(
            ALU_SELECT=op,
            BUS_SOURCE="ALU",
            RF_WRITE=1,
            STATUS_WE=1,
            STEP_RESET=1,
        )
    ]

# Opcode Mapping
OPCODES = dict(
    NOP=0, HLT=1, MOV=2, LIL=3, LIH=4, LDW=5, STW=6, LDB=7, STB=8,
    ADD=9, SUB=10, ADDI=11, AND=13, OR=14, XOR=15, NOT=16, SHL=17,
    SHR=18, SLT=19, BZ=20, BN=21, JMP=22, CALL=23, RET=24, PUSH=25, POP=26
)

PROGRAM = {
    "NOP":  [word(STEP_RESET=1)],                                 # 0x48001
    "HLT":  [word(HALT=1)],                                       # 0x48002
    "MOV":  [word(BUS_SOURCE="RF", RF_WRITE=1, STEP_RESET=1)],   # 0x4d021 (Rd <- QA = Rs)
    "LIL":  [word(BUS_SOURCE="IMM", RF_WRITE=1, STEP_RESET=1)],  # 0x4c021
    "LIH":  [word(BUS_SOURCE="IMM", RF_WRITE=1, STEP_RESET=1)],  # 0x4c021
    
    # --- Load Word (LDW Rdest, offset(Rbase)) ---
    "LDW": [
        word(ALU_SELECT="ADD", BUS_SOURCE="ALU", MAR_LOAD=1),      # T3: 0x4e200 (MAR <- Base + Off)
        word(MEM_READ=1, MDR_LOAD=1, MDR_SRC="MEM"),              # T4: 0x48190 (MDR <- M[MAR])
        word(BUS_SOURCE="MDR", RF_WRITE=1, STEP_RESET=1),          # T5: 0x4a021 (Rdest <- MDR)
    ],
    
    # --- Store Word (STW Rsrc, offset(Rbase)) ---
    "STW": [
        word(ALU_SELECT="ADD", BUS_SOURCE="ALU", MAR_LOAD=1),      # T3: 0x4e200 (MAR <- Base + Off)
        word(BUS_SOURCE="RF2", MDR_LOAD=1, MDR_SRC="BUS"),         # T4: 0x4f100 (MDR <- Rsrc)
        word(MEM_WRITE=1, STEP_RESET=1),                          # T5: 0x48009 (M[MAR] <- MDR)
    ],
    
    # --- Load Byte (LDB Rdest, offset(Rbase)) ---
    "LDB": [
        word(ALU_SELECT="ADD", BUS_SOURCE="ALU", MAR_LOAD=1),      # T3: 0x4e200
        word(MEM_READ=1, MDR_LOAD=1, MDR_SRC="MEM"),              # T4: 0x48190
        word(BUS_SOURCE="MDR", RF_WRITE=1, STEP_RESET=1),          # T5: 0x4a021
    ],
    
    # --- Store Byte (STB Rsrc, offset(Rbase)) ---
    "STB": [
        word(ALU_SELECT="ADD", BUS_SOURCE="ALU", MAR_LOAD=1),      # T3: 0x4e200
        word(MEM_READ=1, MDR_LOAD=1, MDR_SRC="MEM"),              # T4: 0x48190
        word(BUS_SOURCE="RF2", MDR_LOAD=1, MDR_SRC="BUS"),         # T5: 0x4f100
        word(MEM_WRITE=1, STEP_RESET=1),                          # T6: 0x48009
    ],
    
    # --- ALU Operations ---
    "ADD":  alu_rr("ADD"),   # 0x4e025
    "SUB":  alu_rr("SUB"),   # 0x56025
    "ADDI": alu_rr("ADDI"),  # 0x5e025
    "AND":  alu_rr("AND"),   # 0x6e025
    "OR":   alu_rr("OR"),    # 0x76025
    "XOR":  alu_rr("XOR"),   # 0x7e025
    "NOT":  alu_rr("NOT"),   # 0x86025
    "SHL":  alu_rr("SHL"),   # 0x8e025
    "SHR":  alu_rr("SHR"),   # 0x96025
    "SLT":  alu_rr("SLT"),   # 0x9e025
    
    # --- Control Flow & Stack ---
    # BZ / BN: T3 = test state (ALU computes Rt + 0, STATUS_WE latches Z and N).
    # T4 = decide state; its word depends on the latched flag, see BRANCH_TAKEN below.
    "BZ":   [word(STATUS_WE=1),                                    # T3: 0x48004
             word(STEP_RESET=1)],                                  # T4: 0x48001 (not taken)
    "BN":   [word(STATUS_WE=1),                                    # T3: 0x48004
             word(STEP_RESET=1)],                                  # T4: 0x48001 (not taken)
    "JMP":  [word(BUS_SOURCE="IMM", PC_CTRL="LOAD_IMM")],          # T3: 0x4cc00 (PC <- PC + 2*rel11)
    "CALL": [
        word(BUS_SOURCE="PC", RF_WRITE=1),                         # T3: 0x49020 (R6 <- PC, index forced to 6)
        word(BUS_SOURCE="IMM", PC_CTRL="LOAD_IMM"),                # T4: 0x4cc00 (PC <- PC + 2*rel11)
    ],
    "RET":  [word(BUS_SOURCE="RF2", PC_CTRL="LOAD_REG")],          # T3: 0x4f800 (PC <- R6, Rb forced to 6)

    "PUSH": [
        word(BUS_SOURCE="RF", RF_WRITE=1, MAR_LOAD=1),             # T3: 0x4d220 (R7 <- R7-2; MAR <- R7-2)
        word(BUS_SOURCE="RF2", MDR_LOAD=1, MDR_SRC="BUS"),         # T4: 0x4f100 (MDR <- Rs)
        word(BUS_SOURCE="MDR", MEM_WRITE=1),                       # T5: 0x4a008 (M[MAR] <- MDR)
    ],
    "POP": [
        word(BUS_SOURCE="RF2", MAR_LOAD=1),                        # T3: 0x4f200 (MAR <- R7, Rb forced to 7)
        word(MEM_READ=1, MDR_LOAD=1, MDR_SRC="MEM"),               # T4: 0x48190 (MDR <- M[MAR])
        word(BUS_SOURCE="MDR", RF_WRITE=1),                        # T5: 0x4a020 (Rd <- MDR)
        word(BUS_SOURCE="RF", RF_WRITE=1),                         # T6: 0x4d020 (R7 <- R7+2)
    ],
}

# ----------------------------------------------------------------------------
# 4. BUILD ROM TABLE (Z:10, N:9, OP:8..4, T:3..0 -> 2048 words)
# ----------------------------------------------------------------------------
def addr(z, n, op, t):
    return (z << 10) | (n << 9) | (op << 4) | t

rom = [SAFE] * 2048
by_op = {v: k for k, v in OPCODES.items()}

# Taken-branch word for the decide state (T4) of BZ / BN: PC <- PC + 2*sext(rel8).
TAKEN = word(BUS_SOURCE="IMM", PC_CTRL="LOAD_IMM")                 # 0x4cc00
BRANCH_T = 4
# Which latched flag makes each conditional branch taken.
BRANCH_COND = {"BZ": lambda z, n: z == 1, "BN": lambda z, n: n == 1}

# FIX 1: every opcode gets the SAME microprogram in all four (Z, N) blocks.
#        (Before, multi-state instructions only existed in the Z=0, N=0 block, so a
#         stale Z or N flag from an earlier ALU op made them stop after the fetch.)
# FIX 2: only the BZ/BN decide state depends on the flags: BZ on Z, BN on N.
for z in (0, 1):
    for n in (0, 1):
        for op in range(32):
            for t in range(16):
                if t < 3:
                    w = FETCH[t]
                elif op in by_op:
                    name = by_op[op]
                    prog = PROGRAM[name]
                    idx = t - 3
                    if name in BRANCH_COND and t == BRANCH_T:
                        w = TAKEN if BRANCH_COND[name](z, n) else SAFE
                    elif idx < len(prog):
                        w = prog[idx]
                    else:
                        w = word(HALT=1) if name == "HLT" else SAFE
                else:
                    w = SAFE          # MUL (12) and 27..31: safe step-reset word
                rom[addr(z, n, op, t)] = w

# ----------------------------------------------------------------------------
# 4b. SELF-CHECKS (TH5 requirements)
# ----------------------------------------------------------------------------
def check():
    for a, w in enumerate(rom):
        assert not (field(w, "MEM_READ") and field(w, "MEM_WRITE")), "MEM_READ+MEM_WRITE at %03x" % a
        if field(w, "RF_WRITE") or field(w, "MAR_LOAD") or field(w, "IR_LOAD") or \
           (field(w, "MDR_LOAD") and field(w, "MDR_SRC") == 0) or field(w, "PC_CTRL") in (2, 3):
            assert field(w, "BUS_SOURCE") != 0, "write with no bus source at %03x" % a
    for z in (0, 1):
        for n in (0, 1):
            for op in range(32):
                ws = [rom[addr(z, n, op, t)] for t in range(16)]
                assert any(field(w, "STEP_RESET") or field(w, "HALT") for w in ws), "op %d never ends" % op
                if op not in by_op:
                    assert all(w == SAFE for w in ws[3:]), "undefined op %d changes state" % op
                # same microprogram in every flag block, except the branch decide state
                base = [rom[addr(0, 0, op, t)] for t in range(16)]
                for t in range(16):
                    if by_op.get(op) in BRANCH_COND and t == BRANCH_T:
                        continue
                    assert ws[t] == base[t], "op %d T%d differs between flag blocks" % (op, t)
    for name in BRANCH_COND:  # BZ/BN words differ only in the condition
        op = OPCODES[name]
        for z in (0, 1):
            for n in (0, 1):
                exp = TAKEN if BRANCH_COND[name](z, n) else SAFE
                assert rom[addr(z, n, op, BRANCH_T)] == exp
check()

# ----------------------------------------------------------------------------
# 5. WRITE LOGISIM ROM HEX FILE
# ----------------------------------------------------------------------------
out = "control_rom.hex"
with open(out, "w") as f:
    f.write("v3.0 hex words addressed\n")
    for a in range(0, 2048, 8):
        words_str = " ".join("%0*x" % (HEXDIGITS, rom[a + i]) for i in range(8))
        f.write("%03x: %s\n" % (a, words_str))

print("Successfully generated %s (2048 words x %d-bit)." % (out, W))
