# AGENTS.md

These instructions apply to Kukkiri's Apple Silicon restoration paths.

- Use the project environment created by `Kukkiri.command`. Keep the Mac model selection and controls in `kukkiri/gui.py` consistent with the checks in `kukkiri/cli.py`. A fresh Mac profile defaults to kiyo-v4.
- When changing PyTorch or LTX dependencies, verify `torch.mps._host_alias_storage` and `torch._weight_int8pack_mm` on Metal. Keep the dependency pins in `pyproject.toml` and the launcher version check in sync.
- For MPS changes, run the relevant tests on an Apple GPU with pytest installed in the project environment. Check for skipped hardware tests before reporting Metal coverage.

```sh
.venv/bin/python -m pytest -q -rs tests/test_mac_ltx_gate.py tests/test_mps_ltx.py tests/test_mps_kiyo.py tests/test_mps_detector.py tests/test_profiles.py tests/test_sw_video.py
```

- For changes to LTX streaming or memory limits, check a real clip spanning multiple 96-frame windows. Verify frame count, audio preservation and memory pressure. See [the M4 measurements](NOTES.md#verification-and-limits).
- For Mac resume changes, run `.venv/bin/python -m pytest -q -rs tests/test_mac_resume.py tests/test_queue_order.py tests/test_sw_video.py`. Preserve the original job settings and interval across restarts. Keep saved sections intact if the source or settings no longer match. See [restore checkpoints](NOTES.md#apple-silicon-restore-checkpoints).
