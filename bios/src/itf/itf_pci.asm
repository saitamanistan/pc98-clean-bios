.386p
.model small

_TEXT segment word public 'CODE' use16
assume cs:_TEXT

; uint32_t pci_cfg_read32(uint8_t off)
; arg: al = off, ret: dx:ax
public pci_cfg_read32_
pci_cfg_read32_ proc near
    push ebx
    movzx ebx, al
    or ebx, 80000000h
    mov dx, 0CF8h
    mov eax, ebx
    out dx, eax
    mov dx, 0CFCh
    in eax, dx
    mov edx, eax
    shr edx, 16
    pop ebx
    ret
pci_cfg_read32_ endp

; void pci_cfg_write32(uint8_t off, uint32_t v)
; arg: al = off, cx:bx = v
public pci_cfg_write32_
pci_cfg_write32_ proc near
    push ebx
    push ecx
    movzx ebx, al
    or ebx, 80000000h
    mov dx, 0CF8h
    mov eax, ebx
    out dx, eax
    pop ecx
    pop ebx
    shl ecx, 16
    mov cx, bx
    mov eax, ecx
    mov dx, 0CFCh
    out dx, eax
    ret
pci_cfg_write32_ endp

_TEXT ends
end
