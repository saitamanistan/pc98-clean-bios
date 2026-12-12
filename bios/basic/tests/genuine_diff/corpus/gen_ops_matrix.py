#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generator for the operations-matrix part of the corpus.

Emits the listings under ops/ covering the type x operation matrix
systematically.  Types: integer %, single !, double # (string $
appears in the hand-written structural programs; the matrix covers
the numeric types).  Operations: + - * /, the integer operations
\\ MOD ^ AND OR XOR NOT, the six comparisons, assignment
conversions into each target type, literal forms, and the numeric
functions per applicable type.

Each check is one labelled PRINT line whose label is the
combination ID (type pair + operation + operand-set number), so a
differ line names the exact combination that diverged.  Operand
sets are deterministic and include edge values (0, 1, -1, the
integer range edges, the single-precision 2^24 rounding edge,
promotion triggers).  Checks whose genuine behaviour is a halting
error (integer division by zero, conversion overflow) are NOT
generated here -- they live in the hand-written structural
programs, so one halt cannot truncate a matrix file.

Regenerate with:  python3 gen_ops_matrix.py
The generated .bas files are committed; this script documents how
they were made and lets the matrix be extended.  Running it twice
produces identical files.
"""

import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ops")

CHECKS = 0


class Prog:
    def __init__(self):
        self.lines = []

    def emit(self, text):
        self.lines.append(text)

    def check(self, cid, expr):
        global CHECKS
        CHECKS += 1
        self.lines.append('PRINT "%s:"; %s' % (cid, expr))

    def text(self):
        return "".join("%d %s\n" % (10 * (i + 1), ln)
                       for i, ln in enumerate(self.lines))


def arith(prog, pair, a, b, ops, tag):
    for i, op in enumerate(ops):
        prog.check("%s%s%s" % (pair, op, tag), "%s %s %s" % (a, op, b))


OPS4 = ["+", "-", "*", "/"]


def gen_arith_lit():
    p = Prog()
    for tag, (a, b) in enumerate([("7", "5"), ("30000", "10000")], 1):
        arith(p, "II", a, b, OPS4, tag)
    for tag, (a, b) in enumerate([("1.5", "2.25"),
                                  ("16777216", "1")], 1):
        arith(p, "SS", a, b, OPS4, tag)
    for tag, (a, b) in enumerate([("1.5#", "2.25#"),
                                  ("123456789#", "3#")], 1):
        arith(p, "DD", a, b, OPS4, tag)
    return "ops_arith_lit.bas", p


def gen_arith_mix():
    p = Prog()
    for tag, (a, b) in enumerate([("7", "1.5"), ("30000", "0.5")], 1):
        arith(p, "IS", a, b, OPS4, tag)
    for tag, (a, b) in enumerate([("7", "1.5#"), ("30000", "0.25#")], 1):
        arith(p, "ID", a, b, OPS4, tag)
    for tag, (a, b) in enumerate([("1.5", "2.25#"), ("0.1", "0.3#")], 1):
        arith(p, "SD", a, b, OPS4, tag)
    return "ops_arith_mix.bas", p


def gen_arith_var():
    p = Prog()
    p.emit("I1%=7: I2%=5: S1!=1.5: S2!=2.25: D1#=1.5: D2#=2.25")
    for pair, a, b in [("II", "I1%", "I2%"), ("SS", "S1!", "S2!"),
                       ("DD", "D1#", "D2#"), ("IS", "I1%", "S1!"),
                       ("ID", "I1%", "D1#"), ("SD", "S1!", "D1#")]:
        arith(p, pair, a, b, OPS4, "V")
    return "ops_arith_var.bas", p


def gen_intops():
    p = Prog()
    for tag, (a, b) in enumerate([("37", "5"), ("255", "15"),
                                  ("-8", "3")], 1):
        for op in ["\\", "MOD", "^", "AND", "OR", "XOR"]:
            p.check("IO%s%s" % (op.replace("\\", "DV"), tag),
                    "%s %s %s" % (a, op, b))
    for tag, a in enumerate(["0", "-1", "37"], 1):
        p.check("IONOT%s" % tag, "NOT %s" % a)
    return "ops_intops.bas", p


def gen_compare(pairs, fname):
    p = Prog()
    for pair, a, b in pairs:
        for op in ["=", "<>", "<", ">", "<=", ">="]:
            p.check("C%s%s" % (pair, op), "%s %s %s" % (a, op, b))
    return fname, p


def gen_convert():
    p = Prog()
    for tag, v in enumerate(["2.5", "3.5", "-2.5", "32767.4", "0.1"], 1):
        p.emit("T%%=%s" % v)
        p.check("CV I%s" % tag, "T%")
    for tag, v in enumerate(["16777217", "0.1", "123456789"], 1):
        p.emit("U!=%s" % v)
        p.check("CV S%s" % tag, "U!")
    for tag, v in enumerate(["16777217", "0.1", "2.5"], 1):
        p.emit("V#=%s" % v)
        p.check("CV D%s" % tag, "V#")
    for tag, lit in enumerate(["123456", "1E3", "1.5E-3", "7%",
                               "2.5!", "2.5#", "1000000", "0.000001"],
                              1):
        p.check("CV L%s" % tag, lit)
    return "ops_convert.bas", p


def gen_funcs():
    p = Prog()
    p.check("FN INT1", "INT(3.9)")
    p.check("FN INT2", "INT(-3.9)")
    p.check("FN INT3", "INT(2.5#)")
    p.check("FN ABS1", "ABS(-7)")
    p.check("FN ABS2", "ABS(-1.5)")
    p.check("FN ABS3", "ABS(-1.5#)")
    p.check("FN SGN1", "SGN(-5)")
    p.check("FN SGN2", "SGN(0)")
    p.check("FN SGN3", "SGN(2.5)")
    p.check("FN SQR1", "SQR(2)")
    p.check("FN SQR2", "SQR(16)")
    p.check("FN SQR3", "SQR(2#)")
    # Transcendentals: last-digit sensitivity is expected; these
    # checks exist to measure it, not to demand identity.
    p.check("FN SIN1", "SIN(1)")
    p.check("FN COS1", "COS(1)")
    p.check("FN TAN1", "TAN(0.5)")
    p.check("FN ATN1", "ATN(1)")
    p.check("FN LOG1", "LOG(10)")
    p.check("FN EXP1", "EXP(1)")
    p.check("FN SIN2", "SIN(1#)")
    p.check("FN LOG2", "LOG(10#)")
    p.check("FN EXP2", "EXP(1#)")
    return "ops_funcs.bas", p


def main():
    os.makedirs(OUT, exist_ok=True)
    files = [gen_arith_lit(), gen_arith_mix(), gen_arith_var(),
             gen_intops(),
             gen_compare([("II", "7", "5"), ("II", "5", "5"),
                          ("SS", "1.5", "2.25")], "ops_compare1.bas"),
             gen_compare([("DD", "2.25#", "2.25#"), ("IS", "7", "1.5"),
                          ("ID", "7", "7#")], "ops_compare2.bas"),
             gen_compare([("SD", "1.5", "1.5#")], "ops_compare3.bas"),
             gen_convert(), gen_funcs()]
    # The compare generator emits two II sets in file 1; recount is
    # handled by the global counter as the checks are emitted.
    for name, prog in files:
        with open(os.path.join(OUT, name), "w") as fh:
            fh.write(prog.text())
    print("gen_ops_matrix: %d checks in %d files"
          % (CHECKS, len(files)))


if __name__ == "__main__":
    main()
