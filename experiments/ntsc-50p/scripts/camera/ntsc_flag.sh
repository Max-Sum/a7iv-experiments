#!/bin/sh
# 在相机上（方法 09 的 root SSH/Telnet）运行。只改正在运行进程的内存，不写闪存。
#   sh ntsc_flag.sh read        读当前 appFw 的 NTSC/PAL 标志（0=NTSC，1=PAL）
#   sh ntsc_flag.sh pal         把标志写成 1（应用层全部按 PAL 走；显示管线仍是开机时的 NTSC）
#   sh ntsc_flag.sh ntsc        写回 0
# 基线：ILCE-7M4 官方 6.02 的 appFw.so；槽位 VA 0x8003548（getter 0x290a420 返回的地址，位于 .bss）。
# 其它固件布局不要用。
set -eu

SLOT_VA=$((0x8003548))
mode=${1:-read}

pid=""
for m in /proc/[0-9]*/maps; do
    if grep -q '/appFw\.so' "$m" 2>/dev/null; then
        pid=${m#/proc/}; pid=${pid%/maps}
        break
    fi
done
[ -n "$pid" ] || { echo "STOP: 没找到加载 appFw.so 的进程"; exit 1; }

# 第一个 offset 为 0 的 appFw.so 映射起点就是装载基址
line=$(grep '/appFw\.so' /proc/$pid/maps | awk '$3 ~ /^0+$/ {print; exit}')
[ -n "$line" ] || { echo "STOP: 找不到 appFw.so 的 offset-0 映射"; exit 1; }
base_hex=${line%%-*}
base=$((0x$base_hex))
addr=$((base + SLOT_VA))
blk=$((addr / 4))
echo "pid=$pid base=0x$base_hex slot=$(printf '0x%x' "$addr")"

read_word() {
    dd if=/proc/$pid/mem bs=4 skip=$blk count=1 2>/dev/null | od -An -tu4 | tr -d ' '
}

cur=$(read_word)
echo "当前值=$cur  (0=NTSC 1=PAL)"
case "$cur" in 0|1) ;; *) echo "STOP: 值不是 0/1，布局可能不对，未写入"; exit 1;; esac

case "$mode" in
    read) exit 0 ;;
    pal)  new='\001\000\000\000' ;;
    ntsc) new='\000\000\000\000' ;;
    *) echo "用法: $0 read|pal|ntsc"; exit 1 ;;
esac

printf "$new" | dd of=/proc/$pid/mem bs=4 seek=$blk count=1 conv=notrunc 2>/dev/null
echo "写入后=$(read_word)"
