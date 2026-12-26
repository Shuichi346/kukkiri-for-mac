# Notes

## 2026-12-26

### Apple Silicon memory and performance

Expanding the entire LTX transformer to BF16 would exceed the 24 GB Mac's memory budget.
`kukkiri/ltx.py` keeps the published INT8 weights and applies the LoRA during inference.
`kukkiri/mps_ltx.py` alternates two shared Metal buffers so the next block can load while
the GPU uses the current one. CPU writes through storage aliases bypass PyTorch stream
ordering. Synchronize before reusing a buffer and before submitting newly loaded weights.

The encoder and decoder load separately. Contiguous NCDHW reduced encoder time from
8.58 s to 3.67 s in a 17-frame trial. An allocation failure triggers one retry with
24-frame tiles instead of 40. The default 8 GiB limit on a 24 GB Mac applies to the
PyTorch MPS allocator only. CPU frames and other apps also consume unified memory.

### Verification and limits

On a 24 GB M4 Mac mini, the 8-second strawberry sample (768 × 768, 192 frames, one
large mosaic) took 24.64 s before and 20.43 s after the kiyo-v4 changes, including
startup and the initial scan. All decoded frames matched pixel for pixel.
kiyo-ltx-v1.2 took 491.32 s and peaked at 7.83 GiB of sampled process memory.
No additional system swap-outs were observed during that run. Both models preserved
the AAC stream. These measurements cover one clip. LTX remains slow, and Mac VR
and full-frame restoration remain unsupported.

The full suite passed 851 tests with 10 skipped. A subsequent focused run passed
all 50 tests, including the added short-file check. The Mac app also saved a
17-frame LTX clip at strength 0.85. OpenCV and PyAV reported duplicate FFmpeg
classes, and OpenImageIO reported a shutdown warning. Neither prevented saving.

### Desktop language and saved queues

The language selected in the upper-right menu takes precedence over the system locale.
`kukkiri/gui.py` stores elapsed times as `h:mm:ss` and translates the label when displaying
each row. Older queues include a translated label in the `eta` field. The loader extracts
the time so these rows can also switch languages. `tests/test_i18n.py` covers this migration,
saved language preferences and translation placeholders.
