import unittest, tempfile, threading, http.cookiejar, urllib.request, urllib.error
from pathlib import Path
from urllib.parse import urlencode
import server
from common import database,today,ValidationError
from datetime import date,timedelta

class HttpTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'test.db'
        self.httpd=server.create_server(server.ROOT,server.route,server.initialize,0,self.path)
        self.thread=threading.Thread(target=self.httpd.serve_forever,daemon=True);self.thread.start()
        self.url='http://127.0.0.1:'+str(self.httpd.server_port)
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def tearDown(self):
        self.httpd.shutdown();self.httpd.server_close();self.thread.join();self.tmp.cleanup()
    def get(self,path='/',client=None):
        with (client or self.client).open(self.url+path) as response:
            self.assertEqual(response.status,200);return response.read().decode()
    def post(self,path,data,client=None):
        req=urllib.request.Request(self.url+path,data=urlencode(data).encode(),headers={'Content-Type':'application/x-www-form-urlencoded'})
        with (client or self.client).open(req) as response:
            self.assertEqual(response.status,200);return response.read().decode()

class LibraryTests(HttpTest):
    def test_pages(self):
        for path,marker in [('/','Library overview'),('/books','Book catalogue'),('/members','Library members'),('/loans','Issue &amp; return')]:
            self.assertIn(marker,self.get(path))
    def test_book_crud_and_search(self):
        self.assertIn('Book added.',self.post('/books/add',{'title':'Test Book','author':'Test Author','isbn':'BOOK-001','copies':1}))
        self.assertIn('Test Book',self.get('/books?q=BOOK-001'))
        with database(self.path) as db:id_=db.execute("SELECT id FROM books WHERE isbn='BOOK-001'").fetchone()[0]
        self.assertIn('Book updated.',self.post('/books/edit',{'id':id_,'title':'Updated Book','author':'Test Author','isbn':'BOOK-001','copies':2}))
        self.assertIn('Updated Book',self.get('/books?q=BOOK-001'))
        self.assertIn('Book deleted.',self.post('/books/delete',{'id':id_}))
        self.assertNotIn('Updated Book',self.get('/books'))
    def test_member_crud(self):
        self.assertIn('Member registered.',self.post('/members/add',{'name':'Test Member','email':'test@example.test'}))
        with database(self.path) as db:id_=db.execute("SELECT id FROM members WHERE email='test@example.test'").fetchone()[0]
        self.assertIn('Member updated.',self.post('/members/edit',{'id':id_,'name':'Updated Member','email':'test@example.test'}))
        self.assertIn('Member removed.',self.post('/members/delete',{'id':id_}))
    def test_issue_return_stock(self):
        self.post('/books/add',{'title':'One Copy','author':'Test','isbn':'ONE','copies':1})
        with database(self.path) as db:book=db.execute("SELECT id FROM books WHERE isbn='ONE'").fetchone()[0]
        due=(date.today()+timedelta(days=7)).isoformat()
        self.assertIn('Book issued successfully.',self.post('/loans/issue',{'book_id':book,'member_id':1,'due':due}))
        self.assertIn('No copies are available.',self.post('/loans/issue',{'book_id':book,'member_id':2,'due':due}))
        with database(self.path) as db:loan=db.execute('SELECT id FROM loans WHERE book_id=?',(book,)).fetchone()[0]
        self.assertIn('Return recorded.',self.post('/loans/return',{'id':loan}))
        self.assertIn('already returned',self.post('/loans/return',{'id':loan}))
        self.assertIn('Book issued successfully.',self.post('/loans/issue',{'book_id':book,'member_id':2,'due':due}))
        self.assertIn('loan history',self.post('/books/delete',{'id':book}))
    def test_validation(self):
        self.assertIn('Copies must be',self.post('/books/add',{'title':'Bad','author':'Test','isbn':'BAD','copies':0}))
        self.assertIn('valid email',self.post('/members/add',{'name':'Test','email':'bad'}))
        self.assertIn('past',self.post('/loans/issue',{'book_id':2,'member_id':1,'due':'2020-01-01'}))
    def test_browser_origin_policy(self):
        # Browsers send their origin for normal same-origin navigation form POSTs
        # with Referrer-Policy: same-origin; the old no-referrer header sent null.
        with self.client.open(self.url+'/loans') as response:
            self.assertEqual(response.headers.get('Referrer-Policy'),'same-origin')
            self.assertIn('portfolio_session_'+str(self.httpd.server_port)+'=',response.headers.get('Set-Cookie',''))
        for asset,ctype in [('/static/style.css','text/css'),('/static/app.js','application/javascript')]:
            with self.client.open(self.url+asset) as response:
                self.assertEqual(response.headers.get_content_type(),ctype)
        body=urlencode({'id':1}).encode()
        for origin,site in [('null','same-origin'),('https://example.invalid','cross-site'),(self.url,'same-site')]:
            request=urllib.request.Request(self.url+'/loans/return',data=body,headers={'Content-Type':'application/x-www-form-urlencoded','Origin':origin,'Sec-Fetch-Site':site})
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.client.open(request)
            self.assertEqual(error.exception.code,403)
        request=urllib.request.Request(self.url+'/loans/return',data=body,headers={'Content-Type':'application/x-www-form-urlencoded','Origin':self.url,'Sec-Fetch-Site':'same-origin'})
        with self.client.open(request) as response:
            self.assertEqual(response.status,200)
            self.assertIn('Return recorded.',response.read().decode())
if __name__=='__main__':unittest.main()
