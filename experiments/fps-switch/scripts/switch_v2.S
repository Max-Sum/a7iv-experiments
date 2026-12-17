// 6.02: carry the selected enum on our own stack until the stock off request.
.text
.global submit, before_off, visible
submit:
    cmp w1, #4
    b.hi normal
    adrp x9, format
    ldr w10, [x9, :lo12:format]
    cmp w10, #7
    b.ne normal
    adrp x9, region
    ldr w10, [x9, :lo12:region]
    cmp w10, #1
    b.hi cancel
    and w11, w1, #1
    cmp w10, w11
    b.eq normal
    stp x1, x30, [sp, #-16]!
    mov w1, w11
    bl stock_region
from_menu:
    ldp x1, x30, [sp], #16
cancel:
    ret
normal:
    b stock_fps

// detail frame 0x90, wrapper frame 0x60. Check saved caller LR before
// reading the enum. Stock region menu calls pass straight through.
before_off:
    ldr x9, [sp, #0x98]
    adr x10, from_menu
    cmp x9, x10
    b.ne off
    ldr w11, [sp, #0xf0]
    cmp w11, #4
    b.hi off
    adrp x9, region
    ldr w10, [x9, :lo12:region]
    and w12, w11, #1
    cmp w10, w12
    b.ne off
    adrp x9, format
    ldr w10, [x9, :lo12:format]
    cmp w10, #7
    b.ne off
    // x0 is already the detail object. Preserve the stock off-factor pointer.
    stp x0, x1, [sp, #-32]!
    str x30, [sp, #16]
    mov w1, w11
    bl set_rate
    ldr x30, [sp, #16]
    ldp x0, x1, [sp], #32
off:
    b shutdown
#include "menu.inc"
