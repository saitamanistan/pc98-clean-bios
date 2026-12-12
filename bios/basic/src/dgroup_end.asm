.8086
.model small

DGROUP group _BSS

_BSS segment word public 'BSS'
public ___paint_workspace
___paint_workspace db 4096 dup (?)
public ___bss_end
___bss_end label byte
_BSS ends

end
