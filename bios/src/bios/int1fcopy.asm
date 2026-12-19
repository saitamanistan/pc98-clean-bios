.386p
.model small

extrn int1f_dispatch_ : near

CODE_TAIL segment word public 'CODE_TL' use16
public int1f_gdt_
int1f_gdt_:
    dw 0, 0, 0, 0
    dw 0FFFFh
    dw 0000h
    dw 9200h
    dw 00CFh
public int1f_gdtr_
int1f_gdtr_:
    dw 15
    dw offset int1f_gdt_ + 8000h
    dw 000Fh
public _s_nr
_s_nr: db "NOT READY", 0
public _s_sp
_s_sp: db "SPECIFY ERR", 0
public _s_rc
_s_rc: db "RECAL ERR", 0
public _s_ri
_s_ri: db "READ ID ERR", 0

public tvram_put_
tvram_put_ proc near
    push bx
    push es
    mov bx, ax
    shl bx, 1
    mov ax, 0A000h
    mov es, ax
    mov es:[bx], dx
    mov ax, 0A200h
    mov es, ax
    mov word ptr es:[bx], 00E1h
    pop es
    pop bx
    ret
tvram_put_ endp
CODE_TAIL ends

CODE_INT1F segment word public 'CODE_1F' use16
assume cs:CODE_INT1F

; void int1f_xcopy(uint32_t src, uint32_t dst, uint32_t n)
; dx:ax = src, cx:bx = dst, [bp+4] = n (callee pops 4 bytes)
public int1f_xcopy_
int1f_xcopy_ proc near
    push bp
    mov bp, sp
    pushf
    cli
    push fs
    push ebx
    push ecx
    push edx
    push ds
    push eax
    xor ax, ax
    mov ds, ax
    sgdt fword ptr ss:[0000h]
    lgdt fword ptr cs:[int1f_gdtr_]
    mov eax, cr0
    or al, 1
    mov cr0, eax
    jmp short xcp_1
xcp_1:
    mov ax, 8
    mov fs, ax
    mov eax, cr0
    and al, 0FEh
    mov cr0, eax
    jmp short xcp_2
xcp_2:
    pop eax
    ; build 32-bit src in ebx (from dx:ax), dst in edx (from cx:bx), n in ecx
    shl edx, 16
    mov dx, ax
    shl ecx, 16
    mov cx, bx
    mov ebx, edx
    mov edx, ecx
    mov ecx, dword ptr ss:[bp+4]
    db 67h
    jcxz xcp_4
xcp_3:
    mov al, fs:[ebx]
    mov fs:[edx], al
    inc ebx
    inc edx
    dec ecx
    jnz xcp_3
xcp_4:
    lgdt fword ptr ss:[0000h]
    pop ds
    pop edx
    pop ecx
    pop ebx
    pop fs
    popf
    pop bp
    ret 4
int1f_xcopy_ endp

public int1f_trampoline_
int1f_trampoline_ proc near
    push ax
    push ds
    push bp
    mov bp, sp
    xor ax, ax
    mov ds, ax
    mov ax, ds:[05FCh]
    cmp ax, 2
    jae i1f_depth_fail
    inc word ptr ds:[05FCh]
    ; The FD/IDE/SASI entries share this 0A1C0 stack.  If already on
    ; it, keep the live SP so the caller's frames are not overwritten.
    mov ax, ss
    cmp ax, 0A1C0h
    je short i1f_already_shared
    mov ax, 0400h
    cmp word ptr ds:[05FCh], 1
    je short i1f_lvl0
    mov ax, 0300h
i1f_lvl0:
    push ax
    mov ax, ss
    mov ds, ax
    mov ax, 0A1C0h
    mov ss, ax
    mov sp, word ptr ds:[bp-2]
    jmp short i1f_common
i1f_already_shared:
    mov ax, ss
    mov ds, ax
i1f_common:
    push ds
    lea ax, [bp+6]
    push ax
    push word ptr ss:[0004h]
    push word ptr ss:[0002h]
    push word ptr ss:[0000h]
    push word ptr ds:[bp+4]
    push bx
    push cx
    push dx
    push si
    push di
    push word ptr ds:[bp+0]
    push word ptr ds:[bp+2]
    push es
    mov bp, sp
    xor ax, ax
    mov ds, ax
    mov dx, ss
    mov ax, bp
    mov bx, cs
    call int1f_dispatch_
    and al, 1
    mov bx, word ptr ss:[bp+24]
    mov es, word ptr ss:[bp+26]
    and byte ptr es:[bx+4], 0FEh
    or byte ptr es:[bx+4], al
    xor ax, ax
    mov ds, ax
    dec word ptr ds:[05FCh]
    pop es
    pop ds
    add sp, 2
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    pop word ptr ss:[0000h]
    pop word ptr ss:[0002h]
    pop word ptr ss:[0004h]
    lss sp, dword ptr ss:[bp+24]
    mov bp, sp
    sub bp, 6
    mov bp, word ptr ss:[bp]
    iret
i1f_depth_fail:
    or word ptr ss:[bp+10], 1
    pop bp
    pop ds
    pop ax
    iret
int1f_trampoline_ endp

CODE_INT1F ends
end
