import os
import click
from dotenv import load_dotenv
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.security import generate_password_hash, check_password_hash
from ai_service import analyze_ticket
import sqlite3
from datetime import datetime
from pathlib import Path
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")
CATEGORIES = ['Hardware', 'Software', 'Network', 'Access', 'Email', 'Other']
PRIORITIES = ['Low', 'Medium', 'High', 'Critical']
STATUSES = ['Open', 'In Progress', 'Resolved']
DE = {'Dashboard':'Übersicht','Tickets':'Tickets','New ticket':'Neues Ticket','Search tickets':'Tickets suchen','All statuses':'Alle Status','All priorities':'Alle Prioritäten','All categories':'Alle Kategorien','Search':'Suchen','Reset':'Zurücksetzen','Total tickets':'Alle Tickets','Open':'Offen','In Progress':'In Bearbeitung','Resolved':'Gelöst','Ticket overview':'Ticketübersicht','Manage and track support requests':'Supportanfragen verwalten und nachverfolgen','Title':'Titel','Requester':'Anfragende Person','Category':'Kategorie','Priority':'Priorität','Status':'Status','Created':'Erstellt','Actions':'Aktionen','Edit':'Bearbeiten','Delete':'Löschen','No tickets found':'Keine Tickets gefunden','Try changing your search or filters.':'Suchbegriff oder Filter anpassen.','Description':'Beschreibung','Save ticket':'Ticket speichern','Cancel':'Abbrechen','Edit ticket':'Ticket bearbeiten','Create ticket':'Ticket erstellen','Ticket details':'Ticketdetails','Back to tickets':'Zurück zu Tickets','Troubleshooting guide':'Anleitung zur Fehlerbehebung','Suggested first steps based on category. Verify each step before making changes.':'Erste Schritte anhand der Kategorie. Jeden Schritt vor Änderungen prüfen.','Delete this ticket?':'Dieses Ticket löschen?','Low':'Niedrig','Medium':'Mittel','High':'Hoch','Critical':'Kritisch','Network':'Netzwerk','Access':'Zugriff','Email':'E-Mail','Other':'Sonstiges','Support workspace':'Support-Arbeitsbereich','Service desk':'Service Desk','All systems, one clear view.':'Alle Anfragen im Blick.','Track requests from first report to resolution.':'Anfragen von der Meldung bis zur Lösung verfolgen.','Recent tickets':'Neueste Tickets','View all tickets':'Alle Tickets anzeigen','Needs attention':'Handlungsbedarf','Active work':'In Bearbeitung','Completed':'Abgeschlossen','Overview':'Übersicht','Updated':'Aktualisiert','Required fields are marked with *':'Pflichtfelder sind mit * markiert','Ticket created successfully.':'Ticket wurde erstellt.','Ticket updated successfully.':'Ticket wurde aktualisiert.','Ticket deleted.':'Ticket wurde gelöscht.','Please complete all fields and choose valid options.':'Bitte alle Felder ausfüllen und gültige Optionen wählen.','Results':'Ergebnisse','Clear filters':'Filter löschen'}
DE.update({'Sign in':'Anmelden','Sign out':'Abmelden','Username':'Benutzername','Password':'Passwort','Invalid username or password.':'Ungültiger Benutzername oder ungültiges Passwort.','Please sign in again.':'Bitte erneut anmelden.','AI Support Assistant':'KI-Supportassistent','Analyze ticket':'Ticket analysieren','Analyzing…':'Analyse läuft…','Review and edit suggestions before applying them.':'Vorschläge vor dem Übernehmen prüfen und bearbeiten.','Fictional data only. The title and description are sent to OpenAI.':'Nur fiktive Daten verwenden. Titel und Beschreibung werden an OpenAI gesendet.','Summary':'Zusammenfassung','Troubleshooting steps':'Schritte zur Fehlerbehebung','Customer response':'Kundenantwort','Apply reviewed suggestions':'Geprüfte Vorschläge übernehmen','Reviewed suggestions saved.':'Geprüfte Vorschläge wurden gespeichert.','Saved assistance':'Gespeicherte Unterstützung','AI is not configured. The local guide remains available.':'KI ist nicht konfiguriert. Die lokale Anleitung bleibt verfügbar.','AI assistance is unavailable. Please try again; the local guide remains available.':'KI-Unterstützung ist nicht verfügbar. Bitte erneut versuchen; die lokale Anleitung bleibt verfügbar.','Too many requests. Please wait and try again.':'Zu viele Anfragen. Bitte warten und erneut versuchen.'})
DE.update({'Workspace':'Arbeitsbereich','Service overview':'Serviceübersicht','A clear view of your support queue.':'Alle Supportanfragen im Blick.','Ticket distribution':'Ticketverteilung','By status':'Nach Status','By category':'Nach Kategorie','Recent activity':'Letzte Aktivitäten','Latest updated tickets':'Zuletzt aktualisierte Tickets','Last updated':'Zuletzt aktualisiert','All tickets':'Alle Tickets','No activity yet':'Noch keine Aktivitäten','Theme':'Darstellung','Collapse sidebar':'Seitenleiste einklappen','Expand sidebar':'Seitenleiste ausklappen','AI Copilot':'KI-Copilot','Your support sidekick':'Ihre Unterstützung im Support','Review before applying':'Vor dem Übernehmen prüfen','Add step':'Schritt hinzufügen','Remove step':'Schritt entfernen','Mark step complete':'Schritt als erledigt markieren','Edit step':'Schritt bearbeiten','Suggested category':'Empfohlene Kategorie','Suggested priority':'Empfohlene Priorität','Ticket information':'Ticketinformationen','Local guide':'Lokale Anleitung','AI-generated suggestions can be inaccurate. Review before applying.':'KI-Vorschläge können ungenau sein. Vor dem Übernehmen prüfen.','No ticket data yet':'Noch keine Ticketdaten','Toggle navigation':'Navigation umschalten','Analysis in progress':'Analyse läuft','Status distribution':'Statusverteilung','Category distribution':'Kategorieverteilung'})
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
 app.config.update(OPENAI_API_KEY=os.environ.get('OPENAI_API_KEY', ''), OPENAI_MODEL=os.environ.get('OPENAI_MODEL', 'gpt-4.1-mini'), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', MAX_CONTENT_LENGTH=64*1024, RATELIMIT_STORAGE_URI=os.environ.get('RATELIMIT_STORAGE_URI', 'memory://'))
 if config: app.config.update(config)
 csrf = CSRFProtect(app)
 limiter = Limiter(key_func=get_remote_address, app=app, default_limits=[])
 app.extensions['relay_limiter'] = limiter
 def db():
  if 'db' not in g:
   g.db = sqlite3.connect(app.config['DATABASE']); g.db.row_factory = sqlite3.Row
  return g.db
 @app.teardown_appcontext
 def close_db(error):
  if 'db' in g: g.db.close()
 with app.app_context():
  db().execute('CREATE TABLE IF NOT EXISTS tickets (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, requester TEXT NOT NULL, category TEXT NOT NULL, priority TEXT NOT NULL, status TEXT NOT NULL, description TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)'); db().commit()
  db().execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL)')
  columns = {row['name'] for row in db().execute('PRAGMA table_info(tickets)')}
  for column in ('ai_summary', 'ai_steps', 'ai_response'):
   if column not in columns: db().execute('ALTER TABLE tickets ADD COLUMN ' + column + " TEXT NOT NULL DEFAULT ''")
  db().commit()
 @app.before_request
 def require_login():
  if request.endpoint not in ('login', 'language', 'static') and not session.get('user_id'):
   if request.endpoint == 'ai_analyze': return {'error': tr('Please sign in again.')}, 401
   return redirect(url_for('login'))
 @app.route('/login', methods=['GET', 'POST'])
 @limiter.limit('10 per minute', methods=['POST'])
 def login():
  if request.method == 'POST':
   username = request.form.get('username', '').strip()
   user = db().execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
   if user and check_password_hash(user['password_hash'], request.form.get('password','')):
    lang=session.get('lang', 'en'); session.clear(); session['lang']=lang; session['user_id']=user['id']; session['username']=user['username']
    return redirect(url_for('dashboard'))
   flash(tr('Invalid username or password.'), 'error')
  return render_template('login.html')
 @app.post('/logout')
 def logout():
  lang=session.get('lang','en'); session.clear(); session['lang']=lang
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

 @app.context_processor
 def globals_():
  lang = session.get('lang', 'en')
  return dict(lang=lang, t=lambda s: DE.get(s,s) if lang=='de' else s, categories=CATEGORIES, priorities=PRIORITIES, statuses=STATUSES)
 @app.get('/language/<lang>')
 def language(lang):
  if lang not in ('en','de'): abort(404)
  session['lang'] = lang
  return redirect(url_for('dashboard' if session.get('user_id') else 'login'))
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
if __name__ == '__main__': app.run(debug=os.environ.get('FLASK_DEBUG') == '1')
