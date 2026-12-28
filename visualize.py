"""
DISTA-Flow — Interactive HTML Dashboard Generator
==================================================
Reads results.json (from simulation.py) and generates a self-contained
HTML file with interactive Plotly charts. No pip install needed!

Usage:
    python visualize.py
    python visualize.py --input results.json --output dashboard.html
"""

import json
import argparse
from pathlib import Path


def generate_html(data: dict) -> str:
    """Generate a complete standalone HTML dashboard."""

    r = data['results']
    c = data['corridor']
    cfg = data['config']
    stations = c['stations']

    # Prepare data as JS-safe JSON
    fb_delays = json.dumps(r['fb_system_delays_min'])
    di_delays = json.dumps(r['di_system_delays_min'])
    fb_cascade = json.dumps(r['fb_cascade_depths'])
    di_cascade = json.dumps(r['di_cascade_depths'])
    fb_station = json.dumps(r['fb_station_avg_min'])
    di_station = json.dumps(r['di_station_avg_min'])
    injected = json.dumps(r['injected_delays_min'])
    station_names = json.dumps([s['name'] for s in stations])
    station_kms = json.dumps([s['km'] for s in stations])
    station_lats = json.dumps([s['lat'] for s in stations])
    station_lons = json.dumps([s['lon'] for s in stations])
    trains_json = json.dumps(data.get('trains', []), ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>DISTA-Flow — {c['name']}</title>
<script src="https://cdn.plot.ly/plotly-2.27.0.min.js"></script>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{
    font-family: 'Inter', sans-serif;
    background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
    color: #e2e8f0;
    min-height: 100vh;
  }}
  .header {{
    background: linear-gradient(135deg, #1e3a5f 0%, #0f172a 100%);
    padding: 2.5rem 3rem;
    border-bottom: 1px solid #334155;
  }}
  .header h1 {{ font-size: 2.2rem; font-weight: 800; margin-bottom: 0.3rem; }}
  .header .subtitle {{ color: #94a3b8; font-size: 1.05rem; }}
  .container {{ max-width: 1400px; margin: 0 auto; padding: 2rem; }}

  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 1.2rem;
    margin-bottom: 2rem;
  }}
  .kpi {{
    background: linear-gradient(135deg, #1e293b, #0f172a);
    border: 1px solid #334155;
    border-radius: 12px;
    padding: 1.5rem;
    text-align: center;
    transition: transform 0.2s;
  }}
  .kpi:hover {{ transform: translateY(-2px); border-color: #4f8fea; }}
  .kpi .value {{ font-size: 2.5rem; font-weight: 800; }}
  .kpi .label {{ font-size: 0.85rem; color: #94a3b8; margin-top: 0.3rem; }}
  .kpi .sub {{ font-size: 0.8rem; margin-top: 0.2rem; }}
  .green {{ color: #2ecc71; }}
  .red {{ color: #e74c3c; }}
  .blue {{ color: #3b82f6; }}

  .chart-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 1.5rem;
    margin-bottom: 2rem;
  }}
  .chart-full {{ margin-bottom: 2rem; }}
  .chart-card {{
    background: #1e293b;
    border: 1px solid #334155;
    border-radius: 12px;
    padding: 1.2rem;
    overflow: hidden;
  }}
  .chart-card h3 {{
    font-size: 1rem; font-weight: 600;
    margin-bottom: 0.8rem; color: #cbd5e1;
  }}

  .info-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 1.5rem;
    margin-bottom: 2rem;
  }}
  table {{
    width: 100%; border-collapse: collapse;
    font-size: 0.85rem;
  }}
  th, td {{ padding: 0.5rem 0.8rem; text-align: left; border-bottom: 1px solid #334155; }}
  th {{ color: #94a3b8; font-weight: 600; }}
  tr:hover {{ background: rgba(59, 130, 246, 0.05); }}

  .footer {{
    text-align: center; padding: 2rem;
    color: #64748b; font-size: 0.8rem;
    border-top: 1px solid #1e293b;
  }}

  @media (max-width: 900px) {{
    .kpi-grid {{ grid-template-columns: repeat(2, 1fr); }}
    .chart-grid, .info-grid {{ grid-template-columns: 1fr; }}
  }}
</style>
</head>
<body>

<div class="header">
  <h1>DISTA-Flow</h1>
  <div class="subtitle">
    Delay Propagation Monte Carlo Analysis &mdash;
    {c['name']} &mdash; {c['n_trains']} trains &mdash; {c['length_km']:.0f} km
  </div>
</div>

<div class="container">

  <!-- KPI Cards -->
  <div class="kpi-grid">
    <div class="kpi">
      <div class="value green">{r['reduction_pct']}%</div>
      <div class="label">System Delay Reduction</div>
      <div class="sub green">DISTA vs Fixed Block</div>
    </div>
    <div class="kpi">
      <div class="value green">{r['cascade_reduction_pct']}%</div>
      <div class="label">Cascade Reduction</div>
      <div class="sub green">Fewer affected trains</div>
    </div>
    <div class="kpi">
      <div class="value red">{r['fb_mean_system_min']} min</div>
      <div class="label">Fixed Block Avg Delay</div>
      <div class="sub red">Traditional signaling</div>
    </div>
    <div class="kpi">
      <div class="value blue">{r['di_mean_system_min']} min</div>
      <div class="label">DISTA Avg Delay</div>
      <div class="sub blue">AI-supported system</div>
    </div>
  </div>

  <!-- Main Charts -->
  <div class="chart-full">
    <div class="chart-card">
      <h3>System Delay Distribution (Fixed Block vs DISTA)</h3>
      <div id="hist"></div>
    </div>
  </div>

  <div class="chart-grid">
    <div class="chart-card">
      <h3>Cascade Depth Distribution</h3>
      <div id="cascade"></div>
    </div>
    <div class="chart-card">
      <h3>Delay Amplification (Injected vs System)</h3>
      <div id="scatter"></div>
    </div>
  </div>

  <div class="chart-full">
    <div class="chart-card">
      <h3>Average Delay Along Corridor</h3>
      <div id="profile"></div>
    </div>
  </div>

  <div class="chart-full">
    <div class="chart-card">
      <h3>Summary Comparison</h3>
      <div id="bars"></div>
    </div>
  </div>

  <!-- Info Tables -->
  <div class="info-grid">
    <div class="chart-card">
      <h3>Stations ({len(stations)})</h3>
      <table>
        <tr><th>#</th><th>Station</th><th>km</th></tr>
        {''.join(f"<tr><td>{i+1}</td><td>{s['name']}</td><td>{s['km']:.1f}</td></tr>" for i, s in enumerate(stations))}
      </table>
    </div>
    <div class="chart-card">
      <h3>Simulation Parameters</h3>
      <table>
        <tr><td>Simulations</td><td><strong>{cfg['n_runs']}</strong></td></tr>
        <tr><td>Block length</td><td>{cfg['block_km']} km</td></tr>
        <tr><td>Train profile</td><td>{cfg['profile']}</td></tr>
        <tr><td>Delay distribution</td><td>N({cfg['delay_mean_min']}&plusmn;{cfg['delay_std_min']}) min</td></tr>
        <tr><td>Delay range</td><td>1&ndash;15 min</td></tr>
        <tr><td>DISTA AI reaction</td><td>0.8 s</td></tr>
        <tr><td>DISTA safety margin</td><td>50 m</td></tr>
      </table>
      <br>
      <h3>Statistical Summary</h3>
      <table>
        <tr><th>Metric</th><th>Fixed Block</th><th>DISTA</th></tr>
        <tr><td>Mean delay</td><td class="red">{r['fb_mean_system_min']} min</td><td class="blue">{r['di_mean_system_min']} min</td></tr>
        <tr><td>P95 delay</td><td class="red">{r['fb_p95_system_min']} min</td><td class="blue">{r['di_p95_system_min']} min</td></tr>
        <tr><td>Cascade depth</td><td>{r['fb_mean_cascade_depth']}</td><td>{r['di_mean_cascade_depth']}</td></tr>
        <tr><td>Cascade count</td><td>{r['fb_mean_cascade_count']}</td><td>{r['di_mean_cascade_count']}</td></tr>
      </table>
    </div>
  </div>

</div>

<div class="footer">
  DISTA-Flow &mdash; Distance Intelligence System for Train Autonomy<br>
  TDK Research &mdash; Damj&aacute;n D&aacute;niel P&eacute;ter
</div>

<script>
const dark = {{
  paper_bgcolor: '#1e293b', plot_bgcolor: '#1e293b',
  font: {{ family: 'Inter', color: '#e2e8f0' }},
  xaxis: {{ gridcolor: '#334155', zerolinecolor: '#475569' }},
  yaxis: {{ gridcolor: '#334155', zerolinecolor: '#475569' }},
  margin: {{ t: 30, b: 50, l: 60, r: 30 }},
}};
const FB = '#e74c3c', DI = '#2ecc71';

// Histogram
Plotly.newPlot('hist', [
  {{ x: {fb_delays}, type: 'histogram', name: 'Fixed Block',
     marker: {{ color: FB }}, opacity: 0.7, nbinsx: 40 }},
  {{ x: {di_delays}, type: 'histogram', name: 'DISTA',
     marker: {{ color: DI }}, opacity: 0.7, nbinsx: 40 }},
], {{
  ...dark, barmode: 'overlay', height: 380,
  xaxis: {{ ...dark.xaxis, title: 'Total System Delay (minutes)' }},
  yaxis: {{ ...dark.yaxis, title: 'Frequency' }},
  legend: {{ x: 0.7, y: 0.95 }},
}});

// Cascade box plot
Plotly.newPlot('cascade', [
  {{ y: {fb_cascade}, type: 'box', name: 'Fixed Block',
     marker: {{ color: FB }}, boxmean: true }},
  {{ y: {di_cascade}, type: 'box', name: 'DISTA',
     marker: {{ color: DI }}, boxmean: true }},
], {{
  ...dark, height: 350,
  yaxis: {{ ...dark.yaxis, title: 'Cascade Depth (trains)' }},
}});

// Scatter
Plotly.newPlot('scatter', [
  {{ x: {injected}, y: {fb_delays}, mode: 'markers', name: 'Fixed Block',
     marker: {{ color: FB, size: 3, opacity: 0.3 }} }},
  {{ x: {injected}, y: {di_delays}, mode: 'markers', name: 'DISTA',
     marker: {{ color: DI, size: 3, opacity: 0.3 }} }},
], {{
  ...dark, height: 350,
  xaxis: {{ ...dark.xaxis, title: 'Injected Delay (min)' }},
  yaxis: {{ ...dark.yaxis, title: 'System Delay (min)' }},
}});

// Station profile
Plotly.newPlot('profile', [
  {{ x: {station_names}, y: {fb_station}, mode: 'lines+markers',
     name: 'Fixed Block', line: {{ color: FB, width: 3 }}, marker: {{ size: 5 }} }},
  {{ x: {station_names}, y: {di_station}, mode: 'lines+markers',
     name: 'DISTA', line: {{ color: DI, width: 3 }}, marker: {{ size: 5 }} }},
], {{
  ...dark, height: 380,
  xaxis: {{ ...dark.xaxis, tickangle: -45 }},
  yaxis: {{ ...dark.yaxis, title: 'Avg Delay (min)' }},
}});

// Summary bars
const metrics = ['Mean System\\nDelay (min)', 'P95 Delay\\n(min)',
                 'Cascade\\nDepth', 'Cascade\\nCount'];
Plotly.newPlot('bars', [
  {{ x: metrics, y: [{r['fb_mean_system_min']}, {r['fb_p95_system_min']},
     {r['fb_mean_cascade_depth']}, {r['fb_mean_cascade_count']}],
     type: 'bar', name: 'Fixed Block', marker: {{ color: FB }},
     text: ['{r['fb_mean_system_min']}', '{r['fb_p95_system_min']}',
            '{r['fb_mean_cascade_depth']}', '{r['fb_mean_cascade_count']}'],
     textposition: 'outside', textfont: {{ color: '#e2e8f0' }} }},
  {{ x: metrics, y: [{r['di_mean_system_min']}, {r['di_p95_system_min']},
     {r['di_mean_cascade_depth']}, {r['di_mean_cascade_count']}],
     type: 'bar', name: 'DISTA', marker: {{ color: DI }},
     text: ['{r['di_mean_system_min']}', '{r['di_p95_system_min']}',
            '{r['di_mean_cascade_depth']}', '{r['di_mean_cascade_count']}'],
     textposition: 'outside', textfont: {{ color: '#e2e8f0' }} }},
], {{
  ...dark, height: 380, barmode: 'group',
  yaxis: {{ ...dark.yaxis, title: 'Value' }},
}});
</script>
</body>
</html>"""


def main():
    parser = argparse.ArgumentParser(description='Generate DISTA-Flow HTML dashboard')
    parser.add_argument('--input', default='results.json')
    parser.add_argument('--output', default='dashboard.html')
    args = parser.parse_args()

    input_path = Path(__file__).parent / args.input
    output_path = Path(__file__).parent / args.output

    with open(input_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    html = generate_html(data)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html)

    print(f"Dashboard generated: {output_path}")
    print(f"Open it in your browser!")


if __name__ == '__main__':
    main()
