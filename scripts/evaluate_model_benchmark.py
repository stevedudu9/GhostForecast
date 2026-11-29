"""Compute or retrieve local clean and outcome-shock model benchmark results."""

import argparse

from ghostforecast.comparison import DemoModelResults
from ghostforecast.data import load_demo_dataset
from ghostforecast.models import ModelId
from ghostforecast.scenarios import OutcomeShockSeverity


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", nargs="*", metavar="MODEL", help="seasonal_naive, auto_ets, auto_arima")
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
        result = results.evaluate(dataset, model_id)
        print(result.execution, flush=True)
        if result.run is None:
            complete = False
            continue
        print(f"  {result.run.run_id} clean MAE {result.run.summary.mae_mw:.12f} MW", flush=True)
        for severity in OutcomeShockSeverity:
            shock = results.shock(dataset, model_id, severity)
            print(f"  Shock {severity.value}% {shock.outcome.summary} in {shock.scoring_ms:.3f} ms", flush=True)
    if not complete:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
