.8086
.model small

CODE_TAIL segment word public 'CODE_TL'
assume cs:CODE_TAIL

public int08_entry_
int08_entry_ proc near
    push ax
    push ds
    xor ax, ax
    mov ds, ax
    dec word ptr ds:[058Ah]
    jnz int08_cont
    in al, 02h
    or al, 01h
    out 5Fh, al
    out 02h, al
    mov al, 20h
    out 00h, al
    out 5Fh, al
    int 07h
    jmp short int08_done
int08_cont:
    mov al, 20h
    out 00h, al
    out 5Fh, al
    call timer_continue_hw_
int08_done:
    pop ds
    pop ax
    iret
int08_entry_ endp

public timer_continue_hw_
timer_continue_hw_ proc near
    mov al, 00h
    out 71h, al
    mov al, 60h
    out 71h, al
    in al, 02h
    and al, 0FEh
    out 02h, al
    out 5Fh, al
    ret
timer_continue_hw_ endp

public int0a_entry_
int0a_entry_ proc near
    push ax
    out 64h, al
    mov al, 20h
    out 00h, al
    pop ax
    iret
int0a_entry_ endp

CODE_TAIL ends
end
