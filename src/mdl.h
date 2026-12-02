#ifndef MDL_H
#define MDL_H
/* Machine-dependent layer: the ONLY code allowed to touch hardware
   (or, in the harness build, the stub surface).  See spec section 4. */
void mdl_init(void);
void mdl_putc(int c);
int  mdl_getkey(void); /* blocking key read: ASCII code of the key */
void mdl_halt(void);   /* never returns */
#endif
