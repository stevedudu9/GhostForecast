"""Prepare and verify the frozen 90% interval calibration artifacts."""

import argparse

from ghostforecast.calibration import CalibrationResults
from ghostforecast.comparison import DemoModelResults
from ghostforecast.data import load_demo_dataset
from ghostforecast.models import ModelId
from ghostforecast.survival import build_survival_matrix


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", nargs="*", metavar="MODEL", type=ModelId, help=", ".join(ModelId))
    parser.add_argument("--report", action="store_true", help="Score saved final runs and print interval metrics.")
    args = parser.parse_args()
    models = args.models or list(ModelId)
    dataset = load_demo_dataset()
    store = CalibrationResults()
    complete = True
    for model in models:
        print(f"Preparing calibration for {model}...", flush=True)
        result = store.prepare(dataset, model)
        print(result.execution, flush=True)
        profile = result.profile
        if profile:
            print(
                f"  {profile.run_id} | {profile.fold_count} origins, {profile.residual_count} residuals | "
                f"rank {profile.leads[0].rank}/{profile.leads[0].residual_count} per lead",
                flush=True,
            )
        else:
            complete = False
    if args.report:
        matrix = build_survival_matrix(dataset, DemoModelResults(), store)
        print("model,scenario,covered,scored,coverage_pct,deficit_pp,width_mw,winkler_mw,scoring_ms")
        for model in models:
            for scenario, evaluation in matrix.uncertainty[model].items():
                metrics = evaluation.metrics
                if metrics is None:
                    print(f"{model},{scenario},{evaluation.status}: {evaluation.reason}")
                    complete = False
                    continue
                print(
                    f"{model},{scenario},{metrics.covered_count},{metrics.score_count},"
                    f"{metrics.coverage_percent:.6f},{metrics.coverage_deficit_pp:.6f},"
                    f"{metrics.mean_width_mw:.6f},{metrics.mean_winkler_mw:.6f},{evaluation.scoring_ms:.3f}"
                )
    if not complete:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
