"""Read-only exact-image idle table catalog based on supplied 12587811 XDF."""
import json,struct,hashlib
from pathlib import Path
ROOT=Path(__file__).parent
ROM=ROOT/'firmware'/'PeopleEater_811_RTT_IDLE_EXPERIMENTAL_NOT_FOR_FLASH.bin'
ECT=[-40,-18,3,25,46,68,90,111,133,154,176,198,219,241,262,284]
ERR=[0,20,40,60,80,100,150,200,250,300,350,400]
OVER=[0,12.5,25,37.5,50,100,150,200,250,300]
UNDER=[-300,-250,-200,-150,-100,-50,-37.5,-25,-12.5,0]
# B4514 column description and labels conflict in source XDF. Preserve raw indexed column numbers.
SPECS={
'B4603':(0xf378,ECT,['Gear','Gear A/C','P/N','P/N A/C'],5.12,False,'RPM'),
'B4307':(0xecbc,ECT,['In Gear','P/N'],1024,False,'g/s'),
'B4514':(0xf246,ERR,['Raw col 0','Raw col 1','Raw col 2','Raw col 3'],1024,True,'g/s'),
'B4515':(0xf2a6,ERR,['D overspeed','D overspeed A/C','P/N overspeed','D underspeed','D underspeed A/C','P/N underspeed'],128,True,'g/s'),
'B5935':(0x1316c,OVER,['Overspeed'],45.5,True,'degrees'),
'B5936':(0x13180,UNDER,['Underspeed'],45.5,True,'degrees')}
def table(rom,key):
 addr,axis,cols,div,signed,unit=SPECS[key]
 data=[]
 for i,col in enumerate(cols):
  raw=struct.unpack_from('>'+str(len(axis))+('h' if signed else 'H'),rom,addr+2*i*len(axis))
  data.append({'column_index':i,'label':col,'raw':list(raw),'values':[round(x/div,5) for x in raw]})
 return dict(id=key,address=hex(addr),axis=axis,axis_unit='degF' if key in ('B4603','B4307') else 'RPM error',unit=unit,divisor=div,columns=data,storage='column-major based on XDF flags and native B4603 curve reference; other table layouts pending independent firmware trace')
def interpolate(xs,ys,x):
 if x<=xs[0]:return ys[0]
 if x>=xs[-1]:return ys[-1]
 for i in range(1,len(xs)):
  if x<=xs[i]:return ys[i-1]+(ys[i]-ys[i-1])*(x-xs[i-1])/(xs[i]-xs[i-1])
 raise AssertionError()
def target(rom,ect_c,condition=2):
 t=table(rom,'B4603')
 return round(interpolate(t['axis'],t['columns'][condition]['raw'],ect_c*1.8+32))
def catalog(rom):
 return {'rom_sha256':hashlib.sha256(rom).hexdigest(),'xdf':'12587811 OS 2025-07-17.xdf','tables':{k:table(rom,k) for k in SPECS},'limitations':['B4514 XDF column order description disagrees with column labels; no edits until verified.','B4307 also affects non-idle operation; no automated changes.','Interpolation preview uses XDF labeled axes; exact native fixed-point interpolation not emulated.','No BIN modification.']}
if __name__=='__main__':
 from emulator.p59_idle_emulator import load_rom
 out=catalog(load_rom(ROM))
 (ROOT/'results'/'idle_calibration_catalog.json').write_text(json.dumps(out,indent=2))
 for k,t in out['tables'].items():
  print(k,t['address'],[(c['label'],c['values']) for c in t['columns']])
