"""Local Ollama integration. Never downloads a model, sends PCM commands or uses a cloud endpoint."""
import json
import urllib.request
BASE='http://127.0.0.1:11434'
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise RuntimeError('AI redirect refused')
def request(path,payload=None,timeout=5):
    if path not in ('/api/tags','/api/generate'):raise ValueError('Unknown model endpoint')
    data=None if payload is None else json.dumps(payload,allow_nan=False).encode()
    r=urllib.request.Request(BASE+path,data=data,headers={'Content-Type':'application/json'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(r,timeout=timeout) as f:
        raw=f.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:raise ValueError('Model response too large')
    result=json.loads(raw)
    if not isinstance(result,dict):raise ValueError('Invalid model response')
    return result
def models():
    entries=request('/api/tags').get('models')
    if not isinstance(entries,list):raise ValueError('Invalid model catalog')
    # Explicitly exclude advertised remote/cloud models and models without local storage.
    return sorted({m['name'] for m in entries if isinstance(m,dict) and isinstance(m.get('name'),str)
        and isinstance(m.get('size'),int) and m['size']>0 and 'cloud' not in m['name'].lower()
        and not m.get('remote_host') and not m.get('remote_model')})
def generate(prompt,selection='qwen2.5:1.5b'):
    model='qwen2.5:1.5b'
    if selection not in ('auto',model):raise RuntimeError('Only qwen2.5:1.5b is allowed')
    if model not in models():raise RuntimeError('Required local model unavailable')
    r=request('/api/generate',{'model':model,'prompt':prompt,'stream':False,
        'options':{'temperature':0.1,'num_predict':700}},timeout=90)
    if r.get('done') is not True or not isinstance(r.get('response'),str) or not r['response'].strip():
        raise ValueError('Incomplete model response')
    if r.get('model')!=model:raise ValueError('Unexpected returned model')
    return {'state':'generated','model':model,'advice':r['response'],'trust':'advisory_only','pcm_control':False}
def review(report,prompt,selection='qwen2.5:1.5b'):
    if selection=='off':
        report['ai_model_status']={'state':'off','pcm_control':False};return
    try:
        info=generate(prompt,selection);report['ai_model_status']=info
        report['optional_local_ai_advice']=info['advice']
    except Exception as e:
        report['ai_model_status']={'state':'unavailable','detail':str(e),'pcm_control':False}
        report['local_ai_error']=str(e)
