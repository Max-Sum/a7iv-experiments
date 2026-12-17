// Sony ILCE-7M4 6.02. The linker assigns image-relative addresses.
// x0 is a live model API object at both hooks. Keep the original LR.
.text
.global submit, boot, visible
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
    adrp x12, pending
    add x12, x12, :lo12:pending
    cmp w10, w11
    b.eq local_rate
    // Only accept a fresh request. Repeated confirmation cannot reboot twice.
    ldr w13, [x12]
    cbnz w13, cancel
    mov w13, #0x734b0000
    orr w13, w13, w1
    str w13, [x12]
    mov w1, w11
    b stock_region
local_rate:
    ldr w13, [x12]
    mov w14, #0x734b0000
    sub w13, w13, w14
    cmp w13, #4
    b.hi normal
    str wzr, [x12]
normal: b stock_fps
cancel:
    ret

// Called just before the boot controller releases its model API object.
// Consume first. This path can never request a region switch.
boot:
    adrp x9, pending
    add x9, x9, :lo12:pending
    ldr w1, [x9]
    mov w10, #0x734b0000
    sub w1, w1, w10
    cmp w1, #4
    b.hi done
    str wzr, [x9]
    adrp x9, region
    ldr w10, [x9, :lo12:region]
    and w11, w1, #1
    cmp w10, w11
    b.ne done
    adrp x9, format
    ldr w10, [x9, :lo12:format]
    cmp w10, #7
    b.ne done
    ldr w10, [x9, :lo12:fps]
    cmp w10, w1
    b.eq done
    add x9, x9, :lo12:disabled
    ldrb w10, [x9, w1, uxtw]
    cbnz w10, done
    stp x0, x30, [sp, #-16]!
    bl stock_fps
    ldp x0, x30, [sp], #16
done: b release

#include "menu.inc"
