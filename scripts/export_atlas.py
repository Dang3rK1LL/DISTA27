"""Pack one GTFS day and the local 3D atlas into a self-contained HTML file."""

import argparse
import base64
import gzip
import json
import re
from pathlib import Path

from dista.gtfs import DEFAULT_DATA, DEFAULT_DAY
from dista.server import WEB, Lab

ATLAS = WEB / "atlas"
LAYERS = DEFAULT_DATA / "cartography/atlas"
DEFAULT_FILE = Path("output/DISTA27-atlas.html")


def encoded(data):
    return base64.b64encode(data).decode("ascii")


def inline_modules():
    """Give native ES modules stable names, even on file:// with no local web server."""
    imports = {}
    for path in sorted(ATLAS.glob("*.js")):
        code = path.read_text(encoding="utf-8")
        code = re.sub(r"""(from\s*['"])\./""", r"\1atlas/", code)
        imports["atlas/" + path.name] = "data:text/javascript;base64," + encoded(code.encode())
    mapping = json.dumps({"imports": imports}, separators=(",", ":"))
    return (
        f'<script type="importmap">{mapping}</script>\n'
        '<script type="module">import "atlas/ui.js"</script>'
    )


def portable(data):
    html = (ATLAS / "viewer.html").read_text(encoding="utf-8")
    css = (ATLAS / "atlas.css").read_text(encoding="utf-8")
    for path in (WEB / "fonts").glob("*.woff2"):
        css = css.replace(
            "/fonts/" + path.name, "data:font/woff2;base64," + encoded(path.read_bytes())
        )
    html = html.replace('<link rel="stylesheet" href="/atlas/atlas.css">', f"<style>{css}</style>")
    html = html.replace(
        "/mark.svg", "data:image/svg+xml;base64," + encoded((WEB / "mark.svg").read_bytes())
    )
    attributions = [
        WEB.parents[1] / "LICENSE",
        ATLAS / "three-license.txt",
        ATLAS / "ui-license.txt",
        *sorted((WEB / "fonts").glob("*-license.txt")),
    ]
    attributions.append(DEFAULT_DATA / "EUPL-1.2.txt")
    licences = "\n\n".join(f"{p.name}\n{p.read_text(encoding='utf-8')}" for p in attributions)
    blocks = [
        '<div id="embedded" hidden></div>',
        f'<script type="text/plain" id="licenses">{licences}</script>',
    ]

    def add(name, body):
        blocks.append(
            f'<script type="application/octet-stream" id="asset-{name}">{encoded(body)}</script>'
        )

    table = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    add("schedule.json.gz", gzip.compress(table, compresslevel=6, mtime=0))
    add("land.json", (WEB / "land.json").read_bytes())
    for name in (
        "grid.json.gz",
        "relief.bin.gz",
        "rail.json.gz",
        "crossings.json.gz",
        "bridges.json.gz",
        "land.png",
        "water.json.gz",
        "towns.json.gz",
        "roads.json.gz",
    ):
        add(name, (LAYERS / name).read_bytes())
    blocks.append(inline_modules())
    marker = '<script type="module" src="/atlas/ui.js"></script>'
    if marker not in html or '<link rel="stylesheet"' in html or "/fonts/" in html:
        raise ValueError("Check atlas resource paths before exporting.")
    return html.replace(marker, "\n".join(blocks))


def export(day, output):
    if output.suffix.lower() != ".html":
        raise ValueError("Use an .html filename")
    data = Lab(DEFAULT_DATA).atlas(day)
    html = portable(data)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".html.tmp")
    temporary.write_text(html, encoding="utf-8", newline="\n")
    temporary.replace(output)
    if output.resolve() == DEFAULT_DATA.parent / DEFAULT_FILE:
        # A regular script works under file://, where fetch and ES modules do not.
        # Opening the source index now lands directly in the last good export.
        output.with_name("atlas-ready.js").write_text(
            'location.replace(new URL("DISTA27-atlas.html", document.currentScript.src));\n',
            encoding="utf-8",
        )
    print(
        f"{day} | {len(data['trains']):,} published journeys | {output.resolve()} ({output.stat().st_size / 1e6:.1f} MB)"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", default=DEFAULT_DAY)
    parser.add_argument("--output", type=Path, default=DEFAULT_FILE)
    args = parser.parse_args()
    export(args.date, args.output)
