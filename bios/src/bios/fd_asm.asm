.8086
.model small

CODE_FD segment word public 'CODE_FD'
assume cs:CODE_FD

public fd_guard_decide_
fd_guard_decide_ proc near
    push ds
    push es
    push bx
    push si
    push di
    mov si, 0A140h
    mov ds, si
    mov word ptr ds:[030Ch], 0
    xor si, si
    mov ds, si
    mov di, ds:[0586h]
    mov si, 0A140h
    mov ds, si
    test di, di
    jz fgd_zero
    mov ds:[0328h], bx
    mov ds:[031Ch], ax
    mov ds:[031Eh], dx
    xor si, si
    mov ax, ss
    cmp ax, 0A180h
    jne fgd_have_ss
    mov ax, ds:[0336h]
fgd_have_ss:
    shl ax, 1
    rcl si, 1
    shl ax, 1
    rcl si, 1
    shl ax, 1
    rcl si, 1
    shl ax, 1
    rcl si, 1
    mov ds:[0310h], ax
    mov ds:[0312h], si
    mov ds:[0314h], ax
    mov ds:[0316h], si
    mov si, ss
    cmp si, 0A180h
    jne fgd_sp1_raw
    mov si, ds:[0338h]
    jmp short fgd_have_sp1
fgd_sp1_raw:
    mov si, sp
fgd_have_sp1:
    add ds:[0314h], si
    adc word ptr ds:[0316h], 0
    mov si, ss
    cmp si, 0A180h
    jne fgd_sp2_raw
    mov si, ds:[0338h]
    jmp short fgd_have_sp2
fgd_sp2_raw:
    mov si, sp
fgd_have_sp2:
    sub di, si
    jb fgd_zero
    cmp di, 0300h
    ja fgd_zero
    mov si, ds:[0314h]
    mov ds:[0318h], si
    mov si, ds:[0316h]
    mov ds:[031Ah], si
    add ds:[0318h], di
    adc word ptr ds:[031Ah], 0
    mov dx, ds:[031Eh]
    cmp dx, ds:[031Ah]
    ja fgd_zero
    jb fgd_1
    mov ax, ds:[031Ch]
    cmp ax, ds:[0318h]
    jae fgd_zero
fgd_1:
    mov ax, ds:[031Ch]
    add ax, cx
    mov dx, ds:[031Eh]
    adc dx, 0
    cmp dx, ds:[0316h]
    jb fgd_zero
    ja fgd_2
    cmp ax, ds:[0314h]
    jbe fgd_zero
fgd_2:
    mov ax, ds:[031Ch]
    mov ds:[0320h], ax
    mov ax, ds:[031Eh]
    mov ds:[0322h], ax
    mov dx, ds:[031Eh]
    cmp dx, ds:[0316h]
    jb fgd_3
    ja fgd_4
    mov ax, ds:[031Ch]
    cmp ax, ds:[0314h]
    jae fgd_4
fgd_3:
    mov ax, ds:[0314h]
    mov ds:[0320h], ax
    mov ax, ds:[0316h]
    mov ds:[0322h], ax
fgd_4:
    mov ax, ds:[031Ch]
    add ax, ds:[0328h]
    mov ds:[0324h], ax
    mov dx, ds:[031Eh]
    adc dx, 0
    mov ds:[0326h], dx
    cmp dx, ds:[031Ah]
    ja fgd_5
    jb fgd_6
    mov ax, ds:[0324h]
    cmp ax, ds:[0318h]
    jbe fgd_6
fgd_5:
    mov ax, ds:[0318h]
    mov ds:[0324h], ax
    mov ax, ds:[031Ah]
    mov ds:[0326h], ax
fgd_6:
    mov ax, ss
    cmp ax, 0A180h
    jne fgd_have_ss2
    mov ax, ds:[0336h]
fgd_have_ss2:
    mov ds:[0300h], ax
    mov ax, ds:[0320h]
    sub ax, ds:[0310h]
    mov ds:[0308h], ax
    mov ax, ds:[0320h]
    sub ax, ds:[031Ch]
    mov ds:[030Ah], ax
    mov ax, ds:[0324h]
    sub ax, ds:[031Ch]
    mov ds:[030Ch], ax
    cmp ax, ds:[030Ah]
    ja fgd_7
    xor ax, ax
    mov ds:[030Ch], ax
    mov ds:[030Ah], ax
fgd_7:
    mov ax, ds:[0304h]
    test ax, ax
    jnz fgd_9
    mov ax, ds:[0314h]
    sub ax, ds:[0310h]
    mov ds:[0306h], ax
fgd_9:
    mov ax, 1
    jmp short fgd_10
fgd_zero:
    xor ax, ax
fgd_10:
    pop di
    pop si
    pop bx
    pop es
    pop ds
    ret
fd_guard_decide_ endp

public fd_deliver_
fd_deliver_ proc near
    pop ax
    mov bx, ds
    mov cx, 0A140h
    mov ds, cx
    mov ds:[0330h], ax
    mov ds:[0332h], bx
    mov bx, es
    mov ds:[0334h], bx
    mov cx, ds:[0304h]
    test cx, cx
    jz fdel_9
    xor ax, ax
    mov ds:[0304h], ax
    test byte ptr ss:[bp+22], 1
    jnz fdel_9
    mov di, ds:[0302h]
    mov bx, di
    add bx, cx
    mov dx, bp
    sub dx, 6
    cmp bx, dx
    jbe fdel_1
    mov bx, dx
fdel_1:
    mov cx, bx
    sub cx, di
    jbe fdel_9
    mov si, di
    sub si, ds:[0306h]
    mov ax, ds:[0300h]
    mov es, ax
    cld
    rep movsb
fdel_9:
    mov ax, ds:[0330h]
    mov bx, ds:[0334h]
    mov es, bx
    mov bx, ds:[0332h]
    mov ds, bx
    push ax
    ret
fd_deliver_ endp

CODE_FD ends
end
