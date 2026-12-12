.8086
.model small

CODE_INT1E segment byte public 'CODE_1E'
assume cs:CODE_INT1E

public int1e_thunk_
int1e_thunk_ proc near
    retf
int1e_thunk_ endp

CODE_INT1E ends
end
