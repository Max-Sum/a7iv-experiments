/* cpmem: read or write A7 IV coprocessor (CP) memory from an SSH shell on the main processor.
 * Uses the three libsencore.so calls of finding F512 (dmm_alloc, dmm_free, sen_dma_transfer).
 *   cpmem r <addr> <len>              hex dump, len <= 65536
 *   cpmem w <addr> <hexbytes>         read-modify-write the enclosing 64-byte lines, then read back
 *   cpmem t <ms> <addr>...            rate of each 32-bit counter over <ms> milliseconds, per second
 * Prints "ERR ..." and exits 1 on any failure. */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <time.h>
typedef unsigned long u64; typedef unsigned u32;
extern u64 dmm_alloc_(u32 size, u32 *handle) __asm__("_Z9dmm_allocjPj");
extern u64 dmm_free_(u32 handle) __asm__("_Z8dmm_freej");
extern u32 sen_dma_transfer(u32 dir, u64 src, u64 dst, u32 size);
#define BUF 0x10000
static u32 h; static u64 phys; static unsigned char *m; static u64 lead, maplen;
static int setup(void) {
	phys = dmm_alloc_(BUF + 64, &h);
	if (!phys) { puts("ERR alloc"); return 1; }
	int fd = open("/dev/mem", O_RDWR | O_SYNC);
	if (fd < 0) { puts("ERR devmem"); return 1; }
	u64 p = (phys + 63) & ~63UL; lead = p & 0xfff; maplen = (lead + BUF + 0xfff) & ~0xfffUL;
	void *v = mmap(0, maplen, PROT_READ | PROT_WRITE, MAP_SHARED, fd, p - lead);
	if (v == MAP_FAILED) { puts("ERR mmap"); return 1; }
	m = (unsigned char *)v + lead; phys = p; return 0;
}
static int xfer(u32 dir, u64 cp, u32 n) {
	u32 r = dir ? sen_dma_transfer(1, phys, cp, n) : sen_dma_transfer(0, cp, phys, n);
	if (r) { printf("ERR xfer dir=%u addr=0x%lx n=%u r=%u\n", dir, cp, n, r); return 1; }
	return 0;
}
static int rd(u64 a, u32 n) { /* aligned 64-byte span read */
	u64 s = a & ~63UL, e = (a + n + 63) & ~63UL;
	if (e - s > BUF) { puts("ERR len"); return 1; }
	return xfer(0, s, (u32)(e - s));
}
int main(int c, char **v) {
	if (c < 4) { puts("usage: cpmem r addr len | w addr hex"); return 2; }
	u64 a = strtoul(v[2], 0, 0);
	if (setup()) return 1;
	int rc = 0;
	if (v[1][0] == 'r') {
		u32 n = (u32)strtoul(v[3], 0, 0);
		if ((rc = rd(a, n))) goto out;
		const unsigned char *p = m + (a & 63);
		for (u32 i = 0; i < n; i++) printf("%02x", p[i]);
		putchar('\n');
	} else if (v[1][0] == 'w') {
		const char *hx = v[3]; u32 n = (u32)strlen(hx) / 2;
		unsigned char want[4096];
		if (n == 0 || n > sizeof want) { puts("ERR len"); rc = 1; goto out; }
		for (u32 i = 0; i < n; i++) { unsigned x; sscanf(hx + 2 * i, "%2x", &x); want[i] = (unsigned char)x; }
		if ((rc = rd(a, n))) goto out;
		u64 s = a & ~63UL, e = (a + n + 63) & ~63UL;
		memcpy(m + (a & 63), want, n);
		__sync_synchronize();
		if ((rc = xfer(1, s, (u32)(e - s)))) goto out;
		memset(m, 0, e - s); __sync_synchronize();
		if ((rc = rd(a, n))) goto out;
		if (memcmp(m + (a & 63), want, n)) { puts("ERR readback"); rc = 1; goto out; }
		puts("OK");
	} else if (v[1][0] == 't') {
		u32 ms = (u32)a; int k = c - 3; u64 ad[16]; unsigned x0[16], x1[16];
		if (k < 1 || k > 16) { puts("ERR count"); rc = 2; goto out; }
		for (int i = 0; i < k; i++) ad[i] = strtoul(v[3 + i], 0, 0);
		struct timespec t0, t1;
		clock_gettime(CLOCK_MONOTONIC, &t0);
		for (int i = 0; i < k; i++) { if ((rc = rd(ad[i], 4))) goto out; memcpy(&x0[i], m + (ad[i] & 63), 4); }
		usleep(ms * 1000);
		clock_gettime(CLOCK_MONOTONIC, &t1);
		for (int i = 0; i < k; i++) { if ((rc = rd(ad[i], 4))) goto out; memcpy(&x1[i], m + (ad[i] & 63), 4); }
		double dt = (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) / 1e9;
		for (int i = 0; i < k; i++) printf("%s%.3f", i ? " " : "", (double)(x1[i] - x0[i]) / dt);
		putchar('\n');
	} else if (v[1][0] == 'b') { /* raw binary dump to stdout */
		u64 n = strtoul(v[3], 0, 0); a &= ~63UL;
		while (n) { u32 k = n > BUF ? BUF : (u32)n; k = (k + 63) & ~63U;
			if ((rc = xfer(0, a, k))) goto out;
			fwrite(m, 1, k, stdout); a += k; n = n > k ? n - k : 0; }
	} else if (v[1][0] == 'S') { /* per-64K block summary: hash, mean, neighbour diff */
		u64 n = strtoul(v[3], 0, 0); a &= ~0xffffUL;
		for (; n >= BUF; n -= BUF, a += BUF) {
			u32 hsh = 2166136261u; u64 sum = 0, d = 0;
			if (xfer(0, a, BUF)) { printf("%lx X\n", a); continue; }
			for (u32 i = 0; i < BUF; i += 4) { u32 w; memcpy(&w, m + i, 4); hsh = (hsh ^ w) * 16777619u; }
			for (u32 i = 0; i < BUF; i++) { sum += m[i]; if (i) d += m[i] > m[i-1] ? m[i] - m[i-1] : m[i-1] - m[i]; }
			printf("%lx %08x %u %u\n", a, hsh, (unsigned)(sum / BUF), (unsigned)(d * 10 / BUF));
		}
	} else { puts("ERR cmd"); rc = 2; }
out:
	dmm_free_(h);
	return rc;
}
