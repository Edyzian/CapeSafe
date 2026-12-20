"""Monthly map interface backed only by verified full-time annual parquet caches.

Missing input returns None. Primary fields retain their original time series in
cache; this interface returns a monthly 2D mean, unsuitable for P95/P99 fitting.
"""
from functools import lru_cache
import json
import logging
from pathlib import Path
import re

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import xarray as xr

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'cache'
VARIABLES = {'swh', 'mwp', 'mwd', 'u10', 'v10'}
LOG = logging.getLogger(__name__)
CONTRACT_FILE = ROOT / 'data_contract.json'


def _contract(schema):
    raw = (schema.metadata or {}).get(b'capesafe')
    if raw is not None:
        meta = json.loads(raw.decode())
    else:
        # Fish's verified eight-column parquet uses a shared explicit contract.
        # Never infer period semantics from a generic column called mwp.
        meta = json.loads(CONTRACT_FILE.read_text(encoding='utf-8'))
    if not isinstance(meta,dict) or meta.get('period_definition') != 'Tm02':
        raise ValueError('This interface requires explicitly declared Tm02 data')
    return meta


@lru_cache(maxsize=32)
def _load(path_string, year, month, var, agg, mtime_ns, size, contract_version):
    path = Path(path_string)
    schema = pq.read_schema(path)
    meta = _contract(schema)
    start = pd.Timestamp(year=year, month=month, day=1)
    end = start + pd.offsets.MonthBegin(1)
    table = pq.read_table(path, columns=['time','lat','lon',var],
        filters=[('time','>=',start.to_pydatetime()),('time','<',end.to_pydatetime())])
    if not table.num_rows:
        return None
    df = table.to_pandas().sort_values(['time','lat','lon'])
    lat = np.array(meta['lat'], dtype='float64')
    lon = np.array(meta['lon'], dtype='float64')
    expected = pd.date_range(start,end,freq='6h',inclusive='left').values
    nxy = len(lat)*len(lon)
    if len(df)!=len(expected)*nxy or not np.array_equal(df['time'].unique(),expected):
        raise ValueError('Incomplete or duplicate monthly time/grid rows')
    if not np.array_equal(df['time'].values,np.repeat(expected,nxy)):
        raise ValueError('Duplicate/missing time rows')
    if not np.array_equal(df['lat'].values,np.tile(np.repeat(lat,len(lon)),len(expected))) or not np.array_equal(df['lon'].values,np.tile(lon,len(expected)*len(lat))):
        raise ValueError('Duplicate/missing spatial rows')
    values = df[var].to_numpy().reshape(len(expected),len(lat),len(lon))
    a = xr.DataArray(values,dims=('time','lat','lon'),coords={'time':expected,'lat':lat,'lon':lon},name=var)
    if var=='mwd':
        radians=np.deg2rad(a.astype('float64'))
        s=np.sin(radians).mean('time',skipna=True)
        c=np.cos(radians).mean('time',skipna=True)
        field=(np.rad2deg(np.arctan2(s,c))%360).where(np.hypot(s,c)>1e-8)
        method='circular_mean'
    else:
        field=a.max('time',skipna=True) if agg=='max' else a.mean('time',skipna=True)
        method='maximum' if agg=='max' else 'arithmetic_mean'
    field.name=var
    field.attrs={'units':meta['units'][var],'year':year,'month':month,'aggregation':method,
                 'source_time_samples':len(expected),'source_file':str(path),'grid_degrees':.2,
                 'period_definition':meta['period_definition'],'time_zone':'UTC',
                 'agg':agg,
                 'wind_alignment':'ERA5 components bilinearly regridded from 0.25 to CMEMS 0.2 degree grid'}
    return field.load()


def load_field(year: int, month: int, var: str, agg: str = 'mean') -> xr.DataArray | None:
    """Return DataArray(lat,lon) monthly mean, or None for unavailable data.

    swh(m), mwp(Tm02 seconds), mwd(from-direction degrees), u10/v10(m/s).
    Latitude and longitude both increase. NaN is retained, never filled with zero.
    New file size/mtime invalidates cached reads; results are returned as copies.
    """
    if type(year) is not int or type(month) is not int or not isinstance(var,str) or not isinstance(agg,str) or not 1<=month<=12 or var not in VARIABLES or agg not in ('mean','max') or (var=='mwd' and agg=='max'):
        return None
    path=CACHE/f'capesafe_{year}.parquet'
    try:
        stat=path.stat()
        contract_stat=CONTRACT_FILE.stat() if CONTRACT_FILE.exists() else None
        version=(contract_stat.st_mtime_ns,contract_stat.st_size) if contract_stat else None
        field=_load(str(path.resolve()),year,month,var,agg,stat.st_mtime_ns,stat.st_size,version)
        return field.copy(deep=True) if field is not None else None
    except (OSError,ValueError,KeyError,TypeError,OverflowError,pa.ArrowException) as exc:
        LOG.warning('Cannot load %s %s-%02d: %s',var,year,month,exc)
        return None


def clear_field_cache():
    """Clear memoized monthly fields, for example after replacing cache files."""
    _load.cache_clear()


def available_years() -> list[int]:
    """Years with readable eight-column files; not a full quality certificate."""
    result=[]
    for path in CACHE.glob('capesafe_*.parquet'):
        match=re.fullmatch(r'capesafe_(\d{4})\.parquet',path.name)
        if not match:
            continue
        try:
            schema=pq.read_schema(path)
            if {'time','lat','lon',*VARIABLES}.issubset(schema.names):
                _contract(schema)
                result.append(int(match.group(1)))
        except (OSError,ValueError,KeyError,TypeError,pa.ArrowException):
            continue
    return sorted(result)


def field_stats(year: int, month: int, var: str, agg: str = 'mean'):
    """Area-weighted statistics of the returned monthly field, not a time series.

    Only finite cells contribute. Wave and wind valid domains can differ.
    Directions use a circular area mean; numerical angle extrema are undefined.
    """
    field=load_field(year,month,var,agg)
    if field is None:
        return None
    values=field.values.astype('float64')
    valid=np.isfinite(values)
    if not valid.any():
        return None
    weights=np.broadcast_to(np.cos(np.deg2rad(field.lat.values))[:,None],values.shape)
    total=weights[valid].sum()
    if var=='mwd':
        rad=np.deg2rad(values[valid])
        s=np.sum(np.sin(rad)*weights[valid])/total
        c=np.sum(np.cos(rad)*weights[valid])/total
        mean=float(np.rad2deg(np.arctan2(s,c))%360) if np.hypot(s,c)>1e-8 else float('nan')
        minimum=maximum=float('nan')
    else:
        mean=float(np.sum(values[valid]*weights[valid])/total)
        minimum=float(values[valid].min());maximum=float(values[valid].max())
    return {'mean_area_weighted':mean,'max':maximum,'min':minimum,
            'valid_cells':int(valid.sum()),'units':field.attrs['units'],'agg':agg,
            'scope':'valid cells of monthly field; wind domain includes wave-missing cells',
            'direction_mean':'circular' if var=='mwd' else None}
