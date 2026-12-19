; @saitamanistan
; recio.asm - raw floppy sector write/read via DOS INT 26h / INT 25h.
;   int rec_write(unsigned lba, const void *buf)
;   int rec_read (unsigned lba, void *buf)
; OpenWatcom default (register) calling convention: first word arg in
; AX, second word arg in DX, result in AX; names carry a trailing
; underscore. The buffer is a near pointer and DS addresses the
; program segment (tiny model), as INT 25h/26h expect DS:BX.
; DOS leaves the FLAGS word on the stack after INT 25h/26h; the pop
; after the interrupt discards it (its bit 0 is the error CF).
        .286
_TEXT   segment word public "CODE"
        assume  cs:_TEXT
        public  rec_write_
        public  rec_read_

rec_write_ proc near
        mov     bx, dx          ; BX = buffer offset (DS:BX for DOS)
        mov     dx, ax          ; DX = starting logical sector (LBA)
        mov     cx, 1           ; one sector
        xor     al, al          ; AL = drive A:
        int     26h
        pop     ax              ; discard leftover FLAGS; bit 0 = CF
        test    ax, 1
        jz      wr_ok
        mov     ax, -1
        ret
wr_ok:  xor     ax, ax
        ret
rec_write_ endp

rec_read_ proc near
        mov     bx, dx          ; BX = buffer offset (DS:BX for DOS)
        mov     dx, ax          ; DX = starting logical sector (LBA)
        mov     cx, 1           ; one sector
        xor     al, al          ; AL = drive A:
        int     25h
        pop     ax              ; discard leftover FLAGS; bit 0 = CF
        test    ax, 1
        jz      rd_ok
        mov     ax, -1
        ret
rd_ok:  xor     ax, ax
        ret
rec_read_ endp

_TEXT   ends
        end
