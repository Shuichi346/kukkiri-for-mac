from types import SimpleNamespace

import pytest

from kukkiri import cli
from kukkiri.device import Device


class _Past(Exception):
    pass


def _run(monkeypatch, capsys, gb, full_frame=False, dependencies=True):
    from importlib.util import find_spec

    def check_dependency(name, package=None):
        if name in ("ltx_core", "ltx_pipelines"):
            return object() if dependencies else None
        return find_spec(name, package)

    monkeypatch.setattr(cli, "pick", lambda: Device.MPS)
    monkeypatch.setattr(cli, "_ram_gb", lambda: gb)
    monkeypatch.setattr("importlib.util.find_spec", check_dependency)

    def past(args):
        raise _Past

    monkeypatch.setattr(cli, "_live_problem", past)
    args = SimpleNamespace(model="kiyo-ltx-v1.2", vr=None, full_frame=full_frame)
    try:
        code = cli._restore(args)
    except _Past:
        code = "past"
    return code, capsys.readouterr().err


@pytest.mark.parametrize("gb", [8, 16, 23.9])
def test_a_mac_under_24_gb_is_refused(monkeypatch, capsys, gb):
    code, err = _run(monkeypatch, capsys, gb)
    assert code == 1 and "needs 24 GB" in err and "kiyo-v4" in err


@pytest.mark.parametrize("gb", [24, 32, 48, 64, 96, None, -1e-6])
def test_a_24_gb_mac_can_stream_the_weights(monkeypatch, capsys, gb):
    code, err = _run(monkeypatch, capsys, gb)
    assert code == "past" and "int8" in err


def test_missing_dependencies_are_reported_before_the_download(monkeypatch, capsys):
    code, err = _run(monkeypatch, capsys, 24, dependencies=False)
    assert code == 1 and "pip install" in err


def test_apple_silicon_uses_its_own_block_stream_even_with_discrete_card_overrides(monkeypatch):
    from kukkiri import remaster

    monkeypatch.setattr(remaster.device, "pick", lambda: Device.MPS)
    monkeypatch.setenv("KUKKIRI_LTX_STAGED", "1")
    monkeypatch.setenv("KUKKIRI_LTX_RESIDENT_BLOCKS", "48")
    assert not remaster._ltx_staged(big=True)
    assert remaster._ltx_resident_blocks() is None


def test_missing_shared_metal_storage_is_reported_before_the_download(monkeypatch, capsys):
    import torch

    monkeypatch.delattr(torch.mps, "_host_alias_storage", raising=False)
    code, err = _run(monkeypatch, capsys, 24)
    assert code == 1 and "Kukkiri.command" in err


def test_mps_budget_respects_ram_limit_and_explicit_pytorch_setting(monkeypatch):
    import torch

    from kukkiri import limits

    applied = []
    monkeypatch.setattr(torch.mps, "recommended_max_memory", lambda: 18 << 30)
    monkeypatch.setattr(torch.mps, "set_per_process_memory_fraction", applied.append)
    for name in (limits.RAM_ENV, limits.GPU_MEMORY_ENV, "PYTORCH_MPS_HIGH_WATERMARK_RATIO"):
        monkeypatch.delenv(name, raising=False)
    limits.limit_mps_memory(24)
    monkeypatch.setenv(limits.RAM_ENV, "16")
    limits.limit_mps_memory(24)
    monkeypatch.setenv("PYTORCH_MPS_HIGH_WATERMARK_RATIO", "0.25")
    limits.limit_mps_memory(24)
    assert applied == pytest.approx([8 / 18, 16 / 3 / 18])


def test_mps_memory_failure_retries_once_with_shorter_vae_tiles(monkeypatch):
    import torch

    from kukkiri import ltx

    restorer = ltx.LtxRestorer.__new__(ltx.LtxRestorer)
    restorer._mps = restorer._warming = True
    calls = []
    error = RuntimeError("MPS backend out of memory")

    def fail(_crops, _lead):
        calls.append(restorer._mps_tile_frames)
        raise error

    restorer._restore_canvas = fail
    monkeypatch.setattr(torch.mps, "empty_cache", lambda: calls.append("cleared"))
    with pytest.raises(RuntimeError, match="out of memory"):
        restorer.restore_canvas([])
    assert calls == [40, "cleared", 24]
    assert "Apple GPU" in cli._explain(error)


@pytest.mark.parametrize("ltx, budget", [(True, "1"), (False, "2")])
def test_apple_silicon_limits_queued_clips_and_frames(monkeypatch, ltx, budget):
    import os

    from kukkiri import remaster

    monkeypatch.setattr(remaster.device, "pick", lambda: Device.MPS)
    for name in remaster.AUTO_ENV:
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)
    remaster._kiyo_small_gpu(remaster.RemasterConfig(ltx=ltx))
    assert os.environ["KUKKIRI_PRIMARY_BATCH"] == "1"
    assert os.environ["KUKKIRI_FRAME_BUDGET_GB"] == budget
    monkeypatch.setenv("KUKKIRI_FRAME_BUDGET_GB", "1.5")
    remaster._kiyo_small_gpu(remaster.RemasterConfig(ltx=ltx))
    assert os.environ["KUKKIRI_FRAME_BUDGET_GB"] == "1.5"


@pytest.mark.parametrize("gb", [16, 24])
def test_check_reports_apple_gpu_for_ltx(monkeypatch, capsys, tmp_path, gb):
    import json

    from kukkiri import i18n

    monkeypatch.setattr(cli, "pick", lambda: Device.MPS)
    monkeypatch.setattr(cli, "_ram_gb", lambda: gb)
    if gb >= 24:
        monkeypatch.setattr(cli, "_mac_ltx_problem", lambda: None)
    assert cli._check(SimpleNamespace(model="kiyo-ltx-v1.2", weights=tmp_path, ffmpeg="ffmpeg")) == 0
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    row = next(item for item in rows if item["item"] == "{model} on this machine")
    monkeypatch.setattr(i18n, "_lang", "ja")
    detail = i18n.tr(row["detail"], **row["args"])
    if gb < 24:
        assert row["status"] == "fail" and "24 GB以上" in detail and "16 GB" in detail and "kiyo-v4" in detail
    else:
        assert row["status"] == "ok" and "Apple GPU (MPS)" in detail and "順次読み込み" in detail


def test_full_frame_is_refused_on_a_mac(monkeypatch, capsys):
    code, err = _run(monkeypatch, capsys, 96, full_frame=True)
    assert code == 1 and "--full-frame" in err


def test_a_mac_skips_the_warm_up_clips():
    import torch

    from kukkiri.ltx import LtxRestorer

    ltx = LtxRestorer.__new__(LtxRestorer)
    ran = []
    ltx._warm_clips = lambda n: ran.append(n)
    ltx.device = torch.device("mps")
    ltx.warm(96)
    assert ran == []
    ltx.device, ltx.compiled = torch.device("cpu"), False
    ltx.warm(96)
    assert ran == [96]
