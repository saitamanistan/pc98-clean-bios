/*
 * GDCINIT.COM - PC-98 graphics initial-state recorder
 * (c) @saitamanistan
 *
 * Records the guest-visible display initial state into raw sectors
 * at the last track of the boot floppy (drive A:), bypassing the
 * filesystem (DOS INT 26h absolute write, INT 25h read-back verify).
 *
 * Records (one 1024-byte sector each, LBA 1224-1228 = C76/H1/S1-S5):
 *   #0 boot state (as early as AUTOEXEC.BAT can run)
 *   #1 after INT 18h AH=42h CH=00h  (200-line class 0)
 *   #2 after INT 18h AH=42h CH=40h  (200-line class 1)
 *   #3 after INT 18h AH=42h CH=C0h  (400-line)
 *   #4 after INT 18h AH=42h CH=E0h  (400-line, colour path)
 *
 * Record layout (offsets in the sector):
 *   0x000  8s  magic "GDCINIT1"
 *   0x008  u8  timing marker (record # above)
 *   0x009  u8  CH value used (0xFF for the boot record)
 *   0x00C  4 x u8  port A0h reads (graphics GDC status)
 *   0x010  4 x u8  port A2h reads (graphics GDC command port)
 *   0x014  4 x u8  port 60h reads (text GDC status)
 *   0x018  4 x u8  port 62h reads (text GDC command port)
 *   0x020  4 x u16 INT 18h AH=0Bh result AX,BX,CX,DX
 *   0x028  4 x u16 INT 18h AH=30h result AX,BX,CX,DX
 *   0x030  4 x u16 INT 18h AH=31h result AX,BX,CX,DX
 *   0x040  256 bytes  BIOS work area dump 0000:0500-05FF
 *   0x140  u8 x4  copies of WA[053Ch], WA[054Ch], WA[054Dh], WA[0597h]
 *   rest zero
 *
 * Note: the uPD7220 parameter registers (PITCH/ZOOM/SYNC/PRAM) are
 * write-only and cannot be read back from the guest. This program
 * records everything that IS readable from the guest side.
 */
#include <stdio.h>
#include <string.h>
#include <dos.h>
#include <conio.h>

int rec_write(unsigned lba, const void *buf);
int rec_read(unsigned lba, void *buf);

#define SEC_BASE 1224u   /* LBA of first record sector (C76/H1/S1) */

static unsigned char rec[1024];
static unsigned char vfy[1024];

/* Brief busy-wait so a just-issued INT 26h write has settled before
 * the INT 25h read-back verify (some FDC paths complete the write
 * phase lazily). Harmless on real hardware / NP21W. */
static void settle(void)
{
    volatile unsigned long i;
    for (i = 0; i < 2000000UL; i++)
        ;
}

static void putw(unsigned off, unsigned val)
{
    rec[off] = (unsigned char)(val & 0xFF);
    rec[off + 1] = (unsigned char)(val >> 8);
}

static void int18_call(unsigned ax_in, unsigned cx_in, unsigned short out[4])
{
    union REGS in, r;
    memset(&in, 0, sizeof(in));
    in.w.ax = ax_in;
    in.w.cx = cx_in;
    int86(0x18, &in, &r);
    out[0] = r.w.ax; out[1] = r.w.bx; out[2] = r.w.cx; out[3] = r.w.dx;
}

static void snapshot(unsigned char marker, unsigned char ch, unsigned lba)
{
    unsigned short o[4];
    unsigned char __far *wa = (unsigned char __far *)MK_FP(0x0000, 0x0500);
    int i, rc;

    memset(rec, 0, sizeof(rec));
    memcpy(rec, "GDCINIT1", 8);
    rec[8] = marker;
    rec[9] = ch;
    for (i = 0; i < 4; i++) rec[0x0C + i] = (unsigned char)inp(0xA0);
    for (i = 0; i < 4; i++) rec[0x10 + i] = (unsigned char)inp(0xA2);
    for (i = 0; i < 4; i++) rec[0x14 + i] = (unsigned char)inp(0x60);
    for (i = 0; i < 4; i++) rec[0x18 + i] = (unsigned char)inp(0x62);
    int18_call(0x0B00, 0, o);
    putw(0x20, o[0]); putw(0x22, o[1]); putw(0x24, o[2]); putw(0x26, o[3]);
    int18_call(0x3000, 0, o);
    putw(0x28, o[0]); putw(0x2A, o[1]); putw(0x2C, o[2]); putw(0x2E, o[3]);
    int18_call(0x3100, 0, o);
    putw(0x30, o[0]); putw(0x32, o[1]); putw(0x34, o[2]); putw(0x36, o[3]);
    for (i = 0; i < 256; i++) rec[0x40 + i] = wa[i];
    rec[0x140] = wa[0x3C];
    rec[0x141] = wa[0x4C];
    rec[0x142] = wa[0x4D];
    rec[0x143] = wa[0x97];

    rc = rec_write(lba, rec);
    if (rc != 0) {
        printf("REC %u CH=%02X LBA %u: WRITE ERROR\n", marker, ch, lba);
        return;
    }
    /* Read-back verify, with retries: some FDC paths complete the
     * write phase lazily, so an immediate read-back can still see
     * the pre-write contents. Accept the first matching read. */
    {
        int attempt, ok = 0;
        rc = 0;
        for (attempt = 0; attempt < 8 && !ok; attempt++) {
            settle();
            rc = rec_read(lba, vfy);
            if (rc != 0)
                break;
            ok = (memcmp(rec, vfy, 1024) == 0);
        }
        if (rc != 0) {
            printf("REC %u: READBACK ERROR\n", marker);
            return;
        }
        if (!ok) {
            printf("REC %u: VERIFY MISMATCH\n", marker);
            return;
        }
    }
    printf("REC %u CH=%02X LBA %u OK  A0=%02X A2=%02X T60=%02X T62=%02X"
           "  WA053C=%02X WA054C=%02X WA054D=%02X WA0597=%02X\n",
           marker, ch, lba, rec[0x0C], rec[0x10], rec[0x14], rec[0x18],
           rec[0x140], rec[0x141], rec[0x142], rec[0x143]);
}

int main(void)
{
    unsigned short o[4];
    printf("GDCINIT: graphics initial-state recorder\n");
    snapshot(0, 0xFF, SEC_BASE + 0);
    int18_call(0x4200, 0x0000, o); snapshot(1, 0x00, SEC_BASE + 1);
    int18_call(0x4200, 0x4000, o); snapshot(2, 0x40, SEC_BASE + 2);
    int18_call(0x4200, 0xC000, o); snapshot(3, 0xC0, SEC_BASE + 3);
    int18_call(0x4200, 0xE000, o); snapshot(4, 0xE0, SEC_BASE + 4);
    /* leave the graphics display stopped, as at boot */
    int18_call(0x4100, 0, o);
    printf("GDCINIT: DONE (records at C76/H1/S1-S5, LBA 1224-1228)\n");
    return 0;
}
