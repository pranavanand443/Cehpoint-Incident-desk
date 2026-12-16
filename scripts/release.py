"""Build an allowlisted release candidate, with bundled weights and integrity manifest."""
import hashlib
import json
from pathlib import Path
import zipfile
import uuid
from app.domain.definitions import ROOT

VERSION='0.2.0-rc6'
PREFIX='incident-desk-'+VERSION


def build():
    roots=['app','config','data','models','scripts','tests','docs']
    singles=['README.md','CHANGELOG.md',
             'requirements.txt','Dockerfile','compose.yaml','.dockerignore','.gitignore']
    files=[]
    for root in roots:
        files.extend(p for p in (ROOT/root).rglob('*') if p.is_file() and not p.is_symlink()
            and p.name != 'DAY3_REPORT.md' and not p.name.startswith('.')
            and not p.name.endswith(('.sqlite-wal','.sqlite-shm','.pem','.key'))
            and not any(part in {'__pycache__','.cache','.DS_Store'} for part in p.parts)
            and p.suffix not in {'.pyc','.sqlite','.zip'})
    files.extend(ROOT/p for p in singles if (ROOT/p).is_file())
    manifest={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(files))}
    target=ROOT/'dist'/f'{PREFIX}.zip'; target.parent.mkdir(exist_ok=True)
    working=target.with_name(target.name+'.'+uuid.uuid4().hex+'.tmp')
    with zipfile.ZipFile(working,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for name in manifest:
            archive.write(ROOT/name,PREFIX+'/'+name)
        archive.writestr(PREFIX+'/RELEASE_MANIFEST.json',json.dumps({'version':VERSION,'files_sha256':manifest},indent=2)+'\n')
    with zipfile.ZipFile(working) as archive:
        assert archive.testzip() is None, 'CRC failed'
        for name,expected in manifest.items():
            assert hashlib.sha256(archive.read(PREFIX+'/'+name)).hexdigest()==expected
        assert PREFIX+'/models/encoder/model.safetensors' in archive.namelist()
    checksum=hashlib.sha256(working.read_bytes()).hexdigest()
    working.replace(target)
    target.with_suffix('.zip.sha256').write_text(checksum+'  '+target.name+'\n')
    print(json.dumps({'archive':str(target.relative_to(ROOT)), 'files':len(manifest)+1,
                      'bytes':target.stat().st_size,'sha256':checksum,'crc_and_hashes':'passed'}))
    return target

if __name__=='__main__':
    build()
