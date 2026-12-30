from __future__ import annotations

import io
import json

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("numpy")
pytest.importorskip("PIL")

from PIL import Image

from vision_service import model_runtime


class FakeClassifier:
    def __init__(self, logits: list[float]) -> None:
        self.logits = torch.tensor([logits], dtype=torch.float32)

    def __call__(self, _image):
        return self.logits


def _png(color: tuple[int, int, int] = (128, 128, 128)) -> bytes:
    image = Image.new("RGB", (20, 12), color)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _make_runtime(monkeypatch, *, original, added, classifier_logits=None, classifier="Apple"):
    runtime = model_runtime.MultiCropDiseaseRuntime()
    monkeypatch.setattr(runtime, "_prepare_image", lambda _content: "prepared")
    monkeypatch.setattr(
        runtime,
        "_predict_detector",
        lambda detector, _image: original if detector == "original" else added,
    )
    model = FakeClassifier(classifier_logits or [3.0, 1.0, 0.0])
    monkeypatch.setattr(
        runtime,
        "_disease_model",
        lambda _crop: (model, {"classes": ["Healthy", "Spot", "Blight"]}, classifier)
        if classifier_logits is not None or classifier == "Apple"
        else None,
    )
    return runtime


def test_preprocessing_resizes_rgb_and_normalizes_channels() -> None:
    tensor = model_runtime.MultiCropDiseaseRuntime._prepare_image(_png())
    assert tuple(tensor.shape) == (1, 3, 224, 224)
    expected = torch.tensor([(128 / 255 - 0.485) / 0.229, (128 / 255 - 0.456) / 0.224, (128 / 255 - 0.406) / 0.225])
    assert torch.allclose(tensor[0, :, 112, 112], expected, atol=1e-5)


@pytest.mark.parametrize("image_bytes", [b"not an image", b""])
def test_preprocessing_rejects_invalid_or_empty_images(image_bytes: bytes) -> None:
    with pytest.raises(model_runtime.ImageInputError):
        model_runtime.MultiCropDiseaseRuntime._prepare_image(image_bytes)


def test_preprocessing_rejects_non_supported_image_format() -> None:
    image = Image.new("RGB", (8, 8), (0, 0, 0))
    buffer = io.BytesIO()
    image.save(buffer, format="TIFF")
    with pytest.raises(model_runtime.ImageInputError, match="JPEG, PNG, or WebP"):
        model_runtime.MultiCropDiseaseRuntime._prepare_image(buffer.getvalue())


def test_new_detector_only_overrides_for_added_crop_at_threshold(monkeypatch) -> None:
    runtime = _make_runtime(
        monkeypatch,
        original=[{"label": "Apple", "score": 0.94}],
        added=[{"label": "Maize", "score": 0.80}],
        classifier_logits=[4.0, 1.0, 0.0],
        classifier="Maize",
    )
    result = runtime.predict(b"mocked-image")
    assert result["crop_detector"] == "new"
    assert result["crop_label"] == "Maize"
    assert result["status"] == "screened"


def test_added_detector_does_not_override_crop_in_original_label_set(monkeypatch) -> None:
    runtime = _make_runtime(
        monkeypatch,
        original=[{"label": "Apple", "score": 0.77}],
        added=[{"label": "Apple", "score": 0.99}],
        classifier_logits=[4.0, 1.0, 0.0],
    )
    result = runtime.predict(b"mocked-image")
    assert result["crop_detector"] == "original"
    assert result["crop_label"] == "Apple"


def test_low_crop_confidence_abstains_before_classifier(monkeypatch) -> None:
    runtime = _make_runtime(
        monkeypatch,
        original=[{"label": "Apple", "score": 0.599}],
        added=[{"label": "Maize", "score": 0.70}],
    )
    result = runtime.predict(b"mocked-image")
    assert result["status"] == "uncertain_crop"
    assert result["condition_candidates"] == []


def test_low_condition_score_abstains(monkeypatch) -> None:
    runtime = _make_runtime(
        monkeypatch,
        original=[{"label": "Apple", "score": 0.90}],
        added=[{"label": "Maize", "score": 0.60}],
        classifier_logits=[0.0, 0.0, 0.0],
    )
    result = runtime.predict(b"mocked-image")
    assert result["status"] == "uncertain_condition"
    assert result["condition_candidates"][0]["score"] == pytest.approx(1 / 3)


def test_unknown_crop_abstains_as_unsupported(monkeypatch) -> None:
    runtime = _make_runtime(
        monkeypatch,
        original=[{"label": "Apple", "score": 0.58}],
        added=[{"label": "Pepper", "score": 0.91}],
    )
    monkeypatch.setattr(runtime, "_disease_model", lambda _crop: None)
    result = runtime.predict(b"mocked-image")
    assert result["crop_label"] == "Pepper"
    assert result["status"] == "unsupported_crop"
    assert result["condition_candidates"] == []


@pytest.mark.parametrize(
    ("crop", "folder"),
    [("Castard_apple", "Custard_apple"), ("pomegranate", "pomrgranet")],
)
def test_crop_aliases_resolve_only_to_indexed_classifier(monkeypatch, crop, folder) -> None:
    runtime = model_runtime.MultiCropDiseaseRuntime()
    runtime._repo_index = {
        f"{folder}/config.json": {"sha256": "unused", "bytes": 1},
        f"{folder}/model.safetensors": {"sha256": "unused", "bytes": 1},
    }
    runtime._crop_config_paths[model_runtime._normal_crop_label(folder)] = folder
    monkeypatch.setattr(runtime, "_read_config", lambda _path: {"kind": "disease"})
    marker_model = object()
    monkeypatch.setattr(runtime, "_load_model", lambda _path: (marker_model, {"kind": "disease"}))
    assert runtime._disease_model(crop) == (marker_model, {"kind": "disease"}, folder)


def test_mulberry_variety_classifier_is_never_loaded_as_disease(monkeypatch) -> None:
    runtime = model_runtime.MultiCropDiseaseRuntime()
    runtime._repo_index = {"Mulberry/config.json": {"sha256": "unused", "bytes": 1}}
    runtime._crop_config_paths["mulberry"] = "Mulberry"
    monkeypatch.setattr(runtime, "_read_config", lambda _path: {"kind": "variety"})
    monkeypatch.setattr(runtime, "_load_model", lambda _path: pytest.fail("variety weights must not load"))
    assert runtime._disease_model("Mulberry") is None


def test_model_config_requires_explicit_order_and_expected_preprocessing(tmp_path, monkeypatch) -> None:
    runtime = model_runtime.MultiCropDiseaseRuntime()
    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "classes": ["A", "B"],
                "labels": ["First", "Second"],
                "image_size": 224,
                "mean": [0.485, 0.456, 0.406],
                "std": [0.229, 0.224, 0.225],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(runtime, "_download", lambda _filename: str(config_path))
    config = runtime._read_config("crop/config.json")
    assert config["labels"] == ["First", "Second"]
    config["labels"].pop()
    config_path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(RuntimeError, match="display-label order"):
        runtime._read_config("crop/config.json")
