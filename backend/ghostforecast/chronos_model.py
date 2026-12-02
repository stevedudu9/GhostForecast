"""Offline Amazon Chronos-Bolt inference; never imported by the saved runtime."""

import hashlib
import os
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import numpy as np

from .model_ids import ModelId

MODEL_NAME = "amazon/chronos-bolt-small"
REVISION = "772f3d25d38aec6d914c8949dab4462e2d46f5d8"
WEIGHTS_SHA256 = "06a6a19bbe74bc10a9cd193bd4bf2bf638ae07f7e0d51653ae7ab8ea968a21dd"
CONFIG_SHA256 = "9ca0ebbe049ccebacb0546361e8aa728f0cf104cd18d1838d78d296aa317bd21"
CONTEXT_HOURS = 2048
NATIVE_HORIZON = 64
SEED = 42
DEPENDENCIES = {
    "chronos-forecasting": "2.3.2",
    "torch": "2.10.0+cpu",
    "transformers": "4.57.6",
}
SETTINGS = (
    ("checkpoint", MODEL_NAME), ("revision", REVISION), ("weights_sha256", WEIGHTS_SHA256),
    ("config_sha256", CONFIG_SHA256), ("context_hours", CONTEXT_HOURS),
    ("quantile", "0.5"), ("dtype", "float32"), ("device", "cpu"),
    ("threads", 1), ("seed", SEED),
)


class ChronosError(RuntimeError):
    """An actionable Chronos preparation or inference failure."""


def verify_checkpoint(directory: Path) -> None:
    for name, expected in (("config.json", CONFIG_SHA256), ("model.safetensors", WEIGHTS_SHA256)):
        try:
            with (directory / name).open("rb") as asset:
                actual = hashlib.file_digest(asset, "sha256").hexdigest()
        except OSError as error:
            raise ChronosError("The pinned Chronos checkpoint is missing. Prepare the local checkpoint first.") from error
        if actual != expected:
            raise ChronosError("The Chronos checkpoint checksum does not match the pinned revision.")


@lru_cache(maxsize=1)
def load_pipeline(directory: Path):
    verify_checkpoint(directory)
    try:
        for package, expected in DEPENDENCIES.items():
            if version(package) != expected:
                raise ChronosError(f"Local Chronos requires {package}=={expected}.")
    except PackageNotFoundError as error:
        raise ChronosError("Install the optional pinned local Chronos inference dependencies first.") from error

    try:
        import torch
        from chronos import ChronosBoltPipeline

        torch.set_num_threads(1)
        torch.set_num_interop_threads(1)
        torch.manual_seed(SEED)
        torch.use_deterministic_algorithms(True)
        pipeline = ChronosBoltPipeline.from_pretrained(
            str(directory), device_map="cpu", dtype=torch.float32,
            local_files_only=True, use_safetensors=True, trust_remote_code=False,
        )
        pipeline.model.eval()
        return pipeline
    except Exception as error:
        raise ChronosError("The pinned Chronos checkpoint could not initialize on CPU.") from error


@dataclass(frozen=True)
class ChronosAdapter:
    model_id = ModelId.CHRONOS_BOLT
    label = "Chronos-Bolt Small"
    # Zero indicates no explicitly configured seasonal period.
    season_hours = 0
    settings = SETTINGS

    def predict(self, available_history: Sequence[float], steps: int, *, history_end: datetime) -> np.ndarray:
        if not 1 <= steps <= NATIVE_HORIZON:
            raise ChronosError("The forecast exceeds the native Chronos-Bolt horizon.")
        context = np.asarray(available_history[-CONTEXT_HOURS:], dtype=np.float32)
        if context.size == 0 or context.ndim != 1 or not np.isfinite(context).all():
            raise ChronosError("Chronos requires finite, consecutive available observations.")
        directory = os.environ.get("GHOSTFORECAST_CHRONOS_MODEL_DIR")
        if not directory:
            raise ChronosError("Chronos is precomputed. Set GHOSTFORECAST_CHRONOS_MODEL_DIR for local inference.")
        pipeline = load_pipeline(Path(directory).resolve())

        try:
            import torch

            with torch.inference_mode():
                quantiles, _ = pipeline.predict_quantiles(
                    torch.from_numpy(context), prediction_length=steps, quantile_levels=[0.5],
                )
            predictions = quantiles.detach().cpu().numpy()
        except Exception as error:
            raise ChronosError("Chronos inference failed for this forecast origin.") from error
        if predictions.shape != (1, steps, 1) or not np.isfinite(predictions).all():
            raise ChronosError("Chronos returned an incomplete or non-finite median forecast.")
        return predictions[0, :, 0].astype(float)
