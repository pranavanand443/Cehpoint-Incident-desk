"""Fresh HTTP reporter/analyst flow; cookies and passwords remain in memory only."""
import argparse
import http.cookiejar
import html as html_module
import urllib.error
import json
import os
import re
import urllib.parse
import urllib.request


class Smoke:
    def __init__(self, base):
        self.base = base.rstrip('/')
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, path, data=None):
        payload = urllib.parse.urlencode(data).encode() if data is not None else None
        with self.opener.open(self.base+path, payload, timeout=90) as response:
            return response.read().decode()

    @staticmethod
    def hidden(html):
        return dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"',html))

    def run(self, password=None):
        health = json.loads(self.request('/health'))
        assert health['inference_ready'], 'Local inference is not ready'
        html = self.request('/intake')
        values = self.hidden(html)
        values['report'] = 'Synthetic installation check: fictional files are locked and a note demands payment.'
        html = self.request('/intake',values)
        key = re.search(r'/cases/([a-f0-9]{32})/answer',html)[1]
        count=0
        while '/answer"' in html:
            values=self.hidden(html)
            values['answer']='yes' if values['question_id']=='ransom_locked_files' else 'no'
            html=self.request('/cases/'+key+'/answer',values)
            count+=1
            if count==1:
                correction=self.hidden(html)
                correction.update(question_id='ransom_locked_files',answer='no')
                html=self.request('/cases/'+key+'/correct',correction)
                assert 'Flagged for urgent review' in html
                correction=self.hidden(html)
                correction.update(question_id='ransom_locked_files',answer='yes')
                html=self.request('/cases/'+key+'/correct',correction)
            assert count<=10, 'Question loop'
        values=self.hidden(html); values['confirmed']='yes'
        html=self.request('/cases/'+key+'/submit',values)
        assert 'Your report is saved.' in html
        assert 'Flagged for urgent review' in html
        result={'case_id':key,'answered_questions':count,'inference_ready':True,'submitted':True,'hard_escalation':True,'correction_retained_escalation':True}
        if password:
            html=self.request('/analyst/login')
            values=self.hidden(html); values['password']=password
            assert 'Case queue' in self.request('/analyst/login',values)
            html=self.request('/analyst/cases/'+key)
            assert 'Why each question was asked' in html and 'HR-01' in html
            html=self.request('/analyst/cases/'+key+'/acknowledge',self.hidden(html))
            assert 'Acknowledged' in html
            html=self.request('/analyst/cases/'+key+'/review',self.hidden(html))
            assert 'IN_REVIEW' in html
            html=self.request('/analyst/cases/'+key+'/close',self.hidden(html))
            assert 'CLOSED' in html
            assert 'Database integrity: ok' in self.request('/analyst/status')
            editor=self.request('/analyst/probabilities')
            values=self.hidden(editor)
            tables=json.loads(html_module.unescape(re.search(r'<textarea[^>]*>(.*?)</textarea>',editor,re.S)[1]))
            invalid=json.loads(json.dumps(tables))
            invalid['probabilities']['category'][0][0]=2
            try:
                self.request('/analyst/probabilities',{**values,'tables':json.dumps(invalid)})
                raise AssertionError('Invalid probabilities were accepted')
            except urllib.error.HTTPError as exc:
                assert exc.code==422
            unchanged=self.request('/analyst/probabilities')
            assert self.hidden(unchanged)['version']==values['version']
            before_case=self.request('/analyst/cases/'+key)
            tables['probabilities']['category'][0][0]+=.01
            tables['probabilities']['category'][0][1]-=.01
            edited=self.request('/analyst/probabilities',{**values,'tables':json.dumps(tables)})
            assert self.hidden(edited)['version']!=values['version']
            assert before_case==self.request('/analyst/cases/'+key)
            result['probability_edits_and_pinned_case']=True
            result['analyst_review_and_close']=True
        return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--url',default='http://127.0.0.1:8008')
    args=parser.parse_args()
    print(json.dumps(Smoke(args.url).run(os.environ.get('DESK_SMOKE_PASSWORD')),indent=2))
