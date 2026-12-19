/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * ide.c -- the IDE fixed-disk class service of the
 * separate option ROM (spec/bios/spec-1b-ide.md; the
 * ROM's own contracts are spec/option-rom/
 * spec-ide-rom.md).  The image is linked flat at
 * D800:0000 and executes from that segment; like the
 * BIOS image it keeps no mutable state of its own --
 * the published geometry cache lives in the work area,
 * and every transfer re-probes the device, so a call's
 * result never depends on an earlier one.
 *
 * Entry is ide_entry (ide_entry.S), which mirrors the
 * BIOS's class entries: SS:BP addresses the caller's
 * saved-register frame, registers still hold the
 * caller's values, and results go back through the
 * frame.  The class serves INT 1Bh classes 0 (LBA form)
 * and 8 (CHS form) for primary-master unit 0 through
 * bounded ATA PIO, including FORMAT (nibble Dh) in the
 * SASI-derived LBA form of the companion sheet.  When the
 * host provides the bus-master DMA engine (probed per
 * call), READ/WRITE run as one ATA DMA command instead;
 * the moved bytes and the results are identical.
 */

#include <stdint.h>
#include "bios.h"

/* ---- work-area cells (spec/option-rom/spec-ide-rom.md) ---- */
#define WA_IDE_GEOM_C  0x05F0  /* word: cached cylinders */
#define WA_IDE_GEOM_H  0x05F2  /* word: cached heads */
#define WA_IDE_GEOM_S  0x05F4  /* word: cached sectors/track */
#define WA_CLASS0_SEG  0x04B0  /* class 0 cell of the
                                * registration table: this
                                * ROM owns the fixed-disk
                                * classes while it holds
                                * its own segment, D800h */
#define IDE_ROM_SEG    0xD800

#define IDE_CHANNEL_SELECT 0x0432
#define IDE_DATA            0x0640
#define IDE_DEVICE          0x064C
#define IDE_STATUS          0x064E
#define IDE_COMMAND         0x064E

#define IDE_CMD_IDENTIFY    0xEC
#define IDE_CMD_READ        0x20
#define IDE_CMD_WRITE       0x30
#define IDE_CMD_VERIFY      0x40
#define IDE_CMD_READ_DMA    0xC8
#define IDE_CMD_WRITE_DMA   0xCA

/* Bus-master DMA engine (later-period style, BMDMA register layout):
 * command at 750h, status at 752h, PRDT address byte lanes at
 * 754h-757h, primary channel.  Present only on hosts that implement
 * it; ide_dma_present() probes by sentinel readback and every other
 * host keeps the PIO path below. */
#define BMDMA_CMD           0x0750
#define BMDMA_STATUS        0x0752
#define BMDMA_ADDR          0x0754
#define BMDMA_CMD_START     0x01
#define BMDMA_CMD_READ      0x08    /* direction: device -> memory */
#define BMDMA_ST_INT        0x04

/* PRD table scratch at phys A1800h: clear of the shared BIOS stack
 * (A1C00h-A1FFFh), the FD bounce buffer (A1000h) and the FD guard
 * block (A1400h-A173Fh).  8 entries of 8 bytes; a maximal transfer
 * (127 sectors) needs at most 2. */
#define IDE_PRD_SEG         0xA180
#define IDE_PRD_PHYS        0xA1800UL
#define IDE_PRD_MAX         8
#define IDE_STATUS_BSY      0x80
#define IDE_STATUS_DRQ      0x08
#define IDE_STATUS_ERR      0x01

/* All hardware waits terminate, even if the controller or
 * attached device never completes a command. */
#define IDE_SPIN 0xFFFFu

static int ide_identify(uint8_t unit, uint16_t *cylinders, uint16_t *heads,
                        uint16_t *sectors)
{
    uint16_t i;
    uint8_t status = 0;

    /* The 432h bank selector chooses the primary channel (bank 0).
     * Select master (unit 0) or slave (unit 1) before checking the
     * task-file status. */
    outb(IDE_CHANNEL_SELECT, 0x00);
    outb(IDE_DEVICE, (uint8_t)(0xA0 | ((unit & 1u) << 4)));

    status = inb(IDE_STATUS);
    if (status == 0x00 || status == 0xFF)
        return 0;
    if (status & IDE_STATUS_BSY) {
        for (i = 0; i < IDE_SPIN; i++) {
            status = inb(IDE_STATUS);
            if (status == 0x00 || status == 0xFF)
                return 0;
            if (!(status & IDE_STATUS_BSY))
                break;
        }
        if (status & IDE_STATUS_BSY)
            return 0;
    }

    outb(IDE_COMMAND, IDE_CMD_IDENTIFY);
    for (i = 0; i < IDE_SPIN; i++) {
        status = inb(IDE_STATUS);
        if (status == 0x00 || status == 0xFF)
            return 0;
        if (!(status & IDE_STATUS_BSY))
            break;
    }
    if ((status & IDE_STATUS_BSY) || (status & IDE_STATUS_ERR) ||
        !(status & IDE_STATUS_DRQ))
        return 0;

    /* IDENTIFY DEVICE returns a fixed 256-word block through the
     * 16-bit data port. Consume it fully; no response bytes are
     * copied into writable BIOS state. */
    for (i = 0; i < 256; i++) {
        uint16_t word = inw(IDE_DATA);
        if (i == 1 && cylinders)
            *cylinders = word;
        else if (i == 3 && heads)
            *heads = word;
        else if (i == 6 && sectors)
            *sectors = word;
    }

    for (i = 0; i < IDE_SPIN; i++) {
        status = inb(IDE_STATUS);
        if (status == 0x00 || status == 0xFF)
            return 0;
        if (!(status & (IDE_STATUS_BSY | IDE_STATUS_DRQ)))
            return 1;
    }
    return 0;
}

/* Publication (ROM sheet, Initialise): the geometry cache
 * is refreshed from every probe, zeros when no disk
 * answers.  The DISK_EQUIP unit-0 bit (bit 8 of the word)
 * is published only while this ROM owns classes 0/8: it
 * clears exactly its own bit first, then sets it when the
 * probe found the disk -- a read-modify-write that
 * touches no other bit, so a co-resident provider's
 * publication is never erased. */
static void ide_publish(uint8_t unit, int found, uint16_t cylinders,
                        uint16_t heads, uint16_t sectors)
{
    /* Unit 0 keeps the 05F0h project cache; unit 1 uses the free
     * work-area cells 05E6h/05E8h/05EAh (memory-map.md). */
    uint16_t c = unit ? 0x05E6 : WA_IDE_GEOM_C;
    uint16_t h = unit ? 0x05E8 : WA_IDE_GEOM_H;
    uint16_t s = unit ? 0x05EA : WA_IDE_GEOM_S;
    uint16_t bit = (uint16_t)(0x0100u << (unit & 1u));
    wa_wr16(c, found ? cylinders : 0);
    wa_wr16(h, found ? heads : 0);
    wa_wr16(s, found ? sectors : 0);
    if (wa_rd16(WA_CLASS0_SEG) == IDE_ROM_SEG) {
        uint16_t equip = wa_rd16(WA_DISK_EQUIP);
        equip &= (uint16_t)~bit;
        if (found)
            equip |= bit;
        wa_wr16(WA_DISK_EQUIP, equip);
    }
}

static void ide_publish_units(void)
{
    uint8_t unit;
    for (unit = 0; unit < 2; unit++) {
        uint16_t cylinders = 0, heads = 0, sectors = 0;
        int found = ide_identify(unit, &cylinders, &heads, &sectors);
        ide_publish(unit, found, cylinders, heads, sectors);
    }
}

/* The initialise entry body (+0Fh): probe both primary-channel
 * units and publish the results. */
void ide_initialise_body(void)
{
    ide_publish_units();
}

static void ide_result(struct saved_regs __far *r, uint8_t status)
{
    r->ax = (uint16_t)((r->ax & 0x00FFu) | ((uint16_t)status << 8));
    if (status >= 0x20)
        ((uint16_t __far *)r)[11] |= 0x0001;
    else
        ((uint16_t __far *)r)[11] &= 0xFFFE;
}

static int ide_wait_drq(void)
{
    uint16_t i;
    uint8_t status;
    for (i = 0; i < IDE_SPIN; i++) {
        status = inb(IDE_STATUS);
        if (status == 0x00 || status == 0xFF ||
            (status & IDE_STATUS_ERR))
            return 0;
        if (!(status & IDE_STATUS_BSY))
            return (status & IDE_STATUS_DRQ) != 0;
    }
    return 0;
}

static int ide_wait_complete(void)
{
    uint16_t i;
    uint8_t status;
    for (i = 0; i < IDE_SPIN; i++) {
        status = inb(IDE_STATUS);
        if (status == 0x00 || status == 0xFF ||
            (status & IDE_STATUS_ERR))
            return 0;
        if (!(status & (IDE_STATUS_BSY | IDE_STATUS_DRQ)))
            return 1;
    }
    return 0;
}


/* The engine answers the PRDT-address sentinel; an open bus or a
 * PIO-only host does not.  The pattern's low two bits are zero
 * because the address register masks them off, as BMDMA does. */
static int ide_dma_present(void)
{
    /* Stack-built, not static const: at service time DS belongs
     * to the caller, so a static table in the ROM data segment
     * would not read back as written. */
    uint8_t pat[4];
    uint8_t i;

    pat[0] = 0xA4; pat[1] = 0x5A; pat[2] = 0x3C; pat[3] = 0xC3;

    for (i = 0; i < 4; i++)
        outb(BMDMA_ADDR + i, pat[i]);
    for (i = 0; i < 4; i++) {
        if (inb(BMDMA_ADDR + i) != pat[i])
            return 0;
    }
    for (i = 0; i < 4; i++)
        outb(BMDMA_ADDR + i, 0);
    return 1;
}

/* Build the PRD table for [phys, phys+len), splitting at 64 KiB
 * boundaries (one entry carries at most 64 KiB).  Returns the entry
 * count, or 0 when the range cannot be described. */
static uint8_t ide_dma_build_prd(uint32_t phys, uint32_t len)
{
    uint32_t __far *prd =
        (uint32_t __far *)((uint32_t)IDE_PRD_SEG << 16);
    uint8_t n = 0;

    while (len) {
        uint32_t chunk = 0x10000UL - (phys & 0xFFFFUL);
        if (chunk > len)
            chunk = len;
        if (n >= IDE_PRD_MAX)
            return 0;
        prd[n * 2] = phys;
        prd[n * 2 + 1] = (chunk & 0xFFFFUL) |
            ((len == chunk) ? 0x80000000UL : 0);
        phys += chunk;
        len -= chunk;
        n++;
    }
    return n;
}

/* Attempt the whole transfer by bus-master DMA.  Returns 1 when the
 * request was carried out (*result holds the service result), 0 when
 * the caller should run the PIO loop instead -- because DMA cannot
 * describe the buffer, or because the engine did not complete the
 * request.  A redo by PIO is data-safe in both directions: it moves
 * the same bytes between the same sectors and the same buffer. */
#ifdef __WATCOMC__
static uint16_t ide_read_msw(void);
#pragma aux ide_read_msw = \
    "db 0fh" \
    "db 01h" \
    "db 0e0h" \
    value [ax];
#else
static uint16_t ide_read_msw(void)
{
    uint16_t msw;
    __asm__ volatile ("smsw %0" : "=r"(msw));
    return msw;
}
#endif

static int ide_try_dma(struct saved_regs __far *r, uint8_t al, uint8_t unit,
                       uint8_t command, uint16_t heads, uint16_t sectors,
                       uint32_t first, uint16_t count, uint8_t *result)
{
    uint32_t phys = ((uint32_t)r->es << 4) + (uint16_t)r->bp;
    uint32_t len = (uint32_t)count * 512UL;
    uint8_t i;

    if ((ide_read_msw() & 1u) || r->es >= 0xA000u ||
        (phys & 1) || !ide_dma_build_prd(phys, len))
        return 0;

    outb(IDE_CHANNEL_SELECT, 0x00);
    if (al & 0x80) {
        uint32_t track = first / sectors;
        uint16_t cylinder = (uint16_t)(track / heads);
        uint8_t head = (uint8_t)(track - (track / heads) * heads);
        uint8_t sector = (uint8_t)(first - (first / sectors) * sectors);
        outb(IDE_DEVICE, (uint8_t)(0xA0 | ((unit & 1u) << 4) | head));
        outb(0x0644, (uint8_t)count);
        outb(0x0646, (uint8_t)(sector + 1));
        outb(0x0648, (uint8_t)cylinder);
        outb(0x064A, (uint8_t)(cylinder >> 8));
    } else {
        outb(IDE_DEVICE, (uint8_t)(0xE0 | ((unit & 1u) << 4) |
                                   ((first >> 24) & 0x0F)));
        outb(0x0644, (uint8_t)count);
        outb(0x0646, (uint8_t)first);
        outb(0x0648, (uint8_t)(first >> 8));
        outb(0x064A, (uint8_t)(first >> 16));
    }

    for (i = 0; i < 4; i++)
        outb(BMDMA_ADDR + i, (uint8_t)(IDE_PRD_PHYS >> (i * 8)));
    outb(BMDMA_STATUS, 0x06);   /* clear the error/interrupt latches */
    outb(BMDMA_CMD, (uint8_t)(BMDMA_CMD_START |
             (command == IDE_CMD_READ ? BMDMA_CMD_READ : 0)));
    outb(IDE_COMMAND, command == IDE_CMD_READ ?
         IDE_CMD_READ_DMA : IDE_CMD_WRITE_DMA);

    if (!ide_wait_complete() || !(inb(BMDMA_STATUS) & BMDMA_ST_INT)) {
        /* The engine stopped without completing the request (or
         * completed nothing at all): stop it and let PIO redo the
         * whole transfer. */
        outb(BMDMA_CMD, 0);
        return 0;
    }
    outb(BMDMA_CMD, 0);
    *result = 0x00;
    return 1;
}

/* Transfer one 512-byte sector at a time. The public class uses
 * 24-bit LBA (class 00h) or zero-based CHS (class 80h); ATA's
 * task file receives the corresponding LBA or one-based CHS sector. */
static uint8_t ide_transfer(struct saved_regs __far *r, uint8_t al,
                            uint8_t command)
{
    uint16_t cylinders = 0, heads = 0, sectors = 0;
    uint16_t count, i, j;
    uint32_t capacity, lba, first;
    uint16_t cylinder;
    uint8_t unit = (uint8_t)(al & 0x0Fu);
    uint8_t head, sector;
    uint8_t __far *buffer;

    if (!r->bx || (r->bx & 0x01FFu) || r->bx > 0xFE00u)
        return 0x20;
    if (unit > 1 || !ide_identify(unit, &cylinders, &heads, &sectors) ||
        !cylinders || !heads || heads > 0xFF ||
        !sectors || sectors > 0xFF)
        return 0xD0;

    capacity = (uint32_t)cylinders * heads * sectors;
    count = (uint16_t)(r->bx >> 9);
    if (al & 0x80) {
        cylinder = r->cx;
        head = (uint8_t)(r->dx >> 8);
        sector = (uint8_t)r->dx;
        if (cylinder >= cylinders || head >= heads || sector >= sectors)
            return 0xD0;
        first = ((uint32_t)cylinder * heads + head) * sectors + sector;
    } else {
        first = ((uint32_t)(uint8_t)r->dx << 16) | r->cx;
    }
    if (first >= capacity || (uint32_t)count > capacity - first)
        return 0xD0;

    buffer = (uint8_t __far *)(((uint32_t)r->es << 16) | r->bp);
    if (ide_dma_present()) {
        uint8_t dma_result;
        if (ide_try_dma(r, al, unit, command, heads, sectors, first, count,
                        &dma_result))
            return dma_result;
    }
    for (i = 0; i < count; i++) {
        uint8_t device;
        lba = first + i;
        outb(IDE_CHANNEL_SELECT, 0x00);
        if (al & 0x80) {
            uint32_t track = lba / sectors;
            cylinder = (uint16_t)(track / heads);
            head = (uint8_t)(track - (track / heads) * heads);
            sector = (uint8_t)(lba - (lba / sectors) * sectors);
            device = (uint8_t)(0xA0 | ((unit & 1u) << 4) | head);
            outb(IDE_DEVICE, device);
            outb(0x0644, 1);
            outb(0x0646, (uint8_t)(sector + 1));
            outb(0x0648, (uint8_t)cylinder);
            outb(0x064A, (uint8_t)(cylinder >> 8));
        } else {
            device = (uint8_t)(0xE0 | ((unit & 1u) << 4) |
                               ((lba >> 24) & 0x0F));
            outb(IDE_DEVICE, device);
            outb(0x0644, 1);
            outb(0x0646, (uint8_t)lba);
            outb(0x0648, (uint8_t)(lba >> 8));
            outb(0x064A, (uint8_t)(lba >> 16));
        }
        outb(IDE_COMMAND, command);
        if (!ide_wait_drq())
            return 0xD0;
        if (command == IDE_CMD_READ) {
            uint16_t __far *wp = (uint16_t __far *)
                (((uint32_t)r->es << 16) | (uint16_t)(r->bp + i * 512u));
            for (j = 0; j < 256; j++)
                wp[j] = inw(IDE_DATA);
        } else {
            for (j = 0; j < 256; j++) {
                uint16_t offset = (uint16_t)(i * 512u + j * 2u);
                uint16_t word = (uint16_t)(buffer[offset] |
                    ((uint16_t)buffer[(uint16_t)(offset + 1)] << 8));
                outw(IDE_DATA, word);
            }
        }
        if (!ide_wait_complete())
            return 0xD0;
    }
    return 0x00;
}

/* FORMAT one track (companion sheet, section FORMAT).
 * The contract is the SASI-derived LBA form: AH=8Dh (the
 * CHS form) formats nothing and returns AH=D0h; DL must be
 * 00h (else AH=30h); CX carries LBA bits 15..0 and the
 * track containing that LBA is formatted, one track per
 * call; no caller buffer is consumed.  The ATA device on
 * this path offers no format-track command the emulator
 * honours, so the format is effected the way the reference
 * device model effects it: every sector of the addressed
 * track is written with the controller's format pattern,
 * E5h.  A unit that does not answer ready returns AH=60h;
 * an out-of-range LBA and a failed sector write return
 * AH=D0h, the sense-mapped and ATA-conventional failure of
 * this service. */
static uint8_t ide_format(struct saved_regs __far *r, uint8_t ah)
{
    uint16_t cylinders = 0, heads = 0, sectors = 0;
    uint32_t capacity, first, lba;
    uint16_t i, j;
    uint8_t al = (uint8_t)r->ax;
    uint8_t unit = (uint8_t)(al & 0x0Fu);

    if (ah & 0x80)
        return 0xD0;
    if (!(al & 0x80) && (uint8_t)r->dx)
        return 0x30;
    if (unit > 1 || !ide_identify(unit, &cylinders, &heads, &sectors) ||
        !cylinders || !heads || heads > 0xFF ||
        !sectors || sectors > 0xFF)
        return 0x60;

    capacity = (uint32_t)cylinders * heads * sectors;
    if (al & 0x80) {
        /* Class 8 arrival: CHS parameters, the same
         * decoding as READ/WRITE (CX = cylinder,
         * DH = head, DL = zero-based sector). */
        uint16_t cylinder = r->cx;
        uint8_t head = (uint8_t)(r->dx >> 8);
        uint8_t sector = (uint8_t)r->dx;
        if (cylinder >= cylinders || head >= heads ||
            sector >= sectors)
            return 0xD0;
        first = ((uint32_t)cylinder * heads + head) * sectors;
    } else {
        lba = r->cx;
        if (lba >= capacity)
            return 0xD0;
        first = (lba / sectors) * sectors;
    }

    for (i = 0; i < sectors; i++) {
        uint32_t at = first + i;
        outb(IDE_CHANNEL_SELECT, 0x00);
        outb(IDE_DEVICE, (uint8_t)(0xE0 | ((unit & 1u) << 4) |
                                   ((at >> 24) & 0x0F)));
        outb(0x0644, 1);
        outb(0x0646, (uint8_t)at);
        outb(0x0648, (uint8_t)(at >> 8));
        outb(0x064A, (uint8_t)(at >> 16));
        outb(IDE_COMMAND, IDE_CMD_WRITE);
        if (!ide_wait_drq())
            return 0xD0;
        for (j = 0; j < 256; j++)
            outw(IDE_DATA, 0xE5E5);
        if (!ide_wait_complete())
            return 0xD0;
    }
    return 0x00;
}

/* VERIFY one track (companion sheet, section VERIFY).
 * AH=01h is the fixed-disk allocation walk's check: the
 * DOS 3.3D installer formats, then walks the partition
 * track by track with CX = the track LBA's low 16 bits
 * and DX its high word, advancing only on success.  The
 * address form is this class's READ/WRITE LBA form,
 * (DL << 16) | CX; the track containing that LBA is
 * verified with one ATA VERIFY SECTORS covering the
 * whole track; no caller buffer is consumed.  A unit
 * that fails IDENTIFY returns AH=60h; an out-of-range
 * LBA and an ATA error return AH=D0h, the failure forms
 * of this service. */
static uint8_t ide_verify(struct saved_regs __far *r)
{
    uint16_t cylinders = 0, heads = 0, sectors = 0;
    uint32_t capacity, first, lba;
    uint8_t unit = (uint8_t)((uint8_t)r->ax & 0x0Fu);

    if (unit > 1 || !ide_identify(unit, &cylinders, &heads, &sectors) ||
        !cylinders || !heads || heads > 0xFF ||
        !sectors || sectors > 0xFF)
        return 0x60;

    capacity = (uint32_t)cylinders * heads * sectors;
    if ((uint8_t)r->ax & 0x80) {
        /* Class 8 arrival: CHS parameters, as for
         * READ/WRITE (CX = cylinder, DH = head,
         * DL = zero-based sector). */
        uint16_t cylinder = r->cx;
        uint8_t head = (uint8_t)(r->dx >> 8);
        uint8_t sector = (uint8_t)r->dx;
        if (cylinder >= cylinders || head >= heads ||
            sector >= sectors)
            return 0xD0;
        first = ((uint32_t)cylinder * heads + head) * sectors;
    } else {
        lba = ((uint32_t)(uint8_t)r->dx << 16) | r->cx;
        if (lba >= capacity)
            return 0xD0;
        first = (lba / sectors) * sectors;
    }

    outb(IDE_CHANNEL_SELECT, 0x00);
    outb(IDE_DEVICE, (uint8_t)(0xE0 | ((unit & 1u) << 4) |
                               ((first >> 24) & 0x0F)));
    outb(0x0644, (uint8_t)sectors);
    outb(0x0646, (uint8_t)first);
    outb(0x0648, (uint8_t)(first >> 8));
    outb(0x064A, (uint8_t)(first >> 16));
    outb(IDE_COMMAND, IDE_CMD_VERIFY);
    if (!ide_wait_complete())
        return 0xD0;
    return 0x00;
}

void ide_dispatch(struct saved_regs __far *r, uint16_t seg)
{
    uint8_t ah = (uint8_t)(r->ax >> 8);
    uint8_t al = (uint8_t)r->ax;
    uint8_t command = (uint8_t)(ah & 0x0F);
    uint8_t unit = (uint8_t)(al & 0x0Fu);
    (void)seg;

    /* INITIALIZE is class-wide in the reference service: probe both
     * primary-channel units, refresh their geometry caches and, while
     * this ROM owns the classes, the DISK_EQUIP unit bits. */
    if (command == 0x03) {
        ide_publish_units();
        ide_result(r, 0x00);
        return;
    }

    if (unit > 1 ||
        !(wa_rd16(WA_DISK_EQUIP) & (uint16_t)(0x0100u << unit))) {
        ide_result(r, 0x60);
        return;
    }

    if (ah == 0x04) {
        /* IDE media type for the NP21W compatibility path. */
        ide_result(r, 0x0F);
        return;
    }
    if (ah == 0x84) {
        uint16_t cylinders = 0;
        uint16_t heads = 0;
        uint16_t sectors = 0;
        if (!ide_identify(unit, &cylinders, &heads, &sectors) ||
            cylinders == 0 || heads == 0 || heads > 0xFF ||
            sectors == 0 || sectors > 0xFF) {
            ide_result(r, 0x60);
            return;
        }
        r->bx = 512;
        r->cx = cylinders;
        r->dx = (uint16_t)((heads << 8) | sectors);
        ide_result(r, 0x0F);
        return;
    }

    if (ah == 0x05 || ah == 0x06) {
        ide_result(r, ide_transfer(r, al,
                    ah == 0x05 ? IDE_CMD_WRITE : IDE_CMD_READ));
        return;
    }

    if (ah == 0x01 || ah == 0x21) {
        ide_result(r, ide_verify(r));
        return;
    }

    if (ah == 0x0D || ah == 0x8D) {
        ide_result(r, ide_format(r, ah));
        return;
    }

    ide_result(r, 0x40);
}

/* The boot entry body (+15h): when initialise's probe
 * found the primary master (the geometry cache is
 * non-zero), load the fixed-disk IPL (LBA 0 and LBA 1,
 * 1024 bytes) to 1FC0:0000, check the "IPL1" signature,
 * publish [0584h] = 80h and enter the IPL with DS = 0,
 * BP = 0, IF = 1.  Any failure returns to POST with
 * [0584h] unchanged. */
#ifdef __WATCOMC__
void ide_jump_ipl(void);
#pragma aux ide_jump_ipl = \
    "cli" \
    "xor ax, ax" \
    "mov ds, ax" \
    "mov es, ax" \
    "mov bp, ax" \
    "sti" \
    "db 0EAh, 00h, 00h, 0C0h, 1Fh" \
    aborts;
#endif

void ide_boot_body(void)
{
    uint8_t __far *dst =
        (uint8_t __far *)((uint32_t)0x1FC0 << 16);
    uint16_t i, j;

    if (!wa_rd16(WA_IDE_GEOM_C))
        return;

    for (i = 0; i < 2; i++) {
        outb(IDE_CHANNEL_SELECT, 0x00);
        outb(IDE_DEVICE, 0xE0);
        outb(0x0644, 1);
        outb(0x0646, (uint8_t)i);
        outb(0x0648, 0);
        outb(0x064A, 0);
        outb(IDE_COMMAND, IDE_CMD_READ);
        if (!ide_wait_drq())
            return;
        for (j = 0; j < 256; j++) {
            uint16_t word = inw(IDE_DATA);
            uint16_t offset = (uint16_t)(i * 512u + j * 2u);
            dst[offset] = (uint8_t)word;
            dst[(uint16_t)(offset + 1)] = (uint8_t)(word >> 8);
        }
        if (!ide_wait_complete())
            return;
        if (i == 0 && (dst[4] != 'I' || dst[5] != 'P' ||
                       dst[6] != 'L' || dst[7] != '1'))
            return;
    }

    wa_wr8(WA_DISK_BOOT, 0x80);
#ifdef __WATCOMC__
    ide_jump_ipl();
#else
    __asm__ volatile (
        "cli\n"
        "xor %ax, %ax\n"
        "mov %ax, %ds\n"
        "mov %ax, %es\n"
        "mov %ax, %bp\n"
        "sti\n"
        "ljmp $0x1FC0, $0x0000\n");
#endif
}
