# Chronos-Bolt benchmark protocol

Frozen before any final-fold scoring. This protocol adds one pre-trained univariate model to the existing retrospective electricity benchmark. It does not change the dataset, the issue schedule, the calibration method or the stress configuration.

- **Variant and provenance.** Amazon `amazon/chronos-bolt-small`, revision `772f3d25d38aec6d914c8949dab4462e2d46f5d8`, with Apache-2.0 code and weights. Model safetensors SHA-256 `06a6a19bbe74bc10a9cd193bd4bf2bf638ae07f7e0d51653ae7ab8ea968a21dd`. Config SHA-256 `9ca0ebbe049ccebacb0546361e8aa728f0cf104cd18d1838d78d296aa317bd21`. Small was selected before evaluation. It has 47.7M FP32 parameters and a 190,888,824-byte weight file. The reviewed Tiny alternative has 8.65M parameters and 34,622,352 bytes. Use Small if it runs locally. The saved-forecast serving image fits neither variant.
- **Inference.** Amazon's `chronos-forecasting==2.3.2` native Bolt pipeline, PyTorch `2.10.0+cpu`, Transformers `4.57.6`, FP32, CPU, one inference and one interop thread, fixed seed 42 and deterministic algorithms. Use the most recent up-to-2,048 consecutive available hourly values at or before the existing cutoff. Historical outages use the same context rule after the existing causal forward-fill. The native direct forecast supports 64 steps and returns nine quantiles at 0.1 through 0.9. Request 25 steps from the cutoff, discard the unscored issue-boundary prediction and score the native 0.5 quantile on leads 1–24. No fitting, sampling, fine-tuning or native quantile display.
- **Calibration.** Use the same 30 earlier origins and 720 absolute errors. Use rank 28 of 30 per lead for nominal 90% symmetric intervals. Freeze these clean radii before evaluating 28 final origins and 672 scores; use them unchanged for every stress family. Report empirical performance with the existing temporal dependence and publication-lag caveats.
- **Pretraining overlap.** Amazon reports nearly 100 billion observations and the Chronos research includes public electricity datasets. The published sources do not establish the complete Bolt training composition or exclude EIA-930 ISO New England observations from this model's pretraining. The late-2024 evaluation period is retrospective and the exact pretraining date boundaries are unknown. Treat the comparison as a fixed-checkpoint retrospective replay, not proof of a strictly unseen series. No project data enters any training or fine-tuning step.
- **Replay.** Use `rtol=0, atol=0.02 MW` for cross-process/cross-CPU forecast comparison. Require exact equality for zero controls built from saved results. Do not choose a variant or revise this protocol based on final outcomes.

[Amazon source and license](https://github.com/amazon-science/chronos-forecasting) · [Pinned Small checkpoint](https://huggingface.co/amazon/chronos-bolt-small/tree/772f3d25d38aec6d914c8949dab4462e2d46f5d8) · [Tiny checkpoint](https://huggingface.co/amazon/chronos-bolt-tiny) · [Amazon Bolt overview](https://aws.amazon.com/blogs/machine-learning/fast-and-accurate-zero-shot-forecasting-with-chronos-bolt-and-autogluon/) · [Chronos research](https://openreview.net/forum?id=gerNCVqqtR)


## Five-model comparison

The frozen final evaluation matches 672 real demand observations per model and scenario. All MAEs and Winkler scores are in MW. The worst MAE is the maximum across the five nonzero presets. Both zero-stress controls exactly reproduce clean forecasts and scores.

| Model | Clean | +10% | +25% | Recent 6 h | Recent 24 h | Weekly 24 h | Worst | Breaches of 5 | Clean coverage | Clean Winkler | Clean run |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Weekly Seasonal Naive | 1,062.75 | 1,268.31 | 1,744.00 | 1,062.75 | 1,062.75 | 2,035.23 | 2,035.23 | 2 | 73.66% | 6,318.98 | 0.026 s |
| AutoETS | 2,496.69 | 2,178.75 | 1,822.39 | 1,802.74 | 2,411.92 | 2,500.63 | 2,500.63 | 0 | 88.54% | 7,828.15 | 212.30 s |
| AutoARIMA | 707.02 | 926.47 | 1,401.23 | 2,026.76 | 1,312.62 | 709.01 | 2,026.76 | 4 | 86.16% | 3,957.24 | 339.72 s |
| LightGBM | 715.48 | 954.66 | 1,429.18 | 1,711.61 | 1,109.00 | 730.57 | 1,711.61 | 4 | 79.76% | 4,375.85 | 10.82 s |
| Chronos-Bolt Small | **676.44** | **885.70** | **1,356.94** | 1,611.04 | 1,363.21 | **674.77** | **1,611.04** | 4 | 82.59% | **3,936.54** | 14.08 s |

The clean forecasting runtime for Chronos excludes checkpoint initialization. Other times are preserved from the original artifacts, so the numbers give an order of magnitude rather than a controlled cross-model timing experiment. The recent six- and 24-hour outages leave the weekly naive reference untouched. The 25% tolerance compares each model with its own clean MAE.

| Chronos-Bolt scenario | MAE (MW) | Relative change | Signed error (MW) | Coverage | Shortfall (pp) | Width (MW) | Winkler (MW) | Forecast run |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Clean | 676.44 | Reference | −159.58 | 82.59% | 7.41 | 2,454.78 | 3,936.54 | 14.08 s |
| Outcome +0% | 676.44 | 0.00% | −159.58 | 82.59% | 7.41 | 2,454.78 | 3,936.54 | Saved |
| Outcome +10% | 885.70 | +30.94% | −477.66 | 68.45% | 21.55 | 2,454.78 | 6,186.72 | Saved |
| Outcome +25% | 1,356.94 | +100.60% | −954.77 | 61.16% | 28.84 | 2,454.78 | 14,987.55 | Saved |
| Zero-hour outage | 676.44 | 0.00% | −159.58 | 82.59% | 7.41 | 2,454.78 | 3,936.54 | Saved |
| Recent 6 h outage | 1,611.04 | +138.16% | −1,348.48 | 40.77% | 49.23 | 2,454.78 | 16,348.57 | 14.17 s |
| Recent 24 h outage | 1,363.21 | +101.53% | +1,156.29 | 49.40% | 40.60 | 2,454.78 | 12,450.72 | 15.02 s |
| Weekly-reference 24 h outage | 674.77 | −0.25% | −62.80 | 83.33% | 6.67 | 2,454.78 | 3,909.19 | 11.50 s |

- Chronos led clean MAE by 30.58 MW over AutoARIMA and recorded the lowest absolute MAE on both frozen positive outcome shocks. Its own MAE still more than doubled in the +25% shock. [Local clean evidence](http://127.0.0.1:8080/#survival?model=chronos_bolt&scenario=clean) · [Local +25% evidence](http://127.0.0.1:8080/#survival?model=chronos_bolt&scenario=outcome_25)
- Chronos had the best worst-case MAE across the frozen presets, about 100.57 MW below LightGBM’s maximum. It breached tolerance in four of the five presets. For outages, weekly Seasonal Naive had lower MAE in both recent-outage cases, and Chronos had the lowest MAE in the weekly-reference outage. The effect of masking depends on which inputs are removed. [Local six-hour outage evidence](http://127.0.0.1:8080/#survival?model=chronos_bolt&scenario=outage_recent_6h)
- Chronos had the lowest clean Winkler score, but its 82.59% coverage was below nominal and below AutoETS and AutoARIMA on clean data. The six-hour outage dropped its coverage to 40.77%. Positive and negative signed errors indicate over- and underforecasting, respectively. [Local coverage evidence](http://127.0.0.1:8080/#survival?model=chronos_bolt&scenario=outage_recent_6h&metric=coverage)
- The smallest tested default-grid shock that breached Chronos’s tolerance was +5% on leads 1–24. MAE was 1,048.63 MW, up 55.02%, with 58.18% coverage. This identifies a grid cell, and the same grid cannot determine the threshold below its smallest positive severity. [Local vulnerability search](http://127.0.0.1:8080/#vulnerability)

## Offline reproduction

Run these commands from a full Git checkout with its Python 3.12 development dependencies installed as documented in the README. Store the model outside the Git tree. Independently verify the pinned files against the hashes above. The adapter repeats both hash checks, uses safetensors with remote model code disabled and never fetches weights.

```powershell
python -m pip install --index-url https://download.pytorch.org/whl/cpu "torch==2.10.0+cpu"
python -m pip install -r backend/requirements-chronos-cpu.txt
$env:PYTHONPATH = (Resolve-Path backend).Path
$env:HF_HUB_OFFLINE = "1"
$env:OMP_NUM_THREADS = "1"
$env:OPENBLAS_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
$revision = "772f3d25d38aec6d914c8949dab4462e2d46f5d8"
$checkpoint = (New-Item -ItemType Directory -Force ../chronos-bolt-small).FullName
foreach ($asset in @("config.json", "model.safetensors")) {
    curl.exe --fail --silent --show-error --location --output (Join-Path $checkpoint $asset) "https://huggingface.co/amazon/chronos-bolt-small/resolve/$revision/$asset"
    if ($LASTEXITCODE) { throw "Checkpoint download failed for $asset" }
}
python -m scripts.restore_stable_benchmark
python -m scripts.prepare_chronos --checkpoint $checkpoint --profile ../chronos-profile.json
python -m scripts.prepare_release
```

For a fresh timing run, start with the six generated Chronos model records absent. Preserve the original four-model records recovered from Git. Packaging the same records twice reproduces the same ZIP digest. A newly computed record includes run timing and can produce a different archive digest even when point forecasts agree; update the candidate deployment build digest when intentionally releasing a rebuilt archive.

On the measured Windows x64 CPU run, checkpoint initialization took 40.24 s including model-package import and hash verification. Peak resident memory was 433.1 MiB during initialization and 623.7 MiB during evaluation. Calibration took 15.77 s for 30 origins. Warm evaluations took 11.50–15.02 s per 28-origin run. In a separate CPU replay, the 28 direct adapter calls took 10.85 s total, with a median of 377 ms per origin. All 672 clean predictions matched exactly. These are offline preparation costs. Saved-demo requests load neither the checkpoint nor the inference packages.

## License and attribution

Amazon provides the pretrained checkpoint and the Chronos inference library under Apache-2.0. Transformers, Accelerate, Hugging Face Hub and Safetensors are Apache-2.0. PyTorch is BSD-style. The checked-in archive contains derived forecasts and calibration evidence, with no model weights. GhostForecast's code remains MIT. Codex implemented the Chronos integration. Kiro designed and implemented the original vulnerability-search milestone at `432664d`.

[Chronos license](https://github.com/amazon-science/chronos-forecasting/blob/main/LICENSE) · [PyTorch license](https://github.com/pytorch/pytorch/blob/main/LICENSE) · [Transformers license](https://github.com/huggingface/transformers/blob/main/LICENSE) · [Kiro contribution record](../.kiro/specs/vulnerability-search/tasks.md)
