"""Recorded and live telemetry analysis. No physical write code."""
import math,statistics as st,collections
def num(x):return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)
def mean(xs):return round(st.fmean(xs),3) if xs else None
def summarize(rows):
    fields=sorted(set().union(*(r.keys() for r in rows))) if rows else []
    metrics={}
    for k in fields:
        if k in ('time','source'):continue
        vs=[r[k] for r in rows if num(r.get(k))]
        if vs:metrics[k]={'count':len(vs),'min':min(vs),'mean':mean(vs),'max':max(vs)}
    idle=[r for r in rows if num(r.get('rpm')) and 600<=r['rpm']<=1200 and num(r.get('speed')) and abs(r['speed'])<.1 and num(r.get('desired')) and 600<=r['desired']<=1200]
    err=[r['rpm']-r['desired'] for r in idle]; volts=[r['wb_volts'] for r in idle if num(r.get('wb_volts'))]
    afr=[v/.5+9.57 for v in volts if .05<v<4.95]
    ret={'samples':len(rows),'stationary_idle_candidates':len(idle),'tracking_error_rpm':{'mean':mean(err),'min':min(err) if err else None,'max':max(err) if err else None,'mae':mean([abs(x) for x in err])},'wideband_candidate_afr':{'mean':mean(afr),'accepted_samples':len(afr),'rail_or_invalid':len(volts)-len(afr),'verified':False},'all_numeric_channels':metrics,'fuel_status_counts':dict(collections.Counter(str(r.get('fuel_status')) for r in idle))}
    for k in ('spark','idle_base_spark','idle_spark_correction','map','maf','ect','iat','kr','idle_airflow_pid_2228','stft1','stft2','ltft1','ltft2'):
        ret.setdefault('idle_metrics',{})[k]=mean([r[k] for r in idle if num(r.get(k))])
    ret['tracking_error_rpm'].update(under_50=sum(x < -50 for x in err),over_50=sum(x > 50 for x in err),within_50=sum(abs(x)<=50 for x in err))
    ret['temperature_bins']={}
    for label,lo,hi in [('below_60C',-100,60),('60_to_80C',60,80),('80_to_100C',80,100),('above_100C',100,300)]:
        e=[r['rpm']-r['desired'] for r in idle if num(r.get('ect')) and lo<=r['ect']<hi]
        ret['temperature_bins'][label]={'samples':len(e),'mean_error':mean(e),'mae':mean([abs(x) for x in e])}
    ret['advice']=advise(ret)
    return ret
def advise(s):
    n=s['stationary_idle_candidates'];err=s['tracking_error_rpm']['mean'];r=[]
    if n<10:r.append('Insufficient stationary running samples; no calibration change.')
    elif err is not None and err<-30:r.append('RPM is below desired at candidate idle; examine base idle airflow, actual throttle, and spark authority. Do not raise desired RPM to hide tracking error.')
    elif err is not None and err>30:r.append('RPM exceeds desired; examine excess airflow and spark correction before changing target.')
    else:r.append('Mean tracking error is near desired; inspect variability and load transitions before calibration changes.')
    if s['fuel_status_counts'] and all('closed' not in x.lower() for x in s['fuel_status_counts']):r.append('Closed-loop fuel status is not established; zero trims cannot prove correct fueling.')
    if s['idle_metrics'].get('maf') is None:r.append('MAF telemetry missing; airflow diagnosis is incomplete.')
    if s['tracking_error_rpm']['mae'] is not None and s['tracking_error_rpm']['mae']>50:r.append('Tracking variation is substantial; separate underspeed and overspeed, warm-up, load transitions and steady-state windows before changing gains.')
    if s['wideband_candidate_afr']['rail_or_invalid']:r.append('Wideband rail samples present; exclude those and verify sensor transfer function/controller independently.')
    if not s['wideband_candidate_afr']['verified']:r.append('No fuel correction: wideband not independently validated.')
    r.append('Gear and normalized accelerator interlock not verified by these channels; stationary samples are idle candidates, not proof of Park/Neutral.')
    r.append('No automatic PCM write. An engine-off permanent tune is a separate verified workflow.')
    return r
