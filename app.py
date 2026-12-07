import os
import re
import secrets
import time
import click
import hashlib
import hmac
import fcntl
from contextlib import contextmanager
from datetime import timedelta
from dotenv import load_dotenv
from flask_wtf.csrf import CSRFProtect, CSRFError
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
from ai_service import analyze_ticket
import sqlite3
from datetime import datetime
from pathlib import Path
from flask import Flask, abort, flash, g, has_request_context, redirect, render_template, request, session, url_for

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")
CATEGORIES = ['Hardware', 'Software', 'Network', 'Access', 'Email', 'Other']
PRIORITIES = ['Low', 'Medium', 'High', 'Critical']
STATUSES = ['Open', 'In Progress', 'Resolved']
DE = {'Dashboard':'Übersicht','Tickets':'Tickets','New ticket':'Neues Ticket','Search tickets':'Tickets suchen','All statuses':'Alle Status','All priorities':'Alle Prioritäten','All categories':'Alle Kategorien','Search':'Suchen','Reset':'Zurücksetzen','Total tickets':'Alle Tickets','Open':'Offen','In Progress':'In Bearbeitung','Resolved':'Gelöst','Ticket overview':'Ticketübersicht','Manage and track support requests':'Supportanfragen verwalten und nachverfolgen','Title':'Titel','Requester':'Anfragende Person','Category':'Kategorie','Priority':'Priorität','Status':'Status','Created':'Erstellt','Actions':'Aktionen','Edit':'Bearbeiten','Delete':'Löschen','No tickets found':'Keine Tickets gefunden','Try changing your search or filters.':'Suchbegriff oder Filter anpassen.','Description':'Beschreibung','Save ticket':'Ticket speichern','Cancel':'Abbrechen','Edit ticket':'Ticket bearbeiten','Create ticket':'Ticket erstellen','Ticket details':'Ticketdetails','Back to tickets':'Zurück zu Tickets','Troubleshooting guide':'Anleitung zur Fehlerbehebung','Suggested first steps based on category. Verify each step before making changes.':'Erste Schritte anhand der Kategorie. Jeden Schritt vor Änderungen prüfen.','Delete this ticket?':'Dieses Ticket löschen?','Low':'Niedrig','Medium':'Mittel','High':'Hoch','Critical':'Kritisch','Network':'Netzwerk','Access':'Zugriff','Email':'E-Mail','Other':'Sonstiges','Support workspace':'Support-Arbeitsbereich','Service desk':'Service Desk','All systems, one clear view.':'Alle Anfragen im Blick.','Track requests from first report to resolution.':'Anfragen von der Meldung bis zur Lösung verfolgen.','Recent tickets':'Neueste Tickets','View all tickets':'Alle Tickets anzeigen','Needs attention':'Handlungsbedarf','Active work':'In Bearbeitung','Completed':'Abgeschlossen','Overview':'Übersicht','Updated':'Aktualisiert','Required fields are marked with *':'Pflichtfelder sind mit * markiert','Ticket created successfully.':'Ticket wurde erstellt.','Ticket updated successfully.':'Ticket wurde aktualisiert.','Ticket deleted.':'Ticket wurde gelöscht.','Please complete all fields and choose valid options.':'Bitte alle Felder ausfüllen und gültige Optionen wählen.','Results':'Ergebnisse','Clear filters':'Filter löschen'}
DE.update({'Sign in':'Anmelden','Sign out':'Abmelden','Username':'Benutzername','Password':'Passwort','Invalid username or password.':'Ungültiger Benutzername oder ungültiges Passwort.','Please sign in again.':'Bitte erneut anmelden.','AI Support Assistant':'KI-Supportassistent','Analyze ticket':'Ticket analysieren','Analyzing…':'Analyse läuft…','Review and edit suggestions before applying them.':'Vorschläge vor dem Übernehmen prüfen und bearbeiten.','Fictional data only. The title and description are sent to OpenAI.':'Nur fiktive Daten verwenden. Titel und Beschreibung werden an OpenAI gesendet.','Summary':'Zusammenfassung','Troubleshooting steps':'Schritte zur Fehlerbehebung','Customer response':'Kundenantwort','Apply reviewed suggestions':'Geprüfte Vorschläge übernehmen','Reviewed suggestions saved.':'Geprüfte Vorschläge wurden gespeichert.','Saved assistance':'Gespeicherte Unterstützung','AI is not configured. The local guide remains available.':'KI ist nicht konfiguriert. Die lokale Anleitung bleibt verfügbar.','AI assistance is unavailable. Please try again; the local guide remains available.':'KI-Unterstützung ist nicht verfügbar. Bitte erneut versuchen; die lokale Anleitung bleibt verfügbar.','Too many requests. Please wait and try again.':'Zu viele Anfragen. Bitte warten und erneut versuchen.'})
DE.update({'Workspace':'Arbeitsbereich','Service overview':'Serviceübersicht','A clear view of your support queue.':'Alle Supportanfragen im Blick.','Ticket distribution':'Ticketverteilung','By status':'Nach Status','By category':'Nach Kategorie','Recent activity':'Letzte Aktivitäten','Latest updated tickets':'Zuletzt aktualisierte Tickets','Last updated':'Zuletzt aktualisiert','All tickets':'Alle Tickets','No activity yet':'Noch keine Aktivitäten','Theme':'Darstellung','Collapse sidebar':'Seitenleiste einklappen','Expand sidebar':'Seitenleiste ausklappen','AI Copilot':'KI-Copilot','Your support sidekick':'Ihre Unterstützung im Support','Review before applying':'Vor dem Übernehmen prüfen','Add step':'Schritt hinzufügen','Remove step':'Schritt entfernen','Mark step complete':'Schritt als erledigt markieren','Edit step':'Schritt bearbeiten','Suggested category':'Empfohlene Kategorie','Suggested priority':'Empfohlene Priorität','Ticket information':'Ticketinformationen','Local guide':'Lokale Anleitung','AI-generated suggestions can be inaccurate. Review before applying.':'KI-Vorschläge können ungenau sein. Vor dem Übernehmen prüfen.','No ticket data yet':'Noch keine Ticketdaten','Toggle navigation':'Navigation umschalten','Analysis in progress':'Analyse läuft','Status distribution':'Statusverteilung','Category distribution':'Kategorieverteilung'})
DE.update({'Try Demo':'Demo ausprobieren','Demo Mode':'Demo-Modus','Simulated AI · fictional data':'Simulierte KI · fiktive Daten','Explore with fictional tickets and simulated AI. No password required.':'Fiktive Tickets und simulierte KI ausprobieren. Kein Passwort erforderlich.','Demo mode: simulated responses only. No data is sent to OpenAI.':'Demo-Modus: nur simulierte Antworten. Es werden keine Daten an OpenAI gesendet.','Demo workspace expired. Please start a new demo.':'Demo-Arbeitsbereich abgelaufen. Bitte eine neue Demo starten.','or':'oder','Session expired':'Sitzung abgelaufen','Return to sign in':'Zurück zur Anmeldung','Your session or form expired. Reload the page and try again.':'Ihre Sitzung oder das Formular ist abgelaufen. Bitte die Seite neu laden und erneut versuchen.'})
GUIDES = {
 'Hardware': ('Check power, cables and visible device errors.', 'Try a known-good peripheral or port; document the result.', 'Escalate suspected hardware failure according to policy.'),
 'Software': ('Record the exact error and when it started.', 'Restart the application and check for approved updates.', 'Test with another user profile and escalate if needed.'),
 'Network': ('Check the connection and whether others are affected.', 'Reconnect and test internal and external resources.', 'Record IP configuration and escalate a wider outage.'),
 'Access': ('Verify the requester’s identity using the approved process.', 'Check the account status and the access required.', 'Follow authorization policy before changing permissions.'),
 'Email': ('Check service status and whether webmail works.', 'Verify the error, connection and mailbox storage.', 'Escalate suspected phishing without opening suspicious links.'),
 'Other': ('Clarify the impact, scope and exact error.', 'Check the knowledge base and document troubleshooting.', 'Escalate to the appropriate team if unresolved.')}
GUIDES_DE = {
 'Hardware': ('Stromversorgung, Kabel und sichtbare Gerätefehler prüfen.', 'Ein funktionierendes Zubehörteil oder einen anderen Anschluss testen und das Ergebnis dokumentieren.', 'Vermuteten Hardwaredefekt gemäß Richtlinie eskalieren.'),
 'Software': ('Genaue Fehlermeldung und Beginn erfassen.', 'Anwendung neu starten und auf freigegebene Updates prüfen.', 'Mit einem anderen Benutzerprofil testen und bei Bedarf eskalieren.'),
 'Network': ('Verbindung prüfen und feststellen, ob weitere Personen betroffen sind.', 'Verbindung erneuern und interne sowie externe Ressourcen testen.', 'IP-Konfiguration dokumentieren und größere Störungen eskalieren.'),
 'Access': ('Identität der anfragenden Person gemäß Prozess prüfen.', 'Kontostatus und benötigten Zugriff überprüfen.', 'Vor Änderungen an Berechtigungen den Freigabeprozess beachten.'),
 'Email': ('Dienststatus prüfen und Webmail testen.', 'Fehlermeldung, Verbindung und Postfachspeicher prüfen.', 'Phishing-Verdacht eskalieren, ohne verdächtige Links zu öffnen.'),
 'Other': ('Auswirkung, Umfang und genaue Fehlermeldung klären.', 'Wissensdatenbank prüfen und Schritte dokumentieren.', 'Bei Bedarf an das zuständige Team eskalieren.')}
DEMO = [
 ('Laptop will not power on','Anna Becker','Hardware','High','Open','Laptop does not respond to the power button, even when connected to the charger.'),
 ('VPN disconnects during meetings','Lukas Weber','Network','High','In Progress','VPN drops several times a day while working from home.'),
 ('Password reset required','Sofia Müller','Access','Medium','Open','Account locked after several unsuccessful sign-in attempts.'),
 ('Outlook cannot send messages','Daniel Fischer','Email','High','In Progress','Messages remain in the outbox; receiving mail still works.'),
 ('Printer shows paper jam','Mia Schneider','Hardware','Medium','Resolved','Office printer reported a jam. Removed paper and printed a test page.'),
 ('New employee needs shared drive access','Noah Wagner','Access','Medium','Open','New starter needs access to the Finance shared folder after manager approval.'),
 ('Teams microphone not detected','Emma Hoffmann','Software','Medium','In Progress','Microphone is unavailable in Teams but works in system settings.'),
 ('Slow Wi-Fi in meeting room','Paul Schmidt','Network','High','Open','Several users report poor connectivity in meeting room B.'),
 ('Install approved PDF reader','Lea Braun','Software','Low','Resolved','Installed the approved PDF reader and verified it opens documents.'),
 ('Suspicious invoice email','Jonas Richter','Email','Critical','In Progress','User received an unexpected invoice with a link and reported it without clicking.'),
 ('External monitor flickers','Hannah Klein','Hardware','Medium','Open','Second monitor flickers intermittently when connected through the dock.'),
 ('Cannot access HR portal','Ben Wolf','Access','High','Resolved','Account group membership was corrected after authorization.'),
 ('Browser crashes on launch','Clara Neumann','Software','Medium','Open','Browser closes immediately after launch following an update.'),
 ('Ethernet connection unavailable','Felix Hartmann','Network','Medium','Resolved','Reconnected the network cable and confirmed an IP address was assigned.'),
 ('Request for ergonomic keyboard','Marie Krüger','Other','Low','Open','Employee requests an ergonomic keyboard for their workstation.')]

def create_app(config=None):
 app = Flask(__name__)
 app.config.update(SECRET_KEY=os.environ.get('SECRET_KEY') or os.urandom(32), DATABASE=os.environ.get('DATABASE_PATH', str(BASE / 'helpdesk.db')))
 app.config.update(OPENAI_API_KEY=os.environ.get('OPENAI_API_KEY', ''), OPENAI_MODEL=os.environ.get('OPENAI_MODEL', 'gpt-4.1-mini'), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', MAX_CONTENT_LENGTH=64*1024, RATELIMIT_STORAGE_URI=os.environ.get('RATELIMIT_STORAGE_URI', 'memory://'), PUBLIC_DEMO_ONLY=os.environ.get('PUBLIC_DEMO_ONLY', '').lower() in ('1','true','yes') or os.environ.get('RENDER', '').lower() == 'true', DEMO_TTL_SECONDS=1800, DEMO_MAX_SESSIONS=100, DEMO_MAX_TICKETS=30)
 if config: app.config.update(config)
 if app.config['PUBLIC_DEMO_ONLY']:
  if not app.config.get('SECRET_KEY') or (not os.environ.get('SECRET_KEY') and not (config or {}).get('SECRET_KEY')): raise RuntimeError('PUBLIC_DEMO_ONLY requires a persistent SECRET_KEY')
  app.config.update(DEBUG=False, SESSION_COOKIE_SECURE=True, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', PERMANENT_SESSION_LIFETIME=timedelta(seconds=app.config['DEMO_TTL_SECONDS']), OPENAI_API_KEY='')
 # Only trust the HTTPS scheme from Render's ingress; never trust forwarded client IP/host here.
 if os.environ.get('RENDER', '').lower() == 'true' or app.config.get('TRUST_RENDER_PROXY', False):
  app.wsgi_app = ProxyFix(app.wsgi_app, x_for=0, x_proto=1, x_host=0, x_port=0, x_prefix=0)
 app.config.setdefault('DEMO_DATABASE_DIR', str(BASE / 'instance' / 'demo'))
 csrf = CSRFProtect(app)
 limiter = Limiter(key_func=get_remote_address, app=app, default_limits=['120 per minute'] if app.config['PUBLIC_DEMO_ONLY'] else [], default_limits_exempt_when=lambda: request.endpoint in ('health', 'static'))
 app.extensions['relay_limiter'] = limiter
 @app.after_request
 def prevent_sensitive_caching(response):
  if request.endpoint != 'static':
   response.headers['Cache-Control'] = 'no-store, private, max-age=0'
   response.headers['Pragma'] = 'no-cache'
   response.vary.add('Cookie')
  return response
 @app.errorhandler(CSRFError)
 def handle_csrf_error(error):
  message = ('Your session or form expired. Reload the page and try again.' if session.get('lang') != 'de' else 'Ihre Sitzung oder das Formular ist abgelaufen. Bitte die Seite neu laden und erneut versuchen.')
  if request.endpoint == 'ai_analyze' or request.is_json or request.accept_mimetypes.best == 'application/json':
   return {'error': message, 'code': 'csrf_error'}, 400
  return render_template('csrf_error.html', csrf_message=message), 400
 def demo_path(token):
  if not isinstance(token, str) or not re.fullmatch(r'[0-9a-f]{48}', token): abort(403)
  return Path(app.config['DEMO_DATABASE_DIR']) / (token + '.db')
 @contextmanager
 def demo_lock():
  directory=Path(app.config['DEMO_DATABASE_DIR'])
  directory.mkdir(parents=True, exist_ok=True, mode=0o700)
  with open(directory / '.lock', 'a') as lock:
   fcntl.flock(lock, fcntl.LOCK_EX)
   try: yield directory
   finally: fcntl.flock(lock, fcntl.LOCK_UN)
 def cleanup_demos(directory):
  now=time.time()
  for old in directory.glob('*.db'):
   try:
    if re.fullmatch(r'[0-9a-f]{48}\.db', old.name) and old.stat().st_mtime < now-app.config['DEMO_TTL_SECONDS']:
     old.unlink(missing_ok=True)
   except FileNotFoundError: pass
 def db():
  if 'db' not in g:
   if has_request_context() and session.get('demo_id'):
    path = demo_path(session['demo_id'])
    with demo_lock() as directory:
     cleanup_demos(directory)
     if not path.is_file(): abort(410, description=tr('Demo workspace expired. Please start a new demo.'))
     os.utime(path, None)
    g.db = sqlite3.connect(path.resolve().as_uri() + '?mode=rw', uri=True)
   else:
    if has_request_context() and app.config['PUBLIC_DEMO_ONLY']: abort(403)
    g.db = sqlite3.connect(app.config['DATABASE'])
   if has_request_context() and session.get('demo_id'): g.db.execute('PRAGMA max_page_count=256')
   g.db.row_factory = sqlite3.Row
  return g.db
 @app.teardown_appcontext
 def close_db(error):
  if 'db' in g: g.db.close()
 if not app.config['PUBLIC_DEMO_ONLY']:
  with app.app_context():
   db().execute('CREATE TABLE IF NOT EXISTS tickets (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, requester TEXT NOT NULL, category TEXT NOT NULL, priority TEXT NOT NULL, status TEXT NOT NULL, description TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)'); db().commit()
   db().execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL)')
   columns = {row['name'] for row in db().execute('PRAGMA table_info(tickets)')}
   for column in ('ai_summary', 'ai_steps', 'ai_response'):
    if column not in columns: db().execute('ALTER TABLE tickets ADD COLUMN ' + column + " TEXT NOT NULL DEFAULT ''")
   db().commit()
 @app.before_request
 def require_login():
  if app.config['PUBLIC_DEMO_ONLY'] and session.get('user_id'):
   session.clear()
  # Invalidate previously issued sessions for the local demo login after password rotation.
  if session.get('user_id') and not session.get('demo_id'):
   with sqlite3.connect(app.config['DATABASE']) as auth_db:
    account=auth_db.execute('SELECT username, password_hash FROM users WHERE id=?', (session['user_id'],)).fetchone()
   if account and account[0] == 'demo':
    stamp=hashlib.sha256(account[1].encode()).hexdigest()
    if not hmac.compare_digest(session.get('auth_stamp', ''), stamp): session.clear()
  if request.endpoint not in ('login', 'start_demo', 'language', 'static', 'health') and not (session.get('user_id') or session.get('demo_id')):
   if request.endpoint == 'ai_analyze': return {'error': tr('Please sign in again.')}, 401
   return redirect(url_for('login'))
 @app.get('/health')
 def health():
  if app.config['PUBLIC_DEMO_ONLY']:
   with demo_lock() as directory: cleanup_demos(directory)
  return {'status': 'ok'}, 200
 @app.route('/login', methods=['GET', 'POST'])
 @limiter.limit('10 per minute', methods=['POST'])
 def login():
  if request.method == 'POST' and app.config['PUBLIC_DEMO_ONLY']: abort(403)
  if request.method == 'POST':
   username = request.form.get('username', '').strip()
   with sqlite3.connect(app.config['DATABASE']) as auth_db:
    auth_db.row_factory = sqlite3.Row
    user = auth_db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
   if user and check_password_hash(user['password_hash'], request.form.get('password','')):
    lang=session.get('lang', 'en'); session.clear(); session['lang']=lang; session['user_id']=user['id']; session['username']=user['username']; session['auth_stamp']=hashlib.sha256(user['password_hash'].encode()).hexdigest()
    return redirect(url_for('dashboard'))
   flash(tr('Invalid username or password.'), 'error')
  return render_template('login.html')
 @app.post('/demo')
 @limiter.limit('3 per minute')
 def start_demo():
  with demo_lock() as directory:
   cleanup_demos(directory)
   current = session.get('demo_id')
   if current and demo_path(current).is_file():
    os.utime(demo_path(current), None)
    return redirect(url_for('dashboard'))
   if sum(1 for path in directory.glob('*.db') if re.fullmatch(r'[0-9a-f]{48}\.db', path.name)) >= app.config['DEMO_MAX_SESSIONS']:
    abort(503, description='Demo capacity reached. Please try again later.')
   token=secrets.token_hex(24); path=demo_path(token)
   fd=os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600); os.close(fd)
   try:
    with sqlite3.connect(path) as demo_db:
     demo_db.execute('PRAGMA max_page_count=256')
     demo_db.execute("CREATE TABLE tickets (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, requester TEXT NOT NULL, category TEXT NOT NULL, priority TEXT NOT NULL, status TEXT NOT NULL, description TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, ai_summary TEXT NOT NULL DEFAULT '', ai_steps TEXT NOT NULL DEFAULT '', ai_response TEXT NOT NULL DEFAULT '')")
     now=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
     demo_db.executemany('INSERT INTO tickets (title,requester,category,priority,status,description,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)', [row+(now,now) for row in DEMO])
   except Exception:
    path.unlink(missing_ok=True)
    raise
  lang=session.get('lang','en')
  # Keep the anonymous CSRF secret across demo transitions so other tabs remain valid.
  # Authenticated users get a fresh session when moving to the public demo.
  csrf_value = session.get('csrf_token') if not session.get('user_id') else None
  session.clear(); session['lang']=lang
  if csrf_value: session['csrf_token']=csrf_value
  session['demo_id']=token; session.permanent=True
  return redirect(url_for('dashboard'))
 @app.post('/logout')
 def logout():
  token=session.get('demo_id')
  if token: demo_path(token).unlink(missing_ok=True)
  lang=session.get('lang','en')
  csrf_value=session.get('csrf_token') if token and not session.get('user_id') else None
  session.clear(); session['lang']=lang
  if csrf_value: session['csrf_token']=csrf_value
  return redirect(url_for('login'))
 @app.cli.command('create-user')
 @click.option('--username', prompt=True)
 @click.password_option(confirmation_prompt=True)
 def create_user(username, password):
  username=username.strip()
  if not username or len(username)>100 or len(password)<12:
   raise click.ClickException('Username must be 1–100 characters and password at least 12 characters.')
  try:
   db().execute('INSERT INTO users (username, password_hash) VALUES (?, ?)', (username, generate_password_hash(password)))
   db().commit()
  except sqlite3.IntegrityError: raise click.ClickException('Username already exists.')
  click.echo('User created.')

 @app.cli.command('reset-password')
 @click.option('--username', prompt=True)
 @click.password_option(confirmation_prompt=True)
 def reset_password(username, password):
  if len(password)<12: raise click.ClickException('Password must be at least 12 characters.')
  result=db().execute('UPDATE users SET password_hash=? WHERE username=?', (generate_password_hash(password), username.strip()))
  if result.rowcount != 1: raise click.ClickException('User not found.')
  db().commit(); click.echo('Password updated.')

 @app.context_processor
 def globals_():
  lang = session.get('lang', 'en')
  return dict(public_demo_only=app.config['PUBLIC_DEMO_ONLY'], lang=lang, t=lambda s: DE.get(s,s) if lang=='de' else s, categories=CATEGORIES, priorities=PRIORITIES, statuses=STATUSES)
 @app.get('/language/<lang>')
 def language(lang):
  if lang not in ('en','de'): abort(404)
  session['lang'] = lang
  return redirect(url_for('dashboard' if session.get('user_id') or session.get('demo_id') else 'login'))
 def tr(s): return DE.get(s,s) if session.get('lang')=='de' else s
 @app.get('/')
 def dashboard():
  counts = {row['status']: row['n'] for row in db().execute('SELECT status, COUNT(*) n FROM tickets GROUP BY status')}
  recent = db().execute('SELECT * FROM tickets ORDER BY created_at DESC, id DESC LIMIT 5').fetchall()
  activity = db().execute('SELECT * FROM tickets ORDER BY updated_at DESC, id DESC LIMIT 5').fetchall()
  category_counts = {row['category']: row['n'] for row in db().execute('SELECT category, COUNT(*) n FROM tickets GROUP BY category')}
  return render_template('dashboard.html', counts=counts, total=sum(counts.values()), tickets=recent, activity=activity, category_counts=category_counts)
 @app.get('/tickets')
 def tickets():
  q = request.args.get('q','').strip(); status=request.args.get('status',''); priority=request.args.get('priority',''); category=request.args.get('category','')
  clauses=[]; values=[]
  if q:
   clauses.append('(title LIKE ? OR requester LIKE ? OR description LIKE ?)')
   values += ['%'+q+'%']*3
  for field, value, allowed in [('status',status,STATUSES),('priority',priority,PRIORITIES),('category',category,CATEGORIES)]:
   if value in allowed: clauses.append(field+' = ?'); values.append(value)
  sql='SELECT * FROM tickets'+(' WHERE '+' AND '.join(clauses) if clauses else '')+' ORDER BY created_at DESC, id DESC'
  return render_template('tickets.html', tickets=db().execute(sql,values).fetchall(), q=q, selected_status=status, selected_priority=priority, selected_category=category)
 def get_ticket(id):
  ticket=db().execute('SELECT * FROM tickets WHERE id=?',(id,)).fetchone()
  if ticket is None: abort(404)
  return ticket
 @app.route('/tickets/new',methods=['GET','POST'])
 @app.route('/tickets/<int:id>/edit',methods=['GET','POST'])
 def ticket_form(id=None):
  ticket=get_ticket(id) if id else None
  data=dict(ticket) if ticket else {'title':'','requester':'','category':'Hardware','priority':'Medium','status':'Open','description':''}
  if request.method=='POST':
   data={key:request.form.get(key,'').strip() for key in ('title','requester','category','priority','status','description')}
   if not all(data.values()) or data['category'] not in CATEGORIES or data['priority'] not in PRIORITIES or data['status'] not in STATUSES or len(data['title'])>150 or len(data['requester'])>100 or len(data['description'])>5000:
    flash(tr('Please complete all fields and choose valid options.'),'error')
   else:
    if not id and session.get('demo_id') and db().execute('SELECT COUNT(*) FROM tickets').fetchone()[0] >= app.config['DEMO_MAX_TICKETS']:
     abort(429, description='Demo ticket limit reached.')
    now=datetime.now().strftime('%Y-%m-%d %H:%M:%S'); vals=[data[k] for k in ('title','requester','category','priority','status','description')]
    if id: db().execute('UPDATE tickets SET title=?, requester=?, category=?, priority=?, status=?, description=?, updated_at=? WHERE id=?',vals+[now,id])
    else: db().execute('INSERT INTO tickets (title,requester,category,priority,status,description,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)',vals+[now,now])
    db().commit(); flash(tr('Ticket updated successfully.' if id else 'Ticket created successfully.'),'success'); return redirect(url_for('tickets'))
  return render_template('form.html', ticket=data, editing=bool(id))
 @app.get('/tickets/<int:id>')
 def detail(id):
  ticket=get_ticket(id); guide=(GUIDES_DE if session.get('lang')=='de' else GUIDES).get(ticket['category'],GUIDES['Other'])
  return render_template('detail.html', ticket=ticket, guide=guide)
 @app.post('/tickets/<int:id>/ai/analyze')
 @limiter.limit('5 per minute')
 def ai_analyze(id):
  ticket=get_ticket(id)
  if app.config['PUBLIC_DEMO_ONLY'] and not session.get('demo_id'): abort(403)
  if session.get('demo_id'):
   german=session.get('lang')=='de'
   guide=(GUIDES_DE if german else GUIDES).get(ticket['category'], GUIDES['Other'])
   return {'suggestion': {'category': ticket['category'], 'priority': ticket['priority'],
      'summary': ('Simulierte Zusammenfassung: ' if german else 'Simulated summary: ') + ticket['title'],
      'steps': list(guide),
      'customer_response': ('Vielen Dank für Ihre Anfrage. Wir prüfen das Problem und melden uns mit den nächsten Schritten.' if german else 'Thank you for reporting this issue. We will investigate and follow up with the next steps.')}, 'simulated': True}
  if not app.config['OPENAI_API_KEY'] or not app.config['OPENAI_MODEL']:
   return {'error': tr('AI is not configured. The local guide remains available.')}, 503
  try:
   result=analyze_ticket(ticket['title'], ticket['description'], session.get('lang','en'), app.config['OPENAI_API_KEY'], app.config['OPENAI_MODEL'])
   return {'suggestion': result}
  except Exception:
   app.logger.warning('AI assistance request failed; local guide remains available.')
   return {'error': tr('AI assistance is unavailable. Please try again; the local guide remains available.')}, 502
 @app.post('/tickets/<int:id>/ai/apply')
 def ai_apply(id):
  get_ticket(id)
  category=request.form.get('category',''); priority=request.form.get('priority','')
  summary=request.form.get('summary','').strip(); steps=request.form.get('steps','').strip(); response=request.form.get('customer_response','').strip()
  if category not in CATEGORIES or priority not in PRIORITIES or not all((summary,steps,response)) or any(len(v)>5000 for v in (summary,steps,response)):
   flash(tr('Please complete all fields and choose valid options.'), 'error')
   return redirect(url_for('detail', id=id))
  now=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
  db().execute('UPDATE tickets SET category=?, priority=?, ai_summary=?, ai_steps=?, ai_response=?, updated_at=? WHERE id=?', (category,priority,summary,steps,response,now,id))
  db().commit(); flash(tr('Reviewed suggestions saved.'), 'success')
  return redirect(url_for('detail', id=id))
 @app.post('/tickets/<int:id>/delete')
 def delete(id):
  get_ticket(id); db().execute('DELETE FROM tickets WHERE id=?',(id,)); db().commit(); flash(tr('Ticket deleted.'),'success'); return redirect(url_for('tickets'))
 @app.cli.command('seed')
 def seed():
  if db().execute('SELECT COUNT(*) FROM tickets').fetchone()[0]:
   print('Database already contains tickets; no demo data added.'); return
  now=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
  db().executemany('INSERT INTO tickets (title,requester,category,priority,status,description,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)',[row+(now,now) for row in DEMO]); db().commit(); print('Added 15 demo tickets.')
 return app

app = create_app()
if __name__ == '__main__': app.run(host='0.0.0.0' if app.config['PUBLIC_DEMO_ONLY'] else '127.0.0.1', port=int(os.environ.get('PORT', '5000')), debug=False if app.config['PUBLIC_DEMO_ONLY'] else os.environ.get('FLASK_DEBUG') == '1')
