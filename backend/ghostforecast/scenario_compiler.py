"""Compile supported prose to data only and bind a preview to its evidence context."""

import hashlib
import hmac
import json
import re
import secrets
import time
import unicodedata
from dataclasses import dataclass
from math import isfinite
from typing import Protocol

MAX_INSTRUCTION = 240
MAX_OUTAGE_AGE = 48
MAX_OUTAGE_DURATION = 24
MAX_ADDITIVE = 1e12
PREVIEW_TTL = 300
OUTCOME_KINDS = ("multiplicative", "additive")
AMOUNT = r"[+-]?[0-9]{1,13}(?:\.[0-9]{1,6})?"
LEADS = r"leads?\s+(?P<first>[0-9]{1,2})\s*(?:-|–|to)\s*(?P<last>[0-9]{1,2})"
DURATION = r"(?:starting at|from)\s+lead\s+(?P<start>[0-9]{1,2})\s+for\s+(?P<hours>[0-9]{1,2})\s+hours?"
OUTCOME = re.compile(
    rf"(?P<verb>increase|raise|decrease|reduce|lower|add|subtract|multiply)\s+"
    rf"(?:(?:the\s+)?(?:observed\s+)?(?:outcomes?|targets?|demand|temperature)\s+)?(?:by\s+)?"
    rf"(?P<amount>{AMOUNT})\s*(?P<unit>.*?)\s+(?:(?:on|during|for)\s+{LEADS}|{DURATION})",
    re.IGNORECASE,
)
OUTAGE = re.compile(
    r"(?:mask|remove|simulate (?:an? )?outage (?:of|for))\s+(?:the\s+)?(?:last|most recent)\s+"
    r"(?P<duration>[0-9]{1,2})\s+hours?(?:\s+of\s+(?:historical\s+)?inputs?)?(?:\s+before\s+(?:the\s+)?cutoff)?",
    re.IGNORECASE,
)
OUTAGE_WINDOW = re.compile(
    r"(?:mask|remove)\s+(?:historical\s+)?inputs?\s+(?:from|at ages)\s+(?P<old>[0-9]{1,2})\s*"
    r"(?:-|–|to)\s*(?P<new>[0-9]{1,2})\s+hours?\s+before\s+(?:the\s+)?cutoff", re.IGNORECASE,
)
UNSAFE = re.compile(r"[\x00-\x1f\x7f`{}<>;\\]|https?://|\b(?:eval|exec|import|python|shell|system prompt|ignore .*instructions)\b", re.IGNORECASE)


class ScenarioError(ValueError):
    pass


class ScenarioUnsupported(ScenarioError):
    pass


class ScenarioProvider(Protocol):
    def compile(self, *, instruction: str, unit: str, horizon: int, allow_outage: bool) -> object:
        """Return one plain JSON object in the scenario schema. Enforce an adapter deadline."""


@dataclass(frozen=True)
class ScenarioContext:
    key: str
    unit: str
    horizon: int
    allow_outage: bool


def _int(value: object, lower: int, upper: int) -> bool:
    return type(value) is int and lower <= value <= upper


def validate_scenario(value: object, context: ScenarioContext) -> dict:
    if type(value) is not dict or type(value.get("version")) is not int or value["version"] != 1:
        raise ScenarioError("Choose a supported scenario type and schema version.")
    kind = value.get("kind")
    if kind in OUTCOME_KINDS:
        if set(value) != {"version", "kind", "severity", "unit", "first_lead", "last_lead"}:
            raise ScenarioError("Specify one severity, its unit, and both lead endpoints.")
        first, last = value["first_lead"], value["last_lead"]
        if not _int(first, 1, context.horizon) or not _int(last, first, context.horizon):
            raise ScenarioError(f"Specify an inclusive lead window within leads 1–{context.horizon}.")
        unit = "%" if kind == "multiplicative" else context.unit
        if type(value["unit"]) is not str or value["unit"] != unit:
            raise ScenarioError(f"Use {unit} as the severity unit for this scenario.")
        limit = 100 if kind == "multiplicative" else MAX_ADDITIVE
        severity = value["severity"]
        if type(severity) not in (int, float) or not -limit <= severity <= limit or not isfinite(severity):
            raise ScenarioError(f"Severity must be a finite number between {-limit:g} and {limit:g}.")
        return {"version": 1, "kind": kind, "severity": float(severity) or 0.0, "unit": unit,
                "first_lead": first, "last_lead": last}
    if kind == "historical_outage":
        if set(value) != {"version", "kind", "newest_age_hours", "duration_hours"}:
            raise ScenarioError("Specify the outage duration and its position relative to the cutoff.")
        newest, duration = value["newest_age_hours"], value["duration_hours"]
        if not _int(newest, 0, MAX_OUTAGE_AGE) or not _int(duration, 1, MAX_OUTAGE_DURATION) or newest + duration - 1 > MAX_OUTAGE_AGE:
            raise ScenarioError("Use a 1–24 hour outage entirely within ages 0–48 hours before the cutoff.")
        if not context.allow_outage:
            raise ScenarioUnsupported("Saved demo forecasts support outcome shocks. Historical outages need a completed live CSV analysis to refit.")
        return {"version": 1, "kind": kind, "newest_age_hours": newest, "duration_hours": duration}
    raise ScenarioError("Choose one outcome shock or one recent historical-input outage.")


def _outcome(match: re.Match, context: ScenarioContext) -> dict:
    verb, amount, unit = match.group("verb", "amount", "unit")
    verb, number, unit = verb.lower(), float(amount), unit.strip()
    if unit.lower() == "percent":
        unit = "%"
    if verb in ("increase", "raise") and amount.startswith("-"):
        raise ScenarioError("Use decrease with an unsigned amount to describe a reduction.")
    if verb in ("decrease", "reduce", "lower", "subtract"):
        if amount.startswith(("-", "+")):
            raise ScenarioError("Give the decrease as an unsigned amount, or use a signed amount with add.")
        number = -number
    if verb == "multiply":
        if unit not in ("", "x", "×"):
            raise ScenarioError("Give a multiplier such as 1.15, or use increase with a percentage.")
        number, unit = (number - 1) * 100, "%"
        number = round(number, 10)
    if verb in ("add", "subtract") and unit == "%":
        raise ScenarioError("For a percentage change, use increase or decrease. For addition, give the dataset unit.")
    if not unit:
        raise ScenarioError(f"Include % for a proportional shock or {context.unit} for an additive shock.")
    if match["first"] is None:
        first = int(match["start"])
        last = first + int(match["hours"]) - 1
    else:
        first, last = int(match["first"]), int(match["last"])
    return {"version": 1, "kind": "multiplicative" if unit == "%" else "additive", "severity": number,
            "unit": unit, "first_lead": first, "last_lead": last}


def compile_scenario(instruction: object, context: ScenarioContext, *, mode: str = "offline", provider: ScenarioProvider | None = None) -> dict:
    if type(instruction) is not str or not 1 <= len(instruction) <= MAX_INSTRUCTION:
        raise ScenarioError(f"Enter one instruction with at most {MAX_INSTRUCTION} characters.")
    instruction = unicodedata.normalize("NFC", instruction).strip().removesuffix(".")
    if not instruction or UNSAFE.search(instruction) or any(unicodedata.category(ch) in ("Cf", "Cs") for ch in instruction):
        raise ScenarioError("Enter one forecasting scenario in plain language.")
    if mode == "provider":
        if provider is None:
            raise ScenarioError("The optional provider is unavailable. Use offline parsing or try again later.")
        try:
            value = provider.compile(instruction=instruction, unit=context.unit, horizon=context.horizon,
                                     allow_outage=context.allow_outage)
        except Exception as error:
            raise ScenarioError("The optional provider could not interpret this instruction. Try the offline examples.") from error
        return validate_scenario(value, context)
    if mode != "offline":
        raise ScenarioError("Choose an available compiler mode.")
    if match := OUTCOME.fullmatch(instruction):
        return validate_scenario(_outcome(match, context), context)
    if match := OUTAGE.fullmatch(instruction):
        newest, duration = 0, int(match["duration"])
    elif match := OUTAGE_WINDOW.fullmatch(instruction):
        newest, oldest = int(match["new"]), int(match["old"])
        duration = oldest - newest + 1
    else:
        raise ScenarioError("Please clarify one severity and window. Try ‘Increase targets by 15% on leads 7–12’ or ‘Mask the last 6 hours of inputs’.")
    return validate_scenario({"version": 1, "kind": "historical_outage", "newest_age_hours": newest,
                              "duration_hours": duration}, context)


def canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def scenario_id(value: dict) -> str:
    return "exploratory_" + hashlib.sha256(canonical(value)).hexdigest()[:20]


class PreviewSigner:
    def __init__(self) -> None:
        self.key = secrets.token_bytes(32)

    def _signature(self, scenario: dict, context: ScenarioContext, until: int) -> str:
        return hmac.digest(self.key, canonical({"scenario": scenario, "context": context.key, "expires": until}), "sha256").hex()

    def preview(self, instruction: object, context: ScenarioContext, mode: str, provider: ScenarioProvider | None) -> dict:
        scenario = compile_scenario(instruction, context, mode=mode, provider=provider)
        until = int(time.time()) + PREVIEW_TTL
        return {"scenario": scenario, "confirmation": f"{until}.{self._signature(scenario, context, until)}", "mode": mode}

    def confirmed(self, scenario: object, token: object, context: ScenarioContext) -> dict:
        value = validate_scenario(scenario, context)
        match = re.fullmatch(r"([0-9]{1,12})\.([a-f0-9]{64})", token) if type(token) is str else None
        if match:
            until = int(match[1])
            if int(time.time()) < until and hmac.compare_digest(match[2], self._signature(value, context, until)):
                return value
        raise ScenarioError("Preview and confirm this exact scenario against the current analysis before running it.")
