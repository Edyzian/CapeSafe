from pathlib import Path
import shutil
import tempfile
import xarray as xr

root = Path(__file__).resolve().parent
source = root / "data" / "raw" / "cmems_wave_2025.nc"
# Stage in the system temporary directory for Windows netCDF4 path compatibility.
with tempfile.TemporaryDirectory() as directory:
    staged = Path(directory) / "sample.nc"
    shutil.copyfile(source, staged)
    with xr.open_dataset(staged) as ds:
        print(ds)
        january_wave_height = ds.swh.sel(time="2025-01").mean("time", skipna=True)
        january_wave_height = january_wave_height.sortby("latitude").sortby("longitude").load()
print(january_wave_height)
# This monthly field is for a map. Do not use monthly means for P95/P99.
