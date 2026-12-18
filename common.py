"""Small shared HTTP, HTML and SQLite utilities. No third-party packages."""
import argparse
from contextlib import contextmanager
from datetime import date
import html
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import secrets
import sqlite3
from urllib.parse import parse_qs, urlencode, urlparse
from threading import Timer
import webbrowser

class ValidationError(Exception): pass

def e(value): return html.escape(str(value if value is not None else ''),quote=True)
def today(): return date.today().isoformat()
def required(data, key, label, maximum=160):
    value=str(data.get(key,'')).strip()
    if not value: raise ValidationError(f'{label} is required.')
    if len(value)>maximum: raise ValidationError(f'{label} must be at most {maximum} characters.')
    return value
def integer(data,key,label,minimum=1,maximum=10**9):
    try: value=int(data.get(key,''))
    except (TypeError,ValueError): raise ValidationError(f'{label} must be a whole number.')
    if not minimum<=value<=maximum: raise ValidationError(f'{label} must be between {minimum} and {maximum}.')
    return value
def iso_date(value,label='Date',optional=True):
    value=str(value or '').strip()
    if not value and optional:return ''
    try: parsed=date.fromisoformat(value)
    except ValueError: raise ValidationError(f'{label} must be a valid date.')
    return parsed.isoformat()

@contextmanager
def database(path):
    db=sqlite3.connect(path,timeout=10)
    db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON')
    try:
        yield db;db.commit()
    except BaseException:
        db.rollback();raise
    finally:db.close()

def page(brand,subtitle,nav,active,title,description,body,message='',error='',extra=''):
    links=''.join(f'<a class="nav-link {"active" if path==active else ""}" href="{e(path)}">{e(label)}</a>' for path,label in nav)
    flash=f'<div class="message {"error" if error else "success"}" role="{"alert" if error else "status"}">{e(error or message)}</div>' if error or message else ''
    return f'''<!doctype html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)} | {e(brand)}</title><link rel="stylesheet" href="/static/style.css"><script src="/static/app.js" defer></script></head>
<body><header class="top"><div class="top-inner"><a class="brand" href="/"><span class="brand-logo">{e(brand[:1])}</span><span>{e(brand)}<small>{e(subtitle)}</small></span></a><nav aria-label="Main navigation">{links}</nav>{extra}</div></header><main class="container"><div class="page-head"><h1>{e(title)}</h1><p>{e(description)}</p></div>{flash}{body}</main><footer><div class="container footer-inner">{e(brand)} <span>Academic project · Local workspace</span></div></footer></body></html>'''

def field(label,name,kind='text',value='',placeholder='',required_=True,extra=''):
    return f'<label>{e(label)}<input name="{e(name)}" type="{e(kind)}" value="{e(value)}" placeholder="{e(placeholder)}" {"required" if required_ else ""} {extra}></label>'
def dropdown(label,name,options,current=''):
    return f'<label>{e(label)}<select name="{e(name)}">'+''.join(f'<option value="{e(k)}" {"selected" if str(k)==str(current) else ""}>{e(v)}</option>' for k,v in options)+'</select></label>'
def textarea(label,name,value='',required_=False,maxlen=500):
    return f'<label>{e(label)}<textarea name="{e(name)}" maxlength="{int(maxlen)}" {"required" if required_ else ""} rows="3">{e(value)}</textarea></label>'
def form(action,body,button='Save',class_='form-grid'):
    return f'<form method="post" action="{e(action)}" class="{e(class_)}">{body}<div class="form-actions"><button class="btn" type="submit">{e(button)}</button></div></form>'
def inline_action(action,id_,label,confirm='',class_='secondary'):
    return f'<form method="post" action="{e(action)}" class="inline"><input type="hidden" name="id" value="{int(id_)}"><button class="btn small {e(class_)}" type="submit" {"data-confirm="+chr(34)+e(confirm)+chr(34) if confirm else ""}>{e(label)}</button></form>'
def card(title,body,description=''):
    return f'<section class="card"><div class="card-head"><h2>{e(title)}</h2>{f"<p>{e(description)}</p>" if description else ""}</div>{body}</section>'
def table(headers,rows,empty='No records yet.'):
    if not rows: return f'<p class="empty">{e(empty)}</p>'
    return '<div class="table-wrap"><table><thead><tr>'+''.join(f'<th scope="col">{e(x)}</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{cell}</td>' for cell in row)+'</tr>' for row in rows)+'</tbody></table></div>'
def stat(label,value,hint=''):
    return f'<div class="card stat"><div class="stat-label">{e(label)}</div><strong>{e(value)}</strong><small>{e(hint)}</small></div>'
def badge(text_,kind='neutral'):return f'<span class="badge {e(kind)}">{e(text_)}</span>'
def msg_url(path,message='',error=''):
    q={k:v for k,v in [('message',message),('error',error)] if v}
    return path+('?' + urlencode(q) if q else '')
def query(form):return {k:v[-1] for k,v in parse_qs(form,keep_blank_values=True,max_num_fields=100).items()}

class Request:
    def __init__(self,handler,method):
        self.handler=handler;self.method=method;self.parsed=urlparse(handler.path)
        self.path=self.parsed.path;self.query=query(self.parsed.query);self.data={}
        self.db_path=handler.server.db_path
        try:
            cookies=SimpleCookie(handler.headers.get('Cookie',''))
            # Each localhost app has its own cookie; cookie scope ignores ports.
            # Adopt a valid legacy token so the existing store cart is retained.
            existing=cookies.get(handler.server.session_cookie) or cookies.get('portfolio_session')
            token=existing.value if existing else ''
        except Exception: token=''
        self.session=token if re.fullmatch(r'[a-zA-Z0-9_-]{20,60}',token) else secrets.token_urlsafe(24)
        if method=='POST':
            if 'application/x-www-form-urlencoded' not in handler.headers.get('Content-Type',''):raise ValidationError('Invalid form submission.')
            try: n=int(handler.headers.get('Content-Length','0'))
            except ValueError: raise ValidationError('Invalid request length.')
            if not 0<=n<=65536:raise ValidationError('Form was too large.')
            try:self.data=query(handler.rfile.read(n).decode('utf-8'))
            except (UnicodeDecodeError,ValueError):raise ValidationError('Invalid form encoding or too many fields.')
    def respond(self,content,status=200,ctype='text/html; charset=utf-8',headers=None):
        self.handler.respond(content,status,ctype,headers,self.session)
    def redirect(self,path,message='',error=''):
        self.respond('',303,headers={'Location':msg_url(path,message,error)})
    def render(self,content,status=200): self.respond(content,status)

class Handler(BaseHTTPRequestHandler):
    def respond(self,content,status=200,ctype='text/html; charset=utf-8',headers=None,session=None):
        if isinstance(content,str):content=content.encode('utf-8')
        self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(content)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
        # Preserve the real Origin on same-origin browser form POSTs.
        # no-referrer makes navigation-mode POSTs send Origin: null.
        self.send_header('Referrer-Policy','same-origin')
        if session:self.send_header('Set-Cookie',self.server.session_cookie+'='+session+'; Path=/; SameSite=Strict; HttpOnly; Max-Age=86400')
        for k,v in (headers or {}).items(): self.send_header(k,v)
        self.end_headers();self.wfile.write(content)
    def show_error(self,title,description,status):
        content=page('Local workspace','Application message',[],None,title,description,'<div class="card"><p>Return to the application and try again. If the page was open before an update, refresh it first.</p><a class="btn" href="/">Back to the application</a></div>')
        self.respond(content,status)
    def do_GET(self):self.dispatch('GET')
    def do_POST(self):self.dispatch('POST')
    def dispatch(self,method):
        try:
            origin=self.headers.get('Origin');host=self.headers.get('Host','')
            fetch_site=self.headers.get('Sec-Fetch-Site')
            # Keep origin checks: do not accept null or another origin. Reject
            # browser requests originating on another site or localhost port.
            if method=='POST' and ((origin and origin not in ('http://'+host,'https://'+host)) or fetch_site in ('cross-site','same-site')):
                self.show_error('Form submission blocked','This request did not originate from the current application. Reopen the local application and refresh before retrying.',403);return
            path=urlparse(self.path).path
            if method=='GET' and path in ('/static/style.css','/static/app.js'):
                file=self.server.root/path[1:]
                self.respond(file.read_bytes(),ctype=('text/css' if file.suffix=='.css' else 'application/javascript')+'; charset=utf-8');return
            if method=='GET' and path=='/health':
                self.respond('{"status":"ok"}',ctype='application/json');return
            req=Request(self,method);self.server.route(req)
        except ValidationError as err:
            self.show_error('Invalid request',str(err),400)
        except ValueError:self.show_error('Invalid request','The request could not be read.',400)
        except (BrokenPipeError,ConnectionResetError): pass
        except Exception as err:
            self.log_error('Request failed: %s',type(err).__name__)
            self.show_error('Something went wrong','The application could not complete that operation.',500)

def create_server(root,route,initialize,port,db_path):
    root=Path(root);db_path=Path(db_path);db_path.parent.mkdir(parents=True,exist_ok=True)
    initialize(db_path)
    s=ThreadingHTTPServer(('127.0.0.1',port),Handler);s.root=root;s.route=route;s.db_path=db_path;s.session_cookie='portfolio_session_'+str(s.server_port);return s

def run(root,route,initialize,port,db_name,title):
    parser=argparse.ArgumentParser(description=title)
    parser.add_argument('--port',type=int,default=port);parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--db',default=str(Path(root)/'data'/db_name))
    args=parser.parse_args()
    try: server=create_server(root,route,initialize,args.port,args.db)
    except OSError as exc: raise SystemExit(f'Unable to start server: {exc}. Try --port {port+10}.')
    url=f'http://127.0.0.1:{server.server_port}';print(f'{title} running at {url}\nPress Ctrl+C to stop.',flush=True)
    if not args.no_browser: Timer(.6,lambda:webbrowser.open(url)).start()
    try: server.serve_forever()
    except KeyboardInterrupt:print('\nServer stopped.')
    finally:server.server_close()
