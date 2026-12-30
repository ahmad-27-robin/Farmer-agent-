import hashlib
import io
import json
import os
import re
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

import numpy as np
import torch
from huggingface_hub import hf_hub_download
from PIL import Image, UnidentifiedImageError
from safetensors.torch import load_file

if __package__:
    from .errors import ImageInputError
else:
    from errors import ImageInputError

MODEL_REPO = os.getenv("HF_MODEL_REPO", "ixrbhii/multicrop-disease-models")
MODEL_REVISION = os.getenv(
    "HF_MODEL_REVISION", "ac1536cdd3290ba5ab3b6d9c8149638500434e52"
)
MODEL_CACHE_SIZE = max(1, int(os.getenv("VISION_MODEL_CACHE_SIZE", "2")))
MAX_IMAGE_BYTES = 10_000_000
MAX_IMAGE_PIXELS = 25_000_000
CROP_MIN_CONFIDENCE = 0.60
NEW_CROP_OVERRIDE_CONFIDENCE = 0.80
DISEASE_MIN_CONFIDENCE = 0.45

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
torch.set_num_threads(max(1, int(os.getenv("VISION_TORCH_THREADS", "2"))))

_ORIGINAL_DETECTOR_CROPS = {
    "apple", "mango", "cashew", "cherry", "strawberry", "rose"
}
_CROP_ALIASES = {
    "castardapple": "custardapple",
    "pomegranate": "pomrgranet",
}
_NORMALIZE_CROP = re.compile(r"[^a-z0-9]+")


def _normal_crop_label(value: str) -> str:
    normalized = _NORMALIZE_CROP.sub("", value.casefold())
    return _CROP_ALIASES.get(normalized, normalized)


def _softmax_topk(logits: torch.Tensor, labels: list[str], count: int = 3) -> list[dict[str, Any]]:
    scores = torch.softmax(logits.float(), dim=-1)[0]
    indices = torch.argsort(scores, descending=True)[: min(count, len(labels))].tolist()
    return [{"label": labels[index], "score": float(scores[index].item())} for index in indices]


class MultiCropDiseaseRuntime:
    """Lazy, pinned-revision loader for the model card's two detectors and crop classifiers."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._repo_index: dict[str, Any] | None = None
        self._crop_config_paths: dict[str, str] = {}
        self._detectors: dict[str, tuple[torch.nn.Module, dict[str, Any]]] = {}
        self._disease_models: OrderedDict[str, tuple[torch.nn.Module, dict[str, Any]]] = OrderedDict()
        self._hf_home = Path(os.getenv("HF_HOME", "/hf-cache"))
        self._device = torch.device("cpu")

    def _download(self, filename: str) -> str:
        path = hf_hub_download(
            repo_id=MODEL_REPO,
            filename=filename,
            revision=MODEL_REVISION,
            cache_dir=str(self._hf_home),
        )
        index = self._load_index()
        expected_file = index.get(filename)
        if not expected_file or not expected_file.get("sha256"):
            raise RuntimeError(f"Pinned model index has no SHA-256 entry for {filename}")
        if expected_file.get("bytes") != os.path.getsize(path):
            raise RuntimeError(f"Integrity check failed for model file size {filename}")
        digest = hashlib.sha256()
        with open(path, "rb") as file:
            for block in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != expected_file["sha256"]:
            raise RuntimeError(f"Integrity check failed for model file {filename}")
        return path

    def _load_index(self) -> dict[str, Any]:
        if self._repo_index is None:
            index_path = hf_hub_download(
                repo_id=MODEL_REPO,
                filename="index.json",
                revision=MODEL_REVISION,
                cache_dir=str(self._hf_home),
            )
            with open(index_path, "r", encoding="utf-8") as file:
                data = json.load(file)
            self._repo_index = data.get("files", {})
            for filename in self._repo_index:
                if filename.endswith("/config.json") and not filename.startswith("detectors/"):
                    directory = filename.rsplit("/", 1)[0]
                    normalized = _normal_crop_label(directory)
                    if normalized in self._crop_config_paths:
                        raise RuntimeError(f"Duplicate crop classifier mapping for {directory}")
                    self._crop_config_paths[normalized] = directory
        return self._repo_index

    def _read_config(self, config_path: str) -> dict[str, Any]:
        config = json.loads(Path(self._download(config_path)).read_text(encoding="utf-8"))
        classes = config.get("classes")
        labels = config.get("labels", classes)
        if not isinstance(classes, list) or not classes or not all(isinstance(item, str) for item in classes):
            raise RuntimeError(f"Invalid class order in model config {config_path}")
        if not isinstance(labels, list) or len(labels) != len(classes) or not all(
            isinstance(item, str) for item in labels
        ):
            raise RuntimeError(f"Invalid display-label order in model config {config_path}")
        if config.get("image_size") != 224:
            raise RuntimeError(f"Unsupported image size in model config {config_path}")
        if config.get("mean") != [0.485, 0.456, 0.406] or config.get("std") != [
            0.229,
            0.224,
            0.225,
        ]:
            raise RuntimeError(f"Unsupported preprocessing metadata in model config {config_path}")
        return config

    def _load_model(self, config_path: str) -> tuple[torch.nn.Module, dict[str, Any]]:
        import timm

        config = self._read_config(config_path)
        weights_name = config_path.rsplit("/", 1)[0] + "/model.safetensors"
        if weights_name not in self._load_index():
            raise RuntimeError(f"Pinned model index has no weights for {config_path}")
        weights_path = self._download(weights_name)
        model = timm.create_model(
            config["arch"],
            pretrained=False,
            num_classes=len(config["classes"]),
        )
        weights = {key: value.float() for key, value in load_file(weights_path, device="cpu").items()}
        model.load_state_dict(weights, strict=True)
        model.eval()
        model.to(self._device)
        return model, config

    def _detector(self, detector_name: str) -> tuple[torch.nn.Module, dict[str, Any]]:
        with self._lock:
            if detector_name not in self._detectors:
                self._detectors[detector_name] = self._load_model(
                    f"detectors/{detector_name}/config.json"
                )
            return self._detectors[detector_name]

    def _disease_model(self, crop_label: str) -> tuple[torch.nn.Module, dict[str, Any], str] | None:
        self._load_index()
        folder = self._crop_config_paths.get(_normal_crop_label(crop_label))
        if not folder:
            return None
        if f"{folder}/model.safetensors" not in self._load_index():
            return None
        with self._lock:
            if folder in self._disease_models:
                model, config = self._disease_models.pop(folder)
                self._disease_models[folder] = (model, config)
                return model, config, folder
            config_path = f"{folder}/config.json"
            config = self._read_config(config_path)
            if config.get("kind") != "disease":
                return None
            model, config = self._load_model(config_path)
            self._disease_models[folder] = (model, config)
            while len(self._disease_models) > MODEL_CACHE_SIZE:
                self._disease_models.popitem(last=False)
            return model, config, folder

    @staticmethod
    def _prepare_image(image_bytes: bytes) -> torch.Tensor:
        if not image_bytes or len(image_bytes) > MAX_IMAGE_BYTES:
            raise ImageInputError("Image must be between 1 byte and 10 MB")
        try:
            image = Image.open(io.BytesIO(image_bytes))
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ImageInputError("Image dimensions exceed the safety limit")
            if image.format not in {"JPEG", "PNG", "WEBP"}:
                raise ImageInputError("Upload a readable JPEG, PNG, or WebP leaf photo")
            image = image.convert("RGB").resize((224, 224), Image.Resampling.BILINEAR)
        except ImageInputError:
            raise
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
            raise ImageInputError("Upload a readable JPEG, PNG, or WebP leaf photo") from error

        pixels = np.asarray(image, dtype=np.float32) / 255.0
        mean = np.asarray([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.asarray([0.229, 0.224, 0.225], dtype=np.float32)
        normalized = (pixels - mean) / std
        return torch.from_numpy(normalized.transpose(2, 0, 1).copy()).unsqueeze(0).to(torch.device("cpu"))

    def _predict_detector(self, detector_name: str, image: torch.Tensor) -> list[dict[str, Any]]:
        model, config = self._detector(detector_name)
        if config.get("kind") != "crop_detector":
            raise RuntimeError(f"{detector_name} is not a crop detector")
        with torch.inference_mode():
            logits = model(image)
        labels = config["labels"] if "labels" in config else config["classes"]
        return _softmax_topk(logits, labels)

    def predict(self, image_bytes: bytes) -> dict[str, Any]:
        image = self._prepare_image(image_bytes)
        started = time.perf_counter()
        original = self._predict_detector("original", image)
        added = self._predict_detector("new", image)
        if not original or not added:
            raise RuntimeError("Crop detectors returned no labels")

        added_crop = added[0]
        use_added = (
            _normal_crop_label(added_crop["label"]) not in _ORIGINAL_DETECTOR_CROPS
            and added_crop["score"] >= NEW_CROP_OVERRIDE_CONFIDENCE
        )
        crop_prediction = added_crop if use_added else original[0]
        crop_label = crop_prediction["label"]
        result: dict[str, Any] = {
            "model_repository": MODEL_REPO,
            "model_revision": MODEL_REVISION,
            "crop_label": crop_label,
            "crop_confidence": crop_prediction["score"],
            "crop_candidates": original[:3] if not use_added else added[:3],
            "crop_detector": "new" if use_added else "original",
            "condition_candidates": [],
            "crop_model_used": None,
            "status": "uncertain_crop",
            "message": "I could not confidently identify the crop. Try a clearer, closer leaf photo.",
            "inference_ms": 0,
        }
        if crop_prediction["score"] < CROP_MIN_CONFIDENCE:
            result["inference_ms"] = int((time.perf_counter() - started) * 1000)
            return result

        disease_model = self._disease_model(crop_label)
        if disease_model is None:
            result["status"] = "unsupported_crop"
            result["message"] = "This crop has no disease classifier in the selected model."
            result["inference_ms"] = int((time.perf_counter() - started) * 1000)
            return result

        model, config, crop_model_used = disease_model
        with torch.inference_mode():
            logits = model(image)
        condition_labels = config["labels"] if "labels" in config else config["classes"]
        conditions = _softmax_topk(logits, condition_labels)
        result["condition_candidates"] = conditions
        result["crop_model_used"] = crop_model_used
        if not conditions or conditions[0]["score"] < DISEASE_MIN_CONFIDENCE:
            result["status"] = "uncertain_condition"
            result["message"] = "The photo does not give a reliable condition match. Please try a clearer leaf photo."
        else:
            result["status"] = "screened"
            result["message"] = "These are visual screening candidates, not a confirmed diagnosis."
        result["inference_ms"] = int((time.perf_counter() - started) * 1000)
        return result


vision_runtime = MultiCropDiseaseRuntime()
