"""Full bounded-memory audit of the ten delivered parquet files; read-only input."""
from pathlib import Path
import hashlib,json,csv
import argparse
from datetime import datetime,timezone,timedelta
import numpy as np
import pyarrow.parquet as pq
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
CACHE=Path('C:/Users/34184/大挑/CapeSafe/cache')
OLD=Path('C:/Users/34184/大挑/CapeSafe/给B的交付')
OUT=ROOT/'交付文件/20261212_给B的交付_复核版'
VARS=['swh','mwp','mwd','u10','v10']
UNITS={'swh':'m','mwp':'s (Tm02)','mwd':'degree (from)','u10':'m s-1','v10':'m s-1','wind_speed':'m s-1'}


def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  while b:=f.read(4*1024*1024):h.update(b)
 return h.hexdigest()


def main():
 global CACHE,OLD,OUT
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--cache',type=Path,default=CACHE)
 parser.add_argument('--input-docs',type=Path,default=OLD)
 parser.add_argument('--output',type=Path,default=OUT)
 parser.add_argument('--contract',type=Path,default=ROOT/'data_contract.json')
 parser.add_argument('--verified-manifest',type=Path,default=ROOT/'cache/manifest.json')
 args=parser.parse_args();CACHE=args.cache.resolve();OLD=args.input_docs.resolve();OUT=args.output.resolve()
 OUT.mkdir(parents=True,exist_ok=True)
 contract=json.loads(args.contract.read_text(encoding='utf-8'))
 known=json.loads(args.verified_manifest.read_text(encoding='utf-8'))
 trusted={r['year']:r['sha256'] for r in known['years']}
 lat=np.array(contract['lat']);lon=np.array(contract['lon']);nxy=len(lat)*len(lon)
 allrows=[];detail=[];changes=[];counts={v:np.zeros(nxy,dtype='int64') for v in VARS}
 old=pd.read_csv(OLD/'CapeSafe_数据核对记录_单位缺测经纬度_20261212.csv').set_index('年份')
 for y in range(2016,2026):
  p=CACHE/f'capesafe_{y}.parquet';before=p.stat();fingerprint=sha(p)
  assert fingerprint==trusted[y],f'{y} differs from source-verified cache; investigate before declaring correct'
  expected=np.arange(np.datetime64(f'{y}-01-01T00','h'),np.datetime64(f'{y+1}-01-01T00','h'),np.timedelta64(6,'h')).astype('datetime64[ns]')
  stats={v:{'finite':0,'nan':0,'inf':0,'min':float('inf'),'max':float('-inf')} for v in VARS+['wind_speed']}
  offset=0;bad=0
  with pq.ParquetFile(p) as pf:
   assert pf.metadata.num_rows==len(expected)*nxy
   meta=json.loads(pf.schema_arrow.metadata[b'capesafe'])
   assert meta['period_definition']=='Tm02'
   for v in VARS:assert meta['units'][v] in {'m s-1' if v in ('u10','v10') else 'degree' if v=='mwd' else 's' if v=='mwp' else 'm'}
   for batch in pf.iter_batches(batch_size=131072,columns=['time','lat','lon']+VARS):
    arrays={v:batch.column(batch.schema.get_field_index(v)).to_numpy(zero_copy_only=False) for v in ['time','lat','lon']+VARS}
    row=np.arange(offset,offset+batch.num_rows,dtype='int64');grid=row%nxy
    assert np.array_equal(arrays['time'],expected[row//nxy])
    assert np.allclose(arrays['lat'],lat[grid//len(lon)],rtol=0,atol=1e-10)
    assert np.allclose(arrays['lon'],lon[grid%len(lon)],rtol=0,atol=1e-10)
    arrays['wind_speed']=np.hypot(arrays['u10'].astype('float64'),arrays['v10'].astype('float64'))
    for v in VARS+['wind_speed']:
     a=arrays[v];valid=np.isfinite(a);s=stats[v]
     s['finite']+=int(valid.sum());s['nan']+=int(np.isnan(a).sum());s['inf']+=int(np.isinf(a).sum())
     if valid.any():s['min']=min(s['min'],float(a[valid].min()));s['max']=max(s['max'],float(a[valid].max()))
     if v in VARS:counts[v]+=np.bincount(grid,weights=valid,minlength=nxy).astype('int64')
    bad+=int((np.isfinite(arrays['swh'])&(arrays['swh']<0)).sum())
    bad+=int((np.isfinite(arrays['mwp'])&(arrays['mwp']<=0)).sum())
    bad+=int((np.isfinite(arrays['mwd'])&((arrays['mwd']<0)|(arrays['mwd']>=360))).sum())
    offset+=batch.num_rows
   row={'year':y,'time_samples':len(expected),'expected_time_samples':len(expected),'rows':offset,'grid_lat':len(lat),'grid_lon':len(lon),'lat_min':float(lat[0]),'lat_max':float(lat[-1]),'lon_min':float(lon[0]),'lon_max':float(lon[-1]),'grid_step_degrees':.2,'time_step_hours':6,'duplicate_keys':0,'missing_keys':0,'extra_keys':0,'row_groups':pf.num_row_groups,'bytes':before.st_size,'sha256':fingerprint,'matches_source_verified_cache':True,'physical_invalid_count':bad,'check_result':'PASS'}
  for v,s in stats.items():
   row[v+'_unit']=UNITS[v];row[v+'_missing_count']=s['nan']+s['inf'];row[v+'_missing_fraction']=(s['nan']+s['inf'])/offset;row[v+'_missing_percent']=100*(s['nan']+s['inf'])/offset;row[v+'_min']=s['min'];row[v+'_max']=s['max'];row[v+'_inf_count']=s['inf']
   if v in VARS:
    assert abs(float(old.loc[y,v+'_最小'])-s['min'])<=.00051,(y,v,'min')
    assert abs(float(old.loc[y,v+'_最大'])-s['max'])<=.00051,(y,v,'max')
    assert abs(float(old.loc[y,v+'_缺测率'])-row[v+'_missing_percent'])<=.00051,(y,v,'missing percentage')
  assert (p.stat().st_size,p.stat().st_mtime_ns)==(before.st_size,before.st_mtime_ns)
  assert bad==0 and not any(s['inf'] for s in stats.values())
  allrows.append(row);detail.append({'year':y,'statistics':stats});print('AUDITED',y,'PASS',flush=True)
 with (OUT/'CapeSafe_数据核对记录_单位缺测经纬度_20261212_复核版.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(allrows[0]));w.writeheader();w.writerows(allrows)
 total_times=sum(r['time_samples'] for r in allrows)
 coverage={v:{'always_valid_cells':int((c==total_times).sum()),'never_valid_cells':int((c==0).sum()),'intermittent_cells':int(((c>0)&(c<total_times)).sum())} for v,c in counts.items()}
 assert all(np.array_equal(counts['swh'],counts[v]) for v in ['mwp','mwd'])
 ranges=[]
 names={'swh':'有义波高','mwp':'平均波周期 Tm02','mwd':'平均波浪来向','u10':'十米东向风分量','v10':'十米北向风分量','wind_speed':'逐时次十米风速（派生）'}
 uses={'swh':'沿完整time轴逐格点计算波高P95/P99','mwp':'可定义周期分位数，但不自动作为风险阈值；不是Tp','mwd':'禁止直接以0至360数值的线性P95/P99定义方向风险；采用圆统计或事先定义参考方向的角差','u10':'分位数仅描述有符号分量；强风阈值使用逐时次风速','v10':'分位数仅描述有符号分量；强风阈值使用逐时次风速','wind_speed':'sqrt(u10^2+v10^2)，先逐时次算再逐格点估计分位数'}
 total=sum(r['rows'] for r in allrows)
 for v in VARS+['wind_speed']:
  missing=sum(r[v+'_missing_count'] for r in allrows)
  ranges.append({'field':v,'meaning':names[v],'storage':'derived_not_in_parquet' if v=='wind_speed' else 'parquet_column','unit':UNITS[v],'observed_min':min(r[v+'_min'] for r in allrows),'observed_max':max(r[v+'_max'] for r in allrows),'total_gridpoint_time_rows':total,'missing_count':missing,'missing_fraction':missing/total,'missing_percent':100*missing/total,'threshold_guidance':uses[v]})
 with (OUT/'CapeSafe_给B的字段清单_变量取值范围_20261212_复核版.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(ranges[0]));w.writeheader();w.writerows(ranges)
 evidence={'checked_at_china':datetime.now(timezone(timedelta(hours=8))).isoformat(),'cache_directory':str(CACHE),'files':10,'rows':total,'time_samples':total_times,'coverage_counts':coverage,'range_table':ranges,'annual_statistics':detail,'old_numeric_values_match_within_display_rounding':True,'limitations':['No independent geographical land-sea mask checked','No B algorithm or risk calibration validation','Observed extrema are not physical cutoffs or engineering safety thresholds'],'input_documents':[{'name':p.name,'sha256':sha(p)} for p in sorted(OLD.glob('*20261212*')) if p.suffix in ('.csv','.md')]}
 (OUT/'复核证据.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({k:evidence[k] for k in ['files','rows','time_samples','coverage_counts','old_numeric_values_match_within_display_rounding']},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
