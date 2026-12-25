; Scrolling rainbow, possibly the simplest possible demo other than static background
; This file is part of Atari2600, see <https://github.com/MestreLion/atari2600>
; Copyright (C) 2027 Rodrigo Silva (MestreLion) <linux@rodrigosilva.com>
; License: GPLv3 or later, at your choice. See <http://www.gnu.org/licenses/gpl>
    processor 6502
    include "vcs.h"
    include "macro.h"
    ORG $1000
NextFrame:
    VERTICAL_SYNC       ; A9 02 85 02 85 00 85 02 85 02 85 02 A9 00 85 00
    inc $80             ; E6 80     Scroll frame starting color by +1
    ldy $80             ; A4 80     Load starting color into Y
    ldx #229            ; A2 E5     3 VSYNC + 229 lines = 232 (bottom of active window)
DrawLoop:
    sty COLUBK          ; 84 09     Set background color from Y
    sta WSYNC           ; 85 02     Wait for end of scanline
    iny                 ; C8        Next color
    dex                 ; CA        Next scanline
    bne DrawLoop        ; D0 F8
    jmp NextFrame       ; 4C 00 10
