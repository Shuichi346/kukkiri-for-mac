import numpy as np
import pytest
import torch

from kukkiri import detector


@pytest.mark.skipif(not torch.backends.mps.is_available(), reason="needs Apple GPU")
@pytest.mark.parametrize("height,width,res", [(1080, 1920, 384), (103, 157, 192), (1, 1, 8)])
def test_metal_resize_matches_pytorch_for_bgr_frames(monkeypatch, height, width, res):
    rng = np.random.default_rng(5)
    source = rng.integers(0, 256, (height, width + 1, 3), dtype=np.uint8)
    frames = [source[:, 1:], torch.from_numpy(source[:, :-1].copy())]
    assert detector._mps_resize_shader() is not None
    actual = detector._model_input(frames, "mps", res)
    monkeypatch.setattr(detector, "_mps_resize_shader", lambda: None)
    expected = detector._model_input(frames, "mps", res)
    torch.testing.assert_close(actual.cpu(), expected.cpu(), atol=2e-6, rtol=0)


@pytest.mark.parametrize("threshold", [0.5, 1.0])
def test_mask_selection_keeps_ranking_labels_and_empty_frames(threshold):
    pp = pytest.importorskip("rfdetr.models.postprocess").PostProcess(num_select=3, upsample_masks_to_image_size=False)
    if not hasattr(pp, "select_queries"):
        pytest.skip("older RF-DETR selects queries and masks together")

    # Two labels on the same query, tied scores, one empty frame, and a
    # query exactly on the threshold. Masks differ for each batch and query.
    pred = {
        "pred_logits": torch.tensor([[[1., 2.], [1., 4.]], [[-1., -2.], [0., -1.]], [[0., 3.], [2., -3.]]]),
        "pred_boxes": torch.tensor([[[0.3, 0.4, 0.2, 0.6], [0.9, 0.1, 0.4, 0.8]]] * 3),
        "pred_masks": torch.eye(6).reshape(3, 2, 2, 3),
    }
    sizes = torch.tensor([[1080, 1920], [720, 1280], [640, 360]])
    actual = detector._mps_grid_detections(pp, pred, sizes, threshold)
    expected = pp(pred, sizes, score_threshold=threshold)
    assert len(actual) == len(expected)
    for detections, row in zip(actual, expected):
        assert [d.label for d in detections] == row["labels"].tolist()
        assert [d.score for d in detections] == row["scores"].tolist()
        assert [list(d.box) for d in detections] == row["boxes"].int().tolist()
        for detection, mask in zip(detections, row["masks"]):
            np.testing.assert_array_equal(detection.mask, mask[0].numpy())
