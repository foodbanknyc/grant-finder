"""Bounded public-government document retrieval; no credentials, local or arbitrary URLs."""
import ipaddress
import socket
import urllib.parse
import urllib.request
import subprocess
import sys
from pathlib import Path

MAX_BYTES = 5 * 1024 * 1024

def validate_url(url):
    u=urllib.parse.urlsplit(url)
    host=(u.hostname or '').lower()
    if u.scheme!='https' or u.username or u.password or u.port not in (None,443):
        raise ValueError('Document requires public HTTPS')
    if not (host.endswith('.gov') or host.endswith('.cityofnewyork.us') or host=='webserver-mocs-prd.lfr.cloud'):
        raise ValueError('Document host not approved for automatic retrieval; use official link')
    addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError('Non-public document address')
    return url

class PublicRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def extract_document(url):
    validate_url(url)
    with urllib.request.build_opener(PublicRedirect()).open(url,timeout=15) as r:
        raw=r.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES or not raw.startswith(b'%PDF-'):
        raise ValueError('Not a PDF or document exceeds 5 MB')
    result=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--parse'],input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20,check=True)
    text=result.stdout.decode('utf-8')
    if len(text.strip())<100:raise ValueError('PDF requires manual review or OCR')
    return text

if __name__=='__main__':
    import resource,io
    resource.setrlimit(resource.RLIMIT_AS,(512*1024*1024,512*1024*1024))
    resource.setrlimit(resource.RLIMIT_CPU,(15,15))
    from pypdf import PdfReader
    reader=PdfReader(io.BytesIO(sys.stdin.buffer.read(MAX_BYTES+1)))
    chunks=[];remaining=100000
    for page in reader.pages[:40]:
        chunk=(page.extract_text() or '')[:remaining];chunks.append(chunk);remaining-=len(chunk)
        if remaining<=0:break
    sys.stdout.write('\n'.join(chunks))
