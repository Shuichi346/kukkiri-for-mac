import pytest
import torch
from safetensors.torch import save_file

from kukkiri import ltx


requires_mps = pytest.mark.skipif(not torch.backends.mps.is_available(), reason="needs Apple Silicon")


def test_block_reader_checks_short_files_even_when_the_cache_hint_is_unsupported(tmp_path, monkeypatch):
    import errno

    from kukkiri.mps_ltx import _read_block

    fcntl = pytest.importorskip("fcntl")

    def unsupported(*args):
        raise OSError(errno.ENOTSUP, "unsupported hint")

    monkeypatch.setattr(fcntl, "F_NOCACHE", 48, raising=False)
    monkeypatch.setattr(fcntl, "fcntl", unsupported)
    path = tmp_path / "block"
    path.write_bytes(b"abcd1234")
    buf = memoryview(bytearray(6))
    _read_block({path: [(1, buf[:3]), (5, buf[3:])]})
    assert bytes(buf) == b"bcd234"
    with pytest.raises(ValueError, match="incomplete"):
        _read_block({path: [(3, buf)]})


@pytest.mark.parametrize("device", ["cpu", pytest.param("mps", marks=requires_mps)])
@pytest.mark.parametrize("strength", [0.0, 0.85, 1.0])
def test_file_backed_projection_matches_linear_with_adapter(tmp_path, device, strength):
    generator = torch.Generator().manual_seed(42)
    weight = torch.randint(-127, 128, (64, 128), generator=generator, dtype=torch.int8)
    scale = torch.rand(64, generator=generator) * 0.001
    bias = torch.randn(64, generator=generator).bfloat16()
    a = (torch.randn(8, 128, generator=generator) * 0.1).bfloat16()
    b = (torch.randn(64, 8, generator=generator) * 0.1).bfloat16()
    x = torch.randn(2, 128, 32, generator=generator).bfloat16().transpose(1, 2)
    path = tmp_path / "base.safetensors"
    adapter = tmp_path / "adapter.safetensors"
    save_file({"proj.weight": weight, "proj.weight_scale": scale, "proj.bias": bias}, path)
    save_file({"diffusion_model.proj.lora_A.weight": a, "diffusion_model.proj.lora_B.weight": b}, adapter)
    state = ltx._mps_weights(path, torch.device(device))
    unmerged = {}
    if strength:
        ltx._merge_adapter(state, adapter, strength, torch.device(device), unmerged)
    layer = ltx.MpsInt8Linear(128, 64, True)
    layer.load_state_dict({k.removeprefix("proj."): v for k, v in state.items()}, assign=True)
    if strength:
        layer.lora_a, layer.lora_b = unmerged["proj"]
        layer.lora_scale = strength
    assert layer.weight.device.type == "cpu" and layer.weight.dtype == torch.int8
    assert layer.weight_scale.device.type == device
    expected = x.float() @ (weight * scale[:, None] + strength * b.float() @ a.float()).t() + bias
    with torch.inference_mode():
        result = layer(x.to(device)).cpu()
    assert result.shape == expected.shape and result.dtype == x.dtype
    assert (result.float() - expected).norm() < 0.01 * expected.norm()
    assert torch.equal(layer.weight, weight)


@requires_mps
@pytest.mark.parametrize("with_adapter", [False, True])
def test_shared_block_reloads_correct_weights_at_each_offset(tmp_path, with_adapter):
    pytest.importorskip("ltx_core")
    blocks = torch.nn.ModuleList([
        torch.nn.Sequential(ltx.MpsInt8Linear(64, 64, False), ltx.MpsInt8Linear(64, 64, False))
        for _ in range(3)
    ])
    path = tmp_path / "transformer.safetensors"
    adapter = tmp_path / "adapter.safetensors" if with_adapter else None
    eye = torch.eye(64, dtype=torch.int8)
    weights, factors = {}, {}
    for i, block in enumerate(blocks):
        for j, layer in enumerate(block):
            key = f"transformer_blocks.{i}.{j}.weight"
            weights[key] = eye * (2 * i + j + 1)
            layer.weight.zero_()
            layer.weight_scale = torch.ones(64, device="mps")
            if adapter and j == 0:
                prefix = "diffusion_model." + key.removesuffix(".weight")
                factors[prefix + ".lora_A.weight"] = eye.bfloat16()
                factors[prefix + ".lora_B.weight"] = eye.bfloat16() * (i + 1)
                layer.lora_a = torch.zeros_like(eye, dtype=torch.bfloat16)
                layer.lora_b = torch.zeros_like(layer.lora_a)
                layer.lora_scale = 0.5
    save_file(weights, path)
    if adapter:
        save_file(factors, adapter)
    with open(path, "rb") as f:
        header, _, base = ltx._header(f)
    offsets = {name: base + info["data_offsets"][0] for name, info in header.items()}
    ltx._prepare_mps_blocks(blocks, path, offsets, adapter)
    x = torch.ones(1, 32, 64, device="mps", dtype=torch.bfloat16)
    with torch.inference_mode():
        results = [blocks[i](x) for i in (0, 1, 2, 0, 0, 1, 2)]
    expected = (3, 16, 39, 3, 3, 16, 39) if adapter else (2, 12, 30, 2, 2, 12, 30)
    for result, factor in zip(results, expected):
        torch.testing.assert_close(result.cpu(), x.cpu() * factor)
