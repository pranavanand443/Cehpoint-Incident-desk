"""Build a standalone offline candidate review pack. Does not approve any report."""
from html import escape
import json
from app.domain.definitions import ROOT, load_bundle
from app.domain.dataset import validate_records, record_hash


def build():
    definitions = load_bundle()
    records = validate_records([json.loads(s) for s in (ROOT / 'data/incidents.jsonl').read_text().splitlines()], definitions)
    manifest = json.loads((ROOT / 'data/manifest.json').read_text())
    digest = manifest['dataset_sha256']
    families = {}
    for r in records:
        families.setdefault(r.scenario_family, []).append(r)
    blocks = []
    for family, members in families.items():
        first = members[0]
        answers = ''.join(f'<li><span>{escape(q.text)}</span><b>{"Not sure" if first.evidence[q.id] is None else "Yes" if first.evidence[q.id] else "No"}</b></li>' for q in definitions.questions.questions)
        cards = []
        for r in members:
            cards.append(f'''<article data-id="{r.id}" data-hash="{record_hash(r)}"><h3>{r.id} · {r.variant.replace('_', ' ')}</h3><p class="report">{escape(r.report)}</p><label>Review decision <select class="decision"><option value="">Not reviewed</option><option value="accepted">Accept this report and its labels</option><option value="needs_changes">Needs changes</option></select></label><label>Notes <textarea maxlength="2000" placeholder="Explain any label, evidence or wording change"></textarea></label></article>''')
        blocks.append(f'''<details data-category="{first.category}" data-family="{family}"><summary>{family} · {first.category.replace('_',' ')} · {definitions.taxonomy.severities[first.severity]} ({first.severity}) <span class="count">0/5 reviewed</span></summary><p><strong>Label rationale:</strong> {escape(first.rationale)}</p><p><strong>Related-scenario group:</strong> {first.leakage_group}</p><p>Evidence below represents the synthetic reporter's explicit answers. Unmentioned symptoms in the free text may still have an explicit answer here.</p><ul class="answers">{answers}</ul>{''.join(cards)}</details>''')
    html = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Synthetic incident review · 1B</title><style>
body{font:16px/1.6 system-ui,sans-serif;background:#f4f7f6;color:#19353a;max-width:1000px;margin:auto;padding:24px}h1{font-size:34px;line-height:1.2}header{border-bottom:1px solid #ccdcd8;padding-bottom:20px}.notice{background:#e5efeb;padding:16px;border-left:4px solid #18766a}.controls{position:sticky;top:0;background:#f4f7f6;border-bottom:1px solid #ccdcd8;padding:12px 0;z-index:1;display:flex;flex-wrap:wrap;gap:10px;align-items:center}button,select,input,textarea{font:inherit;padding:8px;border:1px solid #a5bab4;border-radius:5px}button{background:#14685c;color:white;cursor:pointer}details{background:white;border:1px solid #ccdcd8;border-radius:8px;padding:18px;margin:16px 0}summary{cursor:pointer;font-weight:650}.count{font-size:12px;margin-left:12px;color:#526b63}.answers{padding:0;list-style:none}.answers li{display:flex;justify-content:space-between;gap:20px;padding:8px;border-bottom:1px solid #eee}.answers b{white-space:nowrap}article{border-top:2px solid #ccdcd8;margin-top:24px;padding-top:12px}.report{white-space:pre-wrap;background:#f4f7f6;padding:16px}label{display:block;margin:12px 0}textarea{display:block;width:95%;height:65px}#status{font-weight:600}footer{font-size:12px;margin:24px 0}a{color:#14685c}*:focus-visible{outline:3px solid #b96b27;outline-offset:3px}@media print{.controls{position:static}button{display:none}} </style></head><body><header><p>CEHPOINT · CHECKPOINT 1B</p><h1>Review the synthetic incident set</h1><p>300 reports · 60 scenario families · 40 conservative leakage groups</p><div class="notice"><strong>Candidate review is pending.</strong> All reports were prepared with AI assistance. Five report variants share each family's facts and labels; these are not 300 independent incidents. Review every variant, the category, severity and structured evidence. Split labels are intentionally omitted here to keep review focused on correctness.</div><p>Read <a href="LABELING_GUIDE.md">the labeling guide</a> first. Expand a family below, inspect its evidence, then mark each report separately. Use Needs changes with a note for ambiguity or contradictory evidence. No records are accepted automatically.</p><p>Your browser saves draft choices locally when available. Export decisions to keep a durable copy. Export does not change the dataset or submit anything to CehPOINT.</p></header><div class="controls"><label>Category <select id="filter"><option value="">All categories</option>''' + ''.join(f'<option value="{c}">{c.replace("_", " ")}</option>' for c in definitions.taxonomy.categories) + '''</select></label><label>Family <input id="search" placeholder="e.g. PH01" size="10"></label><span id="status" aria-live="polite"></span><button id="export">Export review decisions</button></div><main>''' + ''.join(blocks) + '''</main><footer>Dataset SHA-256: ''' + digest + '''<p>After export, import the file using the command in DATA_CARD.md. Acceptance becomes a checkpoint gate only after hash validation. Keep exported files if you revise the dataset.</p></footer><script>
const digest = "''' + digest + '''";
const key='cehpoint-review-'+digest;
const cards=[...document.querySelectorAll('article')];
function payload(){return {dataset_sha256:digest, decisions:cards.filter(c=>c.querySelector('select').value).map(c=>({id:c.dataset.id,sha256:c.dataset.hash,decision:c.querySelector('select').value,note:c.querySelector('textarea').value}))};}
function update(){const data=payload();document.getElementById('status').textContent=data.decisions.length+'/300 reviewed';document.querySelectorAll('details').forEach(d=>{d.querySelector('.count').textContent=[...d.querySelectorAll('article select')].filter(s=>s.value).length+'/5 reviewed';});try{localStorage.setItem(key,JSON.stringify(data));}catch(e){document.getElementById('status').textContent+=' — export to save';}}
try{const saved=JSON.parse(localStorage.getItem(key));if(saved&&saved.dataset_sha256===digest){for(const item of saved.decisions){const c=cards.find(c=>c.dataset.id===item.id&&c.dataset.hash===item.sha256);if(c){c.querySelector('select').value=item.decision;c.querySelector('textarea').value=item.note;}}}}catch(e){}
cards.forEach(c=>{c.addEventListener('change',update);c.addEventListener('input',update);});
function filter(){const category=document.getElementById('filter').value;const search=document.getElementById('search').value.trim().toUpperCase();document.querySelectorAll('details').forEach(d=>{d.hidden=!!((category&&d.dataset.category!==category)||(search&&!d.dataset.family.includes(search)));});}
document.getElementById('filter').addEventListener('change',filter);document.getElementById('search').addEventListener('input',filter);
document.getElementById('export').addEventListener('click',()=>{const data=payload();if(data.decisions.some(d=>d.decision==='needs_changes'&&!d.note.trim())){alert('Add a note to each report marked Needs changes.');return;}const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='cehpoint-candidate-review.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});update();
</script></body></html>'''
    (ROOT / 'docs/DATASET_REVIEW.html').write_text(html)
    print(f'Built offline review pack with {len(records)} report controls; no approvals recorded.')


if __name__ == '__main__':
    build()
