"""Read all ten years at ONE sea grid point; demonstrates data semantics only."""
import argparse,json
from pathlib import Path
import numpy as np
import pyarrow.parquet as pq


def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--cache',required=True,type=Path)
 args=p.parse_args();parts=[]
 for year in range(2016,2026):
  table=pq.read_table(args.cache/f'capesafe_{year}.parquet',columns=['time','swh','mwp','mwd','u10','v10'],filters=[('lat','=',-40.0),('lon','=',20.0)])
  parts.append(table.to_pandas())
 import pandas as pd
 frame=pd.concat(parts,ignore_index=True).sort_values('time')
 expected=pd.date_range('2016-01-01','2026-01-01',freq='6h',inclusive='left').values
 if not np.array_equal(frame.time.values,expected):raise ValueError('Single-point time axis is missing or duplicated')
 hs=frame.swh.to_numpy();u=frame.u10.to_numpy();v=frame.v10.to_numpy()
 speed=np.hypot(u.astype('float64'),v.astype('float64'))
 mask=np.isfinite(frame[['swh','mwp','mwd','u10','v10']].to_numpy()).all(axis=1)&np.isfinite(speed)
 if not mask.any():raise ValueError('No jointly valid samples at selected point')
 wave_from=frame.mwd.to_numpy(dtype='float64')
 wave_to=(wave_from+180)%360
 heading=0.0
 beta_from=(wave_from-heading+180)%360-180
 beta_propagation=(wave_to-heading+180)%360-180
 # Here 0deg wave-from is head sea for a northbound ship; propagation angle is 180deg.
 out={'point':{'lat':-40.0,'lon':20.0},'time_samples':len(frame),'joint_samples':int(mask.sum()),
      'p95_swh_m':float(np.quantile(hs[mask],.95,method='linear')),
      'p95_wind_speed_m_s':float(np.quantile(speed[mask],.95,method='linear')),
      'period_definition':'Tm02; not Tp or Tm-1',
      'example_first_from_relative_heading_deg':float(beta_from[0]),
      'example_first_propagation_relative_heading_deg':float(beta_propagation[0]),
      'scope':'One-point, ten-year linear sample quantiles, not a full threshold grid or validated risk model'}
 print(json.dumps(out,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
