/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * Pair test for spec-18-17.md and spec-18-18.md: the INT 18h
 * buzzer pair.  AH=17h starts the buzzer, AH=18h stops it; both
 * drive the system-PPI port C bit 3 (the active-low buzzer gate),
 * readable at port 35h.
 *
 * Written from the spec: on the free BIOS at 1ef291a74a both
 * functions are missing (the INT 18h dispatch falls through), so
 * this test is expected to FAIL there.
 *
 * Probe: probes/probe-18-17-18.S.  Requires test-probe-common.h.
 * Registration:
 *   qtest_add_func("/pc98/bios/int18-buzzer",
 *                  test_pc98_bios_int18_buzzer);
 */
static const uint8_t pc98_probe_int18_buzzer_ipl[] = {
    0xfa, 0x31, 0xc0, 0x8e, 0xd8, 0x8e, 0xd0, 0xbc, 0x00, 0x7c, 0xfb, 0xb8,
    0x00, 0x70, 0x8e, 0xc0, 0xb0, 0x07, 0xe6, 0x37, 0xe4, 0x35, 0x26, 0xa2,
    0x10, 0x00, 0xb4, 0x17, 0xb0, 0x00, 0xcd, 0x18, 0x26, 0xa2, 0x13, 0x00,
    0x26, 0x88, 0x26, 0x14, 0x00, 0xe4, 0x35, 0x26, 0xa2, 0x11, 0x00, 0xb0,
    0x06, 0xe6, 0x37, 0xb4, 0x18, 0xcd, 0x18, 0xe4, 0x35, 0x26, 0xa2, 0x12,
    0x00, 0x26, 0xc7, 0x06, 0x00, 0x00, 0x0d, 0xd0, 0xfa, 0xf4, 0xeb, 0xfd,
};

static void test_pc98_bios_int18_buzzer(void)
{
    uint8_t result[0x20] = { 0 };

    pc98_probe_run(pc98_probe_int18_buzzer_ipl,
                   sizeof(pc98_probe_int18_buzzer_ipl),
                   "pc9821", result, sizeof(result));

    /* Probe self-check: the forced-off state reads back with the
     * gate bit set (port C bit 3 = 1 while the buzzer is off). */
    g_assert_cmphex(result[0x10] & 0x08, ==, 0x08);
    /* AH=17h (start) clears port C bit 3: the gate opens. */
    g_assert_cmphex(result[0x11] & 0x08, ==, 0x00);
    /* AH=18h (stop) sets port C bit 3 again: the gate closes. */
    g_assert_cmphex(result[0x12] & 0x08, ==, 0x08);
    /* Neither call has register outputs: AX is preserved. */
    g_assert_cmphex(result[0x13], ==, 0x00);
    g_assert_cmphex(result[0x14], ==, 0x17);
}
