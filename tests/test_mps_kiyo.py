import pytest
import torch
import torch.nn.functional as F
from torchvision.ops import deform_conv2d

from kukkiri.basicvsrpp_net import _prepare_motion, flow_warp
from kukkiri.mps_alignment import align


@pytest.mark.parametrize("backward", [False, True])
def test_batched_motion_matches_per_frame_warps_in_propagation_order(backward):
    generator = torch.Generator().manual_seed(5)
    flows = torch.randn(2, 5, 2, 7, 11, generator=generator)
    features = torch.randn(2, 4, 7, 11, generator=generator)
    motion = _prepare_motion(flows, backward)
    order = list(range(flows.size(1)))
    if backward:
        order.reverse()
    for previous, current in zip(order, order[1:]):
        flow = flows[:, current].movedim(1, -1)
        expected = flow_warp(features, flow)
        actual = F.grid_sample(features, motion.grid[:, current], align_corners=True)
        torch.testing.assert_close(actual, expected)
        pair = min(previous, current)
        second = flows[:, current] + flow_warp(flows[:, previous], flow)
        torch.testing.assert_close(motion.second_flow[:, pair], second)
        actual = F.grid_sample(features, motion.second_grid[:, pair], align_corners=True)
        torch.testing.assert_close(actual, flow_warp(features, second.movedim(1, -1)))


@pytest.mark.skipif(not torch.backends.mps.is_available(), reason="needs Apple Silicon")
def test_metal_alignment_matches_torchvision_with_noncontiguous_flows_and_padding():
    generator = torch.Generator().manual_seed(35)

    def random(*shape, scale=1.0):
        return (torch.randn(*shape, generator=generator) * scale).to(device="mps", dtype=torch.half)

    x = random(2, 128, 11, 17)
    predictions = random(2, 432, 11, 17, scale=0.2)
    flows = random(2, 3, 2, 11, 17)
    first, second = flows[:, 1], flows[:, 2]
    weight = random(64, 128, 3, 3, scale=0.03)
    bias = random(64, scale=0.1)
    a, b, mask = predictions.chunk(3, 1)
    offsets = torch.cat([
        10 * a.tanh() + first.flip(1).repeat(1, 72, 1, 1),
        10 * b.tanh() + second.flip(1).repeat(1, 72, 1, 1),
    ], 1)
    expected = deform_conv2d(x, offsets, weight, bias, padding=(1, 1), mask=mask.sigmoid())
    actual = align(x, predictions, first, second, weight, bias, 10)
    assert actual is not None and actual.shape == expected.shape
    error = (actual.float() - expected.float()).abs()
    assert error.mean().item() < 0.002
    assert error.max().item() < 0.04
