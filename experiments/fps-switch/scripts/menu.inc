visible:
    mov w0, #1
    ret

// For a foreign row, reuse the local counterpart's disabled flag.
// PAL has no 24p equivalent. Use 25p for display and check 24p after boot.
.macro row n, peer
.global row\n
row\n:
    adrp x16, region
    ldr w16, [x16, :lo12:region]
    ldrb w20, [x0, #(0x15+\n)]
    cmp w16, #(1-(\n&1))
    b.ne 1f
    ldrb w20, [x0, #(0x15+\peer)]
1:  ret
.endm
row 0, 1
row 1, 0
row 2, 3
row 3, 2
row 4, 3
