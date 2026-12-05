# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
import sys
import re
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

from genuine_diff import (BIOS_SIZE, ITF_SIZE, build_banks, compare_bytes,
                          TextRamOutputCapture, _reference_runtime,
                          _cmt_image, _tokenize_basic, extract_self_output,
                          find_reference_images)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                       / "tests" / "genuine_diff" / "corpus"))
from generate_matrix import (comparison_operator_cases,
                             logical_operator_cases, numeric_arithmetic_cases,
                             main as generate_matrix,
                             numeric_assignments, string_operator_cases)


class GenuineDiffTests(unittest.TestCase):
    def test_maps_96k_bios_and_separate_itf_to_reference_windows(self):
        bios = bytes(index & 0xFF for index in range(0x18000))
        itf = bytes([0xA5]) * 0x8000
        banks = build_banks(bios, itf)
        self.assertEqual(len(banks), 8)
        self.assertEqual(banks[4], itf)
        self.assertEqual(banks[5], bios[:0x8000])
        self.assertEqual(banks[6], bios[0x8000:0x10000])
        self.assertEqual(banks[7], bios[0x10000:])

    def test_captures_exact_text_ram_writes_between_markers(self):
        capture = TextRamOutputCapture()
        row0 = b"@@BEGIN@@"
        row1 = b"VALUE:  1 "
        row2 = b"@@END@@"
        for row, content in enumerate((row0, row1, row2)):
            for col, char in enumerate(content):
                capture.write(0xA0000 + (row * 80 + col) * 2,
                              2, char | 0x0700)
        self.assertTrue(capture.complete)
        self.assertEqual(capture.output, b"VALUE:  1 \n")

    def test_text_ram_capture_stops_after_runtime_error_line(self):
        capture = TextRamOutputCapture()
        rows = (b"@@BEGIN@@", b"VALUE:  1 ", b"?SN", b"Ok")
        for row, content in enumerate(rows):
            for col, char in enumerate(content):
                capture.write(0xA0000 + (row * 80 + col) * 2, 1, char)
        self.assertTrue(capture.runtime_error)
        self.assertEqual(capture.output, b"VALUE:  1 \n?SN\n")

    def test_text_ram_capture_reconstructs_unwritten_tab_fill(self):
        capture = TextRamOutputCapture()
        for col, char in enumerate(b"@@BEGIN@@"):
            capture.write(0xA0000 + col * 2, 1, char)
        capture.write(0xA0000 + 80 * 2, 1, ord("A"))
        capture.write(0xA0000 + (80 + 4) * 2, 1, ord("B"))
        for col, char in enumerate(b"@@END@@", start=160):
            capture.write(0xA0000 + col * 2, 1, char)
        self.assertEqual(capture.output, b"A   B\n")

    def test_keeps_visible_bytes_when_run_stops_before_end_marker(self):
        capture = TextRamOutputCapture()
        for col, char in enumerate(b"@@BEGIN@@"):
            capture.write(0xA0000 + col * 2, 1, char)
        for col, char in enumerate(b"VISIBLE", start=80):
            capture.write(0xA0000 + col * 2, 1, char)
        self.assertTrue(capture.started)
        self.assertFalse(capture.complete)
        self.assertEqual(capture.output, b"VISIBLE")

    def test_unicorn_text_ram_write_hook_feeds_the_capture(self):
        from unicorn.x86_const import UC_X86_REG_DS

        _bh, machine_class = _reference_runtime()
        machine = machine_class(build_banks(bytes(BIOS_SIZE),
                                            bytes(ITF_SIZE)))
        program = bytearray()
        for row, content in enumerate((b"@@BEGIN@@", b"VALUE:  1 ",
                                       b"@@END@@")):
            for col, char in enumerate(content):
                cell = row * 80 + col
                program.extend(b"\xC7\x06")
                program.extend((cell * 2).to_bytes(2, "little"))
                program.extend((char | 0x0700).to_bytes(2, "little"))
        program.append(0xF4)
        machine.uc.mem_write(0x1000, bytes(program))
        machine.uc.reg_write(UC_X86_REG_DS, 0xA000)
        machine.run(0x0100, 0, budget=1000)
        self.assertTrue(machine.text_output.complete)
        self.assertEqual(machine.text_output.output, b"VALUE:  1 \n")
        self.assertEqual(machine.port_in(0x60), 0x04)
        self.assertEqual(machine.input_port_counts[0x60], 1)
        self.assertEqual(machine.input_value_counts[(0x60, 0x04)], 1)

    def test_byte_comparison_reports_first_difference_without_gate_semantics(self):
        self.assertEqual(compare_bytes(b"same\n", b"same\n"), (True, None))
        self.assertEqual(compare_bytes(b"a\nb\n", b"a\nc\n"),
                         (False, 2))

    def test_self_output_extraction_removes_harness_markers_only(self):
        stdout = (b"@@BEGIN@@\nVALUE:  1 \nNEXT\n@@END@@\n")
        self.assertEqual(extract_self_output(stdout),
                         (b"VALUE:  1 \nNEXT\n", "complete"))

    def test_self_output_extraction_keeps_runtime_error_and_marks_status(self):
        stdout = b"@@BEGIN@@\nVALUE: 1 \n?SN\n"
        self.assertEqual(extract_self_output(stdout),
                         (b"VALUE: 1 \n?SN\n", "runtime-error"))

    def test_self_output_extraction_reports_missing_markers(self):
        stdout = b"runner failed before execution\n"
        self.assertEqual(extract_self_output(stdout),
                         (stdout, "missing-markers"))

    def test_missing_reference_rom_is_detected_without_error(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertIsNone(find_reference_images(directory))

    def test_reference_rom_sizes_are_checked(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "bios.rom").write_bytes(bytes(BIOS_SIZE - 1))
            (root / "itf.rom").write_bytes(bytes(ITF_SIZE))
            with self.assertRaisesRegex(ValueError, "98,304 bytes"):
                find_reference_images(root)

    def test_cmt_listing_has_reference_frame_and_tokenized_payload(self):
        source = "10 PRINT 42\n"
        expected = (b"\xD3" * 10 + b"TEST\0\0" + _tokenize_basic(source)
                    + b"\x1A\0\0\0\0")
        self.assertEqual(_cmt_image(source), expected)

    def test_assignment_matrix_uses_assignment_statements_for_every_type_pair(self):
        cases = numeric_assignments()
        pairs = {(target, source) for target, source, _literal in cases}
        self.assertEqual(pairs, {
            (target, source)
            for target in ("X%", "Y!", "Z#")
            for source in ("I%", "S!", "D#")
        })
        for target, _source, literal in cases:
            self.assertIn("=", literal)
            self.assertTrue(target in ("X%", "Y!", "Z#"))

    def test_string_operator_matrix_covers_supported_forms(self):
        cases = string_operator_cases()
        by_operator = {}
        for operator, form, _expression in cases:
            by_operator.setdefault(operator, set()).add(form)
        self.assertEqual(set(by_operator), {"+", "=", "<>", "<", "<=", ">", ">="})
        self.assertTrue(all(forms == {"VV", "LV", "VL", "LL"}
                            for forms in by_operator.values()))

    def test_numeric_arithmetic_matrix_covers_all_type_pairs_and_forms(self):
        cases = numeric_arithmetic_cases()
        by_operator = {}
        for operator, left_type, right_type, form, _expression in cases:
            by_operator.setdefault(operator, set()).add(
                (left_type, right_type, form))
        numeric_types = {"%", "!", "#"}
        all_forms = {"VV", "LV", "VL", "LL"}
        for operator in ("+", "-", "*", "/", "^"):
            self.assertEqual(by_operator[operator], {
                (left, right, form)
                for left in numeric_types for right in numeric_types
                for form in all_forms
            })
        for operator in ("\\", "MOD"):
            self.assertEqual(by_operator[operator], {
                ("%", "%", form) for form in all_forms
            })

    def test_comparison_and_logical_matrices_are_cross_product_complete(self):
        numeric_types = {"%", "!", "#"}
        forms = {"VV", "LV", "VL", "LL"}
        comparisons = comparison_operator_cases()
        for operator in ("=", "<>", "<", "<=", ">", ">="):
            self.assertEqual(
                {(left, right, form) for op, left, right, form, _expr
                 in comparisons if op == operator},
                {(left, right, form) for left in numeric_types
                 for right in numeric_types for form in forms},
            )
        logical = logical_operator_cases()
        for operator in ("AND", "OR", "XOR", "EQV", "IMP"):
            self.assertEqual(
                {(left, right, form) for op, left, right, form, _expr
                 in logical if op == operator},
                {(left, right, form) for left in numeric_types
                 for right in numeric_types for form in forms},
            )

    def test_generator_writes_every_matrix_case_to_a_listing(self):
        generate_matrix()
        labels = []
        for path in (Path(__file__).resolve().parent / "genuine_diff"
                     / "corpus").glob("matrix_*.bas"):
            labels.extend(re.findall(r'PRINT "([^"]+)"',
                                     path.read_text(encoding="ascii")))
        self.assertEqual(sum(label.startswith("AR-") for label in labels), 188)
        self.assertEqual(sum(label.startswith("BOUND-") for label in labels), 4)
        self.assertEqual(sum(label.startswith("CMP-") for label in labels), 216)
        self.assertEqual(sum(label.startswith("LOG-") for label in labels), 180)
        self.assertEqual(sum(label.startswith("STR-") for label in labels), 30)
        self.assertEqual(sum(label.startswith("ASSIGN-") for label in labels), 21)
        self.assertEqual(sum(label == "STR-JOIN" for label in labels), 1)
        self.assertEqual(sum(label == "STR-LITERAL" for label in labels), 1)
        self.assertEqual(sum(label.startswith("LIT-") for label in labels), 12)
if __name__ == "__main__":
    unittest.main()
