"""
DISTA-Flow — Dashboard Builder
===============================
Reads JSON result files and injects them into HTML template files
to produce self-contained dashboards that open directly in a browser.

Usage:
    python build_dashboards.py

Reads:
    network_results.json
    network_rl_results.json
    network_dashboard.template.html
    rl_dashboard.template.html

Writes:
    network_dashboard.html
    rl_dashboard.html
"""

import json
from pathlib import Path


def build():
    base = Path(__file__).parent

    # --- Network Dashboard ---
    net_json_path = base / "network_results.json"
    net_tmpl_path = base / "network_dashboard.template.html"
    net_out_path = base / "network_dashboard.html"

    if net_json_path.exists() and net_tmpl_path.exists():
        net_data = net_json_path.read_text(encoding="utf-8").strip()
        net_html = net_tmpl_path.read_text(encoding="utf-8")
        net_html = net_html.replace("__NETWORK_DATA__", net_data)
        net_out_path.write_text(net_html, encoding="utf-8")
        print(f"OK  {net_out_path.name}  ({len(net_data)//1024} KB data)")
    else:
        print(f"SKIP  network_dashboard — missing {net_json_path.name} or {net_tmpl_path.name}")

    # --- RL Dashboard ---
    rl_json_path = base / "network_rl_results.json"
    rl_tmpl_path = base / "rl_dashboard.template.html"
    rl_out_path = base / "rl_dashboard.html"

    if rl_json_path.exists() and rl_tmpl_path.exists() and net_json_path.exists():
        rl_data = rl_json_path.read_text(encoding="utf-8").strip()
        net_data = net_json_path.read_text(encoding="utf-8").strip()
        rl_html = rl_tmpl_path.read_text(encoding="utf-8")
        rl_html = rl_html.replace("__RL_DATA__", rl_data)
        rl_html = rl_html.replace("__NETWORK_DATA__", net_data)
        rl_out_path.write_text(rl_html, encoding="utf-8")
        print(f"OK  {rl_out_path.name}  ({(len(rl_data)+len(net_data))//1024} KB data)")
    else:
        print(f"SKIP  rl_dashboard — missing JSON or template")

    print("Done.")


if __name__ == "__main__":
    build()
