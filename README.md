<table>
  <thead>
    <tr>
      <th style="text-align:center"><a href="README_ja.md">日本語</a></th>
      <th style="text-align:center"><a href="README.md">English</a></th>
    </tr>
  </thead>
</table>

# Kukkiri for Mac

Restore pixelated areas in videos on an Apple Silicon Mac. This experimental fork of
[treehog2/kukkiri](https://github.com/treehog2/kukkiri) runs locally using PyTorch and Metal.
It tracks mosaic regions across frames, blends the generated details into the video and keeps the audio.

Start with **kiyo-v4** for speed. On a Mac with **24 GB or more** of unified memory, try **kiyo-ltx-v1.2**
for larger mosaics. Click the blue **Advanced** button and choose **Model** to switch.

## Compare the models

<p align="center">
  <img src="githubreadme/strawberry-mac-comparison.gif" width="480" alt="Chocolate pours onto a strawberry. The top row shows the original and pixelated input. Below, kiyo-v4 softens the seeds while kiyo-ltx-v1.2 draws sharper seeds.">
</p>

The top row shows an AI-generated reference and the same scene with a synthetic mosaic.
The bottom row shows synchronized crops from two Mac exports. Watch the seeds beside the chocolate.
LTX draws sharper outlines, but their positions differ from the reference. **Both models generate plausible
detail. Neither can establish what the original pixels were.**

| Mac model | Best for | First download¹ | Time for this 8-second clip |
| --- | --- | ---: | ---: |
| **kiyo-v4** (default) | Fast previews and longer videos | ≈321 MB | 20 s |
| **kiyo-ltx-v1.2** | More detail in large regions | ≈16.5 GB | 8 min 22 s |

¹ Model files only, with an empty cache. Allow extra space for the Python environment and output videos.

These times come from the desktop queue on a Mac mini M4 with 24 GB of unified memory.
The [sample video](docs/media/strawberry.mp4) has three panels, 2304 × 768 pixels in total, at 24 fps.
Only the middle panel contains the mosaic. The GIF uses the same crop from 2.5 to 5.5 seconds in both outputs.
The right panel in the sample is an older demonstration using kiyo-ltx-v1.
Both runs used detector v2 and normal sensitivity. LTX used strength 1.0 and a 9% minimum area size.
Processing time varies with the size and number of regions.

## Install

### Mac (Apple Silicon, experimental)

1. Install [Homebrew](https://brew.sh/) if needed. In Terminal, run `brew install uv ffmpeg`.
2. Download this repository from **Code → Download ZIP** and unzip it. If you already have a checkout, use that folder.
3. In Finder, double-click [Kukkiri.command](Kukkiri.command). The first launch creates a Python 3.13 environment
   in `.venv` and installs the dependencies for both models. Keep the launcher in the project folder.
4. Choose **English** or **日本語** in the upper-right menu. The app remembers your choice.

The first restore with each model downloads missing files from [Hugging Face](https://huggingface.co/treehog/kukkiri).
By default they go in `~/.cache/kukkiri/weights/`. Use **Advanced → Weights folder** to choose a different location.
For LTX, use a fast local SSD. It reads the INT8 weights in blocks as it processes the video.
See [LTX on Apple Silicon](docs/kiyo-ltx.md#apple-silicon) for memory use and [model files](docs/weights.md) for manual setup.

## Usage

1. Click **Add videos**, drop files into the queue or use **Add folder**. Try the bundled `docs/media/strawberry.mp4` first.
2. Click the blue **Advanced** button below the queue. Choose **Model** and optionally **Output folder**.
   Click **Hide settings** to collapse the panel. The model selection stays saved.
3. For a short test, click the scissors in a row and set the start time and duration. For a 4K input,
   **Limit to 1080p** reduces memory use and output resolution.
4. Click **Start** and confirm any download. Once **Watch** becomes available, you can preview the video
   while processing continues. Double-click a completed row to open the result.
   By default, the app saves a new file beside the input, such as `strawberry.kukkiri-kiyo-v4.mp4`.

<p align="center">
  <a href="githubreadme/kukkiri-mac-queue-ja.png"><img src="githubreadme/kukkiri-mac-queue-ja.png" width="480" alt="Japanese Mac interface showing both completed strawberry jobs, their elapsed times and the blue settings button below the queue."></a>
</p>

*The blue 詳細設定 button is Advanced. The rightmost column shows elapsed time for completed jobs.*

### Resume after restarting your Mac

Before starting, turn on **Advanced → Save progress for resume**. This is off by default.
Choose an interval in whole minutes of source video (minimum 1, default 5). The log shows the latest saved position. For example,
if you stop 38 minutes into a video at the default interval, the next run starts around minute 35.
Stopping before the first interval finishes means starting over.

- Click **Stop** to keep completed sections. Open the app again and click **Resume** when the row
  says **Can resume**. Saved videos keep their original settings and output folder, even if you turn
  the option off for new jobs.
- **Pause** keeps the current position while the app stays open.
- Allow extra disk space. Keep the source and the `.kukkiri-job` folder beside the output in place.
  Saved sections are removed automatically after export. To start over, click **Remove**, confirm
  deletion of saved progress and add the video again.
- Saving progress and writing a patch file are mutually exclusive.

### Command line

After the first launch, open Terminal in the project folder. To try the bundled example, run the first command.
Replace `input.mp4` or `movies/` with your own path in the other examples.

```sh
.venv/bin/kukkiri restore docs/media/strawberry.mp4 --model kiyo-v4 -o strawberry-v4.mp4
.venv/bin/kukkiri restore input.mp4 --model kiyo-ltx-v1.2 --max-1080p
.venv/bin/kukkiri restore input.mp4 --save-progress --part-minutes 5 -o restored.mp4
.venv/bin/kukkiri restore input.mp4 -o section.mp4 --start 37:45 --duration 30
.venv/bin/kukkiri restore movies/ -o restored/
```

The CLI defaults to `kiyo-v4` independently of the app's saved selection. A folder search includes subfolders
and skips previous Kukkiri outputs. A failed or skipped file does not stop the rest of the batch.

Repeat the same command with `--save-progress` to continue from the last saved section.
Add `--restart` to discard the saved sections and start over.

Full-video exports keep compatible subtitle tracks. Use `-o restored.mkv` for image subtitles.
Section exports omit subtitles and may start at the preceding MP4 keyframe.

### Settings

| Option | Effect |
| --- | --- |
| `--sensitivity high` or `low` | High finds more small or faint mosaics. Low reduces false detections. |
| `--ltx-strength 0.7` | Reduce invented detail if an LTX result looks unnatural. Default 1.0, recommended range 0.7–1.2. |
| `--ltx-min-size 9` | Regions smaller than 9% of the frame height go to kiyo-v4. Lower the threshold to send more regions to LTX, which takes longer. |
| `--keep-fps` | Preserve high frame rates in LTX. By default, 59.94 fps becomes 29.97 fps. |
| `--codec hevc` | Use HEVC for smaller files. H.264 is the default for wider compatibility. |
| `--quality smaller` or `higher` | Adjust the output bitrate. The default `same` targets the source bitrate. |
| `--previews` | Save up to three short, watermarked before-and-after clips. |
| `--patch` | Save the changed regions for [rebuilding with the original](docs/patches.md). This experimental option requires a full video at its original size. |
| `--skip-check` | Process a video even if the initial scan finds nothing to restore. |

Earlier models `kiyo-v3`, `kiyo-ltx-v1` and `kiyo-ltx-v1.1` remain available via `--model`.
You can also choose a [custom detector or LoRA](docs/weights.md#custom-models).

### Add mosaics

```sh
.venv/bin/kukkiri add-mosaic input.mp4
```

This writes `input.kukkiri-mosaic.mp4` using the kiyo-v4 detector. Set the block size in pixels with
`--block`. Review the entire output before sharing it. The detector can miss frames.

## Troubleshooting

- **Setup fails.** Check that `uv`, `ffmpeg` and `ffprobe` are installed. If Finder cannot launch the script,
  run `zsh Kukkiri.command` from the project folder.
- **LTX is slow or runs out of memory.** Run **System check**, close memory-intensive apps and try a short
  section at 1080p. The log shows block progress before the first frames appear. On Macs below 24 GB use kiyo-v4.
- **Downloads fail.** Check free disk space and access to Hugging Face. You can specify a local folder with
  `--weights` or configure a mirror with `HF_ENDPOINT`.
- **Video is skipped.** The scan looks for videos without mosaics or already processed by a restoration tool.
  Smoothing from an earlier pass cannot be undone. Normal restoration leaves detected pixelated faces alone.

To check the GPU and model files from Terminal, run `.venv/bin/kukkiri check --model kiyo-ltx-v1.2`.
Use **Save log** or look in `~/.cache/kukkiri/logs/`. Review logs for private information before sharing them.
For the underlying project, see [upstream discussions](https://github.com/treehog2/kukkiri/discussions)
and [issues](https://github.com/treehog2/kukkiri/issues).

## Other platforms and integrations

The [Windows installers](docs/windows.md#install), [Linux setup](docs/linux.md#install),
[Docker image](docs/linux.md#docker) and [ComfyUI nodes](https://github.com/treehog2/ComfyUI-kukkiri)
belong to the upstream project. See the [Windows AMD guide](docs/windows.md#amd-gpus-alpha)
and [Linux GPU guide](docs/linux.md#several-gpus) for platform-specific options.
[VR](docs/vr.md) and [full-frame restoration](docs/kiyo-ltx.md#full-frame) are unavailable on Mac.

## License and credits

Copyright © 2026 kukkiri authors. The code and kiyo weights use [GPL-3.0-only](LICENSE) with an
[additional permission for NVIDIA libraries](LICENSE-EXCEPTION.md). The vendored BasicVSR++ code retains
[Apache-2.0](licenses/APACHE-2.0.txt). See [third-party notices](NOTICE.md) and the
[name and logo policy](CONTRIBUTING.md#the-kukkiri-name-and-logo).

The kiyo-ltx weights use the [LTX-2.x Community License](docs/kiyo-ltx.md#licence).
Check its use restrictions and disclosure requirements before publishing generated results.

[How it works](docs/how-it-works.md) covers [RF-DETR](https://github.com/roboflow/rf-detr),
[BasicVSR++](https://arxiv.org/abs/2104.13371) via [MMagic](https://github.com/open-mmlab/mmagic)
and [LTX-2](https://github.com/Lightricks/LTX-2). Thanks to the upstream developers,
[Lada](https://github.com/ladaapp/lada) and tester secretsecret.
