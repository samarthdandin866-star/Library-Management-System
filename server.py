"""Library Management System: book and member CRUD, issue/return and inventory."""
from pathlib import Path
from datetime import date, timedelta
import re
import sqlite3
from common import *
ROOT=Path(__file__).resolve().parent
NAME='ShelfTrack'
NAV=[('/','Overview'),('/books','Books'),('/members','Members'),('/loans','Issue & return')]

def initialize(path):
    with database(path) as db:
        db.executescript("""CREATE TABLE IF NOT EXISTS books(id INTEGER PRIMARY KEY, title TEXT NOT NULL, author TEXT NOT NULL, isbn TEXT NOT NULL UNIQUE, copies INTEGER NOT NULL CHECK(copies>=1));
        CREATE TABLE IF NOT EXISTS members(id INTEGER PRIMARY KEY,name TEXT NOT NULL,email TEXT NOT NULL UNIQUE,joined TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS loans(id INTEGER PRIMARY KEY,book_id INTEGER NOT NULL REFERENCES books(id),member_id INTEGER NOT NULL REFERENCES members(id),issued TEXT NOT NULL,due TEXT NOT NULL,returned TEXT);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
        CREATE INDEX IF NOT EXISTS idx_loans_book ON loans(book_id,returned);""")
        if not db.execute("SELECT 1 FROM settings WHERE key='seeded'").fetchone():
            db.executemany('INSERT INTO books(title,author,isbn,copies) VALUES(?,?,?,?)',[
              ('Python Crash Course','Eric Matthes','9781593279288',3),
              ('Clean Code','Robert C. Martin','9780132350884',2),
              ('The Pragmatic Programmer','David Thomas, Andrew Hunt','9780135957059',2),
              ('Database System Concepts','Silberschatz, Korth, Sudarshan','9780078022159',4),
              ('Introduction to Algorithms','Cormen et al.','9780262046305',2)])
            db.executemany('INSERT INTO members(name,email,joined) VALUES(?,?,?)',[('Aarav Kulkarni','aarav@example.com',today()),('Riya Shah','riya@example.com',today()),('Neha Rao','neha@example.com',today())])
            db.execute('INSERT INTO loans(book_id,member_id,issued,due) VALUES(1,1,?,?)',(today(),(date.today()+timedelta(days=14)).isoformat()))
            db.execute("INSERT INTO settings VALUES('seeded','yes')")

def book_values(data):
    title=required(data,'title','Book title',150); author=required(data,'author','Author',100)
    isbn=required(data,'isbn','ISBN or catalogue code',40);copies=integer(data,'copies','Copies',1,1000)
    return title,author,isbn,copies

def member_values(data):
    name=required(data,'name','Member name',100);email=required(data,'email','Email',150).lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):raise ValidationError('Enter a valid email.')
    return name,email

def issue(db,book_id,member_id,due):
    db.execute('BEGIN IMMEDIATE')
    book=db.execute('SELECT * FROM books WHERE id=?',(book_id,)).fetchone()
    if not book or not db.execute('SELECT 1 FROM members WHERE id=?',(member_id,)).fetchone():raise ValidationError('Choose an existing book and member.')
    if due<today():raise ValidationError('Due date cannot be in the past.')
    if db.execute('SELECT 1 FROM loans WHERE book_id=? AND member_id=? AND returned IS NULL',(book_id,member_id)).fetchone():raise ValidationError('This member already has an active loan for this book.')
    active=db.execute('SELECT count(*) FROM loans WHERE book_id=? AND returned IS NULL',(book_id,)).fetchone()[0]
    if active>=book['copies']:raise ValidationError('No copies are available.')
    return db.execute('INSERT INTO loans(book_id,member_id,issued,due) VALUES(?,?,?,?)',(book_id,member_id,today(),due)).lastrowid

def return_loan(db,id_):
    if not db.execute('UPDATE loans SET returned=? WHERE id=? AND returned IS NULL',(today(),id_)).rowcount:raise ValidationError('Loan is missing or already returned.')

def book_rows(db,q=''):
    needle='%'+q+'%'
    return db.execute("""SELECT books.*, copies-(SELECT count(*) FROM loans WHERE book_id=books.id AND returned IS NULL) AS available FROM books WHERE title LIKE ? OR author LIKE ? OR isbn LIKE ? ORDER BY title""",(needle,needle,needle)).fetchall()

def loan_rows(db,status='all',limit=200):
    where={'all':'1=1','active':'l.returned IS NULL','overdue':"l.returned IS NULL AND l.due < date('now','localtime')",'returned':'l.returned IS NOT NULL'}.get(status,'1=1')
    return db.execute(f"""SELECT l.*,b.title,m.name AS member FROM loans l JOIN books b ON b.id=l.book_id JOIN members m ON m.id=l.member_id WHERE {where} ORDER BY CASE WHEN l.returned IS NULL THEN 0 ELSE 1 END,l.due,l.id DESC LIMIT ?""",(limit,)).fetchall()

def loan_table(rows):
    data=[]
    for r in rows:
        status=badge('Returned','good') if r['returned'] else badge('Overdue','bad') if r['due']<today() else badge('On loan','warn')
        action='Returned '+e(r['returned']) if r['returned'] else inline_action('/loans/return',r['id'],'Return book','Confirm this book has been returned?')
        data.append((f"<strong>{e(r['title'])}</strong>",e(r['member']),e(r['issued']),e(r['due']),status,action))
    return table(['Book','Member','Issued','Due date','Status','Action'],data,'No loans match this view.')

def render(req,title,description,body):
    req.render(page(NAME,'Library management',NAV,req.path,title,description,body,req.query.get('message',''),req.query.get('error','')))

def books_page(req,db):
    q=req.query.get('q','')[:150];rows=book_rows(db,q)
    edit_id=req.query.get('edit','');edit=None
    if edit_id.isdigit():edit=db.execute('SELECT * FROM books WHERE id=?',(int(edit_id),)).fetchone()
    data=edit or {'title':'','author':'','isbn':'','copies':1}
    fields=(f'<input type="hidden" name="id" value="{edit["id"]}">' if edit else '')+field('Book title','title',value=data['title'],extra='maxlength="150"')+field('Author','author',value=data['author'],extra='maxlength="100"')+field('ISBN / catalogue code','isbn',value=data['isbn'],extra='maxlength="40"')+field('Total copies','copies','number',value=data['copies'],extra='min="1" max="1000"')
    bookform=card('Edit book' if edit else 'Add a book',form('/books/edit' if edit else '/books/add',fields,'Save changes' if edit else 'Add book')+('<a class="btn secondary small" href="/books">Cancel editing</a>' if edit else ''),'Catalogue information and available inventory.')
    data_table=[]
    for r in rows:
        availability=badge(f"{r['available']} of {r['copies']} available",'good' if r['available'] else 'bad')
        actions=f'<div class="actions"><a class="btn small secondary" href="/books?edit={r["id"]}">Edit</a>{inline_action("/books/delete",r["id"],"Delete","Delete this book from the catalogue?","danger")}</div>'
        data_table.append((f"<strong>{e(r['title'])}</strong><small>{e(r['author'])}</small>",e(r['isbn']),availability,actions))
    search=f'<form method="get" action="/books" class="search-form"><input name="q" value="{e(q)}" placeholder="Search title, author or ISBN"><button class="btn secondary" type="submit">Search</button><a class="btn secondary" href="/books">Clear</a></form>'
    render(req,'Book catalogue','Manage books and available copies.',f'<div class="section">{bookform}</div>'+card('All books',search+table(['Book / author','ISBN','Availability','Actions'],data_table,'No books found.')))

def members_page(req,db):
    edit_id=req.query.get('edit','');edit=db.execute('SELECT * FROM members WHERE id=?',(int(edit_id),)).fetchone() if edit_id.isdigit() else None
    fields=(f'<input type="hidden" name="id" value="{edit["id"]}">' if edit else '')+field('Full name','name',value=edit['name'] if edit else '',extra='maxlength="100"')+field('Email','email','email',edit['email'] if edit else '',extra='maxlength="150"')
    memberform=card('Edit member' if edit else 'Register a member',form('/members/edit' if edit else '/members/add',fields,'Save changes' if edit else 'Add member')+('<a class="btn secondary small" href="/members">Cancel editing</a>' if edit else ''))
    q=req.query.get('q','')[:100];needle='%'+q+'%'
    records=db.execute("""SELECT members.*,(SELECT count(*) FROM loans WHERE member_id=members.id AND returned IS NULL) active FROM members WHERE name LIKE ? OR email LIKE ? ORDER BY name""",(needle,needle)).fetchall()
    rows=[(f'<strong>{e(r["name"])}</strong><small>{e(r["email"])}</small>',e(r['joined']),badge(r['active'],'warn' if r['active'] else 'good'),f'<div class="actions"><a class="btn small secondary" href="/members?edit={r["id"]}">Edit</a>{inline_action("/members/delete",r["id"],"Delete","Remove this member?","danger")}</div>') for r in records]
    search=f'<form class="search-form"><input name="q" value="{e(q)}" placeholder="Search member name or email"><button class="btn secondary">Search</button><a class="btn secondary" href="/members">Clear</a></form>'
    render(req,'Library members','Register members and review their current borrowing activity.',f'<div class="section">{memberform}</div>'+card('Member records',search+table(['Member','Joined','Active loans','Actions'],rows)))

def loans_page(req,db):
    books=[(r['id'],f"{r['title']} ({r['available']} available)") for r in book_rows(db) if r['available']>0]
    members=[(r['id'],r['name']) for r in db.execute('SELECT id,name FROM members ORDER BY name')]
    fields=dropdown('Book','book_id',books)+dropdown('Member','member_id',members)+field('Due date','due','date',(date.today()+timedelta(days=14)).isoformat(),extra=f'min="{today()}"')
    issue_form=form('/loans/issue',fields,'Issue book') if books and members else '<p class="empty">Add a member and a book with available copies first.</p>'
    status=req.query.get('status','all')
    filter_links='<div class="quicklinks section">'+''.join(f'<a href="/loans?status={k}">{label}</a>' for k,label in [('all','All loans'),('active','Active'),('overdue','Overdue'),('returned','Returned')])+'</div>'
    render(req,'Issue & return','Issue available books, set due dates and record returns.',f'<div class="section">{card("Issue a book",issue_form)}</div>'+card('Loan records',filter_links+loan_table(loan_rows(db,status))))

def dashboard(req,db):
    nbooks,copies=db.execute('SELECT count(*),coalesce(sum(copies),0) FROM books').fetchone()
    members=db.execute('SELECT count(*) FROM members').fetchone()[0]
    active=db.execute('SELECT count(*) FROM loans WHERE returned IS NULL').fetchone()[0]
    overdue=db.execute('SELECT count(*) FROM loans WHERE returned IS NULL AND due<?',(today(),)).fetchone()[0]
    stats='<div class="grid4">'+stat('Book titles',nbooks,f'{copies} copies in library')+stat('Members',members,'Registered readers')+stat('Active loans',active,f'{copies-active} copies available')+stat('Overdue loans',overdue,'Awaiting return')+'</div>'
    hero='<div class="hero"><h2>Library circulation</h2><p>Manage book records, register readers, track borrowed copies and locate books by title, author or ISBN.</p><div class="actions"><a class="btn" href="/loans">Issue a book</a><a class="btn secondary" href="/books">Manage catalogue</a></div></div>'
    render(req,'Library overview','A single place to manage the catalogue and circulation.',hero+stats+card('Recent loans',loan_table(loan_rows(db,limit=8))))

def route(req):
    if req.method=='GET':
        with database(req.db_path) as db:
            pages={'/':dashboard,'/books':books_page,'/members':members_page,'/loans':loans_page}
            if req.path in pages:pages[req.path](req,db)
            else:req.respond('Not found.',404,'text/plain; charset=utf-8')
        return
    path=req.path;dest='/books' if path.startswith('/books/') else '/members' if path.startswith('/members/') else '/loans'
    try:
        with database(req.db_path) as db:
            if path=='/books/add':db.execute('INSERT INTO books(title,author,isbn,copies) VALUES(?,?,?,?)',book_values(req.data));message='Book added.'
            elif path=='/books/edit':
                id_=integer(req.data,'id','Book ID');values=book_values(req.data);db.execute('BEGIN IMMEDIATE')
                active=db.execute('SELECT count(*) FROM loans WHERE book_id=? AND returned IS NULL',(id_,)).fetchone()[0]
                if values[3]<active:raise ValidationError('Total copies cannot be less than active loans.')
                if not db.execute('UPDATE books SET title=?,author=?,isbn=?,copies=? WHERE id=?',(*values,id_)).rowcount:raise ValidationError('Book not found.')
                message='Book updated.'
            elif path=='/books/delete':
                id_=integer(req.data,'id','Book ID')
                if db.execute('SELECT 1 FROM loans WHERE book_id=?',(id_,)).fetchone():raise ValidationError('This book has loan history. Keep its record for consistency.')
                if not db.execute('DELETE FROM books WHERE id=?',(id_,)).rowcount:raise ValidationError('Book not found.')
                message='Book deleted.'
            elif path=='/members/add':db.execute('INSERT INTO members(name,email,joined) VALUES(?,?,?)',(*member_values(req.data),today()));message='Member registered.'
            elif path=='/members/edit':
                if not db.execute('UPDATE members SET name=?,email=? WHERE id=?',(*member_values(req.data),integer(req.data,'id','Member ID'))).rowcount:raise ValidationError('Member not found.')
                message='Member updated.'
            elif path=='/members/delete':
                id_=integer(req.data,'id','Member ID')
                if db.execute('SELECT 1 FROM loans WHERE member_id=?',(id_,)).fetchone():raise ValidationError('This member has loan history. Keep their record.')
                if not db.execute('DELETE FROM members WHERE id=?',(id_,)).rowcount:raise ValidationError('Member not found.')
                message='Member removed.'
            elif path=='/loans/issue':
                issue(db,integer(req.data,'book_id','Book'),integer(req.data,'member_id','Member'),iso_date(req.data.get('due'),'Due date',False));message='Book issued successfully.'
            elif path=='/loans/return':return_loan(db,integer(req.data,'id','Loan'));message='Return recorded.'
            else:req.respond('Not found.',404,'text/plain; charset=utf-8');return
        req.redirect(dest,message)
    except ValidationError as error:req.redirect(dest,error=str(error))
    except sqlite3.IntegrityError:req.redirect(dest,error='Duplicate catalogue code or email, or this record is in use.')

if __name__=='__main__':run(ROOT,route,initialize,8001,'library.db','Library Management System')
