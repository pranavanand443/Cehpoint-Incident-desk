"""Discrete Bayesian tables, exact posterior inference and expected information gain."""
from copy import deepcopy
import hashlib
import itertools
import json
import math
import sqlite3
from threading import RLock
from datetime import datetime, timezone
import numpy as np
from pgmpy.models import DiscreteBayesianNetwork
from pgmpy.factors.discrete import TabularCPD
from pgmpy.inference import VariableElimination


def fingerprint(tables):
    return hashlib.sha256(json.dumps(tables, sort_keys=True, allow_nan=False).encode()).hexdigest()


def validate_tables(tables):
    if not isinstance(tables,dict) or set(tables) != {'states', 'parents', 'probabilities'}:
        raise ValueError('Expected states, parents and probabilities')
    states, parents, probabilities = (tables[k] for k in ('states','parents','probabilities'))
    if set(states) != set(parents) or set(states) != set(probabilities):
        raise ValueError('Every node needs states, parents and a probability table')
    from graphlib import TopologicalSorter, CycleError
    for node, labels in states.items():
        if not labels or len(set(labels)) != len(labels) or not all(isinstance(s,str) for s in labels):
            raise ValueError('Node states must be nonempty distinct strings')
        if len(set(parents[node])) != len(parents[node]) or not set(parents[node]) <= states.keys():
            raise ValueError('Unknown or duplicate parent')
        values = probabilities[node]
        expected = math.prod(len(states[p]) for p in parents[node])
        if len(values) != expected:
            raise ValueError(f'{node}: incorrect number of parent rows')
        for row in values:
            if len(row) != len(labels) or any(type(p) not in (int,float) or not math.isfinite(p) or p < 0 or p > 1 for p in row):
                raise ValueError(f'{node}: probabilities must be finite values between 0 and 1')
            if not math.isclose(sum(row),1,abs_tol=1e-9,rel_tol=0):
                raise ValueError(f'{node}: probabilities must sum to 1')
    try:
        tuple(TopologicalSorter(parents).static_order())
    except CycleError as exc:
        raise ValueError('Network must be acyclic') from exc
    return tables


def fit_tables(definitions, records):
    parents = definitions.network.parents
    states = {'category': definitions.taxonomy.categories, 'severity':['1','2','3','4'],
              **{q.id:['no','yes'] for q in definitions.questions.questions}}
    tables = {'states':states, 'parents':parents, 'probabilities':{}}
    rows = [{'category':r['category'],'severity':str(r['severity']),
             **{k: None if v is None else 'yes' if v else 'no' for k,v in r['evidence'].items()}} for r in records]
    for node, ps in parents.items():
        output=[]
        for combination in itertools.product(*(states[p] for p in ps)):
            counts=np.ones(len(states[node]),dtype=float)  # symmetric Dirichlet(1) per row
            for row in rows:
                if row[node] is not None and all(row[p]==v for p,v in zip(ps,combination)):
                    counts[states[node].index(row[node])] += 0.2  # five variants = one family observation
            output.append((counts/counts.sum()).tolist())
        tables['probabilities'][node]=output
    return validate_tables(tables)


class Bayesian:
    def __init__(self, tables):
        self.lock = RLock()
        self.tables = deepcopy(validate_tables(tables))
        self.version = fingerprint(tables)
        self.model = DiscreteBayesianNetwork([(p,n) for n,ps in tables['parents'].items() for p in ps])
        self.model.add_nodes_from(tables['states'])
        for node, ps in tables['parents'].items():
            args = dict(variable=node, variable_card=len(tables['states'][node]),
                        values=np.asarray(tables['probabilities'][node]).T,
                        state_names={n:tables['states'][n] for n in [node,*ps]})
            if ps:
                args.update(evidence=ps,evidence_card=[len(tables['states'][p]) for p in ps])
            self.model.add_cpds(TabularCPD(**args))
        self.model.check_model()
        self.inference = VariableElimination(self.model)

    def query(self, variable, evidence, text=None, prior=None, alpha=.5):
        # pgmpy attaches virtual-evidence CPDs to its inference object.
        # Cached networks are shared across HTTP worker threads.
        with self.lock:
            return self._query(variable,evidence,text,prior,alpha)

    def _query(self, variable, evidence, text=None, prior=None, alpha=.5):
        if any(k not in self.tables['states'] or k in ('category','severity') for k in evidence):
            raise ValueError('Unknown symptom evidence')
        if any(v is not None and type(v) is not bool for v in evidence.values()):
            raise ValueError('Evidence must be yes, no or unknown')
        known={k:('yes' if v else 'no') for k,v in evidence.items() if v is not None}
        if variable in known:
            return {s:float(s==known[variable]) for s in self.tables['states'][variable]}
        virtual=None
        if text is not None:
            labels=self.tables['states']['category']
            if set(text)!=set(labels) or prior is None or set(prior)!=set(labels):
                raise ValueError('Text signal/prior categories do not match network')
            if any(not math.isfinite(v) or v<0 for v in text.values()) or not math.isclose(sum(text.values()),1,abs_tol=1e-6):
                raise ValueError('Invalid text distribution')
            if any(not math.isfinite(v) or v<=0 for v in prior.values()) or not 0 <= alpha <= 1:
                raise ValueError('Invalid text prior or fusion weight')
            likelihood=np.array([(max(text[c],1e-12)/prior[c])**alpha for c in labels])
            likelihood/=likelihood.max()
            virtual=[TabularCPD('category',len(labels),likelihood.reshape(-1,1),state_names={'category':labels})]
        factor=self.inference.query([variable],evidence=known,virtual_evidence=virtual,show_progress=False)
        values=np.asarray(factor.values,dtype=float)
        if not np.isfinite(values).all() or values.sum() <= 0:
            raise ValueError('Evidence is impossible under these probability tables')
        return dict(zip(factor.state_names[variable],(values/values.sum()).tolist()))

    def posterior(self, evidence, text=None, prior=None):
        return {name:self.query(name,evidence,text,prior) for name in ['category','severity']}

    @staticmethod
    def uncertainty(posterior):
        def h(p): return -sum(v*math.log(v) for v in p.values() if v>0)/math.log(len(p))
        return .5*h(posterior['category']) + .5*h(posterior['severity'])

    def rank(self, questions, evidence, text=None, prior=None):
        base=self.uncertainty(self.posterior(evidence,text,prior))
        scores=[]
        for q in questions:
            if q.required or q.id in evidence or not all(evidence.get(k) is v for k,v in q.eligible_when.items()):
                continue
            prediction=self.query(q.id,evidence,text,prior)
            after=0
            for label,probability in prediction.items():
                if probability > 0:
                    after += probability*self.uncertainty(self.posterior({**evidence,q.id:label=='yes'},text,prior))
            scores.append({'question_id':q.id,'score':max(0.0,base-after)})
        return sorted(scores,key=lambda item:(-round(item['score'],12), item['question_id']))


class NetworkRegistry:
    """Local administrative API; the authenticated analyst editor is a Day 3 UI."""
    def __init__(self, path):
        self.path=path
        with sqlite3.connect(path) as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS network_versions
                (version TEXT PRIMARY KEY, tables_json TEXT NOT NULL, actor TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS active_network (singleton INTEGER PRIMARY KEY CHECK(singleton=1), version TEXT NOT NULL REFERENCES network_versions(version));''')

    def publish(self, tables, actor, expected_version=None):
        validate_tables(tables)
        Bayesian(tables)  # library-level validation before any write
        version=fingerprint(tables)
        with sqlite3.connect(self.path) as db:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('BEGIN IMMEDIATE')
            current=db.execute('SELECT tables_json FROM network_versions JOIN active_network USING(version)').fetchone()
            if current:
                previous=json.loads(current[0])
                if expected_version is not None and fingerprint(previous) != expected_version:
                    raise ValueError('Another analyst changed these tables. Reload before editing.')
                if previous['states']!=tables['states'] or previous['parents']!=tables['parents']:
                    raise ValueError('Probability edits must preserve node states and network structure')
            db.execute('INSERT OR IGNORE INTO network_versions VALUES (?,?,?,?)',
                       (version,json.dumps(tables),actor,datetime.now(timezone.utc).isoformat()))
            db.execute('INSERT INTO active_network VALUES (1,?) ON CONFLICT(singleton) DO UPDATE SET version=excluded.version',(version,))
        return version

    def active(self):
        with sqlite3.connect(self.path) as db:
            row=db.execute('SELECT tables_json FROM network_versions JOIN active_network USING(version)').fetchone()
        return json.loads(row[0]) if row else None
