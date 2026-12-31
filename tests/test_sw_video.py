import shutil
import subprocess

import numpy as np
import pytest
import torch

from kukkiri.errors import FFmpegError
from kukkiri.video_io import frame_rate_mode, iter_frames, probe
from kukkiri.video_io_sw import FfmpegFrameStore, FfmpegVideoWriter, _resize_frame

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


@pytest.fixture
def clip(tmp_path):
    p = tmp_path / "in.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30000/1001:duration=3",
                    "-pix_fmt", "yuv420p", "-crf", "4", "-colorspace", "bt709", str(p)], check=True)
    return p


@pytest.mark.parametrize("stride", [1, 3])
def test_store_reads_every_frame_in_order(clip, stride):
    s = FfmpegFrameStore(clip, batch=8, stride=stride)
    n = sum(len(b) for b in s.iter_batches())
    total = probe(clip)["nb_frames"]
    assert n == len(s) == -(-total // stride) and s.hw == (240, 320)
    want = list(iter_frames(clip))[::stride]
    for i in (0, n // 2, n - 1):
        assert np.abs(s[i].numpy().astype(int) - want[i]).mean() < 12
    s.release(0)
    with pytest.raises(KeyError):
        s[0]
    with pytest.raises(IndexError):
        s[n]


@pytest.mark.parametrize("indexed", [True, False])
def test_resumed_ranges_match_one_pass_with_gaps_and_global_stride(tmp_path, monkeypatch, indexed):
    path = tmp_path / "gaps.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=96x64:rate=30000/1001:duration=4",
                    "-vf", "select='not(between(mod(n,20),5,9))'", *frame_rate_mode("ffmpeg", "passthrough"),
                    "-output_ts_offset", "3", "-g", "15", "-c:v", "libx264", str(path)], check=True)
    total = probe(path)["nb_frames"]
    expected = [f for batch in FfmpegFrameStore(path).iter_batches() for f in batch][::3]
    if not indexed:
        monkeypatch.setattr("kukkiri.video_io_sw._packet_times", lambda video: ())
    actual = []
    for start, end in [(0, 17), (17, 18), (18, 55), (55, total)]:
        store = FfmpegFrameStore(path, start=start, end=end, stride=3)
        count = len(store)
        part = [f for batch in store.iter_batches() for f in batch]
        assert len(part) == len(store) == count
        actual.extend(part)
    assert torch.equal(torch.stack(actual), torch.stack(expected))


@pytest.mark.parametrize("size", [(65, 97), (57, 87)])
def test_mac_downscaling_matches_area_including_halfway_values(monkeypatch, size):
    import sys

    monkeypatch.setattr(sys, "platform", "darwin")
    frame = np.random.default_rng(72).integers(0, 256, (130, 194, 3), dtype=np.uint8)
    frame[:2, :2] = [[[0, 1, 254], [0, 1, 254]], [[1, 2, 255], [1, 2, 255]]]
    x = torch.from_numpy(frame).permute(2, 0, 1)[None].float()
    expected = torch.nn.functional.interpolate(x, size=size, mode="area").round().byte()
    result = _resize_frame(frame, size)
    frame.fill(0)
    assert result.is_contiguous()
    assert torch.equal(result, expected[0].permute(1, 2, 0))


def test_read_and_write_keep_the_stored_colours(clip, tmp_path):
    s = FfmpegFrameStore(clip)
    raw = tmp_path / "out.h264"
    with open(raw, "wb") as f:
        w = FfmpegVideoWriter(320, 240, 30000 / 1001, 4, f)
        for b in s.iter_batches():
            for t in b:
                w.write(t)
        w.close()
    def planes(p):
        o = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-pix_fmt", "yuv420p", "-f", "rawvideo", "-"], capture_output=True).stdout
        return np.frombuffer(o, np.uint8).reshape(-1, 360, 320).astype(int)
    a, b = planes(clip), planes(raw)
    assert len(a) == len(b) == w.n
    for part in (slice(0, 240), slice(240, 300), slice(300, 360)):
        assert abs((b - a)[:, part].mean()) < 0.5


def test_a_failing_encoder_raises_instead_of_hanging(tmp_path):
    with open(tmp_path / "x", "wb") as f:
        # VideoToolbox accepts odd sizes. Force an invalid output format on every encoder.
        w = FfmpegVideoWriter(320, 240, 30.0, 14, f, codec="invalid_format")
        with pytest.raises(FFmpegError, match="ffmpeg encoder ended"):
            for _ in range(200):
                w.write(torch.zeros(240, 320, 3, dtype=torch.uint8))
            w.close()


def test_frame_duration_is_only_stamped_on_a_mac(monkeypatch):
    import sys

    from kukkiri.mux import exact_frame_times

    for platform in ("linux", "win32"):
        monkeypatch.setattr(sys, "platform", platform)
        assert exact_frame_times(30000 / 1001) == ("30000/1001", ["-bsf:v", "setts=ts=N*1001/(30000*TB)"])
    monkeypatch.setattr(sys, "platform", "darwin")
    assert exact_frame_times(25.0)[1][1] == "setts=ts=N*1/(25*TB):duration=1/(25*TB)"
