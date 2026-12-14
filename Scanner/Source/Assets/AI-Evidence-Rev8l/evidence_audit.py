"""Read-only comparison of supplied artifacts. Never authenticates stock or authorizes edits."""
import csv, hashlib, json, struct, re, xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path(__file__).resolve().parent
E=ROOT/'evidence'
SIZE=1048576
OS=12587811
WORKING="PeopleEater_811_rev8l.bin"
WORKING_SHA="5eac1d84fb02cd9e077aea0ce662f3ead9be53144bb73b2853297aa13c9e04b4"
PROTECTION=re.compile(r'knock|misfire|rev.limit|rpm.limit|fuel.cut|over.?temp|shutdown|torque|dtc|failsafe|failure|fault|protection|limiter|abuse|mil enabl',re.I)
FUEL=re.compile(r'injector|pulse.width|fuel|stoich|closed.loop|open.loop|volumetric|VE table|MAF|airflow|spark|idle',re.I)
def sha(b):return hashlib.sha256(b).hexdigest()
def u32(b,p):return struct.unpack_from('>I',b,p)[0]
def words(b,a,z):
    if not (0<=a<=z<=SIZE and (z-a)%2==0):raise ValueError('Invalid checksum span')
    return sum(x[0] for x in struct.iter_unpack('>H',b[a:z]))
def identify(b):
    if len(b)!=SIZE or u32(b,0x504)!=OS:raise ValueError('Wrong BIN length or OS')
    end=u32(b,0x510)+1
    if not 0x20000<=end<=SIZE:raise ValueError('Invalid OS checksum endpoint')
    checks=[(0x500,(-words(b,0,0x500)-words(b,0x502,0x4000)-words(b,0x20000,end))&65535)]
    segments=[]; last=0x7fff
    for p in range(0x514,0x54c,8):
        a,z=u32(b,p),u32(b,p+4)
        if not(last<a<z<0x20000 and a%2==0 and z%2==1):raise ValueError('Invalid segment bounds')
        checks.append((a,-words(b,a+2,z+1)&65535))
        segments.append({'start':hex(a),'end':hex(z),'header_hex':b[a+2:a+10].hex()});last=z
    return {'os':OS,'size':len(b),'sha256':sha(b),'additive_checksums_pass':all(int.from_bytes(b[a:a+2],'big')==v for a,v in checks),'segments':segments,'stock_authenticated':False}
def read_pinned():
    s=json.loads((E/'sources.json').read_text(encoding='utf-8'))
    data={}
    for item in s['files']:
        b=(E/item['name']).read_bytes()
        if sha(b)!=item['sha256']:raise ValueError('Evidence hash mismatch: '+item['name'])
        data[item['name']]=b
    if sha(data[WORKING])!=WORKING_SHA:raise ValueError('Working Rev8l hash mismatch')
    return s,data
def raw_compare(a,b,xdf):
    root=ET.fromstring(xdf)
    base=root.find('XDFHEADER/BASEOFFSET')
    if base is None or base.get('offset')!='0':raise ValueError('Unsupported XDF base offset')
    results=[];skipped=[];covered=set()
    for t in root:
        if t.tag not in ('XDFFLAG','XDFCONSTANT','XDFTABLE'):continue
        title=t.findtext('title','');axis=t.find("XDFAXIS[@id='z']") if t.tag=='XDFTABLE' else t
        item=axis.find('EMBEDDEDDATA') if axis is not None else None
        try:
            if item is None:raise ValueError('no embedded data')
            addr=int(item.get('mmedaddress',''),0);bits=int(item.get('mmedelementsizebits','16'))
            if bits not in (8,16,32) or any(int(item.get(k,'0'))!=0 for k in ('mmedmajorstridebits','mmedminorstridebits')):raise ValueError('stride or width not verified')
            n=int(item.get('mmedrowcount','1'))*int(item.get('mmedcolcount','1'));w=bits//8;end=addr+n*w
            if not (0<=addr<end<=SIZE and n<=65536):raise ValueError('out of range')
            mask=int(t.findtext('mask','0'),0) if t.tag=='XDFFLAG' else None
            if mask is not None and not 0<mask<(1<<bits):raise ValueError('invalid mask')
        except (ValueError,TypeError) as e:
            skipped.append({'title':title,'reason':str(e)});continue
        changed=[]
        for i in range(n):
            p=addr+i*w; old=int.from_bytes(a[p:p+w],'big');new=int.from_bytes(b[p:p+w],'big')
            if mask is not None:old&=mask;new&=mask
            if old!=new:
                changed.append({'index':i,'offset':hex(p),'reference_raw':old,'candidate_raw':new})
                if mask is None:covered.update(range(p,p+w))
                # Flag masks must not mark unrelated changed bits as covered.
        results.append({'title':title,'id':t.get('uniqueid'),'address':hex(addr),'elements':n,'bits':bits,'mask':hex(mask) if mask is not None else None,'units':axis.findtext('units',''),'equation':(axis.find('MATH').get('equation') if axis.find('MATH') is not None else None),'priority':'protection/diagnostic' if PROTECTION.search(title) else 'calibration' if FUEL.search(title) else 'other','changed_cells':len(changed),'changes':changed})
    diffs=[i for i,(x,y) in enumerate(zip(a,b)) if x!=y]
    ranges=[];start=last=None
    for i in diffs:
        if last is None or i!=last+1:
            if last is not None:ranges.append([hex(start),hex(last)])
            start=i
        last=i
    if last is not None:ranges.append([hex(start),hex(last)])
    return {'compared_entries':len(results),'skipped':skipped,'changed_entries':sum(bool(x['changes']) for x in results),'protection_changes':[x for x in results if x['changes'] and x['priority']=='protection/diagnostic'],'changed_bytes':len(diffs),'uncovered_changed_bytes':sum(i not in covered for i in diffs),'changed_byte_ranges':ranges,'entries':results,'limitations':'Raw storage only: duplicate/overlapping definitions possible; index is physical order, not a semantic cell. Nonzero strides skipped. Byte differences include headers, checksums, metadata and unmapped data. No classification is a conclusion of unsafe tuning.'}
def audit():
    sources,data=read_pinned();a=data['reference_candidate.bin'];b=data[WORKING];older=data['rev6_earlier.bin'];rev6=data['rev6_candidate.bin'];xdf=data['12587811 OS 2025-07-17.xdf']
    imgs={k:identify(v) for k,v in data.items() if k.endswith('.bin')}
    if not all(i['additive_checksums_pass'] for i in imgs.values()):raise ValueError('BIN checksum mismatch')
    return {'images':imgs,'stock_alias_rejected':'Stock_Base_Tune.bin SHA-256 equals rev6_earlier.bin; not independent','reference_status':'UNAUTHENTICATED_REFERENCE_CANDIDATE','comparison':raw_compare(a,b,xdf),'earlier_comparison':raw_compare(a,older,xdf),'rev6_revision_comparison':raw_compare(older,rev6,xdf),'rev8l_vs_rev6':raw_compare(rev6,b,xdf),'working_baseline':WORKING,'working_baseline_sha256':WORKING_SHA,'physical_write_enabled':False,'calibration_change_authorized':False}
def policy_context():
    p=json.loads((E/'engine_profile.json').read_text(encoding='utf-8'))
    # Re-hash pinned inputs each time; saved JSON is not an approval token.
    sources,data=read_pinned()
    for k,v in data.items():
        if k.endswith('.bin') and not identify(v)['additive_checksums_pass']:raise ValueError('Evidence checksum failure')
    c=raw_compare(data['reference_candidate.bin'],data[WORKING],data['12587811 OS 2025-07-17.xdf'])
    # Protect all 14 historic differing definitions, including any no longer different.
    prior=raw_compare(data['reference_candidate.bin'],data['rev6_candidate.bin'],data['12587811 OS 2025-07-17.xdf'])
    locked={v['title'] for v in prior['protection_changes']}|{v['title'] for v in c['protection_changes']}
    from calibration import catalog
    idle=catalog(data[WORKING])
    idle['image_role']='operator-selected Rev8l working baseline; NOT proof of installed PCM content'
    idle['limitations'].append('Do not infer real engine response from table values.')
    return {'state':'DIAGNOSTICS_ONLY','factory_baseline_verified':False,'actual_flash_verified':False,'calibration_change_authorized':False,'physical_write_enabled':False,'working_baseline':{'file':WORKING,'sha256':WORKING_SHA,'os':OS,'checksums_pass':True,'role':'working reference only, not proven installed'},'locked_protection_titles':sorted(locked),'working_idle_catalog':idle,'engine':p['reported_build'],'blockers':p['unresolved'],'source_notes':[{k:x[k] for k in ('id','use')} for x in sources['references']],'comparison_candidate':{'warning':'Not verified factory. Raw differences only, never copy values.','changed_entries':c['changed_entries'],'changed_bytes':c['changed_bytes'],'protection_difference_titles':[x['title'] for x in c['protection_changes']],'skipped_entries':len(c['skipped'])},'stock_alias_rejected':'Stock_Base_Tune.bin equals earlier Rev6; not independent','protection_policy':'Operator instruction: leave all 14 differing protection/diagnostic entries alone. Read-only audit only; no suggestions to change or restore them, no automatic changes. Do not suppress active faults or treat the existing protections as proven safe.'}
def write_reports():
    r=audit();out=ROOT/'results';out.mkdir(exist_ok=True)
    (out/'baseline_audit.json').write_text(json.dumps(r,indent=2),encoding='utf-8')
    for key in ('comparison','earlier_comparison','rev6_revision_comparison','rev8l_vs_rev6'):
        with (out/(key+'_raw_cells.csv')).open('w',newline='',encoding='utf-8') as f:
            w=csv.writer(f);w.writerow(['title','priority','units_from_xdf','equation_from_xdf','physical_index','offset','reference_raw','candidate_raw','mask'])
            for t in r[key]['entries']:
                for e in t['changes']:w.writerow([t['title'],t['priority'],t['units'],t['equation'],e['index'],e['offset'],e['reference_raw'],e['candidate_raw'],t['mask']])
    for k in ('comparison','earlier_comparison','rev6_revision_comparison','rev8l_vs_rev6'):
        c=r[k]; print(k, 'entries',c['compared_entries'],'changed',c['changed_entries'],'priority',len(c['protection_changes']),'bytes',c['changed_bytes'],'skipped',len(c['skipped']))
    print('Stock authentication: NOT VERIFIED; PCM writes: DISABLED')
if __name__=='__main__':write_reports()
