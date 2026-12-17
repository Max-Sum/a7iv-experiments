ENTRY(submit)
SECTIONS {
  .text 0x50bba60 : { *(.text) }
  stock_region = 0x276c4b4;
  shutdown = 0x276ba40;
  set_rate = 0x2649eb0;
  stock_fps = 0x264e0b4;
  release = 0x258272c;
  region = 0x8003548;
  format = 0x7feaed0;
  fps = 0x7feaf70;
  disabled = fps + 8 + 0x15;
  /* Final writable page, after PT_LOAD end 0x8f5ffd0. */
  pending = 0x8f5fff0;
}
