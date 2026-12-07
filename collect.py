"""Public government opportunity collector. No credentials or paid APIs."""
import concurrent.futures as cf
import datetime as dt
import http.cookiejar
import json
import re
import sys
import shutil
import hashlib
import html
import logging
import io
import base64
import urllib.error
from safe_documents import extract_document, validate_url
import time
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
NOW = dt.datetime.now(dt.timezone.utc)
STAMP = NOW.isoformat()
ET = ZoneInfo('America/New_York')
SFS = 'https://esupplier.sfs.ny.gov/psc/fscm/SUPPLIER/ERP/c/NY_SUPPUB_FL.AUC_RESP_INQ_AUC.GBL'
PASSPORT = 'https://passport.cityofnewyork.us/page.aspx/en/rfp/request_browse_public'
NYC = 'https://data.cityofnewyork.us/resource/dg92-zbpx.json'
TOPICS = {
 'Food access': r'food bank|foodbank|food pantr|food recover|food rescue|food secur|food insecur|hunger|emergency food|nutrition assistance|\bsnap\b|food scraps|wasted food|meal delivery|congregate meal|home.delivered meal|community food',
 'Workforce & volunteers': r'workforce|employment training|job training|apprentice|americorps|volunteer',
 'Facilities & equipment': r'capital improvement|facility improvement|cold storage|refrigerat|warehouse|equipment|energy efficien|solar|building retrofit',
 'Transportation': r'transportation|truck|vehicle|fleet|logistics',
 'Community services': r'poverty|community development|community service|economic mobility|financial empower|benefits access|benefits enrollment|nutrition|public health|disaster relief',
 'Technology & capacity': r'digital inclusion|cybersecurity|technology|data infrastructure|capacity building|organizational capacity'
}
SPECIALIST = re.compile(r'clinical trial|biomedical|molecular|neuroscience|particle physics|military|weapon|space flight|nuclear|\(R\d{2}\b|\(U\d{2}\b|\(K\d{2}\b|\(P\d{2}\b|basic research|clinical research|animal disease|maritime heritage|fluoridation|underground infrastructure|U.S. embassy|consulate',re.I)
CACHE=ROOT/'.cache';CACHE.mkdir(exist_ok=True)
logging.getLogger('pypdf').setLevel(logging.ERROR)


def request(url, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={'User-Agent':'FBNYC-OpportunityFinder/1.0', 'Content-Type':'application/json'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw=r.read(20*1024*1024+1)
                if len(raw)>20*1024*1024:raise ValueError('API response too large')
                return json.loads(raw)
        except urllib.error.HTTPError as e:
            if e.code not in (429,500,502,503,504) or attempt==2:raise
        except (urllib.error.URLError,TimeoutError):
            if attempt==2:raise
        time.sleep(2**attempt)


def retry_source(fn):
    for attempt in range(3):
        try:return fn()
        except (urllib.error.URLError,TimeoutError,ValueError):
            if attempt==2:raise
            time.sleep(2**attempt)


def plain(value):
    text=str(value or '')
    return BeautifulSoup(text, 'html.parser').get_text(' ', strip=True) if '<' in text else html.unescape(text)


def passport_detail(x):
    validate_url(x['url'])
    with urllib.request.urlopen(x['url'],timeout=30) as response:
        soup=BeautifulSoup(response.read(),'html.parser')
    epin=soup.select_one('input[id*="txtBpmEpin"]')
    description=soup.select_one('textarea[id$="txtRfpProcess"]')
    if not epin or epin.get('value','').strip()!=x['id'].strip() or not description:
        raise ValueError('Public RFx identity or description unavailable')
    text=plain(description.get_text())
    if not text.strip():raise ValueError('Public RFx description empty')
    x.update(description=text,detail_status='read')
    x['documents']=[{'title':a.get_text(' ',strip=True) or 'Funding document','url':a['href'].strip()} for a in soup.select('a[href]') if a['href'].startswith('https://') and re.search(r'pdf|download|attachment',a['href'],re.I)]
    return classify(x)

def classify(x):
    text=' '.join(str(x.get(k,'') or '') for k in ['title','description','eligibility','document_text'])
    title=x['title'];x['topics']=[k for k,v in TOPICS.items() if re.search(v,text,re.I)]
    x['fit']='Possible fit' if x['topics'] else 'Unlikely fit'
    x['why']='Potential overlap: '+', '.join(x['topics'])+'. Review the full scope and eligibility.' if x['topics'] else 'No clear Food Bank program overlap found in the available text. Kept in All collected.'
    if x.get('detail_status')!='read' and not x['topics']:
        x['fit']='Needs review';x['why']='Details are incomplete; relevance cannot be reliably assessed.'
    if SPECIALIST.search(title):
        x['fit']='Unlikely fit';x['why']='Specialist program outside Food Bank’s usual services. Retained for review and potential partnership assessment.'
    eligibility=x.get('eligibility','')
    if eligibility and 'Confirm' not in eligibility and not re.search(r'non.?profit|not.for.profit|unrestricted|other|all entities',eligibility,re.I):
        x['fit']='Unlikely fit';x['why']='Listed applicant types do not explicitly include nonprofits. Review partnership or pass-through options.'
    if x['source']=='NYC':
        category=x.get('procurement_category','')
        if re.search(r'construction|^goods',category,re.I) or re.search(r'construction|roofing|sewer|water main|bridge|cooling tower|scaffolding|electrical system|foodservice products|cleaning products',title,re.I):
            x['fit']='Unlikely fit';x['why']='Government purchase or construction contract, rather than funding for Food Bank programs. Retained for browsing.'
        if re.search(r'cancel',title,re.I):x['availability']='Closed'
        elif re.search(r'pre.solicitation',title,re.I):x['availability']='Upcoming'
        elif re.search(r'PQL|prequalif',title,re.I):x['availability']='Check window';x['kind']='Prequalification'
    # Reviews never override source status, source dates or newly fetched award fields.
    if x['source']=='NYS' and x['id'] in CURATED:
        source_description=x.get('description','')
        live_fields={k:x.get(k) for k in ('start','end','checked','availability','min','max')}
        x.update(CURATED[x['id']])
        x.update({k:v for k,v in live_fields.items() if v is not None})
        if x.get('detail_status')=='read':x['description']=source_description
        x['fit']='Strong fit' if x['id']=='FRI 2026' else 'Possible fit'
        x['topics']=x['topics'] or ['Food access']
    x['priority_score']=(30 if 'Food access' in x['topics'] else 0)+len(x['topics'])+sum((100 if k=='Food access' else 15) for k,pattern in TOPICS.items() if re.search(pattern,title,re.I))
    # Broad discovery across every source; eligibility uncertainty is a review flag.
    hard_specialist=re.search(r'advanced cyberinfrastructure|science instruments|genome|quantum|particle physics|molecular|neuroscience|clinical trial|biomedical|weapon|warfighter|combat|broad agency announcement|department of (?:defense|war)|\bNASA\b|\bROSES\b|space technology|embassy|consulate',title,re.I)
    procurement=x['source']=='NYC' and (re.search(r'construction|^goods',x.get('procurement_category',''),re.I) or re.search(r'sewer|water main|bridge|scaffolding|foodservice products|cleaning products',title,re.I))
    if x['topics'] and not hard_specialist and not procurement:
        if x['fit']!='Strong fit':
            x['fit']='Possible fit'
            x['why']='Potential overlap: '+', '.join(x['topics'])+'. Stretch or partnership opportunity; verify scope, geography and eligibility.'
            if eligibility and 'Confirm' not in eligibility and not re.search(r'non.?profit|not.for.profit|unrestricted|other|all entities',eligibility,re.I):
                x['why']+=' Nonprofits are not explicitly listed; a partner or pass-through route may be needed.'
    elif hard_specialist:
        x['fit']='Unlikely fit'
        x['why']='Specialist technical, scientific or defense program. Available in All collected.'
    return x

def window_status(end,start=None):
    if start and dt.datetime.fromisoformat(start)>NOW:return 'Upcoming'
    if end and dt.datetime.fromisoformat(end)<=NOW:return 'Closed'
    if not end:return 'Check window'
    if dt.datetime.fromisoformat(end).year>NOW.year+5:return 'Check window'
    return 'Open'


def date(value):
    value = re.sub(r'\s+', ' ', value or '').strip()
    for fmt in ('%m/%d/%Y %I:%M%p %Z','%m/%d/%Y %I:%M:%S %p','%m/%d/%y %I:%M%p','%m/%d/%Y','%Y-%m-%d-%H-%M-%S','%Y-%m-%dT%H:%M:%S.%f','%Y-%m-%dT%H:%M:%S'):
        try:
            if fmt.endswith('%Z'):
                v=dt.datetime.strptime(re.sub(r' (EST|EDT)$','',value),fmt[:-3]).replace(tzinfo=ET)
            else:
                v=dt.datetime.strptime(value,fmt).replace(tzinfo=ET)
            # Date-only deadlines: hide on the deadline day, until a writer confirms exact cutoff.
            if fmt=='%m/%d/%Y':v=v.replace(hour=23,minute=59,second=59)
            return v.isoformat()
        except ValueError:
            pass
    return None

def live(end, start=None):
    return bool(end and dt.datetime.fromisoformat(end)>NOW and (not start or dt.datetime.fromisoformat(start)<=NOW))

def base(source, identity, title, start, end, url):
    return dict(source=source,id=str(identity),title=plain(title),start=start,end=end,url=url,apply=url,checked=STAMP,
      min=None,max=None,fit='Review fit',why='Potential mission match. Confirm geography, applicant eligibility and the full notice before committing staff time.',
      eligibility='Confirm in the official notice.',admin='Unknown',burden='Reporting, reimbursement and match requirements have not been verified.',
      description='',agency='',window='Published deadline; check the official notice for amendments.',kind='Grant',documents=[],detail_status='not read',document_status='Not reviewed',availability=window_status(end,start))

CURATED=json.loads((ROOT/'reviewed.json').read_text())

def sfs_detail(x):
    try:
        op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        with op.open(SFS,timeout=40) as r:soup=BeautifulSoup(r.read(),'html.parser')
        target=None
        for row in soup.select('tr[id^="trRESP_INQA_HD_VW_GR"]'):
            cells=row.find_all('td',recursive=False)
            if cells and cells[0].get_text(' ',strip=True)==x['id']:
                target=row.select_one('a[id^="AUC_NAME_LNK"]');break
        if target is None:raise ValueError('Detail link not found')
        form=target.find_parent('form')
        fields={i['name']:i.get('value','') for i in form.select('input[name]') if i.get('type')=='hidden'}
        fields.update(ICAction=target['id'],ICType='Panel',ICElementNum='0')
        with op.open(urllib.parse.urljoin(SFS,form.get('action','')),urllib.parse.urlencode(fields).encode(),timeout=40) as r:
            detail=BeautifulSoup(r.read(),'html.parser')
        text=detail.get_text(' ',strip=True)
        if 'Grant Abstract' not in text:raise ValueError('Grant abstract was not returned')
        x.update(description=text,detail_status='read')
        x['documents']=[{'title':a.get_text(' ',strip=True) or 'Funding announcement','url':a['href']} for a in detail.select('a[href]') if a['href'].startswith('https://')]
        emails=[a['href'][7:] for a in detail.select('a[href^="mailto:"]')]
        if emails:x['contact']='; '.join(emails)
    except Exception as e:x['detail_error']=str(e)[:120]
    return classify(x)

def review_documents(x):
    # Read linked PDFs for strong/possible fits; retain failed and unreviewed links visibly.
    urls=list(dict.fromkeys(d['url'] for d in x.get('documents',[]) if '.pdf' in d['url'].lower() or d.get('mime')=='application/pdf'))
    if '.pdf' in x.get('url','').lower():urls.insert(0,x['url'])
    urls=list(dict.fromkeys(urls))
    if x['fit'] not in ('Strong fit','Possible fit') or not urls:return x
    read=0;texts=[]
    for url in urls[:3]:
        try:
            key=CACHE/('document-'+hashlib.sha256(url.encode()).hexdigest()+'.txt')
            if key.exists() and time.time()-key.stat().st_mtime<20*3600:text=key.read_text()
            else:
                text=extract_document(url)
                tmp=key.with_name(key.name+str(time.time_ns())+'.tmp');tmp.write_text(text);tmp.replace(key)
            read+=1;texts.append(text)
        except Exception:pass
    x['document_status']=f'{read} of {len(urls)} linked PDFs text-extracted (up to 3 documents, 40 pages each); requirements need verification'
    x['document_text']='\n'.join(texts)
    return classify(x)

def state():
    op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    with op.open(SFS,timeout=60) as r: soup=BeautifulSoup(r.read(),'html.parser')
    rows=soup.select('tr[id^="trRESP_INQA_HD_VW_GR"]')
    if not rows: raise ValueError('SFS table was not returned; no results replaced.')
    result=[]
    for row in rows:
        c=[x.get_text(' ',strip=True) for x in row.find_all('td',recursive=False)]
        if len(c)<8: continue
        ident,agency,title,status,eligibility,opening,_,closing=c[:8]
        start,end=date(opening),date(closing)
        if status not in ('Available','Advertised Only - Not in SFS'):continue
        if window_status(end,start) in ('Closed','Upcoming'):continue
        x=base('NYS',ident,title,start,end,SFS)
        x.update(agency=agency,eligibility=eligibility,window='SFS deadline: '+closing)
        if ident in CURATED:x.update(CURATED[ident]);x['detail_status']='reviewed summary'
        # Never overwrite live source dates/status with editorial metadata.
        x.update(start=start,end=end,checked=STAMP)
        result.append(classify(x))
    total_text=soup.get_text(' ',strip=True)
    match=re.search(r'1-(\d+) of (\d+)',total_text)
    if not match or int(match[1])<int(match[2]):raise ValueError('SFS pagination changed; retained previous snapshot.')
    with cf.ThreadPoolExecutor(max_workers=3) as pool:result=list(pool.map(sfs_detail,result))
    return result,dict(checked=STAMP,state='ok' if all(x['detail_status']=='read' for x in result) else 'partial',scanned=len(rows),details_read=sum(x['detail_status']=='read' for x in result),retained=len(result),listing_complete=True,note='All available and advertised SFS rows collected, regardless of mission or applicant type. Detail/document review counts are reported separately.')

def federal():
    found={};offset=0;pages=0;reported=0
    while True:
        d=request('https://api.grants.gov/v1/api/search2',dict(rows=500,startRecordNum=offset,keyword='',oppStatuses='posted'))
        if d.get('errorcode')!=0:raise ValueError('Grants.gov search failed')
        data=d['data'];hits=data['oppHits'];reported=data['hitCount'];pages+=1
        before=len(found)
        for h in hits:found[str(h['id'])]=h
        offset+=len(hits)
        if offset>=reported:break
        if not hits or len(found)==before:raise ValueError('Grants.gov pagination did not advance')
    def detail(h):
        start,end=date(h.get('openDate')),date(h.get('closeDate'))
        if window_status(end,start) in ('Closed','Upcoming'):return None
        x=base('Federal',h['id'],h['title'],start,end,'https://www.grants.gov/search-results-detail/'+str(h['id']))
        x.update(agency=h.get('agency',''),number=h.get('number',''),window='Source close date: '+(h.get('closeDate') or 'Not supplied; confirm rolling or other deadlines.'))
        # A date without a cutoff time stays visible on the due date, marked uncertain.
        if h.get('closeDate') and date(h['closeDate']) and dt.datetime.fromisoformat(date(h['closeDate'])).date()==NOW.astimezone(ET).date():x['availability']='Check window'
        cache=CACHE/('federal-'+str(h['id'])+'.json')
        try:
            if cache.exists() and time.time()-cache.stat().st_mtime<20*3600:d=json.loads(cache.read_text())
            else:
                raw=request('https://api.grants.gov/v1/api/fetchOpportunity',{'opportunityId':int(h['id'])})
                if raw.get('errorcode')!=0:raise ValueError('Detail unavailable')
                d=raw['data'];cache.write_text(json.dumps(d))
            syn=d.get('synopsis') or {}
            if not syn:raise ValueError('Synopsis missing')
            x.update(detail_status='read',eligibility='; '.join(a.get('description','') for a in syn.get('applicantTypes',[])) or 'Confirm in the official notice.',description=plain(syn.get('synopsisDesc')))
            x['eligibility']+=' '+plain(syn.get('applicantEligibilityDesc',''))
            for key,field in [('min','awardFloor'),('max','awardCeiling')]:
                try:x[key]=float(syn[field]) if float(syn[field])>0 else None
                except (KeyError,TypeError,ValueError):pass
            if syn.get('costSharing') is True:x['burden']='Cost sharing required; percentage, reporting and payment terms need review.'
            x['contact']=syn.get('agencyContactEmail') or syn.get('agencyContactDesc') or ''
            for field in ['fundingDescLinkUrl']:
                u=syn.get(field) or ''
                if u.startswith('https://'):x['documents'].append({'title':'Full funding announcement','url':u})
            for doc in d.get('synopsisDocumentURLs',[]):
                if (doc.get('docUrl') or '').startswith('https://'):
                    x['documents'].append({'title':doc.get('description') or 'Related document','url':doc['docUrl']})
            for folder in d.get('synopsisAttachmentFolders',[]):
                for att in folder.get('synopsisAttachments',[]):
                    if att.get('id'):
                        x['documents'].append({'title':att.get('fileDescription') or att.get('fileName') or 'Attachment',
                          'url':'https://apply07.grants.gov/grantsws/rest/opportunity/att/download/'+str(att['id']), 'mime':att.get('mimeType','')})
            # Preserve official related links. Never invent an attachment download address.
            for a in BeautifulSoup(syn.get('synopsisDesc') or '', 'html.parser').select('a[href]'):
                u=a.get('href','')
                if u.startswith('https://'):x['documents'].append({'title':a.get_text(' ',strip=True) or 'Related document','url':u})
        except Exception as e:x['detail_error']=str(e)[:120]
        return classify(x)
    result=[]
    with cf.ThreadPoolExecutor(max_workers=6) as pool:
        for i,x in enumerate(pool.map(detail,found.values())):
            if x:result.append(x)
            if (i+1)%100==0:print('Federal details',i+1,'/',len(found),flush=True)
    read=sum(x['detail_status']=='read' for x in result)
    complete=len(found)>=reported
    return result,dict(state='ok' if complete and read==len(result) else 'partial',checked=STAMP,scanned=len(found),reported=reported,pages=pages,retained=len(result),details_read=read,listing_complete=complete,
      note='All posted Grants.gov listings, without keyword or applicant restrictions. Every retained listing gets a detail request; failed requests remain visible. Attachments are not all reviewed.')


def city_record():
    result=[];offset=0;scanned=0
    while True:
        q=urllib.parse.urlencode({'$where':"section_name='Procurement' AND (due_date > '"+NOW.astimezone(ET).strftime('%Y-%m-%dT00:00:00')+"' OR (due_date IS NULL AND end_date >= '"+NOW.strftime('%Y-%m-%d')+"'))",'$limit':1000,'$offset':offset,'$order':'request_id ASC'})
        rows=request(NYC+'?'+q);scanned+=len(rows)
        for h in rows:
            title=h.get('short_title','');end=date(h.get('due_date'))
            if h.get('type_of_notice_description','').strip().lower()!='solicitation':continue
            if window_status(end) in ('Closed','Upcoming'):continue

            # City Record publication dates are NOT the application opening date.
            x=base('NYC',h.get('pin') or h['request_id'],title,None,end,'https://a856-cityrecord.nyc.gov/')
            x.update(procurement_category=h.get('category_description',''),agency=h.get('agency_name',''),kind='Service contract',description=plain(' '.join(str(v or '') for k,v in h.items() if k.startswith('additional_description'))),detail_status='read',apply=PASSPORT,
                     window='City Record due date. Opening date not supplied.',contact=h.get('contact_email',''),
                     why='Potential food-service funding contract. Confirm that this is a competitive solicitation suitable for a nonprofit food bank.')
            if not end or re.search('sole source|renewal',h.get('selection_method_description',''),re.I):x['availability']='Check window'
            result.append(classify(x))
        if len(rows)<1000:break
        offset+=len(rows)
    latest={x['id']:x for x in result}
    return [x for x in latest.values() if x['availability'] not in ('Closed','Upcoming')],scanned

def city_complete():
    from playwright.sync_api import sync_playwright
    city_error=None
    try:records,n=city_record()
    except Exception as e:records,n=[],0;city_error=str(e)[:180]
    seen=set();pages=0;passport=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True, executable_path=shutil.which("chromium") or None)
        page=browser.new_page(timezone_id='America/New_York')
        page.goto(PASSPORT,wait_until='domcontentloaded',timeout=90000)
        page.get_by_role('combobox',name='RFx Status',exact=True).fill('Released')
        page.locator('#body_x_selStatusCode_1_val').click()
        page.locator('#body_x_prxFilterBar_x_cmdSearchBtn').click()
        page.wait_for_function("() => document.querySelector('#body_x_filter_content')?.innerText.includes('Delete Released')",timeout=60000)
        while True:
            page.locator('tr[data-object-type="rfp"]').first.wait_for(timeout=60000)
            rows=page.locator('tr[data-object-type="rfp"]').evaluate_all("rs=>rs.map(r=>({id:r.dataset.id,c:[...r.querySelectorAll(':scope > td')].map(c=>c.innerText),url:r.querySelector('a[href]')?.href}))")
            signature=','.join(r['id'] for r in rows)
            if signature in seen:raise ValueError('PASSPort pagination did not advance')
            seen.add(signature);pages+=1
            for r in rows:
                c=r['c'];n+=1
                if len(c)<12:raise ValueError('PASSPort columns changed')
                start,end=date(c[10]),date(c[11])
                if c[6]!='Released' or window_status(end,start) in ('Closed','Upcoming'):continue
                x=base('NYC',c[3],c[4],start,end,r['url'])
                x.update(procurement_category=c[2],agency=c[5],kind='Service contract',description=c[1]+' — '+c[-1],why='Open PASSPort solicitation matching food-bank services. Confirm the service scope and nonprofit eligibility.')
                x['detail_status']='listing only'
                if 'RFI' in c[7]:x['kind']='Information request';x['availability']='Check window'
                passport.append(classify(x))
            nxt=page.get_by_role('button',name='Next page',exact=True)
            if not nxt.count() or not nxt.is_enabled() or nxt.get_attribute('aria-disabled')=='true':break
            if pages>=1000:raise ValueError('PASSPort safety page limit reached')
            old=rows[0]['id'];nxt.click()
            page.wait_for_function("old=>document.querySelector('tr[data-object-type=rfp]')?.dataset.id!==old",arg=old,timeout=60000)
        for x in passport:
            try:
                try:
                    passport_detail(x)
                except (ValueError, TimeoutError, urllib.error.URLError):
                    time.sleep(1)
                    passport_detail(x)
            except Exception as e:
                x['detail_status']='unavailable'
                x['detail_error']=str(e)[:180]
        browser.close()
    merged={x['id']:x for x in records}
    for x in passport:
        prior=merged.get(x['id'])
        if x['detail_status']!='read' and prior and prior['detail_status']=='read':
            x.update(description=prior['description'],detail_status='read',detail_source='City Record fallback')
            classify(x)
        merged[x['id']]=x
    return list(merged.values()),dict(state='ok' if not city_error and all(x['detail_status']=='read' for x in merged.values()) else 'partial',checked=STAMP,scanned=n,retained=len(merged),details_read=sum(x['detail_status']=='read' for x in merged.values()),listing_complete=not bool(city_error),note=f'PASSPort: {pages} listing pages; '+str(sum(x['detail_status']!='read' for x in merged.values()))+' details unavailable. '+('City Record unavailable: '+city_error if city_error else 'City Record included.'))

def city():
    try:
        return city_complete()
    except Exception as e:
        records, scanned = city_record()
        return records, dict(state='partial',checked=STAMP,scanned=scanned,retained=len(records),details_read=len(records),listing_complete=False,
            note='City Record checked; PASSPort incomplete: '+str(e)[:180])

def main():
    path=ROOT/'opportunities.json'
    previous=json.loads(path.read_text()) if path.exists() else {'items':[],'sources':{}}
    output={'generated':STAMP,'items':[],'sources':{}}
    with cf.ThreadPoolExecutor(max_workers=3) as pool:
        jobs={name:pool.submit(retry_source,fn) for name,fn in [('NYC',city),('Federal',federal),('NYS',state)]}
        for name,job in jobs.items():
            try:
                items,status=job.result();print(name,len(items),'matches;',status['scanned'],'screened')
            except Exception as e:
                items=[x for x in previous['items'] if x['source']==name]
                status={**previous.get('sources',{}).get(name,{}),'state':'error','attempted':STAMP,'note':'Refresh failed; showing dated previous results. '+str(e)[:180]}
                print(name,status['note'],file=sys.stderr)
            if status.get('listing_complete') is False:
                current={x['id'] for x in items}
                items += [x for x in previous['items'] if x['source']==name and x['id'] not in current]
                status['retained']=len(items)
            output['items'].extend(items);output['sources'][name]=status
    with cf.ThreadPoolExecutor(max_workers=3) as pool:output['items']=list(pool.map(review_documents,output['items']))
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(output,indent=2));tmp.replace(path)
    build()
    for name, status in output['sources'].items():
        if status['state'] != 'ok':
            message = (name + ': ' + status.get('note', 'Incomplete source coverage')).replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
            print('::warning::' + message)
    if all(s['state']=='error' for s in output['sources'].values()):
        raise RuntimeError('All sources failed; no fresh collection available')

def build():
    raw=(ROOT/'opportunities.json').read_text().replace('<','\\u003c')
    html=(ROOT/'template.html').read_text().replace('/*__DATA__*/',raw)
    scripts=re.findall(r'<script>(.*?)</script>',html,re.S)
    hashes=' '.join("'sha256-"+base64.b64encode(hashlib.sha256(t.encode()).digest()).decode()+"'" for t in scripts)
    policy="default-src 'none'; script-src "+hashes+"; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; base-uri 'none'; form-action 'none'"
    html=html.replace('<!--CSP-->', '<meta http-equiv="Content-Security-Policy" content="'+policy+'">')
    tmp=ROOT/'index.html.tmp';tmp.write_text(html);tmp.replace(ROOT/'index.html')

if __name__=='__main__':
    if '--build' in sys.argv:build()
    else:main()
