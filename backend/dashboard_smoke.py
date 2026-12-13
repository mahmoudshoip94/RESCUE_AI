"""Optional real-browser integration check. Run from the repository root."""
import argparse
import csv
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from .app import __main__ as api, calibration
from .app.jobs import TrainingJobs


class Quiet:
    def log_message(self, *args):
        pass


class Backend(Quiet, api.Handler):
    pass


class Frontend(Quiet, SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/script.js":
            return super().do_GET()
        self.send_response(200)
        self.send_header("Content-Type", "application/javascript")
        self.end_headers()
        self.wfile.write(Path("frontend/script.js").read_bytes().replace(
            b":8000", f":{self.server.api_port}".encode()))


def run(page, url, output):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(15000)
    page.goto(url)
    page.wait_for_selector("#connection.online")
    assert page.locator("#run").is_disabled()
    assert page.locator('input[type=checkbox]').count() == 0
    assert page.locator("canvas").count() == 1
    assert not any(text.lower() in {"up", "down", "left", "right", "rescue", "wait"}
                   for text in page.locator("#simulation button").all_text_contents())
    page.click("#mic")
    page.wait_for_selector("#voice")
    assert "Calibration required" in page.inner_text("#calibration")
    assert page.is_disabled("#listen")
    page.click("#record")
    page.wait_for_function("document.querySelector('#record').disabled === false")
    assert page.inner_text("#voice-feedback") and "saved" not in page.inner_text("#voice-feedback")
    page.click("#voice .close")
    print("Missing model, uncalibrated voice and microphone failure passed", flush=True)

    def visit(name):
        page.click(f'nav a[href="#{name}"]')

    def snap(name):
        page.wait_for_timeout(200)
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        if output:
            page.screenshot(path=output / f"{name}.png", full_page=True)

    visit("training")
    page.fill("[name=epsilon]", "0.01")
    page.click("#train")
    page.wait_for_selector("#error")
    page.click("button[type=reset]")
    assert page.input_value("[name=epsilon]") == "1"
    page.fill("[name=episodes]", "20000")
    page.click("#train")
    page.wait_for_selector("#learning polyline")
    page.click("#cancel")
    page.wait_for_selector("#job:text('Cancelled')")
    assert page.locator("#saved option").count() == 0
    print("Validation, restore, live learning curves and cancellation passed", flush=True)

    def train(name, episodes):
        page.select_option("[name=algorithm]", name)
        page.select_option("[name=difficulty]", "all")
        page.fill("[name=episodes]", str(episodes))
        page.click("#train")
        page.wait_for_selector("#cancel", state="hidden", timeout=60000)
        page.wait_for_selector("#job:text('Completed')", timeout=60000)
        page.wait_for_function("document.querySelector('progress').value===1")

    train("Cooperative", 1500)
    visit("simulation")
    page.wait_for_selector("#fleet .robot:nth-child(2)")
    page.select_option("#map", "dynamic")
    page.wait_for_function("mission.map_type==='dynamic'")
    page.click("#speed button:last-child")
    page.click("#run")
    page.wait_for_function("mission.adaptation.updates>=3")
    page.click("#run")
    page.wait_for_function("!busy && !running")
    steps = page.evaluate("mission.steps")
    page.wait_for_timeout(350)
    assert steps == page.evaluate("mission.steps")
    assert page.evaluate("mission.robots.every(r=>r.path.length>1) && mission.change_count>0")
    page.click("#run")
    page.wait_for_function(f"mission.steps>{steps}")
    page.click("#run")
    page.click("#reset")
    page.wait_for_function("mission.steps===0")
    page.select_option("#map", "fixed")
    page.wait_for_function("mission.map_type==='fixed'")
    page.click("#run")
    page.wait_for_function("mission.steps>=12")
    page.click("#run")
    page.wait_for_function("!busy && !running")
    snap("simulation")
    page.reload()
    page.wait_for_selector("#state:text('Paused')")
    print("Two robots, dynamic changes, adaptation, playback, reload and reset passed", flush=True)
    visit("training")
    train("all", 4000)
    page.wait_for_selector("#learning polyline:nth-of-type(3)")
    assert page.evaluate("""[...document.querySelectorAll('#learning polyline')].every(
        line => line.getBBox().width <= line.ownerSVGElement.viewBox.baseVal.width)""")
    snap("training")
    page.select_option("#saved", index=1)
    page.click("#load")
    page.wait_for_selector("#loaded:text('Cooperative')")
    page.select_option("#saved", index=0)
    page.click("#load")
    page.wait_for_selector("#loaded:text('Train All')")
    visit("simulation")
    for name in ("Q-Learning", "SARSA", "Expected SARSA", "Ensemble"):
        page.select_option("#policy", name)
        page.wait_for_function(f"mission.algorithm==='{name}'")
        page.click("#run")
        page.wait_for_function("mission.steps>0")
        page.click("#run")
    for difficulty in ("Easy", "Medium", "Hard", "Expert"):
        page.select_option("#level", difficulty)
        for mode in ("dynamic", "random", "fixed"):
            page.select_option("#map", mode)
            page.wait_for_function(f"mission.difficulty==='{difficulty}' && mission.map_type==='{mode}'")
    page.select_option("#level", "Easy")
    page.wait_for_function("mission.difficulty==='Easy'")
    page.click("#run")
    page.wait_for_function("mission.success")
    print("Library, four deployment policies, twelve map settings and rescue passed", flush=True)
    visit("analytics")
    page.select_option("#difficulty", "Expert")
    page.click("#evaluate")
    page.wait_for_selector("#results > b:has-text('Familiar')")
    snap("analytics")
    page.select_option("#mode", "random")
    page.click("#evaluate")
    page.wait_for_selector("#results > b:has-text('Held-out')")
    exports = {}
    for kind in ("csv", "json"):
        with page.expect_download() as download:
            page.click("#" + kind)
        with download.value.path().open() as file:
            exports[kind] = json.load(file) if kind == "json" else list(csv.DictReader(file))
    assert len(exports["csv"]) == len(exports["json"]) == 8
    assert exports["json"] == page.evaluate("comparisons")
    for row, saved in zip(exports["json"], exports["csv"]):
        assert row["algorithm"] == saved["algorithm"]
        assert row["success_rate"] == float(saved["success_rate"])
    print("Exports", [(r["algorithm"], r["group"], r["success_rate"]) for r in exports["json"]])
    page.click("#studies")
    page.wait_for_selector("#archive")
    assert page.locator("#studyData tbody tr").count() == 2
    page.click("#archive .close")
    page.set_viewport_size({"width": 1280, "height": 800})
    visit("simulation")
    page.wait_for_timeout(250)
    assert page.locator("#arena").bounding_box()["y"] + page.locator("#arena").bounding_box()["height"] <= 800
    page.set_viewport_size({"width": 390, "height": 844})
    for name in ("analytics", "training", "simulation"):
        visit(name)
        snap(name + "-mobile")
    page.route("**/api/training", lambda route: route.abort())
    page.wait_for_selector("#connection:text('Disconnected')")
    assert page.is_disabled("#run")
    page.unroute("**/api/training")
    page.wait_for_selector("#connection.online")
    assert not errors, errors
    print("Archive, mobile layout and backend reconnect passed", flush=True)
    visit("training")
    for name in ("Q-Learning", "SARSA", "Expected SARSA", "Hierarchical", "Transfer Q"):
        train(name, 16)
        page.wait_for_function(f"statusData.agent.algorithm==='{name}'")
        visit("simulation")
        page.wait_for_function(f"mission.algorithm==='{name}'")
        page.click("#run")
        page.wait_for_function("mission.steps>0")
        page.click("#run")
        visit("training")
    print("Individual training and deployment selections passed", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshots", type=Path)
    output = parser.parse_args().screenshots
    if output:
        output.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as temp, sync_playwright() as pw, \
            ThreadingHTTPServer(("127.0.0.1", 0), Backend) as backend, \
            ThreadingHTTPServer(("127.0.0.1", 0), partial(Frontend, directory="frontend")) as ui:
        url = f"http://127.0.0.1:{ui.server_port}"
        ui.api_port = backend.server_port
        with patch.multiple(api, jobs=TrainingJobs(temp), FRONTEND_ORIGIN=url), \
                patch.object(calibration, "ROOT", Path(temp) / "human"):
            for server in (backend, ui):
                Thread(target=server.serve_forever, daemon=True).start()
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            try:
                run(browser.new_page(viewport={"width": 1440, "height": 920}), url, output)
            finally:
                browser.close()
                ui.shutdown()
                backend.shutdown()


if __name__ == "__main__":
    main()
