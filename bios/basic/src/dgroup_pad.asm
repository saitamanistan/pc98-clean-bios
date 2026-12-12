.8086
.model small

DGROUP group DGROUP_PAD

DGROUP_PAD segment para public 'DATA'
    db 2000h dup (0)
DGROUP_PAD ends

_TEXT segment word public 'CODE'
_TEXT ends

end
