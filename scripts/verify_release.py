"""Verify an extracted release with Compose, fresh data and a full HTTP flow.

Uses cached dependency layers when available. Retains stopped synthetic data volume.
"""
import hashlib,json,os,secrets,subprocess,sys,time,zipfile,tempfile
from argparse import ArgumentParser
from pathlib import Path
root=Path(__file__).resolve().parents[1]; start=time.monotonic()
parser=ArgumentParser(); parser.add_argument('archive',type=Path); parser.add_argument('--port',default='8010'); args=parser.parse_args()
archive=args.archive.resolve()
folder=Path(tempfile.mkdtemp(prefix='cehpoint-release-'))
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    z.extractall(folder)
project=folder/archive.stem
manifest=json.loads((project/'RELEASE_MANIFEST.json').read_text())
for p,h in manifest['files_sha256'].items():
    assert hashlib.sha256((project/p).read_bytes()).hexdigest()==h
os.environ['PATH']='/Applications/Docker.app/Contents/Resources/bin:'+os.environ['PATH']
os.environ['DESK_PORT']=args.port
name='cehpoint-rehearsal-'+secrets.token_hex(3)
command=['docker','compose','-p',name]
(root/'dist').mkdir(exist_ok=True)
log=(root/'dist/rehearsal-rc6.log').open('w')
def run(args, input=None):
    return subprocess.run(command+args,cwd=project,input=input,text=True,stdout=log,stderr=subprocess.STDOUT,check=True)
run(['build'])
build_seconds=time.monotonic()-start
run(['up','-d'])
sys.path.insert(0,str(project))
from scripts.smoke import Smoke
client=Smoke('http://127.0.0.1:'+args.port)
def ready():
    for _ in range(90):
        try:
            if json.loads(client.request('/health'))['inference_ready']: return
        except Exception: pass
        time.sleep(1)
    raise RuntimeError('Container did not become inference-ready')
ready()
password=secrets.token_urlsafe(24)
setup = ['exec','-T','desk','python','-m','scripts.set_analyst_password','--stdin']
run(setup, input=password)
result=client.run(password)
flow_seconds=time.monotonic()-start
before=client.request('/analyst/cases/'+result['case_id'])
run(['restart'])
ready()
after=client.request('/analyst/cases/'+result['case_id'])
assert before==after, 'Case changed or analyst session lost across restart'
result.update({'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
    'build_seconds':round(build_seconds,2),'install_and_flow_seconds':round(flow_seconds,2),
    'including_restart_seconds':round(time.monotonic()-start,2),'restart_preserved_case_and_session':True,
    'case_page_sha256':hashlib.sha256(after.encode()).hexdigest(), 'compose_project':name,
    'environment':'Final extracted archive, cached dependency layers and new named volume; existing Docker Desktop Linux ARM64 VM and base-image cache on developer host. Not a pristine machine.',
    'extracted_project':str(project),
    'password_setup':'Temporary random QA password supplied via stdin only; no plaintext saved'})
# Invalidate temporary QA credentials, retain synthetic evidence volume.
run(setup, input=secrets.token_urlsafe(32))
run(['down'])
(root/'dist/verification-rc6.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
