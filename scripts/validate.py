"""Run from the repository root: python -m scripts.validate."""
import json
from app.domain.definitions import load_bundle
from app.domain.workflow import example_trace

if __name__ == '__main__':
    bundle = load_bundle()
    print(json.dumps({'valid': True, 'states': len(bundle.workflow.states),
                      'questions': len(bundle.questions.questions), 'rules': len(bundle.rules.rules),
                      'network_nodes': len(bundle.network.parents),
                      'config_hash': bundle.fingerprint}, indent=2))
    print(json.dumps(example_trace(bundle), indent=2))
