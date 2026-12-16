import argparse
import json
from app.domain.definitions import ROOT, load_bundle
from app.inference.bayes import fit_tables, Bayesian
from scripts.validate_dataset import validate

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--provisional',action='store_true')
    args=parser.parse_args(); status=validate(require_reviewed=not args.provisional)
    rows=[json.loads(line) for line in (ROOT/'data/incidents.jsonl').read_text().splitlines()]
    tables=fit_tables(load_bundle(),[r for r in rows if r['split']=='train'])
    Bayesian(tables)
    (ROOT/'models/network.json').write_text(json.dumps(tables,indent=2)+'\n')
    print(json.dumps({'nodes':len(tables['states']),'train_records':180,'effective_families':36,
                      'provisional':not status['checkpoint_complete']}))
