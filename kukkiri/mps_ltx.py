"""Stream LTX checkpoint blocks into two alternating, CPU-visible Metal buffers."""

from __future__ import annotations

import errno
from concurrent.futures import Future, ThreadPoolExecutor
from functools import partial
from pathlib import Path
from typing import NamedTuple

import torch

from kukkiri import health


class Projection(NamedTuple):
    path: Path
    start: int
    layer: torch.nn.Module
    attribute: str
    tensor: torch.Tensor


_Reads = dict[Path, list[tuple[int, memoryview]]]


def _shared_buffer(size: int) -> tuple[torch.Tensor, memoryview]:
    buffer = torch.empty(size, device="mps", dtype=torch.int8)
    storage = torch.mps._host_alias_storage(buffer.untyped_storage())
    host = torch.empty(0, device="cpu", dtype=torch.int8).set_(storage)
    return buffer, memoryview(host.numpy())


def _read_block(reads: _Reads) -> None:
    import fcntl

    # Avoid filling the file cache with a fresh 13 GB scan on every step.
    for path, entries in reads.items():
        with open(path, "rb", buffering=0) as f:
            try:
                fcntl.fcntl(f, fcntl.F_NOCACHE, 1)
            except OSError as exc:
                # Network volumes and some external drives do not support this hint.
                if exc.errno not in (errno.EINVAL, errno.ENOTSUP, errno.ENOTTY):
                    raise
            for offset, dest in entries:
                f.seek(offset)
                while dest:
                    read = f.readinto(dest)
                    if not read:
                        raise ValueError(f"{path.name} is incomplete: download it again")
                    dest = dest[read:]


class _BlockReader:
    """Prefetch only the next block while the Apple GPU uses the current one."""

    def __init__(self, plans: list[_Reads]) -> None:
        self.plans = plans
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ltx-weights")
        self.pending: tuple[int, Future] | None = None

    def before_block(self, index: int, _module, _args) -> None:
        # CPU aliases bypass PyTorch's stream ordering. Finish GPU reads
        # before recycling a slot, and CPU writes before submitting the block.
        torch.mps.synchronize()
        ready = None
        if self.pending is not None:
            ready, future = self.pending
            self.pending = None
            future.result()
        if ready != index:
            # The first block or a restart after an interrupted forward pass.
            _read_block(self.plans[index])
        torch.mps.synchronize()
        health.set_progress("kiyo-ltx block", index + 1, len(self.plans))
        if index + 1 < len(self.plans):
            self.pending = index + 1, self.pool.submit(_read_block, self.plans[index + 1])


def stream_blocks(blocks: torch.nn.ModuleList, groups: list[list[Projection]]) -> None:
    """Bind projection views to two buffers, independent of transformer depth."""
    size = max(sum(item.tensor.nbytes for item in group) for group in groups)
    slots = [_shared_buffer(size) for _ in range(2)]
    plans = []
    for i, group in enumerate(groups):
        # Keep the checkpoint's order so reads within each file are sequential.
        buffer, host = slots[i % 2]
        reads: _Reads = {}
        offset = 0
        for path, start, layer, attr, tensor in sorted(group, key=lambda item: (item.path, item.start)):
            end = offset + tensor.nbytes
            setattr(layer, attr, buffer[offset:end].view(tensor.dtype).view_as(tensor))
            reads.setdefault(path, []).append((start, host[offset:end]))
            offset = end
        plans.append(reads)
    reader = _BlockReader(plans)
    for i, block in enumerate(blocks):
        block.register_forward_pre_hook(partial(reader.before_block, i))
