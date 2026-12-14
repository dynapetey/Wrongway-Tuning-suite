"""Native scanner bridge. Read-only, no adapter access or write endpoint."""
import bisect, json, math, os, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent / "AI-Evidence-Rev8l"
EXPECTED = "5eac1d84fb02cd9e077aea0ce662f3ead9be53144bb73b2853297aa13c9e04b4"
OS = 12587811
def norm(s):
    return re.sub(r"[^a-z0-9%°/]+", "", str(s).lower())
def number(x):
    return isinstance(x, (int,float)) and not isinstance(x,bool) and math.isfinite(x)
# Exact names and physical units; SAE/GM live PIDs differ from HP Tuners IDs.
FIELDS = [
 ("rpm", ["Engine Speed","RPM","Engine RPM"], ["rpm"]),
 ("desired", ["Desired Idle Speed","Idle Desired RPM","Desired Idle RPM","Idle Speed Desired"], ["rpm"]),
 ("speed", ["Vehicle Speed Sensor","Vehicle Speed","Speed"], ["kph","km/h","mph"]),
 ("ect", ["ECT Sensor","Engine Coolant Temperature","Coolant Temperature","ECT"], ["°c","c","°f","f","degc","degf"]),
 ("iat", ["IAT Sensor","Intake Air Temperature","IAT"], ["°c","c","°f","f","degc","degf"]),
 ("map", ["MAP Sensor","Manifold Absolute Pressure","MAP"], ["kpa"]),
 ("maf", ["MAF Sensor","Mass Air Flow","Mass Airflow","MAF"], ["g/s"]),
 ("spark", ["Ignition Timing","Spark Advance","Timing Advance","Spark"], ["°","deg","degrees"]),
 ("kr", ["Knock Retard Degrees","Knock Retard","KR"], ["°","deg","degrees"]),
 ("wb_volts", ["A/C High Side Pressure Sensor","A/C Pressure Sensor","AC Pressure Sensor","A/C Pressure","Air Conditioning Pressure Sensor","A/C High Side Pressure"], ["v","volt","volts"]),
 ("fuel_status", ["Fueling Mode","Fuel System Status","Fuel System 1 Status","Fuel System 1"], ["raw","","status"]),
 ("stft1", ["Short Term FT Left Bank","Short Term Fuel Trim Bank 1","Short Term Fuel Trim B1","STFT Bank 1"], ["%"]),
 ("stft2", ["Short Term FT Right Bank","Short Term Fuel Trim Bank 2","Short Term Fuel Trim B2","STFT Bank 2"], ["%"]),
 ("ltft1", ["Long Term FT Left Bank","Long Term Fuel Trim Bank 1","Long Term Fuel Trim B1","LTFT Bank 1"], ["%"]),
 ("ltft2", ["Long Term FT Right Bank","Long Term Fuel Trim Bank 2","Long Term Fuel Trim B2","LTFT Bank 2"], ["%"]),
 ("idle_airflow_pid_2228", ["Desired IAC Airflow","Desired Idle Airflow"], ["g/s"]),
 ("idle_base_spark", ["Idle Base Spark","Base Idle Spark"], ["°","deg","degrees"]),
 ("idle_spark_correction", ["Idle Spark Correction","Idle Spark Advance Correction"], ["°","deg","degrees"]),
]
def field_for(c):
    name,unit=norm(c.get("name","")), norm(c.get("unit",""))
    for key,names,units in FIELDS:
        if name in map(norm,names) and unit in units: return key,unit
    return None,unit
def convert(k,u,v,txt):
    if k=="fuel_status":
        # No interpretation of arbitrary numeric manufacturer fuel-status codes.
        return txt if isinstance(txt,str) and txt.strip() else ("raw:"+str(v) if number(v) else None)
    if not number(v):return None
    if k in ("ect","iat") and u in ("°f","f","degf"): return (v-32)/1.8
    if k=="speed" and u=="mph":return v*1.609344
    return v
def align(payload):
    data={}; ambiguous=set(); unknown=[]; mapping={}
    for c in payload.get("channels",[]):
        k,u=field_for(c)
        if not k:
            unknown.append(str(c.get("name",""))+" ["+str(c.get("unit",""))+"]")
            continue
        if k in data or k in ambiguous:
            ambiguous.add(k); data.pop(k,None); mapping.pop(k,None);continue
        samples={}
        for r in c.get("samples",[]):
            t=r.get("t")
            v=convert(k,u,r.get("number"),r.get("text"))
            # Retain invalid readings as missing; never use previous good values across invalid readings.
            if type(t) is int:samples[t]=v
        ts=sorted(samples)
        if ts:
            data[k]=(ts,[samples[t] for t in ts]);mapping[k]={"name":c.get("name"),"unit":c.get("unit"),"pid":c.get("pid")}
    rows=[]
    end=payload.get("end")
    if "rpm" in data and type(end) is int:
        for t in data["rpm"][0]:
            if not end-60000<=t<=end:continue
            row={"time":t}
            for k,(ts,vs) in data.items():
                i=bisect.bisect_right(ts,t)-1
                if i>=0 and t-ts[i]<=1500 and vs[i] is not None:row[k]=vs[i]
            if "rpm" in row:rows.append(row)
    return rows,mapping,sorted(ambiguous),unknown
def context():
    if not (ROOT/"evidence"/"sources.json").is_file():raise RuntimeError("Private Rev8l evidence is missing. Install the exact operator evidence folder at "+str(ROOT/"evidence")+"; review is blocked.")
    sys.path.insert(0,str(ROOT))
    from evidence_audit import policy_context
    c=policy_context()
    b=c["working_baseline"]
    if b["sha256"]!=EXPECTED or b["os"]!=OS or b["checksums_pass"] is not True or len(c["locked_protection_titles"])!=14:
        raise RuntimeError("Pinned baseline or protected-entry check failed")
    if c["physical_write_enabled"] or c["calibration_change_authorized"]:
        raise RuntimeError("Read-only evidence policy mismatch")
    return c
def review(p,generate=None):
    return _review(p,context(),generate)

def _review(p,c,generate=None):
    sys.path.insert(0,str(ROOT))
    from idle_analysis import summarize
    b=c["working_baseline"]
    mode=p.get("mode","baseline")
    rows,mapped,ambiguous,unknown=align(p)
    summary=summarize(rows)
    blockers=[]
    if mode!="scanner-live":blockers.append("No fresh live scan; recorded data cannot verify installed calibration.")
    if mode=="scanner-live" and p.get("os")!=OS:blockers.append("OS 12587811 not identified in this recording session.")
    if summary["stationary_idle_candidates"]<10:blockers.append("Insufficient aligned stationary running samples (need RPM, desired RPM, and vehicle speed).")
    for k in ("ect","maf","map","spark","kr","wb_volts","fuel_status"):
        if k not in mapped:blockers.append("Missing unambiguous channel: "+k)
    if rows and (not number(p.get("end")) or p["end"]-rows[-1]["time"]>1500):blockers.append("RPM stream is stale.")
    candidate=[r for r in rows if 600<=r["rpm"]<=1200 and number(r.get("speed")) and abs(r["speed"])<.1 and number(r.get("desired")) and 600<=r["desired"]<=1200]
    required=("ect","maf","map","spark","kr","wb_volts","fuel_status")
    complete=[r for r in candidate if all(k in r for k in required) and .05<r["wb_volts"]<4.95]
    if len(complete)<10:blockers.append("Fewer than ten idle candidates with fresh complete required telemetry and non-rail wideband.")
    if candidate and any(r.get("kr",0)>0 for r in candidate):blockers.append("Knock retard reported; investigate before tuning.")
    if candidate and any(not 0<r.get("ect",-1)<110 for r in complete):blockers.append("Coolant reading outside review window.")
    result={"mode":mode,"source":p.get("source"),"session_os":p.get("os"),"baseline":b,
          "factory_reference_verified":False,"actual_pcm_flash_verified":False,
          "pcm_writes":False,"protected_entries":c["locked_protection_titles"],
          "operator_reported_build":c["engine"],"wideband_formula":"volts / 0.5 + 9.57; reject rails",
          "mapped_channels":mapped,"ambiguous_channels":ambiguous,"other_recorded_channels":unknown,
          "complete_idle_candidates":len(complete),"telemetry":summary,"inference_blockers":blockers,
          "model":{"state":"not_run","model":"qwen2.5:1.5b","pcm_control":False}}
    if not blockers:
        if generate is None:
            from ai_model import generate
        prompt=("You are an advisory-only idle diagnostic reviewer for a P59 LM7. "
                "The selected working baseline is NOT verified factory or actual flash. Stock injectors and wideband accuracy are operator reports. "
                "Do not propose numeric calibration adjustments, write addresses, commands, protection changes, or claim safety. "
                "Do not treat zero trims as proof of correct fueling. Report evidence, uncertainty, and what to inspect next. "
                "Gear and accelerator interlocks are not verified. Use only the supplied telemetry and pinned evidence.\n"
                +json.dumps({"telemetry":summary,"working_idle_catalog":c["working_idle_catalog"],"locked_protections":c["locked_protection_titles"],"engine":c["engine"],"blockers":c["blockers"]},ensure_ascii=True,allow_nan=False))
        try:result["model"]=generate(prompt,"qwen2.5:1.5b")
        except Exception as e:result["model"]={"state":"unavailable","model":"qwen2.5:1.5b","detail":str(e),"pcm_control":False}
    return result
def self_test():
    def ch(n,u,v,times=range(0,20000,1000)):
        return {"name":n,"unit":u,"samples":[{"t":t,"number":v} for t in times]}
    channels=[ch("Engine Speed","RPM",800),ch("Desired Idle Speed","RPM",825),ch("Vehicle Speed Sensor","kph",0),ch("ECT Sensor","°F",194),ch("IAT Sensor","°C",25),ch("MAF Sensor","g/s",7),ch("MAP Sensor","kPa",40),ch("Ignition Timing","°",15),ch("Knock Retard Degrees","°",0),ch("A/C High Side Pressure Sensor","Volts",2.5),ch("Fueling Mode","Raw",2)]
    p={"mode":"scanner-live","source":"synthetic test only","os":OS,"end":19000,"channels":channels}
    calls=[]
    def mock(prompt,model):
        assert model=="qwen2.5:1.5b" and "NOT verified" in prompt
        calls.append(model); return {"state":"mocked","pcm_control":False}
    # Synthetic context never enters the production review entry point.
    fixture={"working_baseline":{"sha256":"synthetic-only","os":OS,"checksums_pass":True},"locked_protection_titles":["synthetic-"+str(i) for i in range(14)],"engine":{},"working_idle_catalog":{},"blockers":[]}
    r=_review(p,fixture,mock)
    assert not r["inference_blockers"] and r["model"]["state"]=="mocked" and not r["pcm_writes"]
    assert r["telemetry"]["wideband_candidate_afr"]["mean"]==14.57
    assert r["telemetry"]["idle_metrics"]["ect"]==90
    for q in (dict(p,mode="scanner-recorded"),dict(p,os=None),dict(p,os=1),dict(p,mode="scanner-stale"),dict(p,end=30000),dict(p,channels=channels[:-1]),dict(p,channels=channels+[channels[0]]),dict(p,channels=channels[:-2]+[ch("A/C High Side Pressure Sensor","kPa",2.5),channels[-1]]),dict(p,channels=channels[:-2]+[ch("A/C High Side Pressure Sensor","Volts",5),channels[-1]])):
        rs=_review(q,fixture,mock);assert rs["inference_blockers"] and rs["model"]["state"]=="not_run" and not rs["pcm_writes"]
    assert len(calls)==1
    assert _review({"mode":"baseline","channels":[]},fixture,mock)["model"]["state"]=="not_run"
    # Production path must either verify real private evidence or fail closed, never use synthetic context.
    if (ROOT/"evidence"/"sources.json").is_file():
        c=context();assert len(c["locked_protection_titles"])==14
        assert review({"mode":"baseline","channels":[]},mock)["model"]["state"]=="not_run"
        print("Private Rev8l evidence hash and 14 protected definitions verified.")
    else:
        try:review(p,mock)
        except RuntimeError as e:assert "Private Rev8l evidence is missing" in str(e)
        else:raise AssertionError("Missing private evidence did not block production review")
        assert len(calls)==1
        print("Private Rev8l evidence absent: production inference blocked as designed.")
    print("AI Idle bridge: synthetic validation scenarios passed; units, stale/OS gates, no PCM writes.")
if __name__=="__main__":
    if "--self-test" in sys.argv:self_test()
    else:
        try:
            raw=sys.stdin.read(24*1024*1024+1)
            if len(raw)>24*1024*1024:raise ValueError("Snapshot too large")
            print(json.dumps(review(json.loads(raw)),indent=2,ensure_ascii=False,allow_nan=False))
        except Exception as e:
            print(str(e),file=sys.stderr);sys.exit(1)

