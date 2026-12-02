"""Deterministic audit of the saved survival matrix, with no fitting dependencies."""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, replace
from math import fsum, isfinite
import re
from typing import Protocol


PATH = "/api/v1/demo/investigator"
QUESTIONS = (
    "reliability", "model_failure", "outages", "intervals", "vulnerability",
)
PRIORITIES = {
    "clean_accuracy": "Lowest clean MAE",
    "worst_stressed_accuracy": "Lowest worst-case stressed MAE",
    "uncertainty": "Smallest worst coverage shortfall",
    "efficiency": "Shortest recorded clean evaluation",
    "scenario": "Lowest MAE under the selected scenario",
}
GROUPS = {
    "stress": "Worst stress scenarios",
    "breaches": "Tolerance breaches",
    "coverage": "Interval coverage shortfalls",
    "bias": "Directional errors",
    "tradeoffs": "Accuracy, robustness and runtime",
    "gaps": "Evidence gaps",
}
ASSUMPTIONS = (
    "Results use the pinned retrospective electricity snapshot and its assumed publication lag.",
    "The frozen disruptions are sensitivity tests. They cannot establish causality or how likely a disruption is.",
    "Coverage is empirical. Time dependence and distribution shifts weaken classical conformal guarantees.",
    "Recommendations describe this benchmark and the selected priority. They require fresh validation before operational use.",
)


class InvalidInvestigation(ValueError):
    pass


@dataclass(frozen=True)
class Investigation:
    question: str = "reliability"
    priority: str = "worst_stressed_accuracy"
    model: str = "seasonal_naive"
    scenario: str = "outage_recent_24h"
    mode: str = "deterministic"
    search_id: str | None = None


@dataclass(frozen=True)
class Finding:
    id: str
    kind: str
    title: str
    text: str
    sources: tuple[str, ...] = ()


class ExplanationProvider(Protocol):
    def select(self, *, question: str, findings: tuple[Finding, ...]) -> object:
        """Return {'finding_ids': [...]} using only the offered IDs, in display order."""


def parse_investigation(
    pairs: Iterable[tuple[str, str]], models: Iterable[str], scenarios: Iterable[str],
) -> Investigation:
    allowed = {"question": QUESTIONS, "priority": PRIORITIES, "model": set(models),
               "scenario": set(scenarios), "mode": ("deterministic", "provider")}
    values = {}
    for key, value in pairs:
        if key == "search_id" and key not in values and re.fullmatch(r"[0-9a-f]{64}", value):
            values[key] = value
            continue
        if key in values or key not in allowed or value not in allowed[key]:
            raise InvalidInvestigation("Choose a supported question, priority, model, scenario and explanation mode.")
        values[key] = value
    if "search_id" in values and values.get("question") != "vulnerability":
        raise InvalidInvestigation("Search evidence requires the vulnerability question.")
    default_priority = {"intervals": "uncertainty", "model_failure": "scenario"}.get(values.get("question"))
    if default_priority:
        values.setdefault("priority", default_priority)
    return Investigation(**values)


def _finite(value: object) -> bool:
    return type(value) in (int, float) and isfinite(value)


@dataclass(frozen=True)
class Evidence:
    model_id: str
    model_label: str
    scenario_id: str
    scenario_label: str
    run_id: str | None
    score_count: int
    status: str
    scores: dict | None
    interval: dict | None
    evaluation_ms: float | None
    issue_at: str | None = None
    diagnostics: dict | None = None

    @property
    def id(self) -> str:
        cell = f"{self.model_id}:{self.scenario_id}"
        return f"{cell}:{self.issue_at}" if self.issue_at else cell


def _evidence(matrix: dict, row: dict, scenario: dict, cell: dict) -> Evidence:
    run_id = cell.get("run_id")
    expected = matrix["expected_score_count"]
    scores = cell.get("scores")
    if (cell["status"] != "ready" or not run_id or cell["score_count"] != expected or not scores
            or not all(_finite(scores.get(metric)) for metric in ("mae_mw", "clean_mae_mw", "signed_error_mw"))):
        scores = None
    summary = matrix.get("uncertainty", {}).get(row["model_id"], {}).get(scenario["id"], {})
    metrics = summary.get("metrics") or {}
    interval = None
    if (scores and summary.get("status") == "ready" and summary.get("point_run_id") == run_id
            and summary.get("calibration_run_id") and metrics.get("score_count") == expected
            and summary.get("calibration_residual_count", 0) > 0
            and summary.get("calibration_residual_count") == summary.get("expected_calibration_residuals")
            and all(_finite(metrics.get(key)) for key in (
                "coverage_percent", "covered_count", "coverage_deficit_pp", "mean_winkler_mw", "mean_width_mw",
            )) and _finite(summary.get("nominal_percent"))):
        interval = {**metrics, **{key: summary[key] for key in (
            "calibration_run_id", "calibration_residual_count", "nominal_percent",
        )}}
    family = {"clean": "", "outcome_shock": "Outcome shock ", "historical_outage": "Historical outage · "}
    return Evidence(
        row["model_id"], row["label"], scenario["id"], family[scenario["family"]] + scenario["label"],
        run_id, cell["score_count"], cell["status"], scores, interval,
        cell.get("evaluation_ms") if scores and _finite(cell.get("evaluation_ms")) else None,
    )


def _finding(id: str, title: str, text: str, cells: Iterable[Evidence] = (), *, kind: str = "observed") -> Finding:
    return Finding(id, kind, title, text, tuple(dict.fromkeys(cell.id for cell in cells)))


def _amount(value: float) -> str:
    return f"{value:,.2f}"


def _point_text(cell: Evidence, unit: str) -> str:
    scores = cell.scores
    text = f"MAE {_amount(scores['mae_mw'])} {unit} across {cell.score_count:,} matched scores"
    if cell.scenario_id == "clean":
        return text + "."
    text += f". The same model’s clean MAE was {_amount(scores['clean_mae_mw'])} {unit}."
    change = scores.get("degradation_percent")
    if _finite(change):
        return text + f" Relative change was {change:+,.2f}%."
    return text + (" Relative change is undefined for a zero clean MAE." if scores['clean_mae_mw'] == 0
                   else " Relative change is unavailable.")


def _recommendation(
    query: Investigation, cells: dict[tuple[str, str], Evidence], models: tuple[str, ...],
    nonzero: tuple[str, ...], outages: tuple[str, ...], unit: str,
) -> Finding:
    priority = query.priority
    use_outages = query.question == "outages" and priority == "worst_stressed_accuracy"
    label = "Lowest worst-case historical-outage MAE" if use_outages else PRIORITIES[priority]
    candidates = []
    supporting = []
    for model in models:
        ids = (outages if use_outages else nonzero) if priority == "worst_stressed_accuracy" else (
            ("clean", *nonzero) if priority == "uncertainty" else ((query.scenario,) if priority == "scenario" else ("clean",))
        )
        values = [cells[model, id] for id in ids]
        supporting.extend(values)
        if not values or any(cell.scores is None for cell in values):
            continue
        if priority == "uncertainty":
            if any(cell.interval is None for cell in values):
                continue
            value = max(cell.interval["coverage_deficit_pp"] for cell in values)
        elif priority == "efficiency":
            value = values[0].evaluation_ms
        else:
            value = max(cell.scores["mae_mw"] for cell in values)
        if value is not None:
            candidates.append((value, values[0].model_label))
    if not candidates:
        return _finding("recommendation", label, "The required benchmark evidence is unavailable.", supporting, kind="unavailable")
    best = min(value for value, _ in candidates)
    winners = ", ".join(name for value, name in candidates if value == best)
    unit = {"uncertainty": "percentage points", "efficiency": "ms"}.get(priority, unit)
    message = f"{winners} {'tie at' if sum(value == best for value, _ in candidates) > 1 else 'leads at'} {_amount(best)} {unit}."
    if priority == "scenario":
        message += f" Comparison scope: {cells[models[0], query.scenario].scenario_label}."
    if priority == "efficiency":
        message += " Runtime was recorded when the benchmark was fitted and depends on the hardware and environment."
    if priority == "uncertainty":
        message += " This comparison uses clean and all nonzero presets. Coverage shortfall does not measure interval width."
    if len(candidates) != len(models):
        message += " The comparison excludes models with missing or incomplete evidence."
    return _finding("recommendation", label, message, supporting, kind="recommendation")


def _fold_errors(fold: dict) -> list[float]:
    return [point.get("corrupted_forecast_mw", point["forecast_mw"])
            - point.get("simulated_target_mw", point["actual_mw"]) for point in fold["points"]]


def _diagnose(cell: Evidence, clean: Evidence, run: dict | None, unit: str) -> tuple[list[Finding], tuple[Evidence, ...]]:
    if cell.scores is None or not run or not run.get("folds"):
        return [_finding("diagnosis", "Selected scenario evidence unavailable",
                         "This audit needs a complete, matching saved run.", (cell,), kind="unavailable")], ()
    fold = max(run["folds"], key=lambda item: (item.get("comparison") or item).get("stressed_mae_mw", item.get("mae_mw")))
    errors = _fold_errors(fold)
    fold_mae, fold_signed = fsum(map(abs, errors)) / len(errors), fsum(errors) / len(errors)
    fold_evidence = Evidence(
        cell.model_id, cell.model_label, cell.scenario_id, cell.scenario_label, cell.run_id, len(errors),
        cell.status, None, None, None, fold["issue_at"], {
            "mae_mw": fold_mae, "signed_error_mw": fold_signed,
        },
    )
    tolerance = cell.scores.get("within_tolerance")
    result = _point_text(cell, unit)
    if tolerance is not None:
        result += " The run stayed within the frozen MAE tolerance." if tolerance else " The run exceeded the frozen MAE tolerance."
    findings = [_finding("diagnosis", f"{cell.model_label} · {cell.scenario_label}", result, (cell, clean)),
                _finding("diagnosis-fold", "Highest-error fold in the selected run",
                         f"MAE {_amount(fold_mae)} {unit} and signed error "
                         f"{fold_signed:+,.2f} {unit} over {len(errors)} scores. The evidence opens this UTC issue.",
                         (fold_evidence,))]
    detail = {}
    if "window_summary" in run and run["config"]["severity_percent"] > 0:
        window = run["window_summary"]
        changed = [point for origin in run["folds"] for point in origin["points"] if point["target_changed"]]
        old_errors = [point["forecast_mw"] - point["actual_mw"] for point in changed]
        new_errors = [point["forecast_mw"] - point["simulated_target_mw"] for point in changed]
        pairs = tuple(zip(old_errors, new_errors, strict=True))
        improved = sum(abs(after) < abs(before) for before, after in pairs)
        detail["affected_window"] = {**window, "improved_count": improved}
        findings.append(_finding("diagnosis-window", "What changed on the affected leads",
                                 f"On {window['score_count']:,} matched scores in the affected window, MAE went from "
                                 f"{_amount(window['clean_mae_mw'])} to {_amount(window['stressed_mae_mw'])} {unit}. "
                                 "The simulation changed the scoring target while holding forecasts fixed.", (cell, clean)))
        findings.append(_finding("diagnosis-movement", "How the simulated targets moved",
                                 f"The simulated targets moved closer to the fixed forecast on {improved:,} of "
                                 f"{len(pairs):,} affected scores. This describes the paired errors under the preset.", (cell,)))
    if any(item.get("masked") for item in fold.get("history", ())):
        findings.append(_finding("diagnosis-input", "Possible explanation to inspect",
                                 "The outage replaces the affected history with the last available earlier observation. "
                                 "That can remove variation used by the model. Compare the two forecasts against the same "
                                 "observed targets in this fold.", (fold_evidence,), kind="explanation"))
    audited_cell = replace(cell, diagnostics=detail) if detail else cell
    return findings, (audited_cell, fold_evidence)


def _valid_run(cell: Evidence, load: Callable[[str, str], dict], fold_count: int, horizon: int) -> dict | None:
    if cell.scores is None:
        return None
    saved = load(cell.model_id, cell.scenario_id)
    run = saved.get("run") or {}
    folds = run.get("folds", ())
    if (run.get("run_id") != cell.run_id or len(folds) != fold_count
            or any(len(fold.get("points", ())) != horizon for fold in folds)):
        return None
    return run


def _provider_order(query: Investigation, provider: ExplanationProvider | None, answer: Sequence[Finding]) -> tuple[list[str], str, str | None]:
    original = [item.id for item in answer]
    if query.mode == "deterministic":
        return original, "deterministic", None
    if provider is None:
        return original, "deterministic", "The optional explanation provider is not configured."
    offered = tuple(item for item in answer if item.sources and item.kind != "unavailable")
    allowed = {item.id for item in offered}
    if not offered:
        return original, "deterministic", "The question has no complete evidence for the optional provider."
    try:
        result = provider.select(question=query.question, findings=offered)
        ids = result.get("finding_ids") if type(result) is dict and set(result) == {"finding_ids"} else None
        if (type(ids) is list and 0 < len(ids) <= len(allowed)
                and all(type(id) is str and id in allowed for id in ids) and len(set(ids)) == len(ids)):
            # The provider may prioritize verified findings. All required findings remain visible.
            return ids + [id for id in original if id not in ids], "provider_assisted", None
    except Exception:
        return original, "deterministic", "The optional explanation provider could not respond."
    return original, "deterministic", "The optional explanation provider returned an invalid evidence selection."


def _bias(cell: Evidence, run: dict | None, unit: str) -> tuple[Finding, Evidence]:
    mean = cell.scores["signed_error_mw"]
    direction = "overforecasting" if mean > 0 else "underforecasting" if mean < 0 else "no net signed error"
    message = f"Mean forecast minus scoring target was {mean:+,.2f} {unit} over {cell.score_count:,} scores, indicating {direction} on average."
    if run:
        sums = [fsum(_fold_errors(fold)) for fold in run["folds"]]
        counts = {"fold_count": len(sums), "positive": sum(total > 0 for total in sums), "negative": sum(total < 0 for total in sums)}
        message += f" Of {counts['fold_count']} folds, {counts['positive']} had positive mean error and "
        message += f"{counts['negative']} had negative mean error."
        cell = replace(cell, diagnostics={**(cell.diagnostics or {}), "fold_directions": counts})
    return _finding(f"bias:{cell.id}", f"{cell.model_label} · {cell.scenario_label}", message, (cell,)), cell


def _interval_text(cell: Evidence, unit: str) -> str:
    interval = cell.interval
    return (
        f"Empirical coverage {_amount(interval['coverage_percent'])}% "
        f"({interval['covered_count']:,} of {interval['score_count']:,}) against "
        f"{interval['nominal_percent']:g}% nominal. Shortfall {_amount(interval['coverage_deficit_pp'])} pp. "
        f"Mean width {_amount(interval['mean_width_mw'])} {unit} and mean Winkler score {_amount(interval['mean_winkler_mw'])} {unit}."
    )


def _vulnerability_findings_from_search(result: object, unit: str) -> list[Finding]:
    """Build Investigator findings from a VulnerabilitySearchResult.

    All numerical values come from the computed result object; no constants are
    embedded in the text.  Exploratory cells are labelled "exploratory" and
    frozen preset cells are labelled "frozen benchmark".
    """
    # Import here to avoid circular imports at module load time.
    from .vulnerability import VulnerabilitySearchResult

    if not isinstance(result, VulnerabilitySearchResult):
        return [_finding(
            "vuln-no-data",
            "Vulnerability search evidence unavailable",
            "This saved result may have expired. Run the grid again from Vulnerability search.",
            kind="unavailable",
        )]

    findings: list[Finding] = []
    search_id = result.search_id
    def evidence(cells):
        sources = []
        for cell in cells:
            sources.append(f"search:{search_id}:{cell.model_id}:{cell.severity_percent}:{cell.first_lead}:{cell.last_lead}")
            if cell.is_frozen_preset:
                sources.append(f"{cell.model_id}:outcome_{cell.severity_percent}")
        return tuple(dict.fromkeys(sources))

    worst = max((cell for cell in result.cells if cell.degradation_percent is not None),
                key=lambda cell: cell.degradation_percent, default=None)
    if worst:
        scope = "frozen benchmark" if worst.is_frozen_preset else "exploratory"
        findings.append(Finding("vuln-overall", "observed",
            "Largest relative deterioration in the tested grid",
            f"{worst.model_id} reached {worst.stressed_mae_mw:,.2f} {unit} MAE "
            f"({worst.degradation_percent:+,.2f}%) over {worst.score_count} scores at "
            f"{worst.severity_percent}%, leads {worst.first_lead}–{worst.last_lead} ({scope}).",
            evidence((worst,))))
    n_sev = result.grid_shape.severity_count
    n_win = result.grid_shape.window_count
    n_cells = result.grid_shape.cell_count

    # --- Overall grid description ---
    findings.append(_finding(
        "vuln-grid",
        "Tested parameter grid",
        (
            f"The search evaluated {n_cells:,} cells "
            f"({n_sev} {'severity' if n_sev == 1 else 'severities'} × "
            f"{n_win} {'window' if n_win == 1 else 'windows'}) "
            f"across {len(result.threshold_findings)} "
            f"{'model' if len(result.threshold_findings) == 1 else 'models'}. "
            f"Results labelled exploratory are outside the frozen benchmark grid. "
            f"Results labelled frozen benchmark reproduce a preset cell exactly. "
            f"This is empirical sensitivity under a specified simulation. "
            f"Search ID: {search_id[:16]}…"
        ),
        kind="observed",
    ))

    # --- Per-model threshold findings ---
    for tf in result.threshold_findings:
        model_cells = [c for c in result.cells if c.model_id == tf.model_id]
        model_label = tf.model_id.value

        # Largest degradation across the grid
        if tf.max_degradation_percent is not None:
            worst_cells = [
                c for c in model_cells
                if c.degradation_percent is not None
                and abs(c.degradation_percent - tf.max_degradation_percent) < 1e-9
            ]
            if worst_cells:
                wc = worst_cells[0]
                preset_label = "frozen benchmark" if wc.is_frozen_preset else "exploratory"
                findings.append(_finding(
                    f"vuln-worst-{tf.model_id.value}",
                    f"{model_label} · Largest relative deterioration",
                    (
                        f"Relative degradation {tf.max_degradation_percent:+,.2f}% "
                        f"at severity {wc.severity_percent}%, leads {wc.first_lead}–{wc.last_lead} "
                        f"({preset_label}). "
                        f"Stressed MAE {wc.stressed_mae_mw:,.2f} {unit}, "
                        f"clean MAE {wc.clean_mae_mw:,.2f} {unit}, "
                        f"over {wc.score_count:,} scores. "
                        f"Compare absolute MAE separately when choosing a model."
                    ),
                    kind="observed",
                ))
                findings[-1] = replace(findings[-1], sources=evidence((wc,)))

        # MAE breach summary
        if tf.min_breach_severity is not None:
            first_breaches = [c for c in tf.breach_cells if c.severity_percent == tf.min_breach_severity]
            breach_windows = sorted({(c.first_lead, c.last_lead) for c in first_breaches})
            win_text = "; ".join(f"leads {f}–{l}" for f, l in breach_windows)
            preset_flags = {
                "frozen benchmark" if c.is_frozen_preset else "exploratory"
                for c in first_breaches
            }
            preset_note = " and ".join(sorted(preset_flags))
            mono_note = (
                " The pass/fail profile is non-monotone — not all higher severities breach."
                if tf.non_monotone_mae else ""
            )
            all_breach_sevs = sorted({c.severity_percent for c in tf.breach_cells})
            breach_sev_text = ", ".join(str(s) for s in all_breach_sevs)
            findings.append(_finding(
                f"vuln-breach-{tf.model_id.value}",
                f"{model_label} · Smallest tested severity that breaches tolerance",
                (
                    f"The smallest tested severity causing stressed MAE > 1.25 × clean MAE "
                    f"was {tf.min_breach_severity}% (all breaching severities: {breach_sev_text}%). "
                    f"Triggered at: {win_text}. "
                    f"These cells are labelled {preset_note}. "
                    f"This reports the smallest tested shock in the grid, not the exact mathematical failure threshold."
                    + mono_note
                ),
                kind="observed",
            ))
            findings[-1] = replace(findings[-1], sources=evidence(first_breaches))
        else:
            findings.append(_finding(
                f"vuln-no-breach-{tf.model_id.value}",
                f"{model_label} · No tolerance breach in tested grid",
                (
                    f"No cell in the tested grid exceeded stressed MAE > 1.25 × clean MAE. "
                    + (
                        f"Maximum relative degradation observed was {tf.max_degradation_percent:+,.2f}%."
                        if tf.max_degradation_percent is not None else "Relative degradation data is unavailable."
                    )
                    + " Safety outside the tested grid cannot be inferred."
                ),
                kind="observed",
            ))

        # Coverage breach summary
        if tf.min_coverage_breach_severity is not None:
            first_shortfalls = [c for c in tf.coverage_breach_cells if c.severity_percent == tf.min_coverage_breach_severity]
            cov_windows = sorted({(c.first_lead, c.last_lead) for c in first_shortfalls})
            cov_win_text = "; ".join(f"leads {f}–{l}" for f, l in cov_windows)
            cov_preset_flags = {
                "frozen benchmark" if c.is_frozen_preset else "exploratory"
                for c in first_shortfalls
            }
            cov_preset_note = " and ".join(sorted(cov_preset_flags))
            findings.append(_finding(
                f"vuln-cov-{tf.model_id.value}",
                f"{model_label} · Smallest nonzero severity with a coverage deficit",
                (
                    f"The smallest nonzero tested severity with coverage below the nominal target "
                    f"was {tf.min_coverage_breach_severity}%. "
                    f"Triggered at: {cov_win_text}. "
                    f"These cells are labelled {cov_preset_note}. "
                    f"Empirical coverage is limited by temporal dependence and the small calibration sample."
                ),
                kind="observed",
            ))
            findings[-1] = replace(findings[-1], sources=evidence(first_shortfalls))
        elif any(
            c.coverage_percent is not None for c in model_cells
        ):
            findings.append(_finding(
                f"vuln-cov-ok-{tf.model_id.value}",
                f"{model_label} · No coverage deficit in tested grid",
                "No cell in the tested grid produced a coverage deficit.",
                kind="observed",
            ))

    return findings


def investigate(
    matrix: dict, load_cell: Callable[[str, str], dict], query: Investigation,
    provider: ExplanationProvider | None = None, *, assumptions: tuple[str, ...] = ASSUMPTIONS,
    vulnerability_result: object = None,
) -> dict:
    """Compute an audit without changing source records or including request timings."""
    scenarios = {scenario["id"]: scenario for scenario in matrix["scenarios"]}
    unit = matrix["dataset"].get("unit", "MW")
    models = tuple(row["model_id"] for row in matrix["rows"])
    cells = {
        (row["model_id"], cell["scenario_id"]): _evidence(matrix, row, scenarios[cell["scenario_id"]], cell)
        for row in matrix["rows"] for cell in row["cells"]
    }
    nonzero = tuple(id for id, scenario in scenarios.items() if not scenario["is_control"])
    outages = tuple(id for id in nonzero if scenarios[id]["family"] == "historical_outage")
    selected = cells[query.model, query.scenario]
    clean = cells[query.model, "clean"]
    evidence = {cell.id: cell for cell in cells.values()}
    groups: dict[str, list[Finding]] = {key: [] for key in GROUPS}
    recommendation = _recommendation(query, cells, models, nonzero, outages, unit)
    diagnosis = []
    if query.question == "model_failure":
        diagnosis, sources = _diagnose(
            selected, clean, _valid_run(selected, load_cell, matrix["fold_count"], matrix["horizon_hours"]),
            unit,
        )
        evidence.update({source.id: source for source in sources})
    if query.question == "outages":
        for model in models:
            tested = [cells[model, id] for id in outages]
            reference = cells[model, "clean"]
            if not tested or any(cell.scores is None for cell in tested):
                diagnosis.append(_finding(f"outages:{model}", reference.model_label,
                                          "A complete historical-outage comparison is unavailable.", tested, kind="unavailable"))
                continue
            worst_mae = max(cell.scores["mae_mw"] for cell in tested)
            worst = [cell for cell in tested if cell.scores["mae_mw"] == worst_mae]
            labels = ", ".join(cell.scenario_label for cell in worst)
            diagnosis.append(_finding(f"outages:{model}", f"{reference.model_label} · {labels}",
                                      f"Highest MAE across the tested nonzero outages. {_point_text(worst[0], unit)}",
                                      (*worst, *tested, reference)))

    relative = []
    assessed_nonzero = []
    for model in models:
        reference = cells[model, "clean"]
        stressed = [cells[model, id] for id in nonzero]
        complete = [cell for cell in stressed if cell.scores is not None]
        assessed_nonzero.extend(complete)
        if complete:
            worst_mae = max(cell.scores["mae_mw"] for cell in complete)
            worst = [cell for cell in complete if cell.scores["mae_mw"] == worst_mae]
            labels = ", ".join(cell.scenario_label for cell in worst)
            scope = "Worst tested stress" if len(complete) == len(stressed) else "Worst available stress (incomplete grid)"
            groups["stress"].append(_finding(f"worst:{model}", f"{reference.model_label} · {labels}",
                                             f"{scope} by absolute MAE. {_point_text(worst[0], unit)}", (*worst, reference, *stressed)))
        for cell in stressed:
            if cell.scores is None:
                groups["gaps"].append(_finding(f"point-gap:{cell.id}", f"{cell.model_label} · {cell.scenario_label}",
                                                "A complete point result is unavailable.", (cell,), kind="unavailable"))
                continue
            change = cell.scores.get("degradation_percent")
            if _finite(change):
                relative.append((change, cell))
            if cell.scores.get("within_tolerance") is False:
                threshold = (matrix["mae_tolerance_multiplier"] - 1) * 100
                groups["breaches"].append(_finding(f"breach:{cell.id}", f"{cell.model_label} · {cell.scenario_label}",
                    f"Exceeded the frozen {threshold:g}% deterioration tolerance. {_point_text(cell, unit)}", (cell, reference)))
            bias, _ = _bias(cell, None, unit)
            groups["bias"].append(bias)
        if reference.scores is not None:
            bias, updated = _bias(reference, _valid_run(reference, load_cell, matrix["fold_count"], matrix["horizon_hours"]), unit)
            groups["bias"].append(bias)
            evidence[updated.id] = updated
            runtime = reference.evaluation_ms
            runtime_note = f" Recorded clean evaluation took {_amount(runtime)} ms." if runtime is not None else " Recorded clean evaluation time is unavailable."
            worst_note = (
                f" Worst nonzero-stress MAE was {_amount(max(cell.scores['mae_mw'] for cell in complete))} {unit}."
                if complete and len(complete) == len(stressed) else " The full stress grid is incomplete."
            )
            groups["tradeoffs"].append(_finding(f"tradeoffs:{model}", reference.model_label,
                                                 _point_text(reference, unit) + worst_note + runtime_note, (reference, *stressed)))
    for cell in cells.values():
        if cell.interval is None:
            groups["gaps"].append(_finding(f"interval-gap:{cell.id}", f"{cell.model_label} · {cell.scenario_label}",
                                            "A matching point run and complete calibration and interval scores are required.",
                                            (cell,), kind="unavailable"))
        elif cell.interval["coverage_deficit_pp"] > 0:
            groups["coverage"].append(_finding(f"coverage:{cell.id}", f"{cell.model_label} · {cell.scenario_label}",
                                                _interval_text(cell, unit), (cell,)))

    if query.question == "intervals":
        focus = [selected] if selected.scenario_id == "clean" else [clean, selected]
        diagnosis = [_finding(f"interval-focus:{cell.id}", f"{cell.model_label} · {cell.scenario_label}",
                              _interval_text(cell, unit) if cell.interval else "Matching calibration or scoring evidence is unavailable.",
                              (cell,), kind="observed" if cell.interval else "unavailable") for cell in focus]
    if query.question == "vulnerability":
        if vulnerability_result is not None or query.search_id:
            diagnosis = _vulnerability_findings_from_search(vulnerability_result, unit)
        elif relative:
            largest = max(change for change, _ in relative)
            peaks = [cell for change, cell in relative if change == largest]
            scope = "Largest observed relative degradation" if largest > 0 else "No increase among available relative scores"
            peers = " · ".join(f"{cell.model_label} / {cell.scenario_label}" for cell in peaks)
            text = f"{peers}. {_point_text(peaks[0], unit)} Compare absolute MAE separately when choosing a model."
            if len(relative) != len(nonzero) * len(models):
                text += " Some scenario-model pairs have no comparable relative score."
            diagnosis = [_finding("largest-relative", scope, text, (*peaks, *assessed_nonzero))]
        else:
            diagnosis = [_finding("largest-relative", "Relative deterioration unavailable",
                                  "A defined, matched relative MAE is required.", kind="unavailable")]

    if query.question == "outages":
        answer = [recommendation, *diagnosis]
    else:
        answer = [*diagnosis, recommendation] if diagnosis else [recommendation, *groups["stress"]]
    raw_order, mode, fallback = _provider_order(query, provider, answer)
    by_id = {item.id: item for item in answer}
    return {
        "dataset_sha256": matrix["dataset"]["sha256"], "query": {k: v for k, v in asdict(query).items() if v is not None},
        "mae_tolerance_multiplier": matrix["mae_tolerance_multiplier"],
        "models": [{"id": model, "label": cells[model, "clean"].model_label} for model in models],
        "scenarios": [{"id": id, "label": cells[models[0], id].scenario_label} for id in scenarios],
        "provider_available": provider is not None, "mode": mode, "fallback": fallback,
        "assumptions": assumptions, "answer": [asdict(by_id[id]) for id in raw_order],
        "groups": [{"id": key, "label": label, "findings": [asdict(item) for item in groups[key]]} for key, label in GROUPS.items()],
        "evidence": {id: asdict(item) for id, item in evidence.items()},
    }
