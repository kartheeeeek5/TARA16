#!/usr/bin/env python3
"""Disassemble a Logisim 'v2.0 raw' TARA-16 program image.
Usage: python3 tools/disasm.py programs/G12_prog1.hex
Branch/jump operands are printed as raw word displacements; the target is
(address of next instruction) + 2*displacement.
"""
import sys

NAMES = {0:"NOP",1:"HLT",2:"MOV",3:"LIL",4:"LIH",5:"LDW",6:"STW",7:"LDB",8:"STB",
 9:"ADD",10:"SUB",11:"ADDI",12:"MUL",13:"AND",14:"OR",15:"XOR",16:"NOT",17:"SHL",
 18:"SHR",19:"SLT",20:"BZ",21:"BN",22:"JMP",23:"CALL",24:"RET",25:"PUSH",26:"POP"}
F1={9,10,12,13,14,15,19}; F2={2,16}; F3={3,4,11,17,18}; F4={5,6,7,8}; F5={20,21}; F6={22,23}; F7={25,26}

def sx(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v

def dis(w):
    op=(w>>11)&31; rd=(w>>8)&7; ra=(w>>5)&7; rb=(w>>2)&7
    n=NAMES.get(op)
    if n is None: return f".word 0x{w:04X}"
    if op in F1: return f"{n} R{rd}, R{ra}, R{rb}"
    if op in F2: return f"{n} R{rd}, R{ra}"
    if op in F3:
        i=w&0xFF
        return f"{n} R{rd}, {sx(i,8) if op==11 else i}"
    if op in F4: return f"{n} R{rd}, {sx(w&31,5)}(R{ra})"
    if op in F5: return f"{n} R{rd}, {sx(w&0xFF,8)}"
    if op in F6: return f"{n} {sx(w&0x7FF,11)}"
    if op in F7: return f"{n} R{rd}"
    return n

def load(path):
    words=[]
    for line in open(path).read().splitlines()[1:]:
        words += [int(t,16) for t in line.split()]
    return words

if __name__=="__main__":
    for i,w in enumerate(load(sys.argv[1])):
        print(f"{2*i:04X}:  {w:04X}   {dis(w)}")
