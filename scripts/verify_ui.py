import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("base")
parser.add_argument("--stage", choices=("before", "after"), required=True)
parser.add_argument("--screens", type=Path, required=True)
parser.add_argument("--axe", type=Path)
parser.add_argument("--executable")
parser.add_argument("--widths", type=int, nargs="+", default=[320, 390, 768, 1024, 1440, 1920])
parser.add_argument("--live", action="store_true")
parser.add_argument("--all-evidence", action="store_true")
args = parser.parse_args()
args.screens.mkdir(parents=True, exist_ok=True)
axe = args.axe.read_text(encoding="utf-8") if args.axe else None
strict = args.stage == "after"


def evidence_links(page, view):
    return page.locator(f'main a[href^="#{view}?"]').evaluate_all("links => links.map(link => link.hash)")


def check_evidence(page, prefix, matrix_links):
    names = {"seasonal_naive": "Seasonal Naive", "auto_ets": "AutoETS", "auto_arima": "AutoARIMA",
             "lightgbm": "LightGBM", "chronos_bolt": "Chronos-Bolt Small"}
    search_links = sorted(set(evidence_links(page, "vulnerability")))
    matrix_links.update(evidence_links(page, "survival"))
    for link in search_links:
        query = parse_qs(link.split("?", 1)[1])
        name = names[query["model"][0]]
        severity, first, last = (query[key][0] for key in ("severity", "first", "last"))
        page.goto(prefix + link)
        pane = page.get_by_role("region", name="Selected search cell")
        expect(pane).to_contain_text(f"{name} · {severity}% · Leads {first}–{last}")
        expect(pane).to_contain_text("672 paired scores")
    for link in sorted(matrix_links):
        query = parse_qs(link.split("?", 1)[1])
        model, scenario = (query[key][0] for key in ("model", "scenario"))
        page.goto(prefix + link)
        expect(page.locator(f'[data-matrix-model="{model}"] button[data-scenario="{scenario}"]')).to_have_attribute("aria-expanded", "true")
        expect(page.locator("#matrix-evidence").get_by_text("672 matched scores", exact=False)).to_be_visible()
    print(f"Resolved {len(matrix_links)} benchmark links and {len(search_links)} search-cell links.", flush=True)


def exercise(page, width):
    problems = []
    audit = width in (390, 1440) and axe
    record = width in (390, 1440)
    verify_links = args.all_evidence and width == 1440 and strict
    page.on("pageerror", lambda error: problems.append(f"page error: {error}"))
    page.on("console", lambda entry: problems.append(f"console: {entry.text} ({entry.location['url']})") if entry.type == "error" else None)
    page.on("response", lambda res: problems.append(f"HTTP {res.status}: {res.url}") if res.status >= 400 else None)
    page.on("requestfailed", lambda req: problems.append(f"{req.failure}: {req.url}") if req.failure != "net::ERR_ABORTED" else None)

    def inspect(name, anchor=None):
        page.evaluate("document.fonts.ready")
        if anchor:
            anchor.scroll_into_view_if_needed()
        else:
            page.evaluate("window.scrollTo(0,0)")
        page.evaluate("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
        layout = page.evaluate("""() => ({innerWidth, scroll: document.documentElement.scrollWidth,
          hiddenControls: [...document.querySelectorAll('main button, main input, main select')].filter(e => {
            const r=e.getBoundingClientRect();
            return r.width>0 && r.height>0 && !e.closest('.table-scroll') &&
              (r.right>innerWidth+2 || r.left < -2);
          }).map(e => e.getAttribute('aria-label') || e.textContent.trim()).slice(0,8)})""")
        result = {"width": width, "screen": name, **layout}
        if audit:
            if not page.evaluate("typeof window.axe === 'object'"):
                page.evaluate(axe + "\nvoid 0")
            result["axe"] = page.evaluate("""async () => {
              const result = await axe.run(document, {runOnly: {type: "tag", values:
                ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]}});
              return {rules: result.passes.length, violations: result.violations.map(v =>
                ({id: v.id, impact: v.impact, targets: v.nodes.map(n => n.target)}))};
            }""")
        if record:
            page.screenshot(path=str(args.screens / f"{args.stage}-{width}-{name}.png"), animations="disabled")
        print(json.dumps(result), flush=True)
        if strict and (layout["scroll"] > width or layout["hiddenControls"] or result.get("axe", {}).get("violations")):
            problems.append(json.dumps(result))

    page.goto(args.base)
    expect(page.get_by_text("Worst-case accuracy changes the choice")).to_be_visible(timeout=18000)
    matrix_links = set(evidence_links(page, "survival")) if verify_links else set()
    if record:
        page.keyboard.press("Tab")
        expect(page.get_by_role("link", name="Skip to main content")).to_be_focused()
        page.keyboard.press("Enter")
        expect(page.get_by_role("main")).to_be_focused()
    inspect("dataset")
    page.get_by_role("button", name=re.compile("Start guided demo|Launch Forecast Lab")).click()
    expect(page.get_by_role("heading", name="Backtest", exact=True)).to_be_focused(timeout=20000)
    expect(page.locator(".js-plotly-plot")).to_be_visible(timeout=20000)
    page.get_by_label("Model", exact=True).select_option("auto_arima")
    expect(page.get_by_text("707.0", exact=True).first).to_be_visible(timeout=15000)
    page.get_by_label("Model", exact=True).select_option("chronos_bolt")
    expect(page.get_by_text("Chronos-Bolt Small uses up to 2,048", exact=False)).to_be_attached(timeout=15000)
    page.get_by_role("button", name="Show nominal 90% interval").click()
    page.get_by_role("button", name="Previous fold").click()
    expect(page.get_by_text("Fold 27 of 28", exact=False)).to_be_attached()
    inspect("backtest")
    page.get_by_role("link", name="Next: Stress test").click()
    page.get_by_role("radio", name="+25%", exact=True).check()
    page.get_by_role("button", name="Run stress test", exact=True).click()
    expect(page.get_by_role("heading", name="Full-run comparison")).to_be_visible(timeout=20000)
    inspect("outcome")
    page.get_by_role("radio", name="Historical input outage", exact=True).check()
    page.get_by_label("Outage window").select_option("recent_6h")
    page.get_by_role("button", name="Run stress test", exact=True).click()
    expect(page.get_by_text("Stress result ready for Most recent 6 h.")).to_be_attached(timeout=20000)
    inspect("outage")
    page.get_by_role("link", name="Next: Survival matrix").click()
    page.get_by_label("Display metric").select_option("coverage")
    expect(page.locator('[data-matrix-model="chronos_bolt"] button[data-scenario]')).to_have_count(8)
    matrix_cell = page.get_by_role("button", name=re.compile("Inspect evidence")).first
    expect(matrix_cell).to_be_visible(timeout=15000)
    inspect("matrix")
    matrix_cell.click()
    expect(page.locator("#matrix-evidence").get_by_text("672 matched scores", exact=False)).to_be_visible(timeout=15000)
    page.get_by_role("link", name="Next: Investigator").click()
    expect(page.get_by_role("heading", name="Which model is most reliable?")).to_be_visible(timeout=15000)
    if verify_links:
        matrix_links.update(evidence_links(page, "survival"))
    inspect("investigator")
    page.get_by_role("link", name="Next: Scenario explorer").click()
    page.get_by_role("button", name="Increase targets by 15% on leads 7–12").click()
    page.get_by_role("button", name="Preview scenario", exact=True).click()
    expect(page.get_by_role("heading", name="Structured scenario preview")).to_be_focused(timeout=10000)
    expect(page.get_by_role("heading", name="Exploratory scenario results")).to_have_count(0)
    page.get_by_role("button", name="Confirm and run scenario").click()
    expect(page.get_by_role("heading", name="Exploratory scenario results")).to_be_visible(timeout=18000)
    inspect("scenario")
    page.get_by_role("button", name="Finish guide").click()
    page.goto(f"{args.base}/#vulnerability")
    expect(page.get_by_role("button", name="Run search")).to_be_enabled(timeout=15000)
    inspect("search-setup")
    if strict:
        severity = page.get_by_label("Severity grid", exact=False)
        previous = severity.input_value()
        severity.fill("101")
        expect(page.get_by_role("button", name="Run search")).to_be_disabled()
        expect(page.get_by_role("alert")).to_contain_text("valid integer")
        severity.fill(previous)
    page.get_by_role("button", name="Run search").click()
    expect(page.get_by_role("heading", name="Parameter grid results")).to_be_visible(timeout=20000)
    chronos_grid = page.get_by_role("region", name="Degradation grid for Chronos-Bolt Small")
    expect(chronos_grid.locator("button[data-cell]")).to_have_count(35)
    inspect("search")
    if record:
        inspect("search-grid", page.get_by_role("heading", name="Parameter grid results"))
    if strict:
        grid = page.get_by_role("region", name="Degradation grid for Seasonal Naive")
        grid.locator('button[data-cell="0:0"]').focus()
        page.keyboard.press("ArrowRight")
        target = grid.locator('button[data-cell="0:1"]')
        expect(target).to_be_focused()
        page.keyboard.press("Enter")
        expect(page.get_by_role("heading", name="Selected search cell")).to_be_focused()
        page.get_by_role("button", name="Return to grid cell").click()
        expect(target).to_be_focused()
        page.get_by_role("link", name="Open benchmark fold evidence").click()
        expect(page.get_by_role("heading", name="Seasonal Naive (weekly) evidence")).to_be_visible(timeout=15000)
        page.go_back()
    page.get_by_role("link", name="Open in Investigator").click()
    expect(page.get_by_role("heading", name="What is my biggest forecasting vulnerability?")).to_be_visible(timeout=15000)
    evidence = page.locator('main a[href^="#vulnerability?"]').evaluate_all("els => [...new Set(els.map(a => a.hash))]")
    assert len(evidence) >= 2
    prefix = args.base.rstrip("/") + "/"
    page.goto(prefix + evidence[0])
    expected = parse_qs(evidence[0].split("?", 1)[1])
    expect(page.get_by_role("region", name="Selected search cell")).to_contain_text(f"{expected['severity'][0]}%")
    if strict:
        page.goto(prefix + evidence[1])
        expected = parse_qs(evidence[1].split("?", 1)[1])
        expect(page.get_by_role("region", name="Selected search cell")).to_contain_text(f"{expected['severity'][0]}%")
    if verify_links:
        page.get_by_role("link", name="Open in Investigator").click()
        expect(page.get_by_role("heading", name="What is my biggest forecasting vulnerability?")).to_be_visible()
        check_evidence(page, prefix, matrix_links)
    page.goto(f"{args.base}/#methodology")
    expect(page.get_by_role("heading", name="Metric guide")).to_be_visible()
    inspect("methodology")
    if args.live:
        page.goto(f"{args.base}/#custom")
        expect(page.get_by_role("heading", name="Custom analysis", exact=True)).to_be_visible()
        inspect("custom")
        first = datetime(2024, 1, 1, tzinfo=timezone.utc)
        rows = ["utc,measurement"]
        for hour in range(1200):
            when = first + timedelta(hours=hour)
            rows.append(f"{when.isoformat()},{80 + 2 * (hour % 24) + (hour // 24) % 7}")
        page.get_by_label("Hourly CSV").set_input_files(
            {"name": "synthetic-hourly.csv", "mimeType": "text/csv", "buffer": "\n".join(rows).encode()}
        )
        page.get_by_label("Timestamp column").select_option("utc")
        page.get_by_label("Numerical target column").select_option("measurement")
        page.get_by_label("Target unit").fill("packages")
        page.get_by_role("button", name="Run custom analysis").click()
        expect(page.get_by_role("heading", name="Custom Survival Matrix")).to_be_visible(timeout=30000)
        cell = page.get_by_role("button", name=re.compile(r"LightGBM, Clean, .*packages.*Inspect evidence"))
        cell.click()
        expect(page.get_by_role("heading", name="LightGBM evidence")).to_be_focused()
        inspect("custom-result")
    return problems


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=args.executable, args=["--no-sandbox"])
    failures = []
    for w in args.widths:
        page = browser.new_page(viewport={"width": w, "height": 900 if w >= 768 else 844},
                                is_mobile=w < 768, has_touch=w < 768, reduced_motion="reduce")
        try:
            failures.extend(exercise(page, w))
        except Exception as error:
            print(f"{w}px: {error}", flush=True)
            failures.append(str(error))
        finally:
            page.close()
    if strict:
        page = browser.new_page()
        page.route("**/api/v1/demo/models/seasonal_naive",
                   lambda route: route.fulfill(status=503, json={"detail": {"message": "Fixture temporarily unavailable"}}))
        page.goto(args.base)
        page.get_by_role("button", name="Launch Forecast Lab").click()
        expect(page.get_by_role("alert")).to_contain_text("Fixture temporarily unavailable")
        page.unroute("**/api/v1/demo/models/seasonal_naive")
        page.get_by_role("button", name="Retry baseline").click()
        expect(page.get_by_role("heading", name="Backtest", exact=True)).to_be_focused()
        page.close()
        print("Injected baseline API failure recovered through Retry baseline.", flush=True)
    browser.close()
    print(json.dumps({"stage": args.stage, "browserIssues": failures}), flush=True)
    if strict and failures:
        raise SystemExit(1)
