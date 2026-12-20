"""Merge 20 explicitly selected annual files without modifying sources."""
from pathlib import Path
import sys
import json
import hashlib
import csv
import shutil
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone

import netCDF4 as nc
import numpy as np
import xarray as xr

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path('C:/Users/34184/大挑/_打包_好望角数据/好望角数据包_2016-2025')
OUT = ROOT / '交付文件' / '十年风浪清洁数据_2016-2025'
if len(sys.argv) > 1: SOURCE = Path(sys.argv[1]).resolve()
if len(sys.argv) > 2: OUT = Path(sys.argv[2]).resolve()
LAT = np.linspace(-42, -30, 61)
LON = np.linspace(15, 25, 51)
VARS = ['swh', 'mwp', 'mwd', 'u10', 'v10', 'wind_speed', 'mwd_sin', 'mwd_cos']
UNITS = dict(swh='m', mwp='s', mwd='degree', u10='m s-1', v10='m s-1', wind_speed='m s-1', mwd_sin='1', mwd_cos='1')


@contextmanager
def open_nc(path):
    with tempfile.TemporaryDirectory() as directory:
        staged = Path(directory) / 'input.nc'
        shutil.copyfile(path, staged)
        with xr.open_dataset(staged) as ds:
            yield ds


def digest_file(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        while block := f.read(4*1024*1024): h.update(block)
    return h.hexdigest()


def digest_array(a):
    return hashlib.sha256(np.asarray(a, dtype='<f4').tobytes()).hexdigest()


def bilinear(a, y, x, yt, xt):
    assert np.all(np.diff(y) > 0) and np.all(np.diff(x) > 0)
    assert min(yt) >= min(y) and max(yt) <= max(y)
    assert min(xt) >= min(x) and max(xt) <= max(x)
    yi = np.clip(np.searchsorted(y, yt, side='right')-1, 0, len(y)-2)
    xi = np.clip(np.searchsorted(x, xt, side='right')-1, 0, len(x)-2)
    wy = (yt-y[yi])/(y[yi+1]-y[yi])
    wx = (xt-x[xi])/(x[xi+1]-x[xi])
    def blend(lo, hi, w):
        # Exact grid points do not inherit NaN from an unused neighbour.
        return np.where(w == 0, lo, np.where(w == 1, hi, lo*(1-w)+hi*w))
    mid = blend(a[:, :, xi], a[:, :, xi+1], wx[None, None, :])
    return blend(mid[:, yi, :], mid[:, yi+1, :], wy[None, :, None]).astype('float32')


def stats(a):
    finite = np.isfinite(a)
    values = a[finite].astype('float64')
    return {'count': int(a.size), 'finite': int(finite.sum()), 'missing': int((~finite).sum()),
            'missing_fraction': float((~finite).mean()), 'min': float(values.min()) if values.size else None,
            'max': float(values.max()) if values.size else None, 'sum': float(values.sum())}


def prepare(ds, year, names, kind):
    if 'valid_time' in ds: ds = ds.rename({'valid_time': 'time'})
    ds = ds.sortby('time').sortby('latitude').sortby('longitude')
    times = ds.time.values
    expected = np.arange(np.datetime64(f'{year}-01-01T00', 'h'), np.datetime64(f'{year+1}-01-01T00', 'h'), np.timedelta64(6, 'h')).astype('datetime64[ns]')
    assert np.array_equal(times, expected), f'{kind} {year} missing/duplicate/off-grid time'
    target_lat = LAT if kind == 'wave' else np.linspace(-42, -30, 49)
    target_lon = LON if kind == 'wave' else np.linspace(15, 25, 41)
    assert np.allclose(ds.latitude, target_lat) and np.allclose(ds.longitude, target_lon), f'{kind} grid {year}'
    for name in names:
        assert name in ds and set(ds[name].dims) == {'time','latitude','longitude'}, (year, name, ds[name].dims)
        unit = ds[name].attrs.get('units')
        allowed = {'m'} if name == 'swh' else {'s'} if name == 'mwp' else {'degree', 'degrees', 'Degree true'} if name == 'mwd' else {'m s**-1', 'm s-1', 'm/s'}
        assert unit in allowed, (year, name, unit)
    if kind == 'wave':
        assert ds.mwp.attrs.get('standard_name') == 'sea_surface_wave_mean_period_from_variance_spectral_density_second_frequency_moment'
    return ds


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    final = OUT / 'capesafe_clean_2016_2025.nc'
    if final.exists(): raise FileExistsError('Final output exists; do not overwrite without reviewing')
    # Validate the interpolator against a known affine field.
    y, x = np.array([0.,1.,2.]), np.array([0.,1.,2.])
    a = (3*y[:,None]+2*x[None,:]+7)[None,:,:]
    assert np.allclose(bilinear(a,y,x,np.array([.3,1.8]),np.array([.2,1.4])),(3*np.array([.3,1.8])[:,None]+2*np.array([.2,1.4])[None,:]+7)[None,:,:])
    audit = {'source_root': str(SOURCE), 'created_utc': datetime.now(timezone.utc).isoformat(),
             'method': 'retain CMEMS 0.2 degree wave grid; bilinear ERA5 u10/v10 from 0.25 degrees; no extrapolation, no temporal averaging',
             'input_files': [], 'annual': [], 'readback_verified': False}
    expected_hashes, source_states = {}, {}
    counts = np.zeros((61,51),dtype='int32')
    joint_counts = counts.copy()
    with tempfile.TemporaryDirectory() as tmp:
        staged = Path(tmp) / 'clean.nc'
        offset = 0
        with nc.Dataset(staged,'w',format='NETCDF4') as f:
            for name,size in [('time',None),('lat',61),('lon',51)]: f.createDimension(name,size)
            t = f.createVariable('time','i8',('time',)); t.units='hours since 2016-01-01 00:00:00'; t.calendar='proleptic_gregorian'; t.standard_name='time'; t.axis='T'
            for name,values,unit,standard,axis in [('lat',LAT,'degrees_north','latitude','Y'),('lon',LON,'degrees_east','longitude','X')]:
                c=f.createVariable(name,'f8',(name,)); c[:]=values; c.units=unit; c.standard_name=standard; c.axis=axis
            for name in VARS:
                v=f.createVariable(name,'f4',('time','lat','lon'),zlib=True,complevel=1,shuffle=True,chunksizes=(32,61,51),fill_value=np.nan)
                v.units=UNITS[name]; v.coordinates='time lat lon'
                v.source='CMEMS WAVERYS' if name in ['swh','mwp','mwd','mwd_sin','mwd_cos'] else 'ERA5'
            f['swh'].standard_name='sea_surface_wave_significant_height'
            f['mwp'].standard_name='sea_surface_wave_mean_period_from_variance_spectral_density_second_frequency_moment'
            f['mwp'].long_name='Mean wave period Tm02; not peak period or Tm-1'
            f['mwd'].standard_name='sea_surface_wave_from_direction'; f['mwd'].valid_range=np.array([0,360],dtype='float32'); f['mwd'].comment='From-direction; north=0, east=90 clockwise; 360 normalized to 0'
            f['u10'].standard_name='eastward_wind'; f['v10'].standard_name='northward_wind'
            f['u10'].comment=f['v10'].comment='10m component; bilinear 0.25 to 0.2 degree output grid; original effective resolution retained'
            f['wind_speed'].long_name='10m wind speed from interpolated u10 and v10'
            valid=f.createVariable('valid_wave_wind','u1',('time','lat','lon'),zlib=True,complevel=1,chunksizes=(32,61,51),fill_value=255)
            valid.flag_values=np.array([0,1],dtype='uint8'); valid.flag_meanings='incomplete complete'; valid.comment='All five primary fields finite; does not denote an independent land-sea classification'
            for year in range(2016,2026):
                paths={'wave':SOURCE/'01_海浪_CMEMS'/str(year)/f'cmems_wave_{year}.nc','wind':SOURCE/'02_风场_ERA5'/str(year)/f'era5_wind_{year}.nc'}
                for kind,p in paths.items():
                    st=p.stat(); source_states[str(p)]=(st.st_size,st.st_mtime_ns)
                    audit['input_files'].append({'year':year,'kind':kind,'path':str(p),'bytes':st.st_size,'sha256':digest_file(p)})
                with open_nc(paths['wave']) as wd, open_nc(paths['wind']) as ud:
                    w=prepare(wd,year,['swh','mwp','mwd'],'wave')
                    u=prepare(ud,year,['u10','v10'],'wind')
                    assert np.array_equal(w.time,u.time)
                    fields={v:np.array(w[v].transpose('time','latitude','longitude').values,dtype='float32') for v in ['swh','mwp','mwd']}
                    original={v:stats(a) for v,a in fields.items()}
                    flags={}
                    for v,a in fields.items():
                        bad=(~np.isfinite(a)) | ((a<0) if v=='swh' else (a<=0) if v=='mwp' else ((a<0)|(a>360)))
                        flags[v]=int((bad & np.isfinite(a)).sum()); a[bad]=np.nan
                    flags['mwd_360_to_0']=int((fields['mwd']==360).sum()); fields['mwd']%=360
                    wind_source={v:np.array(u[v].transpose('time','latitude','longitude').values,dtype='float32') for v in ['u10','v10']}
                    original.update({v:stats(a) for v,a in wind_source.items()})
                    for v,a in wind_source.items():
                        a[~np.isfinite(a)]=np.nan
                        fields[v]=bilinear(a,u.latitude.values,u.longitude.values,LAT,LON)
                        # Every 1 degree is a shared point: values must be preserved.
                        assert np.allclose(fields[v][:,::5,::5],a[:,::4,::4],atol=2e-5,equal_nan=True)
                    fields['wind_speed']=np.hypot(fields['u10'],fields['v10']).astype('float32')
                    r=np.deg2rad(fields['mwd']); fields['mwd_sin']=np.sin(r).astype('float32'); fields['mwd_cos']=np.cos(r).astype('float32')
                    wave_valid=np.isfinite(fields['swh'])&np.isfinite(fields['mwp'])&np.isfinite(fields['mwd'])
                    joint=wave_valid&np.isfinite(fields['u10'])&np.isfinite(fields['v10'])
                    counts+=wave_valid.sum(axis=0,dtype='int32'); joint_counts+=joint.sum(axis=0,dtype='int32')
                    n=len(w.time); sl=slice(offset,offset+n)
                    f['time'][sl]=((w.time.values.astype('datetime64[h]')-np.datetime64('2016-01-01T00','h'))/np.timedelta64(1,'h')).astype('int64')
                    for name,a in fields.items(): f[name][sl]=a; expected_hashes[f'{year}/{name}']=digest_array(a)
                    f['valid_wave_wind'][sl]=joint.astype('uint8')
                    audit['annual'].append({'year':year,'time_samples':n,'input_stats':original,'output_stats':{v:stats(a) for v,a in fields.items()},'physical_invalid_to_nan':flags,'joint_missing_fraction':float((~joint).mean()),'wind_missing_inside_wave_domain':int((wave_valid&~joint).sum()),'joint_flag_sha256':hashlib.sha256(joint.astype('uint8').tobytes()).hexdigest()})
                    offset+=n; f.sync(); print(f'MERGED {year}: {n} time samples; joint missing {(~joint).mean():.4%}',flush=True)
            assert offset==14612
            for name,array,description in [('wave_valid_count',counts,'Number of times all three wave variables are finite'),('joint_valid_count',joint_counts,'Number of times all five wave and wind variables are finite')]:
                v=f.createVariable(name,'i4',('lat','lon'),zlib=True);v[:]=array;v.long_name=description
            mask=f.createVariable('wave_valid_mask','u1',('lat','lon'));mask[:]=(counts>0).astype('uint8');mask.long_name='At least one valid wave observation time in supplied reanalysis data';mask.comment='Derived data availability mask; not an independent geographic land-sea mask'
            f.Conventions='CF-1.8'; f.title='CapeSafe harmonized CMEMS waves and ERA5 winds 2016 to 2025'; f.time_coverage_start='2016-01-01T00:00:00Z'; f.time_coverage_end='2025-12-31T18:00:00Z';f.history=audit['created_utc']+' merge_decade.py; source files preserved'
            f.wave_source='CMEMS WAVERYS GLOBAL_MULTIYEAR_WAV_001_032; VHM0 VTM02 VMDR'
            f.wind_source='ERA5 reanalysis-era5-single-levels; 10m u and v components'
            f.processing=audit['method']; f.missing_data_policy='Keep NaN, no temporal/spatial filling; wind retained over wave-missing grid points; use valid_wave_wind for joint analysis'
            f.period_definition='Tm02 throughout all ten years; not Tm-1 or Tp'; f.geospatial_lat_resolution=.2; f.geospatial_lon_resolution=.2
            f.input_manifest='source_manifest.json'
        # Reopen the completed file and read every value back by year/variable.
        with nc.Dataset(staged) as f:
            f.set_auto_mask(False)
            assert np.array_equal(f['time'][:],np.arange(14612,dtype='int64')*6)
            offset=0
            for row in audit['annual']:
                year,n=row['year'],row['time_samples']; sl=slice(offset,offset+n)
                for name in VARS: assert digest_array(f[name][sl])==expected_hashes[f'{year}/{name}'],(year,name)
                assert hashlib.sha256(f['valid_wave_wind'][sl].tobytes()).hexdigest()==row['joint_flag_sha256']
                offset+=n
            assert np.array_equal(f['wave_valid_count'][:],counts)
            assert np.array_equal(f['joint_valid_count'][:],joint_counts)
            assert np.array_equal(f['wave_valid_mask'][:],counts>0)
        audit['readback_verified']=True
        for name,(size,modified) in source_states.items():
            p=Path(name); assert (p.stat().st_size,p.stat().st_mtime_ns)==(size,modified),name
        dest=OUT/'capesafe_clean_2016_2025.nc.part'; shutil.copyfile(staged,dest)
        assert digest_file(dest)==digest_file(staged)
        dest.replace(final)
    audit.update(output_file=final.name,output_bytes=final.stat().st_size,output_sha256=digest_file(final),total_time_samples=14612,
                 wave_valid_grid_points=int((counts>0).sum()),wave_never_valid_grid_points=int((counts==0).sum()),
                 wave_intermittent_grid_points=int(((counts>0)&(counts<14612)).sum()))
    (OUT/'qc_details.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'source_manifest.json').write_text(json.dumps(audit['input_files'],ensure_ascii=False,indent=2),encoding='utf-8')
    rows=[]
    for annual in audit['annual']:
        for name,st in annual['output_stats'].items(): rows.append({'year':annual['year'],'variable':name,'time_samples':annual['time_samples'],'min':st['min'],'max':st['max'],'missing_fraction':st['missing_fraction'],'mean':st['sum']/st['finite'] if st['finite'] and name!='mwd' else '', 'physical_invalid_to_nan':annual['physical_invalid_to_nan'].get(name,0)})
    with (OUT/'annual_qc.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    lines=['CapeSafe 十年风浪数据质控记录','生成时间 '+audit['created_utc'],'',
           '一 数据与对齐','输入为10个CMEMS海浪文件和10个ERA5风场文件，均保留原样。',
           '输出 capesafe_clean_2016_2025.nc，维度time=14612、lat=61、lon=51。',
           '范围2016-01-01 00:00至2025-12-31 18:00 UTC，每日00/06/12/18四时次。',
           '纬度-42至-30、经度15至25，均升序，网格0.2度。',
           '保留海浪原0.2度值；风场先转升序，再将u10/v10从0.25度双线性插值至0.2度，无外推。',
           '风场原始有效分辨率仍为0.25度，不能宣称经插值获得更高真实分辨率。',
           'mwp全十年均为Tm02，单位秒，不混入Tm-1或峰值周期Tp。',
           'swh单位m；风分量和wind_speed单位m/s；mwd为来向，0北90东，360归一为0。',
           'wind_speed在风分量插值后计算；另存mwd_sin/mwd_cos供圆平均使用。','',
           '二 时间轴检查','20个输入时间轴均逐项匹配当年六小时时间轴。无缺时、重复时次或错位。',
           '平年1460时次，2016/2020/2024闰年1464时次；风浪时间完全相同。','',
           '三 缺测和物理范围','保留NaN，不填零，不插补海浪缺测；风场在海浪缺测区仍保留。',
           '仅将swh<0、mwp<=0、mwd不在[0,360]及非有限值置NaN，逐年计数见下表。',
           '没有用经验上限裁掉高波高或强风，避免误删极端事件。',
           f"存在有效海浪的格点{audit['wave_valid_grid_points']}；全时段无有效海浪格点{audit['wave_never_valid_grid_points']}；间歇缺测格点{audit['wave_intermittent_grid_points']}。",
           'wave_valid_mask只代表供给数据有无有效海浪，不是独立地理陆海掩膜。',
           'valid_wave_wind(time,lat,lon)=1表示五个主变量同时有效，联合统计应据此选择分母。','',
           '四 年度核验','年份 时次 海浪swh缺测率 风u/v缺测率 联合有效海域内风缺测数 物理异常置空数']
    for row in audit['annual']:
        st=row['output_stats'];bad=sum(v for k,v in row['physical_invalid_to_nan'].items() if k!='mwd_360_to_0')
        lines.append(f"{row['year']} {row['time_samples']} {st['swh']['missing_fraction']:.6%} {st['u10']['missing_fraction']:.6%}/{st['v10']['missing_fraction']:.6%} {row['wind_missing_inside_wave_domain']} {bad}")
    lines+=['','五 验证与限制','插值器用解析线性场测试；每年重合坐标点的风分量与源值核对通过。',
            '最终文件关闭重开，逐年逐变量读取全部值，SHA256与写入数组一致；联合标志和静态计数场亦核对通过。',
            '复制到交付目录后的完整文件SHA256与暂存文件一致；20个源文件大小和修改时间未改变。',
            'source_manifest.json给出20个输入文件的SHA256；数据集文件SHA256：'+audit['output_sha256'],
            'annual_qc.csv中的均值为有效格点时次等权平均，不是面积加权海域均值。波向不提供算术均值。',
            '计算P95/P99应逐格点使用完整time轴；本次未计算阈值或风险指数。',
            'Tm02的深水波长代理等派生指标需算法负责人确认，不自动当作峰值周期。',
            '缺测原因未用独立陆海地理数据验证；产品间差异、插值误差和风险模型性能不属于本次完整性验收。',
            '交付文件大小 '+str(audit['output_bytes'])+' 字节。']
    (OUT/'质控记录.txt').write_text('\n'.join(lines),encoding='utf-8')
    (OUT/'读取说明.txt').write_text('使用xarray.open_dataset打开capesafe_clean_2016_2025.nc。\n主变量swh/mwp/mwd/u10/v10，维度(time,lat,lon)。\nmwp是Tm02。缺测保留NaN。风场已在0.2度网格与海浪对齐。\n地图月均可对swh等沿time求mean(skipna=True)；mwd必须用mwd_sin/mwd_cos的平均向量求角度。\n使用valid_wave_wind选择五变量共同有效格点。面积统计需cos(lat)权重。\n不要把月平均场用于P95/P99。\nWindows中文目录下若netCDF4无法打开，可先复制到系统英文临时目录再读取。\n本次交付为NetCDF，没有更改现有core/data.py或声称已经制作parquet缓存。',encoding='utf-8')
    shutil.copyfile(Path(__file__),OUT/'merge_decade.py')
    print(json.dumps({k:audit[k] for k in ['output_bytes','total_time_samples','wave_valid_grid_points','wave_never_valid_grid_points','wave_intermittent_grid_points','readback_verified']},indent=2),flush=True)


if __name__=='__main__': main()
