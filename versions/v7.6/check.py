"""Local installation and numerical smoke test, run from the edition root."""
import logging
logging.getLogger("streamlit.runtime.caching.cache_data_api").setLevel(logging.ERROR)
import os
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
app = root / "app"
os.chdir(app)
sys.path.insert(0, str(app))
os.environ["CAPESAFE_THEME"] = Path("ui/theme.txt").read_text("utf8").strip()
import numpy as np
import netCDF4, xarray, pandas, streamlit, plotly
from core.route_modes import evaluate
from ui.theme import get_theme

print("CapeSafe v7.6", get_theme()["key"], sys.version.split()[0], flush=True)
for f in ["app.py", "ui/page_optimize.py", "ui/_base.css", "data/accidents.json",
          "static/fonts/NotoSansSC-VF.ttf", "data/geo/land_mask_0.0025.npz",
          "data/clean/capesafe_clean_2016_2025.nc", "cache/monthly_fields.npz",
          "cache/thresholds_cmems_2016_2025.npz",
          *(f"data/raw/cmems_wave_{year}.nc" for year in range(2016, 2026))]:
    if not Path(f).is_file() or not Path(f).stat().st_size:
        raise FileNotFoundError(f)
print("[OK] 数据与界面文件")
for key, n, peak, danger in [
    ("great_circle",100,.4744273427,0),
    ("smooth",320,.4758921564,0),
    ("encounter",320,.5575723153,324.667),
]:
    p, _ = evaluate(17., -35., 24.5, -38.5, (), 20., 2025, 7, "container", "mean", key)
    s = p["summary"]
    assert n == len(p["risk"]) == s["n_nodes"]
    assert s["max_risk_index"] == int(np.nanargmax(p["risk"]))
    np.testing.assert_allclose(s["max_risk"], peak, atol=1e-6)
    np.testing.assert_allclose(s["danger_km"], danger, atol=.001)
    print(f"[OK] {key}  {n} 节点  R={s['max_risk']:.6f}  危险里程 {s['danger_km']:.3f} km")
