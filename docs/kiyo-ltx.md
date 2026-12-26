# kiyo-ltx

The kiyo-ltx models restore with Lightricks' [LTX-2.5](https://huggingface.co/Lightricks/LTX-2.5) video diffusion model,
fine-tuned to restore mosaics, for clearer detail on larger mosaics; small ones still go to kiyo. `kiyo-ltx-v1.2`
is recommended: it invents hands and fingers much less often. The earlier `kiyo-ltx-v1.1` and `kiyo-ltx-v1` are still
available.

```
kukkiri restore input.mp4 --model kiyo-ltx-v1.2
```

## Apple Silicon

Follow the [Mac setup](../README.md#mac-apple-silicon-experimental). Mac inference uses PyTorch MPS and requires
at least 24 GB of unified memory. The published INT8 weights work directly. Kukkiri reads one transformer block
and its LoRA into shared Metal memory while processing the previous block. The encoder and decoder load separately.
The same weights are reused for every clip, so SSD speed affects run time. Avoid other memory-intensive jobs
while restoring large videos on a 24 GB machine.

For a first run, try a short video with **kiyo-ltx-v1.2** and leave the strength at 1.0. The **minimum area size**
controls which tracked areas use LTX. Smaller ones use kiyo-v4. Use **Limit to 1080p** (`--max-1080p`) for 4K sources
to reduce the size of the video frame buffer. Mac supports normal video restoration only, without VR or full-frame mode.

On a Mac mini M4 with 24 GB of memory, an 8-second clip from the strawberry example (768 × 768, 24 fps,
one large mosaic throughout) took **20 seconds with kiyo-v4** and **8 minutes 11 seconds with kiyo-ltx-v1.2**,
including startup, the initial scan and saving the video. These times depend on the number and size of the
tracked areas. The log shows the current LTX step and block while the first frames are still being processed.

On this Mac the default PyTorch Metal allocation limit is 8 GiB. Video frames and other CPU memory count
separately. If a clip reaches the limit, LTX releases cached memory and retries once with smaller temporal
tiles. An explicit `PYTORCH_MPS_HIGH_WATERMARK_RATIO` overrides the automatic limit.

## What it needs on Windows and Linux

- A GPU with at least **8 GB** of memory, or an NVIDIA RTX 30-series or newer GPU with **6 GB**. Below 32 GB it keeps part of the model in system memory and streams it to
  the GPU as needed: the same result, but slower (about 1.5x on a 24 GB card, 1.75x on 16 GB). Below
  12 GB (16 GB for video above 1080p; on Windows PCs with 36 GB of RAM or less, 15 GB and 20 GB) it also runs in three passes (find the mosaics, restore the large ones with LTX, then the small ones and the
  video), so the models are never on the GPU together; it needs about 8 GB free, so close other GPU programs on an
  8 GB card. It stops with a message on less than 7.5 GB (5.5 GB on those 6 GB cards). If it runs out of GPU memory in one pass (other programs use some
  of the card), it carries on in three passes by itself.
- On those 6 GB cards the LTX pass works in smaller steps as well: slower, and the result differs very slightly
  from a larger card's. Videos above 1080p are restored at 1080p. It needs about 4.5 GB free, so close other GPU
  programs.
- System memory (RAM): **32 GB recommended** on Windows with a GPU under 32 GB. With less than 24 GB of RAM there it
  runs in the three passes too, which worked with 16 GB of RAM but left nothing free: close other programs first; it
  may still run out.
- Cards older than the RTX 30 series (RTX 20, GTX 16) work too, but slowly: they lack bf16 support, so kiyo-ltx
  computes some steps in smaller pieces (about 90 s per 3 s of video on a T4).
- About a 17 GB download on first use; later kiyo-ltx updates are much smaller.
- A few minutes on the first run on a machine, to build its GPU kernels (cached in the weights folder afterwards).

After that, a 10-second 1080p clip takes about 45 seconds on a high-end GPU, including loading the model.

Videos above 30 fps are restored at 30 fps by default (59.94 becomes 29.97), which halves the work; `--keep-fps` keeps
the full frame rate at about twice the time. VR with kiyo-ltx needs a GPU with 32 GB ([VR](vr.md)).

`--ltx-strength` (default 1.0, recommended 0.7 to 1.2; **kiyo-ltx strength** in the app) sets how strongly the restoration
training applies. Lower values invent less detail but restore less firmly.

## Your own LoRA

`kiyo-ltx-v1.1` and `kiyo-ltx-v1.2` are the same base model plus a restoration LoRA each. A LoRA of your own restores
in place of the built-in one (it is not added on top of it) when it is in a [custom model folder](weights.md#custom-models):

```
kukkiri restore input.mp4 --model path/to/my-model
```

The file is a `.safetensors` with a `<layer>.lora_A.weight` / `<layer>.lora_B.weight` pair per adapted layer, trained
on the plain base model (LTX-2.5 22B distilled, video only), with alpha equal to its rank. `--ltx-strength`
(**kiyo-ltx strength** in the app) applies to it.

## Install on Linux

The Windows app, `./install.sh` and the Docker image include everything it needs. By hand, install the files in
[packaging/linux](../packaging/linux) in order: `requirements-torch.txt`, `requirements-base.txt`, then
`requirements-nodeps.txt` with `--no-deps` (the LTX packages' own pins are older than the versions kiyo-ltx uses).

## Full frame

`--full-frame` (kiyo-ltx only, not with `--vr`) redraws the whole picture instead of finding the mosaics, for mosaics
that are not found otherwise (on objects, for example). It is slow and needs a high-VRAM GPU, so leave it off for
ordinary censored video. It also redraws faces and areas without a mosaic. The result is generated, not recovered: do
not use it to try to identify real people. A 5-second clip takes about 40 seconds on a high-end GPU.

## Licence

The kiyo-ltx weights are a derivative of LTX-2.x and are licensed under the **LTX-2.x Community License**, not the GPL
(see `ltx-v1/LICENSE-LTX-2.x.txt` and `ltx-v1/NOTICE.md` on Hugging Face). That licence includes use restrictions, and
it asks that content made with the model be disclosed as machine-generated wherever it is published.
