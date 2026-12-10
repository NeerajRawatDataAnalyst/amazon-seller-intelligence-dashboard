"""Run the whole pipeline end to end (about a minute).

    python run_pipeline.py            # generate -> warehouse -> forecast -> AI analyst -> dashboards -> checks
    python run_pipeline.py --llm      # same, with the weekly brief written by Claude (needs API credentials)
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = [
    ("Generate synthetic SP-API / Ads data", ["data_generation/generate_data.py"]),
    ("Build SQLite warehouse, star schema and KPI marts", ["src/build_warehouse.py"]),
    ("Forecast 7/30/90 days + inventory plan", ["src/forecasting.py"]),
    ("Run AI business analyst", ["src/ai_analyst.py"] + (["--llm"] if "--llm" in sys.argv else [])),
    ("AI layer: root causes, ranked actions, lifecycle, scenarios, executive summary",
     ["src/intelligence.py"] + (["--llm"] if "--llm" in sys.argv else [])),
    ("Render the 10 dashboard pages per seller", ["src/render_dashboards.py"]),
    ("Run data-quality and logic checks", ["tests/run_checks.py"]),
]

for i, (label, args) in enumerate(STEPS, 1):
    print(f"\n[{i}/{len(STEPS)}] {label}")
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)
print("\nDone. Open dashboard-screenshots/ and outputs/ to see the results.")
