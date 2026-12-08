"""Versioned, plain-text knowledge guidance; permissions remain native."""
import json,re,datetime,unicodedata,math
from urllib.parse import urlencode
from pathlib import Path
import km_operating_standard as operating
import km_governance
import km_metadata
SEED=json.loads(Path(__file__).with_name('knowledge-seed.json').read_text(encoding='utf-8'))
FIELDS=['module','stage','audience','title','purpose','steps','requirements','next_step','issues']
AUDIENCES=['all','citizen','officer','verifier','supervisor']
MODULES={m['id']:m['name'] for m in SEED['modules']}
def reference_metadata(item):
 from urllib.parse import urlparse
 sources=[]
 for source in item.get('sources',[]):
  url=source.get('url','');parsed=urlparse(url)
  if parsed.scheme=='https' and (parsed.hostname in ['docs.openg2p.org','g2p.wverve.in'] or parsed.hostname=='github.com' and parsed.path.startswith('/OpenG2P/openg2p-documentation/')):
   sources.append({'title':str(source.get('title','Reference'))[:160],'url':url[:1200]})
 result={'sources':sources[:8]} if sources else {}
 if item.get('scope') in ['upstream_reference','local_workflow','installed']:result['scope']=item['scope']
 if re.fullmatch(r'\d{4}-\d{2}-\d{2}',item.get('sources_checked_on','')):result['sources_checked_on']=item['sources_checked_on']
 if item.get('help_level') in ('field','screen','workflow'):result['help_level']=item['help_level']
 if re.fullmatch(r'context-[a-z0-9-]+',item.get('context_key','')):result['context_key']=item['context_key']
 if item.get('provisional') is True:result['provisional']=True
 if item.get('source_note'):result['source_note']=str(item['source_note'])[:400]
 return result
# These checks flag drafts for sourcing. An editorial review or a recorded
# reference alone cannot establish that a government authority validated a rule.
POLICY_CLAIM = re.compile(
 r'\b(consent|eligib\w*|refus\w*|revalidat\w*|reject\w*|approv\w*|payments?|disbursements?)\b', re.I)
def needs_authority(item):
 if km_metadata.technical_source(item):return False
 return bool(item.get('policy_sensitive') or item.get('context_key') or
             (item.get('scope') != 'upstream_reference' and
              POLICY_CLAIM.search(' '.join(item.get(key,'') for key in FIELDS[3:]))))
def editorial_content(item):
 result={**item,**km_metadata.metadata(item)}
 return result
def reader_content(item):
 result=dict(item)
 meta=km_metadata.metadata(item)
 for k in ('visibility','provisional','release_status'):result[k]=meta[k]
 mapping=km_metadata.mapping(item)
 result['task_role_labels']=[km_metadata.ROLE_LABELS.get(role,role) for role in mapping['role_keys']]
 result['audience_label']=km_metadata.ROLE_LABELS.get(item.get('audience'),item.get('audience'))
 for key in ('technical_evidence','implementation_source','source_note','authority_reference','policy_sensitive','source_status','review_dependencies'):
  result.pop(key,None)
 # Generic template filler carries no task-specific instruction. Keep it in
 # the editor and history so reviewers can identify the affected source text.
 stock_lines = km_metadata.STOCK
 for field,stock in stock_lines.items():
  if result.get(field,'').strip() == stock:
   result[field]=''
 return result
def install(r):
 from flask import Blueprint,g,request,abort,redirect
 bp=Blueprint('knowledge',__name__)
 seed_mode=r.app.config.get('KMS_REFERENCE_SEED','draft')
 if seed_mode not in ('draft','reference','off'):
  raise ValueError('KMS_REFERENCE_SEED must be draft, reference or off')
 with r.db() as c:
  c.executescript("""CREATE TABLE IF NOT EXISTS km_articles(id INTEGER PRIMARY KEY,slug TEXT UNIQUE NOT NULL,module TEXT NOT NULL,stage TEXT NOT NULL,audience TEXT NOT NULL,draft TEXT NOT NULL,version INTEGER NOT NULL,status TEXT NOT NULL,author TEXT NOT NULL,reviewer TEXT,published TEXT,published_version INTEGER,updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS km_history(id INTEGER PRIMARY KEY,article INTEGER NOT NULL,version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,at TEXT NOT NULL,content TEXT NOT NULL);""")
  for table,column in [('km_articles','review_note'),('km_history','note')]:
   if column not in {row[1] for row in c.execute('PRAGMA table_info('+table+')')}:c.execute('ALTER TABLE '+table+' ADD COLUMN '+column+" TEXT DEFAULT ''")
  seed_articles=SEED['articles'] if seed_mode!='off' else []
  publish_reference=seed_mode=='reference'
  for item in seed_articles:
   content=json.dumps({**{k:item[k] for k in FIELDS},**reference_metadata(item),'visibility':item.get('visibility','public')})
   now=r.stamp()
   actor='system:documentation-import' if item.get('origin')=='system:documentation-import' else 'system:initial-guidance'
   cur=c.execute(
    "INSERT OR IGNORE INTO km_articles(slug,module,stage,audience,draft,version,status,author,published,published_version,updated) VALUES(?,?,?,?,?,1,?,?,?,?,?)",
    (item['slug'],item['module'],item['stage'],item['audience'],content,'published' if publish_reference else 'draft',
     actor,content if publish_reference else None,1 if publish_reference else None,now))
   if cur.rowcount:
    c.execute("INSERT INTO km_history(article,version,action,actor,at,content) VALUES(?,1,?,?,?,?)",
              (cur.lastrowid,'reference_seed' if publish_reference else 'draft_seed',actor,now,content))
  c.execute(km_metadata.DDL)
  for row in c.execute('SELECT id,version,draft,published_version,published FROM km_articles'):
   km_metadata.remember(c,row['id'],row['version'],row['draft'])
   km_metadata.remember(c,row['id'],row['published_version'],row['published'])
 def permissions():
  roles=g.user.get('roles',[]) if g.user else [];staff=g.session.get('mode')=='staff'
  legacy=bool(r.app.config.get('KMS_LEGACY_REVIEWER_ACCESS',False) and g.staff)
  return {'edit':staff and (legacy or any(role in roles for role in ['iqs-registration-officer','iqs-verification-officer','iqs-programme-supervisor'])),'review':staff and (legacy or 'iqs-verification-officer' in roles),'publish':staff and (legacy or 'iqs-programme-supervisor' in roles)}
 def require(action):
  r.require_user()
  if not permissions()[action]:abort(403,'Your account cannot perform this knowledge action.')
 def history(c,a,action,note=''):
  km_metadata.remember(c,a['id'],a['version'],a['draft'])
  c.execute('INSERT INTO km_history(article,version,action,actor,at,content,note) VALUES(?,?,?,?,?,?,?)',(a['id'],a['version'],action,g.user['sub'],r.stamp(),a['draft'],note))
 def readable(content):
  if content.get('visibility','public')=='public':return True
  if not g.user or g.session.get('mode')!='staff':return False
  roles=set(g.user.get('roles',[]))
  if r.app.config.get('KMS_LEGACY_REVIEWER_ACCESS',False) and 'iqs-intake-reviewer' in roles:return True
  required={'officer':'iqs-registration-officer','verifier':'iqs-verification-officer','supervisor':'iqs-programme-supervisor'}
  audience=content.get('audience','all')
  return bool(roles.intersection(required.values())) if audience in ('all','citizen') else required.get(audience) in roles
 def governance(form,previous=None):
  previous=previous or {};visibility=form.get('visibility',previous.get('visibility','public'));due=form.get('review_due',previous.get('review_due','')).strip()
  if visibility not in ('public','staff'):abort(400,'Choose public or staff-only visibility.')
  if due:
   try:datetime.date.fromisoformat(due)
   except ValueError:abort(400,'Use a valid review date.')
  reference=form.get('authority_reference',previous.get('authority_reference','')).strip()
  if len(reference)>500:abort(400,'Keep the authority reference under 501 characters.')
  level=form.get('help_level',previous.get('help_level',''))
  if level not in ('','field','screen','workflow'):abort(400,'Choose a valid guidance level.')
  if previous.get('context_key') and level!=previous.get('help_level'):abort(400,'Keep the level of mapped guidance.')
  result={'visibility':visibility,'review_due':due}
  raw=form.get('review_dependencies', '\n'.join(previous.get('review_dependencies',[])))
  keys=list(dict.fromkeys(raw.split()))
  if len(keys)>40 or any(not re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,119}',k) for k in keys):abort(400,'Use up to 40 lowercase dependency identifiers.')
  if keys:result['review_dependencies']=keys
  if level:result['help_level']=level
  if reference:result['authority_reference']=reference
  if form.get('policy_sensitive') or ('source_review_form' not in form and previous.get('policy_sensitive')):result['policy_sensitive']=True
  return result
 def normalized(value):
  return ''.join(c for c in unicodedata.normalize('NFKD',value.casefold()) if not unicodedata.combining(c))
 def matches(article,query):
  words=normalized(query).split();text=normalized(' '.join(str(article[k]) for k in FIELDS))
  return all(word in text for word in words)
 def published():
  result=[]
  for row in r.rows("SELECT a.*,m.metadata AS release_metadata FROM km_articles a LEFT JOIN km_version_metadata m ON m.article=a.id AND m.version=a.published_version WHERE a.published IS NOT NULL AND a.status!='archived' ORDER BY a.module,a.stage,a.audience"):
   content=json.loads(row['published'])
   procedures=operating.sections_for(row['id'],row['published_version'],content)
   if row['release_metadata']:content['visibility']=json.loads(row['release_metadata'])['visibility']
   if readable(content):
    article={'id':row['id'],'slug':row['slug'],'version':row['published_version'],**reader_content(content),'operating_sections':procedures}
    result.append(article)
  return result
 @bp.get(r.PREFIX+'/api/knowledge')
 def public_api():
  articles=published();module=request.args.get('module');audience=request.args.get('audience','all')
  if module and module not in MODULES:abort(400,'Unknown service')
  if module:articles=[a for a in articles if a['module']==module]
  if audience not in AUDIENCES:abort(400,'Unknown audience')
  if request.args.get('include_roles')!='1':articles=[a for a in articles if a['audience'] in ['all',audience]]
  query=request.args.get('q','').strip()
  if len(query)>160:abort(400,'Keep searches under 160 characters.')
  if query:articles=[a for a in articles if matches(a,query)]
  response=r.app.make_response({'articles':articles,'modules':SEED['modules'],'audiences':AUDIENCES,'audience_labels':km_metadata.ROLE_LABELS,'notice':'Public guidance is open; staff-only guidance requires an authorised staff session. Audience filters do not grant permissions.'})
  response.headers['Cache-Control']='private, no-store'
  response.headers['Vary']='Cookie, Origin'
  return response
 @bp.get(r.PREFIX+'/knowledge')
 def library():
  articles=published();total_published=len(articles);source_guides=sum(bool(a.get('sources')) for a in articles);q=request.args.get('q','').strip().lower();module=request.args.get('module','');audience=request.args.get('audience','all')
  if module:articles=[a for a in articles if a['module']==module]
  if audience not in AUDIENCES:abort(400)
  if len(q)>160 or module and module not in MODULES:abort(400,'Choose a service and a search of at most 160 characters.')
  articles=[a for a in articles if a['audience'] in ['all',audience] and matches(a,q)]
  if audience!='all':
   choices={}
   for a in articles:
    key=(a['module'],a['stage'])
    if key not in choices or a['audience']==audience:choices[key]=a
   articles=list(choices.values())
  if q and hasattr(r,'analytics_search'):r.analytics_search(module,len(articles))
  if q:articles.sort(key=lambda a:sum(normalized(a['title']).count(w)*3 for w in normalized(q).split()),reverse=True)
  total_matches=len(articles)
  try:page_number=int(request.args.get('page','1'))
  except ValueError:abort(400,'Use a valid page number.')
  pages=max(1,math.ceil(total_matches/12))
  if not 1<=page_number<=pages:abort(400,'This result page does not exist.')
  articles=articles[(page_number-1)*12:page_number*12]
  def page_url(n):return r.PREFIX+'/knowledge?'+urlencode({'q':request.args.get('q',''),'module':module,'audience':audience,'page':n})
  return r.page('knowledge-library.html',articles=articles,modules=MODULES,audience_labels=km_metadata.ROLE_LABELS,audiences=AUDIENCES,perms=permissions(),total_published=total_published,source_guides=source_guides,q=request.args.get('q',''),module=module,audience=audience,total_matches=total_matches,page_number=page_number,pages=pages,previous_url=page_url(page_number-1) if page_number>1 else None,next_url=page_url(page_number+1) if page_number<pages else None)
 @bp.get(r.PREFIX+'/knowledge/operating-standard')
 def operating_standard():
  return r.page('knowledge-standard.html',standard=operating.STANDARD)
 @bp.get(r.PREFIX+'/knowledge/<int:aid>')
 def article_page(aid):
  item=next((a for a in published() if a['id']==aid),None)
  if not item:abort(404)
  return r.page('knowledge-article.html',article=item,modules=MODULES)
 @bp.get(r.PREFIX+'/knowledge/<int:aid>/export')
 def export(aid):
  item=next((a for a in published() if a['id']==aid),None)
  if not item:abort(404)
  status=' · Provisional sandbox guidance · Business validation pending' if item.get('provisional') and not item['operating_sections'] else ''
  body=item['title']+'\nPublished version '+str(item['version'])+status+'\n\n'+'\n\n'.join(k.replace('_',' ').title()+'\n'+item[k] for k in FIELDS if k not in ('title','module','audience','stage') and item[k])
  if item['operating_sections']:
   instructions=['G2P sandbox operating standard '+operating.STANDARD['edition']+' · Use these instructions for this sandbox exercise.']
   for section in item['operating_sections']:
    instructions.extend([section['title'], 'Responsible role · '+section['owner'], *section['steps']])
   body='\n\n'.join(instructions)+'\n\nPublished guide text\n'+body
  response=r.app.make_response(body);response.headers['Content-Type']='text/plain; charset=utf-8';response.headers['Content-Disposition']='attachment; filename="knowledge-'+str(aid)+'-v'+str(item['version'])+'.txt"';response.headers['Cache-Control']='private, no-store';return response
 @bp.get(r.PREFIX+'/knowledge/admin')
 def admin():
  if not g.user:return redirect(r.PREFIX+'/login?mode=staff&knowledge=1')
  require('edit');items=r.rows('SELECT * FROM km_articles ORDER BY updated DESC')
  for a in items:a['content']=json.loads(a['draft'])
  return r.page('knowledge-admin.html',items=items,perms=permissions())
 @bp.get(r.PREFIX+'/knowledge/admin/new')
 @bp.get(r.PREFIX+'/knowledge/admin/<int:aid>')
 def editor(aid=None):
  require('edit');a=r.one('SELECT * FROM km_articles WHERE id=?',(aid,)) if aid else None
  if aid and not a:abort(404)
  published_sections=operating.sections_for(aid,a['published_version'],json.loads(a['published'])) if a and a['published'] else []
  published_revision=reader_content(json.loads(a['published'])) if a and a['published'] else {}
  return r.page('knowledge-editor.html',article=a,published_revision=published_revision,published_sections=published_sections,operating_sections=operating.sections_for(aid,a['version'],json.loads(a['draft'])) if a else [],content=editorial_content(json.loads(a['draft'])) if a else {},modules=MODULES,audience_labels=km_metadata.ROLE_LABELS,audiences=AUDIENCES,perms=permissions(),history=r.rows('SELECT id,version,action,actor,at,note FROM km_history WHERE article=? ORDER BY id DESC',(aid,)) if aid else [])
 @bp.post(r.PREFIX+'/knowledge/admin/save')
 def save():
  require('edit');aid=request.form.get('id');data={k:request.form.get(k,'').strip() for k in FIELDS}
  if data['module'] not in MODULES or data['audience'] not in AUDIENCES:abort(400,'Choose a valid module and audience.')
  if any(not data[k] for k in ['title','purpose','stage']) or any(len(v)>6000 for v in data.values()) or len(data['title'])>160 or len(data['stage'])>160:abort(400,'Complete the title, stage and purpose; keep guidance concise.')
  actor=g.user['sub'];now=r.stamp();content=json.dumps({**data,**governance(request.form)})
  with r.db() as c:
   c.execute('BEGIN IMMEDIATE')
   if aid:
    a=c.execute('SELECT * FROM km_articles WHERE id=?',(aid,)).fetchone()
    if not a:abort(404)
    if request.form.get('version')!=str(a['version']):abort(409,'Guidance changed. Reload before saving.')
    previous=json.loads(a['draft'])
    if previous.get('help_level')=='field':
     for key in ('steps','requirements','next_step','issues'):
      if key not in request.form:data[key]=previous.get(key,'')
    if not previous.get('context_key') and request.form.get('help_level',previous.get('help_level'))!='field' and any(not data[k] for k in FIELDS):abort(400,'Complete all guidance fields.')
    if previous.get('context_key') and any(data[k]!=previous[k] for k in ('module','audience')):abort(400,'This guide is mapped to an application context. Keep its service and audience.')
    content=json.dumps({**data,**reference_metadata(previous),**governance(request.form,previous)});version=a['version']+1;c.execute("UPDATE km_articles SET module=?,stage=?,audience=?,draft=?,version=?,status='draft',author=?,reviewer=NULL,review_note='',updated=? WHERE id=?",(data['module'],data['stage'],data['audience'],content,version,actor,now,aid))
   else:
    if request.form.get('help_level')!='field' and any(not data[k] for k in FIELDS):abort(400,'Complete all guidance fields.')
    import secrets
    slug=re.sub('[^a-z0-9]+','-',data['title'].lower()).strip('-')+'-'+secrets.token_hex(4)
    aid=c.execute("INSERT INTO km_articles(slug,module,stage,audience,draft,version,status,author,updated) VALUES(?,?,?,?,?,1,'draft',?,?)",(slug,data['module'],data['stage'],data['audience'],content,actor,now)).lastrowid
   a=dict(c.execute('SELECT * FROM km_articles WHERE id=?',(aid,)).fetchone());history(c,a,'saved')
  return redirect(r.PREFIX+'/knowledge/admin/'+str(aid))
 @bp.post(r.PREFIX+'/knowledge/admin/<int:aid>/<action>')
 def transition(aid,action):
  if action not in ['submit','review','return','publish','archive','restore']:abort(404)
  require('review' if action in ['review','return'] else 'publish' if action in ['publish','archive','restore'] else 'edit')
  note=request.form.get('reason','').strip()
  if len(note)>2000 or (action=='return' and len(note)<10):abort(400,'Provide a useful return reason (10–2000 characters).')
  with r.db() as c:
   c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT * FROM km_articles WHERE id=?',(aid,)).fetchone()
   if not row:abort(404)
   a=dict(row);actor=g.user['sub']
   if request.form.get('version')!=str(a['version']):abort(409,'Guidance changed. Reload before continuing.')
   allowed={'submit':['draft'],'review':['in_review'],'return':['in_review'],'publish':['reviewed'],'archive':['published','draft','in_review','reviewed'],'restore':['archived']}
   if a['status'] not in allowed[action]:abort(409,'This action is not available in the current status.')
   if action=='submit' and a['author'].startswith('system:'):
    abort(409,'A staff author must save the reference as a draft under their own account before submitting.')
   if action in ['review','return'] and a['author']==actor:abort(403,'A different staff member must review your guidance.')
   if action=='publish' and (not a['reviewer'] or a['reviewer']==a['author'] or actor in (a['author'],a['reviewer'])):
    abort(403,'A staff member who did not author or review this version must publish it.')
   if action in ('submit','publish'):
    peers=c.execute("SELECT id,draft FROM km_articles WHERE status!='archived'").fetchall()
    issues=km_governance.preflight(a,peers,needs_authority)
    km_governance.record(c,a,'preflight',actor,r.stamp(),{'action':action,'issues':issues})
   if action=='publish':c.execute("UPDATE km_articles SET published=draft,published_version=version,status='published',updated=? WHERE id=?",(r.stamp(),aid))
   else:
    status={'submit':'in_review','review':'reviewed','return':'draft','archive':'archived','restore':'draft'}[action]
    c.execute('UPDATE km_articles SET status=?,reviewer=?,updated=? WHERE id=?',(status,actor if action=='review' else None,r.stamp(),aid))
    if action=='restore':c.execute('UPDATE km_articles SET published=NULL,published_version=NULL WHERE id=?',(aid,))
   if action in ['review','return']:c.execute('UPDATE km_articles SET review_note=? WHERE id=?',(note,aid))
   history(c,a,action,note)
  return redirect(r.PREFIX+'/knowledge/admin/'+str(aid))
 @bp.get(r.PREFIX+'/knowledge/admin/<int:aid>/history/<int:hid>')
 def revision(aid,hid):
  require('edit');row=r.one('SELECT * FROM km_history WHERE article=? AND id=?',(aid,hid))
  if not row:abort(404)
  return r.page('knowledge-revision.html',revision=row,content=editorial_content(json.loads(row['content'])),article=r.one('SELECT * FROM km_articles WHERE id=?',(aid,)),perms=permissions())
 @bp.post(r.PREFIX+'/knowledge/admin/<int:aid>/restore-version/<int:hid>')
 def restore_version(aid,hid):
  require('edit')
  with r.db() as c:
   c.execute('BEGIN IMMEDIATE');a=c.execute('SELECT * FROM km_articles WHERE id=?',(aid,)).fetchone();old=c.execute('SELECT * FROM km_history WHERE article=? AND id=?',(aid,hid)).fetchone()
   if not a or not old:abort(404)
   if request.form.get('version')!=str(a['version']):abort(409,'Guidance changed. Reload before restoring.')
   content=json.loads(old['content']);c.execute("UPDATE km_articles SET module=?,stage=?,audience=?,draft=?,version=version+1,status='draft',author=?,reviewer=NULL,review_note='',updated=? WHERE id=?",(content['module'],content['stage'],content['audience'],old['content'],g.user['sub'],r.stamp(),aid))
   if a['status']=='archived':c.execute('UPDATE km_articles SET published=NULL,published_version=NULL WHERE id=?',(aid,))
   history(c,dict(c.execute('SELECT * FROM km_articles WHERE id=?',(aid,)).fetchone()),'restore_version')
  return redirect(r.PREFIX+'/knowledge/admin/'+str(aid))
 km_governance.install(r,bp,require,permissions,needs_authority)
 r.knowledge_readable=readable
 r.app.register_blueprint(bp)
