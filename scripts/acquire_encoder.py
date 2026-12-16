"""One-time network acquisition. Subsequent calls reuse the recorded immutable revision."""
import os
os.environ.setdefault('HF_HOME', '.runtime/huggingface')
from pathlib import Path
import hashlib
import json
from huggingface_hub import HfApi, snapshot_download
from app.domain.definitions import ROOT

REPO = 'sentence-transformers/all-MiniLM-L6-v2'
manifest_path = ROOT / 'models/encoder_manifest.json'
if __name__ == '__main__':
    revision = json.loads(manifest_path.read_text())['revision'] if manifest_path.exists() else HfApi().model_info(REPO).sha
    folder = ROOT / 'models/encoder'
    snapshot_download(REPO, revision=revision, local_dir=folder,
                      allow_patterns=['*.json', '*.txt', 'model.safetensors', 'README.md'])
    checksums = {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in sorted(folder.rglob('*')) if p.is_file() and '.cache' not in p.parts}
    manifest_path.write_text(json.dumps({'repo': REPO, 'revision': revision,
        'files_sha256': checksums, 'license': 'Apache-2.0; see encoder/README.md'}, indent=2)+'\n')
    print(json.dumps({'revision': revision, 'files': len(checksums), 'weights_present': (folder/'model.safetensors').exists()}))
