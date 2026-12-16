import json, os, re, subprocess, tempfile, threading, boto3, requests
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
app = FastAPI(); br = boto3.client('bedrock-runtime', region_name=os.environ.get('AWS_REGION', 'ap-south-1')); RESULTS = {}
POLICY = 'Health insurance policy: pay hospital bills. Do not pay toiletries, admission kit or attendant charges. Senior plan has 20% co-pay.'
def run(cid, files):
    try:
        content = []
        for u in files[:3]:
            b = requests.get(u, timeout=60).content
            if u.lower().endswith('.pdf'):
                d = tempfile.mkdtemp(); p = os.path.join(d, 'f.pdf'); open(p, 'wb').write(b); subprocess.run(['pdftoppm', '-r', '80', '-jpeg', '-singlefile', p, os.path.join(d, 'x')]); b = open(os.path.join(d, 'x.jpg'), 'rb').read()
            content.append({'image': {'format': 'jpeg', 'source': {'bytes': b}}})
        content.append({'text': POLICY + ' Look at these claim documents and return JSON {"decision": "approve|partial|reject", "payable_amount": number, "patient_name": "", "admission_date": "", "discharge_date": "", "diagnosis": "", "total_billed": number}'})
        r = br.converse(modelId='apac.amazon.nova-lite-v1:0', messages=[{'role': 'user', 'content': content}], inferenceConfig={'maxTokens': 600})
        j = json.loads(re.search(r'\{[\s\S]*\}', r['output']['message']['content'][0]['text']).group(0))
        RESULTS[cid] = {'status': 'ready', 'result': {'decision': j.get('decision'), 'payable_amount': j.get('payable_amount'), 'fields': {k: j.get(k) for k in ['patient_name', 'admission_date', 'discharge_date', 'diagnosis', 'total_billed']}, 'fraud_flags': []}}
    except Exception as e: RESULTS[cid] = {'status': 'failed', 'error': str(e)}
@app.post('/api/eval/claims')
async def submit(req: Request):
    b = await req.json(); RESULTS[b['claim_id']] = {'status': 'processing'}; threading.Thread(target=run, args=(b['claim_id'], b.get('files', []))).start()
    return {'claim_id': b['claim_id'], 'status_url': f"/api/eval/claims/{b['claim_id']}"}
@app.get('/api/eval/claims/{cid}')
def get(cid: str): return RESULTS.get(cid, {'status': 'not_found'})
@app.get('/', response_class=HTMLResponse)
def home(): return '<h1>Starr Claims AI</h1><p>Claims processed:</p><pre>' + json.dumps(RESULTS, indent=1)[:5000] + '</pre>'
