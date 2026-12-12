.386p
.model small

_TEXT segment word public 'CODE' use16
assume cs:_TEXT

; uint16_t ext_rd16(uint32_t addr)
; arg: dx:ax = addr, ret: ax
public ext_rd16_
ext_rd16_ proc near
    push ebx
    shl edx, 16
    mov dx, ax
    mov ebx, edx
    mov ax, fs:[ebx]
    pop ebx
    ret
ext_rd16_ endp

; void ext_wr16(uint32_t addr, uint16_t v)
; arg: dx:ax = addr, bx = v
public ext_wr16_
ext_wr16_ proc near
    push ebx
    push ecx
    mov cx, bx
    shl edx, 16
    mov dx, ax
    mov ebx, edx
    mov ax, cx
    mov fs:[ebx], ax
    pop ecx
    pop ebx
    ret
ext_wr16_ endp

; void extmem_enter(void)
public extmem_enter_
extmem_enter_ proc near
    pushf
    cli
    push ds
    xor ax, ax
    mov ds, ax
    lgdt fword ptr ds:[0600h]
    mov eax, cr0
    or al, 1
    mov cr0, eax
    jmp short pm_flush
pm_flush:
    mov ax, 8
    mov fs, ax
    mov eax, cr0
    and al, 0FEh
    mov cr0, eax
    jmp short rm_flush
rm_flush:
    pop ds
    popf
    ret
extmem_enter_ endp

_TEXT ends
end
