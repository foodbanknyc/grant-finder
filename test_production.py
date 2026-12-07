import datetime as dt
import hashlib,base64,json,re,unittest
from unittest.mock import patch
import collect,safe_documents,heartbeat

class ProductionTests(unittest.TestCase):
    def test_dangerous_document_urls(self):
        for url in ['file:///etc/passwd','https://127.0.0.1/a.pdf','https://example.org/a.pdf','https://evil.gov@localhost/a.pdf','http://a.gov/x','https://a.gov:444/x']:
            with self.subTest(url=url),self.assertRaises(ValueError):safe_documents.validate_url(url)
    def test_private_dns(self):
        with patch.object(safe_documents.socket,'getaddrinfo',return_value=[(2,1,6,'',('127.0.0.1',443))]),self.assertRaises(ValueError):
            safe_documents.validate_url('https://agency.gov/a.pdf')
    def test_public_dns(self):
        with patch.object(safe_documents.socket,'getaddrinfo',return_value=[(2,1,6,'',('8.8.8.8',443))]):
            self.assertEqual(safe_documents.validate_url('https://agency.gov/a.pdf'),'https://agency.gov/a.pdf')
    def test_retry_source(self):
        with patch.object(collect.time,'sleep'),patch.object(collect,'state',side_effect=[ValueError('empty'),([],{'state':'ok'})]) as fn:
            self.assertEqual(collect.retry_source(fn)[1]['state'],'ok');self.assertEqual(fn.call_count,2)
    def test_retry_exhaustion(self):
        with patch.object(collect.time,'sleep'),patch.object(collect,'state',side_effect=ValueError('bad')) as fn:
            with self.assertRaises(ValueError):collect.retry_source(fn)
            self.assertEqual(fn.call_count,3)
    def test_heartbeat(self):
        now=dt.datetime.now(dt.timezone.utc)
        self.assertTrue(heartbeat.due(None,now))
        self.assertFalse(heartbeat.due((now-dt.timedelta(days=24)).isoformat(),now))
        self.assertTrue(heartbeat.due((now-dt.timedelta(days=25)).isoformat(),now))
    def test_csp_and_seed(self):
        html=(collect.ROOT/'index.html').read_text()
        self.assertIn('Content-Security-Policy',html)
        self.assertNotIn('<button onclick=',html)
        for script in re.findall(r'<script>(.*?)</script>',html,re.S):
            digest=base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
            self.assertIn('sha256-'+digest,html)
        seed=re.search(r'<script id="seed" type="application/json">(.*?)</script>',html,re.S)[1]
        self.assertIsInstance(json.loads(seed)['items'],list)

if __name__=='__main__':unittest.main()
