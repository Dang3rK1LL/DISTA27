"""Optional end-to-end browser check. Requires Playwright plus Chromium or Edge."""

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright

from dista.server import make_server


def exercise(page, url):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    page.set_default_timeout(60000)
    page.goto(url)

    def done():
        page.locator("#busy").wait_for(state="hidden")
        assert not errors, errors
        assert not page.locator("#toast").is_visible(), page.locator("#toast").text_content()

    def click(selector):
        page.locator(selector).first.click()

    done()
    assert "Esztergom" in page.locator("#inspector").inner_text()
    click("#play")
    initial = page.locator("#clock").text_content()
    page.wait_for_function("s => document.querySelector('#clock').textContent !== s", arg=initial)
    click("#play")
    click("#plus")
    click("#resetView")
    click("#layerBtn")
    click("[data-layer=tracks]")
    click("#layerBtn")
    click("[data-layer=delay]")
    click("#pass")
    assert page.locator(".stop.pass").count() > 0
    click("[data-action=trace]")
    assert "Recovered" in page.locator("#content").inner_text()
    click("#close")
    click("[data-action=delay]")
    page.locator("input[name=minutes]").fill("12")
    click("button[type=submit]")
    done()
    assert page.locator("#scenarioCount").inner_text() == "2"
    click("[data-action=restrict]")
    page.locator("select[name=type]").select_option("slow")
    page.locator("input[name=kmh]").fill("20")
    click("button[type=submit]")
    done()
    assert page.locator("#scenarioCount").inner_text() == "3"
    click("[data-action=restrict]")
    click("button[type=submit]")
    done()
    assert page.locator("#scenarioCount").inner_text() == "4"
    click("#scenarioBtn")
    click("[data-action=remove]")
    done()
    assert page.locator("#scenarioCount").inner_text() == "3"
    click("#settingsBtn")
    page.locator("select[name=signal]").select_option("moving")
    page.locator("select[name=traffic]").select_option("sample")
    page.locator("input[name=traffic_seed]").fill("37")
    click("button[type=submit]")
    done()
    assert page.locator("#modeLabel").inner_text() == "Moving block"
    click("[data-page=compare]")
    page.locator("#compare .plot").wait_for()
    assert "seed 37" in page.locator("#compare").inner_text()
    click("#compare [data-action=export]")
    with page.expect_download() as save:
        click("[data-action=json]")
    with TemporaryDirectory() as temp:
        path = Path(temp) / "run.json"
        save.value.save_as(path)
        case = json.loads(path.read_text(encoding="utf-8"))
        assert len(case["scenario"]["restrictions"]) == 2
        assert case["settings"]["traffic"] == "sample"
        click("#compare [data-action=scenario]")
        click("[data-action=reset]")
        done()
        assert page.locator("#scenarioCount").inner_text() == "0"
        click("#compare [data-action=scenario]")
        page.locator("#upload").set_input_files(path)
        page.locator("#modal").wait_for(state="hidden")
        done()
        assert page.locator("#scenarioCount").inner_text() == "3"
        click("#compare [data-action=export]")
        with page.expect_download() as export:
            click("[data-action=csv]")
        report = Path(temp) / "events.csv"
        export.value.save_as(report)
        audit = case["audit"]
        with report.open(encoding="utf-8-sig", newline="") as src:
            rows = list(csv.DictReader(src))
        assert len(rows) == audit["calls"] + audit["passes"]
        assert any(int(x["background_s"]) > 0 for x in rows)
        assert any(int(x["extra_stop_s"]) > 0 for x in rows)

    click("[data-page=services]")
    page.locator("#filter").fill("debrecen")
    click("#rows button")
    page.locator("#network").wait_for()
    page.locator("#find").fill("gyor")
    click("#matches [data-station]")
    assert "Győr" in page.locator("#inspector").inner_text()
    page.locator("#find").fill("savoly")
    click("#matches [data-station]")
    assert "Operating point" in page.locator("#inspector").text_content()
    assert page.locator("#inspector button[data-train]").count() > 0
    click("#clock")
    page.locator("input[name=start]").fill("25:10")
    click("button[type=submit]")
    assert page.locator("#clock").inner_text() == "25:10:00"
    click("#dateBtn")
    page.locator("input[name=day]").fill("2026-04-11")
    click("button[type=submit]")
    done()
    assert page.locator("#scenarioCount").inner_text() == "0"
    assert "11 Apr 2026" in page.locator("#dateLabel").inner_text()
    click("[data-page=sections]")
    click("[data-action=coverage]")
    assert "No minimum frequency" in page.locator("#content").inner_text()
    click("#close")
    click("#edgeRows button")
    page.locator("[data-action=edgeclose]").wait_for()
    click("[data-ride]")
    page.locator("[data-action=delay]").wait_for()
    click("#settingsBtn")
    page.locator("select[name=signal]").select_option("fixed")
    page.locator("select[name=traffic]").select_option("quiet")
    click("button[type=submit]")
    done()
    click("[data-page=sections]")
    page.locator("#edgeFilter").fill("Keleti")
    page.locator("#blockBasis").select_option("posts")
    click('#edgeRows tr:has-text("Kőbánya felső") .blockLink')
    page.locator("#nextBlock").wait_for()
    assert "827 m" in page.locator("#blockRows").inner_text()
    assert page.locator(".chainage").first.inner_text() == "18+12 → 26+39"
    click("#nextBlock")
    assert page.locator("#blockRows .occupied").count() > 0
    click("#reverseSpan")
    assert "741 m" in page.locator("#blockRows tr").first.inner_text()
    assert page.locator(".chainage").first.inner_text() == "40+49 → 33+08"
    for width in (320, 390, 1366):
        page.set_viewport_size(dict(width=width, height=800))
        assert page.locator(".blockScroll").evaluate("el=>el.scrollWidth <= el.clientWidth + 1")
    click("#editSpan")
    page.locator("#lengths").fill("10 20")
    click("button[type=submit]")
    assert "must total" in page.locator("#content [role=alert]").inner_text()
    page.locator("input[name=count]").fill("5")
    click("#divide")
    click("button[type=submit]")
    done()
    page.locator("#blockBasis").select_option("custom")
    click("#edgeRows .blockLink")
    page.locator("#spanTime").wait_for()
    assert page.locator("#blockRows tr").count() == 5
    assert page.locator(".chainage").nth(1).inner_text() == "— → —"
    page.set_viewport_size(dict(width=390, height=800))
    click("#spanMap")
    page.locator("#network").wait_for()
    for w in (390, 1366):
        page.set_viewport_size(dict(width=w, height=800))
        page.wait_for_function("""() => atlas.w === document.querySelector('#map').clientWidth &&
            [section.a,section.b].every(k=>{const [x,y]=atlas.point(k);
            return x>0 && x<atlas.w && y>0 && y<atlas.h;})""")
    click("#exportBtn")
    with page.expect_download() as save:
        click("[data-action=blockCSV]")
    with TemporaryDirectory() as temp:
        path = Path(temp) / "blocks.csv"
        save.value.save_as(path)
        with path.open(encoding="utf-8-sig", newline="") as src:
            edits = [row for row in csv.DictReader(src) if row["basis"] == "custom"]
            assert edits and sum(int(row["length_m"]) for row in edits[:5]) == 2237
            assert edits[0]["start_chainage_m"] in ("1812", "4049")
            assert not edits[0]["end_chainage_m"]
    for width in (320, 390, 768, 1024, 1440):
        page.set_viewport_size(dict(width=width, height=800))
        for name in ("services", "compare", "sections", "network"):
            click(f"[data-page={name}]")
            page.locator("#" + name).wait_for()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (
                name,
                width,
            )
    done()


def main():
    with make_server(port=0) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        channel = None if Path(pw.chromium.executable_path).exists() else "msedge"
        browser = pw.chromium.launch(channel=channel, headless=True)
        try:
            page = browser.new_page(viewport={"width": 1366, "height": 800})
            exercise(page, f"http://127.0.0.1:{server.server_port}")
            print("Browser simulation, controls, exports and responsive layouts passed.")
        finally:
            browser.close()
            server.shutdown()


if __name__ == "__main__":
    main()
