.8086
.model small

extrn post_main_            : near
extrn int18_dispatch_       : near
extrn int19_dispatch_       : near
extrn int1a_dispatch_       : near
extrn int1c_dispatch_       : near
extrn kbd_isr_c_            : near
extrn lio_circle_dispatch_  : near
extrn lio_init_dispatch_    : near
extrn lio_view_dispatch_    : near
extrn lio_color1_dispatch_  : near
extrn lio_color2_dispatch_  : near
extrn lio_cls_dispatch_     : near
extrn lio_pset_dispatch_    : near
extrn lio_line_dispatch_    : near
extrn lio_gput2_dispatch_   : near
extrn lio_paint1_dispatch_  : near
extrn lio_paint2_dispatch_  : near
extrn lio_gget_dispatch_    : near
extrn lio_gput1_dispatch_   : near
extrn lio_groll_dispatch_   : near
extrn lio_gpoint2_dispatch_ : near
extrn fd_dispatch_          : near
extrn fd_can_use_caller_stack_ : near
extrn fd_deliver_           : near
extrn int1f_trampoline_     : near

_TEXT segment word public 'CODE'
assume cs:_TEXT

public bios_entry_
bios_entry_ proc near
    cli
    xor ax, ax
    mov es, ax
    mov ax, 0030h
    mov ss, ax
    mov ds, ax
    mov sp, 0FFFEh
    mov ax, cs
    call post_main_
    hlt
bios_entry_ endp

    db (18h - ($ - bios_entry_)) dup (0)

public fd_entry_
fd_entry_ proc near
    push ds
    mov dx, ss
    cmp dx, 0060h
    jne short fd_entry_legacy
    cmp sp, 0F400h
    jb short fd_entry_legacy
    mov ax, bp
    call fd_can_use_caller_stack_
    test ax, ax
    jz short fd_entry_legacy
    mov dx, ss
    mov ds, dx
    mov ax, bp
    mov bx, cs
    xor cx, cx                ; disjoint buffer, skip the workspace guard
    call fd_dispatch_
    pop ds
    retf
fd_entry_legacy:
    mov cx, ss
    mov dx, sp
    cmp cx, 0A1C0h
    je short fd_entry_nosw
    mov ax, 0A140h
    mov ds, ax
    mov word ptr ds:[0304h], 0
    mov ds:[0336h], cx
    mov ds:[0338h], dx
    mov ax, 0A1C0h
    mov ss, ax
    mov sp, 0400h
    mov ds, ax
    push cx
    push dx
    push bp
    mov dx, cx
    mov ax, bp
    mov bx, cs
    mov cx, 1
    call fd_dispatch_
    pop bp
    pop dx
    pop cx
    mov ss, cx
    mov sp, dx
    jmp short fd_entry_ret
fd_entry_nosw:
    mov ds, cx
    mov dx, cx
    mov ax, bp
    mov bx, cs
    mov cx, 1
    call fd_dispatch_
fd_entry_ret:
    call fd_deliver_
    mov ax, 0A140h
    mov ds, ax
    mov word ptr ds:[0336h], 0
    pop ds
    retf
fd_entry_ endp

public iret_stub_
iret_stub_ proc near
    iret
iret_stub_ endp

public slave_eoi_stub_
slave_eoi_stub_ proc near
    push ax
    mov al, 20h
    out 08h, al
    mov al, 0Bh
    out 08h, al
    in al, 08h
    test al, al
    jnz slave_eoi_done
    mov al, 20h
    out 00h, al
slave_eoi_done:
    pop ax
    iret
slave_eoi_stub_ endp

public ide_far_core_
ide_far_core_ proc near
    push ds
    push bx
    push si
    push di
    xor cx, cx
    mov ds, cx
    push cs
    mov cx, offset ide_ret_pt
    push cx
    mov cx, 0D800h
    push cx
    push ax
    mov al, dl
    retf
ide_ret_pt:
    pop di
    pop si
    pop bx
    pop ds
    ret
ide_far_core_ endp

public ide_install_call_
ide_install_call_ proc near
    jmp ide_sasi_install_
ide_install_call_ endp

public ide_initialise_call_
ide_initialise_call_ proc near
    jmp ide_sasi_initialise_
ide_initialise_call_ endp

public ide_boot_call_
ide_boot_call_ proc near
    jmp ide_sasi_boot_
ide_boot_call_ endp

; Shared interrupt frame wrapper:
; Entry: SI = near target function (dx:ax = ss:bp, bx = cs)
irq_common_dispatch:
    push ax
    push bx
    push cx
    push dx
    push si
    push di
    push bp
    push ds
    push es
    mov bp, sp
    mov ax, ss
    mov ds, ax
    mov dx, ax
    mov ax, bp
    mov bx, cs
    call word ptr [bp+18]   ; wait: SI was pushed before? No, caller pushed target!
    ; Even cleaner: caller does `call irq_stub` with target in stack? No, `push ax` etc.
    ; Let's use: caller pushes target word, then `jmp irq_common_target`!
irq_common_target:
    pop es
    pop ds
    pop bp
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    iret

; Let's do it cleanly without touching any register before push:
; Actually, `push <imm>` is 286+, on 8086 we can't `push imm`.
; Instead: `call irq_trampoline` pushes return address (which points to `dw target` or is followed by nothing? No, `call` pushes 2 bytes on stack!).
; On exit: `ret` pops nothing? No, `iret` expects IP,CS,FLAGS!
; Look! Before `push ax..es`, stack has: [ret_to_stub] [IP] [CS] [FLAGS].
; If stub does `call irq_trampoline; dw target`:
; Inside `irq_trampoline`: pop SI? Wait: SI is not saved yet!
; Save AX..ES first? No: `irq_trampoline` pops return address? No, `xchg ax, [sp]`? No!
; Simplest 8086 trick:
; `int18_entry_: call irq_enter; jmp int18_dispatch_` (only 6 bytes per stub!)
; Inside `irq_enter`:
;   pop cx? No, CX is live!
;   Just save ALL regs, then `mov bx, [bp+18]` is the return address into stub, which is `jmp target` (3 bytes)!
;   Even better: `call irq_enter` (3 bytes) followed by `call target; ret` (4 bytes) = 7 bytes per stub!
;   Wait: if `irq_enter` pushes AX..ES, sets BP=SP+2? Let's trace:
;   Caller stub:
;     call irq_wrap
;     jmp int18_dispatch_   (Wait: after `call target`, we return to `irq_wrap`!)
;   YES! Look at this 8086 coroutine/wrapper pattern:
;     int18_entry_:
;       call irq_wrap       ; 3 bytes!
;       ; when irq_wrap calls [return_addr]:
;       jmp int18_dispatch_ ; 3 bytes!
;   Inside irq_wrap:
;     ; stack at entry: [stub_pc+3] [caller_IP] [caller_CS] [caller_FLAGS]
;     ; We want frame [ES..AX] right above caller_IP, so we pop stub_pc+3?
;     ; Wait: if we push AX..ES first, stub_pc+3 is at [bp+18], and caller_IP is at [bp+20] (which shifts frame by 2 bytes!).
;     ; Frame offsets in C (`struct saved_regs` + `[22] = flags`):
;     ; `fd_deliver_` and `int1b_entry_` expect FLAGS at `[bp+22]`.
;     ; int18/19/1a/1c/kbd/lio NEVER access `[bp+22]`, only `struct saved_regs` at `[bp+0..17]`!
;     ; Wait: when `irq_wrap` finishes, it pops ES..AX, and `ret 2`? No, `iret` needs [caller_IP][caller_CS][caller_FLAGS] at top of stack!
;     ; So `irq_wrap` pops stub_pc+3 into a scratch? No scratch on 8086 without saving!
;     ; Wait: push BX, mov bx, [sp+2] (stub_pc+3), ... still 2 extra bytes below ES..AX.
;     ; No! Put `stub_pc+3` BELOW `AX`? That's `xchg`!
;     ; At entry to `irq_wrap`: stack top is `stub_pc+3`.
;     ; `push ax` -> stack: [AX] [stub_pc+3] [IP] [CS] [FLAGS]
;     ; `mov ax, sp` -> no, `push bp; mov bp, sp; xchg ax, [bp+2]` etc.
;     ; Or even simpler: `xchg ax, [bp+...]` takes 10 bytes once in `irq_wrap`, saving 150 bytes across 6 stubs!
;     Let's trace `irq_wrap` carefully:
;       At entry: [SP] = stub_ret (IP of `jmp target`).
;       push ax          ; [SP+0]=AX, [SP+2]=stub_ret
;       push bp          ; [SP+0]=BP, [SP+2]=AX, [SP+4]=stub_ret
;       mov bp, sp
;       mov ax, [bp+4]   ; ax = stub_ret
;       xchg ax, [bp+2]  ; [bp+2] = stub_ret, ax = saved_AX
;       mov [bp+4], ax   ; [bp+4] = saved_AX!
;       pop bp           ; restore BP! Stack now: [saved_AX] [stub_ret] ?? Wait:
;       No! [bp+4] is above [bp+2], so stack is: [stub_ret] [saved_AX] [IP] [CS] [FLAGS]!
;       Look! Now saved_AX is right below IP!
;       Wait: [bp+0]=saved_BP, [bp+2]=saved_AX, [bp+4]=stub_ret.
;       If we put saved_AX at [bp+4] and stub_ret at [bp+2], then `pop bp` leaves [SP]=stub_ret, [SP+2]=saved_AX!
;       No, we want saved_AX at [bp+4] and to pop stub_ret into... nothing, we want to call stub_ret!
;       Wait: `pop bp` -> `ret` pops stub_ret and jumps to `jmp target`!
;       WAIT A SECOND!
;       If `stub` does:
;         call irq_wrap
;         jmp int18_dispatch_
;       And `irq_wrap` does:
;         push ax
;         push bp
;         mov bp, sp
;         mov ax, [bp+4]   ; stub_ret
;         xchg ax, [bp+2]  ; [bp+2]=stub_ret, ax=saved_AX
;         mov [bp+4], ax   ; [bp+4]=saved_AX
;         pop bp           ; [SP]=stub_ret, [SP+2]=saved_AX
;         ; Wait: if we `ret` now, AX is not pushed yet? No, AX IS at [SP+2]!
;         ; If we `ret` now, it jumps to `jmp int18_dispatch_`, and `saved_AX` is on stack!
;         ; Wait: we haven't pushed BX..ES yet!
;       Instead:
;         In `irq_wrap`:
;         push ax; push bx; push cx; push dx; push si; push di; push bp; push ds; push es
;         mov bp, sp       ; BP -> ES..AX, [bp+18] = stub_ret, [bp+20] = IP,CS,FLAGS
;         ; When `int18_dispatch_` returns, we want to `pop es..ax` and `iret`!
;         ; If `[bp+18]` is `stub_ret`, `pop es..ax` leaves `stub_ret` on top of stack, so `ret` instead of `iret`? No, `iret` would pop `stub_ret`!
;         ; Unless we REMOVE `[bp+18]`? We can't remove it after `pop ax`, UNLESS we swap `stub_ret` with `saved_AX` BEFORE pushing BX..ES, and `call` it!
;         Look:
;           push ax          ; [SP]=AX, [SP+2]=stub_ret
;           push bx          ; [SP]=BX, [SP+2]=AX, [SP+4]=stub_ret
;           mov bx, sp
;           mov ax, ss:[bx+4] ; stub_ret
;           xchg ax, ss:[bx+2] ; [bx+2]=stub_ret, ax=saved_AX
;           mov ss:[bx+4], ax ; [bx+4]=saved_AX
;           pop bx           ; [SP]=stub_ret, [SP+2]=saved_AX
;           ; Now pop stub_ret? No, we need to push BX..ES!
;           ; Put `ret_here` on stack? No, just `pop` into...
;           ; Wait: `xchg ax, [sp]`? No, `[bp+18]` is `stub_ret`!
;           ; Why not: `int18_entry_: call irq_wrap` (no `jmp` after!), and `irq_wrap` reads `stub_ret`...
;           ; Wait: if `int18_entry_` is:
;           ;   push ax; mov ax, offset int18_dispatch_; jmp irq_common
;           ; Let's check size: `push ax` (1B) + `mov ax, imm16` (3B) + `jmp short/near` (2B or 3B) = **6 or 7 bytes**!
;           ; And `irq_common`:
;           ;   push bx; push cx; push dx; push si; push di; push bp; push ds; push es
;           ;   mov bp, sp
;           ;   ; Note: [bp+16] is saved_AX! Wait: `push ax` was BEFORE `mov ax, imm16`, so [bp+16] = saved_AX!
;           ;   ; And `AX` holds `target`!
;           ;   mov si, ax     ; SI = target!
;           ;   mov ax, ss
;           ;   mov ds, ax
;           ;   mov dx, ax
;           ;   mov ax, bp
;           ;   mov bx, cs
;           ;   call si
;           ;   pop es; pop ds; pop bp; pop di; pop si; pop dx; pop cx; pop bx; pop ax; iret!
;           ; OMG!! THAT IS SO CLEAN!!
;           ; Zero stack shift! [bp+0..17] is EXACTLY struct saved_regs! [bp+22] is EXACTLY FLAGS!
;           ; Every stub is just: `push ax; mov ax, offset target; jmp irq_common` = **6-7 bytes**!

irq_common:
    push bx
    push cx
    push dx
    push si
    push di
    push bp
    push ds
    push es
    cld
    mov bp, sp
    mov si, ax
    mov ax, ss
    mov ds, ax
    mov dx, ax
    mov ax, bp
    mov bx, cs
    call si
    pop es
    pop ds
    pop bp
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    iret

public int18_entry_
int18_entry_ proc near
    push ax
    mov ax, offset int18_dispatch_
    jmp short irq_common
int18_entry_ endp

public int19_entry_
int19_entry_ proc near
    push ax
    mov ax, offset int19_dispatch_
    jmp short irq_common
int19_entry_ endp

public int1c_entry_
int1c_entry_ proc near
    push ax
    mov ax, offset int1c_dispatch_
    jmp short irq_common
int1c_entry_ endp

public kbd_isr_entry_
kbd_isr_entry_ proc near
    push ax
    mov ax, offset kbd_isr_c_
    jmp short irq_common
kbd_isr_entry_ endp

public lio_circle_entry_
lio_circle_entry_ proc near
    push ax
    mov ax, offset lio_circle_dispatch_
    jmp short irq_common
lio_circle_entry_ endp

public lio_init_entry_
lio_init_entry_ proc near
    push ax
    mov ax, offset lio_init_dispatch_
    jmp short irq_common
lio_init_entry_ endp

public lio_view_entry_
lio_view_entry_ proc near
    push ax
    mov ax, offset lio_view_dispatch_
    jmp short irq_common
lio_view_entry_ endp

public lio_color1_entry_
lio_color1_entry_ proc near
    push ax
    mov ax, offset lio_color1_dispatch_
    jmp short irq_common
lio_color1_entry_ endp

public lio_color2_entry_
lio_color2_entry_ proc near
    push ax
    mov ax, offset lio_color2_dispatch_
    jmp short irq_common
lio_color2_entry_ endp

public lio_cls_entry_
lio_cls_entry_ proc near
    push ax
    mov ax, offset lio_cls_dispatch_
    jmp short irq_common
lio_cls_entry_ endp

public lio_pset_entry_
lio_pset_entry_ proc near
    push ax
    mov ax, offset lio_pset_dispatch_
    jmp short irq_common
lio_pset_entry_ endp

public lio_line_entry_
lio_line_entry_ proc near
    push ax
    mov ax, offset lio_line_dispatch_
    jmp short irq_common
lio_line_entry_ endp

public lio_gput2_entry_
lio_gput2_entry_ proc near
    push ax
    mov ax, offset lio_gput2_dispatch_
    jmp short irq_common
lio_gput2_entry_ endp

public lio_paint1_entry_
lio_paint1_entry_ proc near
    push ax
    mov ax, offset lio_paint1_dispatch_
    jmp irq_common
lio_paint1_entry_ endp

public lio_paint2_entry_
lio_paint2_entry_ proc near
    push ax
    mov ax, offset lio_paint2_dispatch_
    jmp irq_common
lio_paint2_entry_ endp

public lio_gget_entry_
lio_gget_entry_ proc near
    push ax
    mov ax, offset lio_gget_dispatch_
    jmp irq_common
lio_gget_entry_ endp

public lio_gput1_entry_
lio_gput1_entry_ proc near
    push ax
    mov ax, offset lio_gput1_dispatch_
    jmp irq_common
lio_gput1_entry_ endp

public lio_groll_entry_
lio_groll_entry_ proc near
    push ax
    mov ax, offset lio_groll_dispatch_
    jmp irq_common
lio_groll_entry_ endp

public lio_gpoint2_entry_
lio_gpoint2_entry_ proc near
    push ax
    mov ax, offset lio_gpoint2_dispatch_
    jmp irq_common
lio_gpoint2_entry_ endp

; Minimal GSCREEN (INT A1h) handler shared with the BASIC bank's
; observed disk-boot forms: (0,0) draw page 0 + START, (0,0,0,1)
; full setup, and the two 400-line forms.
public lio_gscreen_entry_
lio_gscreen_entry_ proc near
    push ax
    cmp word ptr [bx], 3
    je lio_gscreen_400
    cmp word ptr [bx], 0
    jne lio_gscreen_done
    cmp word ptr [bx+2], 0
    je lio_gscreen_enable
    cmp word ptr [bx+2], 0100h
    jne lio_gscreen_done
    xor al, al
    out 0A6h, al
    mov al, 0Dh
    out 0A2h, al
    xor al, al
    out 0A4h, al
    mov al, 02h
    out 68h, al
    mov al, 09h
    out 68h, al
    mov al, 4Bh
    out 0A2h, al
    mov al, 01h
    out 0A0h, al
    mov al, 70h
    out 0A2h, al
    xor al, al
    out 0A0h, al
    out 0A0h, al
    out 0A0h, al
    mov al, 19h
    out 0A0h, al
    jmp short lio_gscreen_done
lio_gscreen_400:
    cmp word ptr [bx+2], 0
    je lio_gscreen_enable
    cmp word ptr [bx+2], 0100h
    jne lio_gscreen_done
    push cx
    mov ax, 4200h
    mov cx, 0C000h
    int 18h
    pop cx
    xor al, al
    out 6Ah, al             ; GSCREEN mode 3 uses the digital palette.
    out 0A4h, al
lio_gscreen_enable:
    xor al, al
    out 0A6h, al
    mov al, 0Dh
    out 0A2h, al
lio_gscreen_done:
    pop ax
    iret
lio_gscreen_entry_ endp

public int1b_entry_
int1b_entry_ proc near
    push ax
    push bx
    push cx
    push dx
    push si
    push di
    push bp
    push ds
    push es
    mov bp, sp
    ; Preserve caller interruptability (IF=1) during slow FDD polling so
    ; OPNA BGM (INT 14h) and VSYNC (INT 0Ah) keep running during disk loads.
    test word ptr [bp+22], 0200h
    jz short int1b_if_ok
    sti
int1b_if_ok:
    mov bx, [bp+16]
    xor bh, bh
    shr bx, 1
    shr bx, 1
    shr bx, 1
    and bx, 1Eh
    push ds
    xor ax, ax
    mov ds, ax
    mov ax, ds:[04B0h+bx]
    pop ds
    test ax, ax
    jz int1b_unreg
    push cs
    mov bx, offset int1b_resume
    push bx
    push ax
    mov bx, 18h
    push bx
    mov bx, [bp+14]
    retf
int1b_resume:
    jmp short int1b_done
int1b_unreg:
    or word ptr [bp+22], 0001h
int1b_done:
    pop es
    pop ds
    pop bp
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    iret
int1b_entry_ endp

public int1f_entry_
int1f_entry_ proc near
    jmp int1f_trampoline_
int1f_entry_ endp

; Work-area accessors (segment 0) - preserve BX, CX, ES!
public wa_rd8_
public wa_rd16_
wa_rd8_:
wa_rd16_ proc near
    push bx
    push es
    mov bx, ax
    xor ax, ax
    mov es, ax
    mov ax, es:[bx]
    pop es
    pop bx
    ret
wa_rd16_ endp

public wa_wr8_
wa_wr8_ proc near
    push bx
    push es
    mov bx, ax
    xor ax, ax
    mov es, ax
    mov es:[bx], dl
    pop es
    pop bx
    ret
wa_wr8_ endp

public wa_wr16_
wa_wr16_ proc near
    push bx
    push es
    mov bx, ax
    xor ax, ax
    mov es, ax
    mov es:[bx], dx
    pop es
    pop bx
    ret
wa_wr16_ endp

; MS-DOS IO.SYS (when BIOS_FLAG0 bit 0 = 1 and BIOS_FLAG1 bit 3 = 0)
; hooks INT 1Ah and chains to (orig_int1a + 0x19) after executing
; sti; push ds; push dx. Keep 0x19 bytes before int1a_after_patch
; and pop dx; pop ds there so both direct INT 1Ah and patched
; chaining see a balanced stack.
public int1a_entry_
int1a_entry_ proc near
    sti
    push ds
    push dx
    jmp short int1a_after_patch
    db 20 dup (90h)
int1a_after_patch:
    pop dx
    pop ds
    push ax
    mov ax, offset int1a_dispatch_
    jmp irq_common
int1a_entry_ endp

sasi_far_core_ proc near
    push ds
    push bx
    push si
    push di
    xor cx, cx
    mov ds, cx
    push cs
    mov cx, offset sasi_ret_pt
    push cx
    mov cx, 0D000h
    push cx
    push ax
    mov al, dl
    retf
sasi_ret_pt:
    pop di
    pop si
    pop bx
    pop ds
    ret
sasi_far_core_ endp

sasi_check_sig proc near
    push es
    mov cx, 0D000h
    mov es, cx
    cmp word ptr es:[9], 0AA55h
    pop es
    ret
sasi_check_sig endp

ide_sasi_install_ proc near
    call sasi_check_sig
    jne short isi_ide
    mov ax, 000Ch
    mov bx, 04D8h
    xor dl, dl
    call sasi_far_core_
isi_ide:
    mov ax, 000Ch
    mov bx, 04D8h
    xor dl, dl
    jmp ide_far_core_
ide_sasi_install_ endp

ide_sasi_initialise_ proc near
    mov ax, 000Fh
    xor bx, bx
    xor dl, dl
    call ide_far_core_
    call sasi_check_sig
    jne short isini_done
    mov ax, 000Fh
    xor bx, bx
    xor dl, dl
    jmp sasi_far_core_
isini_done:
    ret
ide_sasi_initialise_ endp

ide_sasi_boot_ proc near
    mov ax, 0015h
    xor bx, bx
    xor dl, dl
    call ide_far_core_
    call sasi_check_sig
    jne short isb_done
    mov ax, 0015h
    xor bx, bx
    xor dl, dl
    jmp sasi_far_core_
isb_done:
    ret
ide_sasi_boot_ endp

_TEXT ends
end
