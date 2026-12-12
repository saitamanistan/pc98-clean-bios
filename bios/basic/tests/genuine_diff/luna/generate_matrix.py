#!/usr/bin/env python3
"""Generate deterministic BASIC listings for numeric and string operators."""
from pathlib import Path

HERE = Path(__file__).resolve().parent


def make_listing(setup, expressions):
    rows = ["5 CLS", '10 PRINT "@@BEGIN@@"']
    line = 20
    for statement in setup:
        rows.append(f"{line} {statement}")
        line += 10
    for label, expression in expressions:
        rows.append(f'{line} PRINT "{label}";{expression}')
        line += 10
    rows.extend([f'{line} PRINT "@@END@@"', f'{line + 10} END'])
    return "\n".join(rows) + "\n"


def emit(name, setup, expressions):
    # Keep each visible listing below one 25-row text screen so the end marker
    # remains capturable without scrolling.
    chunks = [expressions[i:i + 13] for i in range(0, len(expressions), 13)]
    for index, chunk in enumerate(chunks, 1):
        stem = f"matrix_{name}_{index:02d}"
        (HERE / f"{stem}.bas").write_text(
            make_listing(setup, chunk), encoding="ascii")


def numeric_assignments():
    """Return every numeric target/source type pair as a real LET form."""
    targets = ("X%", "Y!", "Z#")
    sources = ("I%", "S!", "D#")
    return [(target, source, f"{target}={source}")
            for target in targets for source in sources]


def string_operator_cases():
    forms = [
        ("VV", "A$", "B$"),
        ("LV", '"PC98"', "B$"),
        ("VL", "A$", '"BASIC"'),
        ("LL", '"PC98"', '"BASIC"'),
    ]
    cases = []
    for operator in ("+", "=", "<>", "<", "<=", ">", ">="):
        cases.extend((operator, form, f"{left}{operator}{right}")
                     for form, left, right in forms)
    return cases


def numeric_arithmetic_cases():
    types = [("I%", "1%"), ("S!", "1.25!"), ("D#", "1.25#")]
    cases = []
    for symbol in ("+", "-", "*", "/", "^", "\\", " MOD "):
        operator = "MOD" if symbol == " MOD " else symbol
        for left_name, left_literal in types:
            for right_name, right_literal in types:
                if symbol in ("\\", " MOD ") and (
                        left_name != "I%" or right_name != "I%"):
                    continue
                forms = [
                    (f"{left_name}{symbol}{right_name}", "VV"),
                    (f"{left_literal}{symbol}{right_name}", "LV"),
                    (f"{left_name}{symbol}{right_literal}", "VL"),
                    (f"{left_literal}{symbol}{right_literal}", "LL"),
                ]
                cases.extend((operator, left_name[-1], right_name[-1], form,
                              expression)
                             for expression, form in forms)
    return cases


def comparison_operator_cases():
    types = [
        ("I%", "J%", "1%", "2%"),
        ("S!", "T!", "1.25!", "2.5!"),
        ("D#", "E#", "1.25#", "2.5#"),
    ]
    cases = []
    for operator in ("=", "<>", "<", "<=", ">", ">="):
        for left_var, _left_other, left_literal, _left_literal_other in types:
            for _right_var, right_var, _right_literal, right_literal in types:
                forms = [
                    (f"{left_var}{operator}{right_var}", "VV"),
                    (f"{left_literal}{operator}{right_var}", "LV"),
                    (f"{left_var}{operator}{right_literal}", "VL"),
                    (f"{left_literal}{operator}{right_literal}", "LL"),
                ]
                cases.extend((operator, left_var[-1], right_var[-1], form,
                              expression)
                             for expression, form in forms)
    return cases


def logical_operator_cases():
    types = [
        ("I%", "J%", "3%", "1%"),
        ("S!", "T!", "3.0!", "1.0!"),
        ("D#", "E#", "3.0#", "1.0#"),
    ]
    cases = []
    for operator in ("AND", "OR", "XOR", "EQV", "IMP"):
        for left_var, _left_other, left_literal, _left_other_literal in types:
            for _right_var, right_var, _right_literal, right_literal in types:
                forms = [
                    (f"{left_var} {operator} {right_var}", "VV"),
                    (f"{left_literal} {operator} {right_var}", "LV"),
                    (f"{left_var} {operator} {right_literal}", "VL"),
                    (f"{left_literal} {operator} {right_literal}", "LL"),
                ]
                cases.extend((operator, left_var[-1], right_var[-1], form,
                              expression)
                             for expression, form in forms)
    return cases


def emit_assignment_cases(setup, cases):
    # Assign and then print the destination. Each expression case is two
    # BASIC lines; generated output itself remains under the screen markers.
    for index, start in enumerate(range(0, len(cases), 10), 1):
        rows = ["5 CLS", '10 PRINT "@@BEGIN@@"']
        line = 20
        for statement in setup:
            rows.append(f"{line} {statement}")
            line += 10
        for target, statement, label in cases[start:start + 10]:
            rows.append(f"{line} {statement}")
            line += 10
            rows.append(f'{line} PRINT "{label}";{target}')
            line += 10
        rows.extend([f'{line} PRINT "@@END@@"', f"{line + 10} END"])
        (HERE / f"matrix_assignment_{index:02d}.bas").write_text(
            "\n".join(rows) + "\n", encoding="ascii")


def main():
    # Matrix listings are derived artifacts; remove obsolete batches so a
    # later reduction of the matrix cannot silently leave stale corpus cases.
    for generated in HERE.glob("matrix_*.bas"):
        generated.unlink()

    setup = [f"{name}={value}" for name, value in
             [("I%", "7"), ("J%", "2"), ("S!", "7.25"),
              ("T!", "2.5"), ("D#", "7.25"), ("E#", "2.5"),
              ("A$", '"PC98"'), ("B$", '"BASIC"')]]
    arithmetic = [
        (f"AR-{operator}-{left_type}{right_type}-{form}", expression)
        for operator, left_type, right_type, form, expression
        in numeric_arithmetic_cases()]
    arithmetic += [("BOUND-ZERO", "0+0"), ("BOUND-ONE", "1!-1#"),
                   ("BOUND-SINGLE", "16777217!"),
                   ("BOUND-DOUBLE", "9007199254740993#")]

    comparisons = [
        (f"CMP-{operator}-{left_type}{right_type}-{form}", expression)
        for operator, left_type, right_type, form, expression
        in comparison_operator_cases()]
    comparisons.extend(
        (f"LOG-{operator}-{left_type}{right_type}-{form}", expression)
        for operator, left_type, right_type, form, expression
        in logical_operator_cases())
    literal_forms = [
        ("LIT-DECIMAL", "10"), ("LIT-REAL", "10.0"),
        ("LIT-LEADING-DOT", ".5"), ("LIT-TRAILING-DOT", "1."),
        ("LIT-SCI-E", "1.25E+2"), ("LIT-SCI-D", "1.25D+2"),
        ("LIT-HEX", "&H10"), ("LIT-OCTAL-SHORT", "&10"),
        ("LIT-OCTAL-O", "&O10"), ("LIT-PERCENT", "10%"),
        ("LIT-SINGLE", "10!"), ("LIT-DOUBLE", "10#"),
    ]
    emit("arithmetic", setup, arithmetic)
    emit("comparison_logic", setup, comparisons)
    op_names = {"+": "PLUS", "=": "EQ", "<>": "NE", "<": "LT",
                "<=": "LE", ">": "GT", ">=": "GE"}
    string_expressions = [
        (f"STR-{op_names[operator]}-{form}", expression)
        for operator, form, expression in string_operator_cases()]
    emit("string_operators", setup, string_expressions)
    assignment_cases = [
        (target, statement, f"ASSIGN-{target}-{source}")
        for target, source, statement in numeric_assignments()
    ]
    assignment_cases += [
        ("I%", "I%=32767", "ASSIGN-INT-MAX"),
        ("I%", "I%=-32768", "ASSIGN-INT-MIN"),
        ("S!", "S!=16777217", "ASSIGN-SINGLE-ROUND"),
        ("D#", "D#=9007199254740993", "ASSIGN-DOUBLE-ROUND"),
        ("S!", "S!=1.70141E+38", "ASSIGN-SINGLE-MAX"),
        ("S!", "S!=-1.70141E+38", "ASSIGN-SINGLE-MIN"),
        ("D#", "D#=1.701411834604692D+38", "ASSIGN-DOUBLE-MAX"),
        ("D#", "D#=-1.701411834604692D+38", "ASSIGN-DOUBLE-MIN"),
        ("I%", "I%=32766.6", "ASSIGN-INT-ROUND"),
        ("D#", "D#=I%+S!", "ASSIGN-UP"),
        ("S!", "S!=D#", "ASSIGN-DOWN"),
        ("B$", 'B$="PC98"', "ASSIGN-STRING"),
        ("B$", 'B$=A$+" BASIC"', "STR-JOIN"),
        ("B$", 'B$="A"', "STR-LITERAL"),
    ]
    emit_assignment_cases(setup, assignment_cases)
    emit("literal_forms", [], literal_forms)


if __name__ == "__main__":
    main()
