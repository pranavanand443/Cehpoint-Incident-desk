"""Local administrative probability editor; authenticated web editing is Day 3."""
import argparse
import json
from pathlib import Path
from app.inference.bayes import NetworkRegistry
from app.domain.definitions import ROOT

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--database',type=Path,default=ROOT/'.runtime/desk.sqlite')
    parser.add_argument('--import-file',type=Path)
    parser.add_argument('--actor',default='local-analyst')
    args=parser.parse_args()
    registry=NetworkRegistry(args.database)
    if args.import_file:
        print(json.dumps({'published_version':registry.publish(json.loads(args.import_file.read_text()),args.actor)}))
    else:
        print(json.dumps(registry.active(),indent=2))
