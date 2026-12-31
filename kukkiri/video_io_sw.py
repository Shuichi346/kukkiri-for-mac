from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from kukkiri.errors import FFmpegError, SourceTruncated
from kukkiri.tools import tool
from kukkiri.video_io import FROM_BGR, TO_BGR, _packet_times, encoder_args, frame_rate_mode, probe
from kukkiri.video_io_gpu import SharedFrameStore

TAIL_S = 3.0
REORDERED = 2


def _lost_at_end(video: Path, lost: int, fps: float) -> bool:
    try:
        length = probe(video)["video_duration"]
        for part in (["-read_intervals", f"{max(0.0, length - TAIL_S):.3f}%+{length + 1:.3f}"], []):
            proc = subprocess.run([tool("ffprobe"), "-v", "quiet", "-select_streams", "v:0", *part, "-show_entries",
                                   "frame=best_effort_timestamp_time:stream=start_time", "-of", "json", str(video)],
                                  capture_output=True, encoding="utf-8", errors="replace")
            j = json.loads(proc.stdout, strict=False)
            times = sorted(float(f["best_effort_timestamp_time"]) for f in j.get("frames", []))
            if times:
                break
        n = round((float(j["streams"][0]["start_time"]) + length - times[0]) * fps)
    except (OSError, FFmpegError, ValueError, LookupError):
        return False
    missing = set(range(n)) - {round((t - times[0]) * fps) for t in times}
    return len(times) + lost == n and len(missing) == lost and min(missing) >= n - lost - REORDERED


def _resize_frame(frame: np.ndarray, size: tuple[int, int]) -> torch.Tensor:
    """Downsample a decoded BGR frame, retaining PyTorch's nearest-even rounding."""
    h, w = size
    if sys.platform == "darwin" and frame.shape[:2] == (2 * h, 2 * w):
        import cv2

        # 4K to 1080p. Keep the four-pixel sum exact until the final conversion.
        # Short strips avoid a full-resolution float buffer on unified memory.
        out = np.empty((h, w, 3), dtype=np.uint8)
        for start in range(0, h, 64):
            end = min(start + 64, h)
            strip = np.multiply(frame[2 * start:2 * end], 4, dtype=np.uint16)
            sums = cv2.resize(strip, (w, end - start), interpolation=cv2.INTER_AREA)
            cv2.convertScaleAbs(sums, dst=out[start:end], alpha=0.25)
        return torch.from_numpy(out)
    x = torch.from_numpy(frame)[None].permute(0, 3, 1, 2).float()
    y = F.interpolate(x, size=size, mode="area").round_().clamp_(0, 255)
    return y.to(torch.uint8)[0].permute(1, 2, 0).contiguous()


class FfmpegFrameStore(SharedFrameStore):

    def __init__(self, video: Path, batch: int = 8, scale_to: tuple[int, int] | None = None,
                 budget_bytes: int = 6 << 30, min_window: int = 256, stride: int = 1, ffmpeg: str = "ffmpeg",
                 start: int = 0, end: int | None = None):
        info = probe(video)
        self.video, self.ffmpeg, self.stride, self.device, self.batch = video, ffmpeg, stride, "cpu", batch
        self._src_hw = self.hw = (info["height"], info["width"])
        self._expected, self._src_fps = info["nb_frames"], info["fps"]
        total = info["nb_frames"] or round(info["fps"] * info["duration"])
        self._first, self._end = -(-start // stride) * stride, end
        self.n = len(range(self._first, total if end is None else end, stride))
        self.fps = info["fps"] / stride
        self.scale_to = None if scale_to is None or tuple(scale_to) == self.hw else tuple(scale_to)
        if self.scale_to is not None:
            self.hw = self.scale_to
        self.max_window = max(min_window, int(budget_bytes // (self.hw[0] * self.hw[1] * 3)))
        self._buf: dict = {}
        self._cv = threading.Condition()
        self._head = self._low = self.decoded = 0
        self._done = False
        self._stopped = False

    def _seek_time(self) -> float | None:
        if not self._first:
            return None
        # Use the cached presentation order, including variable frame rates and
        # non-zero stream starts. Incomplete indices need frame-count trimming.
        try:
            pts = _packet_times(self.video)
        except (OSError, subprocess.CalledProcessError, ValueError):
            return None
        if (self._expected and len(pts) != self._expected) or self._first >= len(pts) or pts[0] < 0:
            return None
        if pts[self._first] <= pts[self._first - 1]:
            return None
        return pts[self._first]

    def _batches(self):
        h, w = self._src_hw
        hw = ["-hwaccel", "videotoolbox"] if sys.platform == "darwin" else []
        if self._end is not None and self._first >= self._end:
            return
        at = self._seek_time()
        seek = ["-seek_timestamp", "1", "-ss", f"{at:.6f}"] if at is not None else []
        trim = f"trim=start_frame={self._first}," if self._first and not seek else ""
        limit = ["-frames:v", str(self._end - self._first)] if self._end is not None else []
        cmd = [self.ffmpeg, "-loglevel", "error", *hw, "-noautorotate", *seek, "-i", str(self.video), "-map", "0:v:0",
               *frame_rate_mode(self.ffmpeg, "passthrough"), "-vf", trim + TO_BGR, *limit, "-f", "rawvideo", "-"]
        err = tempfile.TemporaryFile()
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, bufsize=0)
        got = 0
        try:
            while True:
                buf = np.empty((self.batch, h, w, 3), np.uint8)
                mv, off = memoryview(buf).cast("B"), 0
                while off < buf.nbytes:
                    k = p.stdout.readinto(mv[off:])
                    if not k:
                        break
                    off += k
                n = off // (h * w * 3)
                got += n
                if n:
                    yield buf[:n]
                if n < self.batch:
                    break
            rc = p.wait()
            err.seek(0)
            why = err.read().decode(errors="replace")[-2000:]
            if not got:
                raise FFmpegError(f"no frames could be read from {self.video.name} ({rc}): {why}")
            expected = self._end if self._end is not None else self._expected
            lost = expected - (self._first + got)
            if (rc or why) and lost > 0:
                if expected != self._expected or lost > 2 or not _lost_at_end(self.video, lost, self._src_fps):
                    raise SourceTruncated(self._first + got, expected, self._src_fps)
        finally:
            if p.poll() is None:
                p.kill()
            p.stdout.close()
            p.wait()
            err.close()

    def iter_batches(self):
        src = self._first
        try:
            for batch in self._batches():
                keep = range(-src % self.stride, len(batch), self.stride)
                src += len(batch)
                if not keep:
                    continue
                with self._cv:
                    while self._head - self._low > self.max_window and not self._stopped:
                        self._cv.wait(timeout=0.5)
                if self._stopped:
                    return
                if self.scale_to is None:
                    out = [torch.from_numpy(batch[k].copy()) for k in keep]
                else:
                    out = [_resize_frame(batch[k], self.scale_to) for k in keep]
                with self._cv:
                    for t in out:
                        self._buf[self._head] = t
                        self._head += 1
                    self.decoded = self._head
                    self._cv.notify_all()
                yield out
        finally:
            with self._cv:
                self._done = True
                self.n = self._head
                self._cv.notify_all()


class FfmpegVideoWriter:

    def __init__(self, width: int, height: int, fps: float, qp: int, stream, max_bitrate: int | None = None,
                 idr_period: int | None = None, ffmpeg: str = "ffmpeg", codec: str = "h264"):
        enc = encoder_args(codec, qp, max_bitrate)
        cmd = [ffmpeg, "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}", "-r", f"{fps:.6f}",
               "-i", "-", "-vf", FROM_BGR, *enc,
               "-bf", "0", *(["-g", str(idr_period)] if idr_period else []), "-f", codec, "-"]
        self._err = tempfile.TemporaryFile()
        self._p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=stream, stderr=self._err)
        self.n = 0

    def write(self, frame_bgr: torch.Tensor) -> None:
        try:
            self._p.stdin.write(np.ascontiguousarray(frame_bgr.cpu().numpy()).data)
        except OSError:
            raise FFmpegError(self._errors()) from None
        self.n += 1

    def close(self) -> None:
        try:
            self._p.stdin.close()
        except OSError:
            pass
        if self._p.wait() != 0:
            raise FFmpegError(self._errors())

    def _errors(self) -> str:
        rc = self._p.wait()
        self._err.seek(0)
        return f"ffmpeg encoder ended ({rc}): " + self._err.read().decode(errors="replace")[-2000:]

    def abort(self) -> None:
        self._p.kill()
        self._p.wait()
