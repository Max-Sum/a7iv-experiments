#!/bin/sh
# hp.sh: camera-side HMAX probe helpers. RAM only.
A=/usr/bin/app_monio.elf; M=/tmp_wbshd/cpmem
key(){ $A input_event $1 >/dev/null 2>&1; }
play(){ key EVENT_INPUT_TACT_PLAY_ON; sleep 0.3; key EVENT_INPUT_TACT_PLAY_OFF; }
reenter(){ play; sleep 1.5; play; sleep 2; }
le32(){ printf '%02x%02x%02x%02x' $(($1&255)) $(($1>>8&255)) $(($1>>16&255)) $(($1>>24&255)); }
le16(){ printf '%02x%02x' $(($1&255)) $(($1>>8&255)); }
# patch <recaddr> <H> <V>
patch(){ R=$1; HV=$(le32 $2)$(le32 $3); V2=$(le16 $3)$(le16 $3)
 $M w $((R+0x24)) $HV >/dev/null; $M w $((R+0x30)) $HV >/dev/null
 $M w $((R+0xc2)) $V2 >/dev/null; $M w $((R+0x126)) $V2 >/dev/null; }
status(){ echo "mode $($M r 0x11d0d28 4) hv $($M r 0x11d0e3c 8) vd $($M t 1500 0x11d05d0)"; }
"$@"
