# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# itf-pci.S -- PCI configuration-space dword access for the
# ITF's IDE probe latch (spec/itf/spec-itf.md section 6).
# Assembly for the same reason as src/bios/extmem.S: the
# -march=i8086 assembler rejects the 386 in/out forms, so
# this file is assembled with -Wa,-march=i386 and the
# suffixes pin the 16-bit encodings.
#
# Calling convention matches the C code (and extmem.S):
# every argument occupies a 32-bit stack slot, arg0 at
# 4(%bp), arg1 at 8(%bp); a uint32_t result is in %eax.

    .code16gcc
    .text

# uint32_t pci_cfg_read32(uint8_t off)
# Read the config dword at bus 0 / device 0 / function 0,
# byte offset off (dword-aligned: 00h, 68h, ...).
    .globl pci_cfg_read32
pci_cfg_read32:
    push %bp
    mov %sp, %bp
    pushl %ebx
    mov 4(%bp), %ebx
    or $0x80000000, %ebx
    mov $0xCF8, %dx
    mov %ebx, %eax
    outl %eax, %dx
    mov $0xCFC, %dx
    inl %dx, %eax
    popl %ebx
    pop %bp
    retw

# void pci_cfg_write32(uint8_t off, uint32_t v)
    .globl pci_cfg_write32
pci_cfg_write32:
    push %bp
    mov %sp, %bp
    pushl %ebx
    mov 4(%bp), %ebx
    or $0x80000000, %ebx
    mov $0xCF8, %dx
    mov %ebx, %eax
    outl %eax, %dx
    mov 8(%bp), %eax
    mov $0xCFC, %dx
    outl %eax, %dx
    popl %ebx
    pop %bp
    retw
