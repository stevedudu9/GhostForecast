"""Compute or retrieve local clean and outcome-shock model benchmark results."""

import argparse

from ghostforecast.comparison import DemoModelResults
from ghostforecast.data import load_demo_dataset
from ghostforecast.models import ModelId
from ghostforecast.outages import InputOutagePreset
from ghostforecast.scenarios import OutcomeShockSeverity


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", nargs="*", metavar="MODEL", help=", ".join(model.value for model in ModelId))
    parser.add_argument("--outage", type=InputOutagePreset, choices=list(InputOutagePreset), action="append")
    args = parser.parse_args()
    try:
        models = [ModelId(value) for value in args.models] or list(ModelId)
    except ValueError as error:
        parser.error(str(error))

    dataset = load_demo_dataset()
    results = DemoModelResults()
    complete = True
    for model_id in models:
        print(f"Evaluating {model_id.value}...", flush=True)
        if args.outage:
            for preset in args.outage:
                outage = results.historical_outage(dataset, model_id, preset)
                print(f"  {preset.value} {outage.execution}", flush=True)
                if outage.outcome is None:
                    complete = False
                    continue
                print(f"    {outage.outcome.summary}", flush=True)
                print(
                    f"    Clean signed error {outage.outcome.clean_signed_errors.mean_forecast_error_mw:+.6f} MW, "
                    f"outage signed error {outage.outcome.corrupted_signed_errors.mean_forecast_error_mw:+.6f} MW, "
                    f"scoring {outage.scoring_ms:.3f} ms",
                    flush=True,
                )
            continue
        result = results.evaluate(dataset, model_id)
        print(result.execution, flush=True)
        if result.run is None:
            complete = False
            continue
        print(f"  {result.run.run_id} clean MAE {result.run.summary.mae_mw:.12f} MW", flush=True)
        print(f"  Clean signed forecast error {result.signed_errors.mean_forecast_error_mw:+.6f} MW", flush=True)
        for severity in OutcomeShockSeverity:
            shock = results.shock(dataset, model_id, severity)
            print(f"  Shock {severity.value}% {shock.outcome.summary} in {shock.scoring_ms:.3f} ms", flush=True)
            affected = shock.diagnostics
            print(f"    All leads signed error {affected.stressed.mean_forecast_error_mw:+.6f} MW", flush=True)
            print(
                f"    Leads 7-12: MAE {shock.outcome.window_summary.stressed_mae_mw:.6f} MW, "
                f"signed error {affected.affected_stressed.mean_forecast_error_mw:+.6f} MW, "
                f"overforecasts {affected.affected_stressed.overforecast_count}/{affected.affected_stressed.score_count}, "
                f"absolute error fell on {affected.affected_improved_count}, rose on {affected.affected_worsened_count}",
                flush=True,
            )
    if not complete:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
