import json
import subprocess
from types import SimpleNamespace

import pytest

from kukkiri import cli, device, split, video_io
from kukkiri.errors import Explained
from kukkiri.remaster import RemasterConfig


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(cli, "pick", lambda: device.Device.MPS)
    monkeypatch.setattr(device, "pick", lambda: device.Device.MPS)
    monkeypatch.setattr(device, "nv_video", lambda: False)


def test_mac_saving_is_opt_in_and_uses_minutes_of_video(mac, monkeypatch, tmp_path):
    args = SimpleNamespace(save_progress=False, part_minutes=5)
    src, dst = tmp_path / "in.mp4", tmp_path / "out.mp4"
    monkeypatch.setattr(video_io, "probe", lambda path: {"video_duration": 300, "duration": 301})

    def selected():
        return cli._split_gpus(args, src, dst, RemasterConfig())

    assert selected() is None
    args.save_progress = True
    assert selected() is None
    args.part_minutes = 1
    assert selected() == [None]
    split.job_dir(dst).mkdir()
    args.part_minutes = 10
    assert selected() == [None]
    args.patch = True
    assert selected() is None


@pytest.mark.parametrize("value", ["0", "-1", "1.5", "nan"])
def test_mac_interval_requires_whole_minutes(value):
    with pytest.raises(SystemExit) as exc:
        cli.main(["restore", "movie.mp4", "--save-progress", "--part-minutes", value])
    assert exc.value.code == 2


def test_minute_boundaries_align_to_kept_frames_without_accumulating_rounding_errors():
    fps = 60000 / 1001
    frames = round(60 * 60 * fps)
    parts = split._mac_plan(frames, fps, 2, 5)
    assert len(parts) == 12
    assert parts[-1][1] == frames
    for i, (a, b) in enumerate(parts):
        assert a == (parts[i - 1][1] if i else 0)
        assert a % 2 == 0 and a < b
        assert abs(a - i * 300 * fps) <= 1


def test_variable_rate_boundaries_follow_presentation_time():
    repeats = [2] * 30 + [1] * 61
    assert split._mac_plan(181, 2, 2, 1, repeats) == [(0, 60), (60, 180), (180, 181)]


@pytest.fixture
def saved_job(mac, tmp_path):
    src, dst = tmp_path / "in.mp4", tmp_path / "out.mp4"
    job = split.job_dir(dst)
    job.mkdir()
    ff = ["ffmpeg", "-nostdin", "-loglevel", "error"]
    subprocess.run([*ff, "-f", "lavfi", "-i", "testsrc2=size=128x96:rate=2:duration=65", "-f", "lavfi",
                    "-i", "sine=duration=65", "-c:v", "libx264", "-c:a", "aac", str(src)], check=True)
    identity = split._identity(src, RemasterConfig(), None, tmp_path)
    identity["mtime_ns"] = src.stat().st_mtime_ns
    meta = {"identity": identity, "parts": [[0, 120], [120, 130]], "readable": str(src.resolve()),
            "stride": 1, "fps": 2, "part_minutes": 1, "repaired": False}
    (job / "job.json").write_text(json.dumps(meta))
    for i, (a, b) in enumerate(meta["parts"]):
        path = split.part_path(job, i, "h264")
        subprocess.run([*ff, "-i", str(src), "-vf", f"trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS", "-an", "-c:v",
                        "libx264", "-bf", "0", "-f", "h264", str(path)], check=True)
        result = {"frames": b - a, "width": 128, "height": 96, "output_bytes": path.stat().st_size,
                  "frames_touched": 0, "n_tracks": 0, "n_clips": 0, "tracks": [], "source_bitrate": 0}
        (job / f"part{i:03d}.json").write_text(json.dumps(result))
    return src, dst, job


def test_restart_after_last_checkpoint_only_needs_muxing(saved_job, tmp_path):
    src, dst, job = saved_job
    (job / "joined.mp4").write_bytes(b"interrupted mux")
    assert split.saved_progress(src, dst) == 100
    result = split.remaster_split(src, dst, tmp_path, config=RemasterConfig(), gpus=[None], part_minutes=5)
    assert result.frames == video_io.probe(dst)["nb_frames"] == 130
    assert not job.exists()

    def audio_hash(path):
        return subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a", "-c", "copy",
                                        "-f", "hash", "-"])

    assert audio_hash(src) == audio_hash(dst)


def test_incomplete_data_is_not_reported_as_saved(saved_job):
    src, dst, job = saved_job
    split.part_path(job, 1, "h264").write_bytes(b"truncated")
    assert split.saved_progress(src, dst) == pytest.approx(100 * 120 / 130)
    (job / "part000.json").write_text("{")
    assert split.saved_progress(src, dst) == 0
    src.write_bytes(b"different")
    assert split.saved_progress(src, dst) is None


def test_mismatches_do_not_discard_saved_parts_or_overwrite_the_source(saved_job, tmp_path):
    src, dst, job = saved_job
    part = split.part_path(job, 0, "h264")
    before = part.read_bytes()
    with pytest.raises(Explained, match="settings"):
        split.remaster_split(src, dst, tmp_path, config=RemasterConfig(codec="hevc"), gpus=[None])
    with pytest.raises(Explained, match="output path"):
        split.remaster_split(src, src, tmp_path, config=RemasterConfig(), gpus=[None])
    meta = json.loads((job / "job.json").read_text())
    meta["parts"][1][0] += 1
    (job / "job.json").write_text(json.dumps(meta))
    with pytest.raises(Explained, match="timing"):
        split.remaster_split(src, dst, tmp_path, config=RemasterConfig(), gpus=[None])
    assert part.read_bytes() == before and not dst.exists()
