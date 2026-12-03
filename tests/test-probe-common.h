/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * Shared probe-boot helper for the BIOS spec/test pairs.
 *
 * Each pair test boots a raw 2HD floppy image whose first sector is
 * a small hand-assembled IPL (assembly sources in probes/).  The
 * IPL runs its BIOS calls, stores the observed results in a block
 * at physical 0x70000, writes the done magic 0xD00D there last,
 * and halts.  The helper polls for the magic and hands the result
 * block to the test.
 *
 * The guest is run with the TCG accelerator (not the qtest
 * accelerator): the BIOS boot path waits on real device timing
 * (floppy spin-up, seek and recalibrate timeouts), and under the
 * qtest virtual clock those waits do not complete within any
 * practical number of clock steps.  The qtest protocol is used
 * only to read guest memory.
 *
 * To use: place this code in tests/qtest/pc98-machine-test.c before
 * the pair tests, then add each test file's body and its
 * qtest_add_func() line (given at the end of each test file).
 */
#define PC98_PROBE_RESULT_ADDR 0x70000

static void pc98_probe_run(const uint8_t *ipl, size_t ipl_len,
                           const char *machine,
                           uint8_t *result, size_t result_len)
{
    g_autoptr(GError) err = NULL;
    g_autofree char *image = NULL;
    QTestState *qts;
    const size_t image_size = 2 * 77 * 8 * 1024; /* 2HD: 77/2/8 x 1024 */
    uint8_t magic[2] = { 0, 0 };
    int fd, i;

    fd = g_file_open_tmp("qemu-pc98-probe-XXXXXX", &image, &err);
    g_assert_no_error(err);
    g_assert_cmpint(fd, >=, 0);
    g_assert_cmpint(ftruncate(fd, (off_t)image_size), ==, 0);
    g_assert_cmpint(write(fd, ipl, ipl_len), ==, (ssize_t)ipl_len);
    close(fd);

    qts = qtest_initf("-accel tcg -machine %s -nodefaults -display none "
                      "-drive if=floppy,unit=0,format=raw,file=%s",
                      machine, image);
    for (i = 0; i < 600; i++) {
        qtest_memread(qts, PC98_PROBE_RESULT_ADDR, magic, sizeof(magic));
        if (magic[0] == 0x0d && magic[1] == 0xd0) {
            break;
        }
        g_usleep(50 * 1000); /* 50 ms; up to ~30 s of wall time */
    }
    g_assert_cmphex(magic[0], ==, 0x0d);
    g_assert_cmphex(magic[1], ==, 0xd0);
    qtest_memread(qts, PC98_PROBE_RESULT_ADDR, result, result_len);
    qtest_quit(qts);
    g_assert_cmpint(g_remove(image), ==, 0);
}
