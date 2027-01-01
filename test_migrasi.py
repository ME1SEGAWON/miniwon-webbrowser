"""Fixtures are synthetic. These tests never use the user's browser profile."""
import csv
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import migrasi as m


class Migration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.p = self.root / "User Data" / "Default"
        self.p.mkdir(parents=True)
        self.out = self.root / "MiniwonBrowser" / "profiles"
        self.csv = self.root / "user.csv"
        self.vault = {}

    def seal(self, row):
        label = 'mock-' + str(len(self.vault))
        self.vault[label] = row
        return label

    def fixture(self):
        link = {"url": "https://example.org/wiki", "name": "Artikel"}
        folder = {"name": "Miniwon Tabs", "children": [link, link, {"url": "javascript:void(0)"}]}
        self.write('Bookmarks', {'roots': {'bookmark_bar': {'children': [
            {'name': 'Kelas', 'children': [folder]}, link, {'url': 'brave://settings'}]}}})
        self.write('Preferences', {'intl': {'accept_languages': 'id-ID,en'},
              'bookmark_bar': {'show_on_all_tabs': False}, 'session': {'restore_on_startup': 5},
              'default_search_provider_data': {'template_url_data': {'url': 'https://search.brave.com/search?q={searchTerms}'}},
              'proxy': {'mode': 'ignored'}})
        (self.p / "Extensions" / ("a"*32)).mkdir(parents=True)
        (self.p / "Extensions" / ("z"*32)).mkdir()
        with closing(sqlite3.connect(self.p / 'History')) as db, db:
            db.executescript("""
            CREATE TABLE urls(id INTEGER PRIMARY KEY,url TEXT,title TEXT);
            CREATE TABLE visits(url INTEGER,visit_time INTEGER);
            INSERT INTO urls VALUES(1,'https://example.org/','Home'),(2,'https://example.org/?code=secret','Skip');
            CREATE TABLE downloads(id INTEGER PRIMARY KEY,target_path TEXT,received_bytes INTEGER,state INTEGER,start_time INTEGER);
            CREATE TABLE downloads_url_chains(id INTEGER, chain_index INTEGER, url TEXT);
            INSERT INTO downloads_url_chains VALUES(1,0,'https://origin.example.org'),(1,1,'https://cdn.example.org/book.pdf');
            """)
            db.executemany('INSERT INTO visits VALUES(?,?)',[(i,(m.EPOCH + t)*1000000) for i,t in [(1,500),(1,20),(1,500),(2,35)]])
            db.executemany('INSERT INTO downloads VALUES(?,?,?,?,?)',[
                (1, r"C:\Books\book.pdf",85,1,3), (2,r"C:\Books\incomplete",3,0,4), (3,r"\\server\share\bad",40,1,1)])
        with closing(sqlite3.connect(self.p / 'Web Data')) as db, db:
            db.executescript("""
            CREATE TABLE address_type_tokens(guid TEXT,type INTEGER,value TEXT);
            INSERT INTO address_type_tokens VALUES ('x',7,'Ana'),('x',9,'ana@example.org'),('x',52,'excluded');
            """)
        with self.csv.open('w',newline='',encoding='utf-8-sig') as f:
            w=csv.writer(f)
            w.writerow(['name','url','username','password','note'])
            for _ in range(2):w.writerow(['Test','https://example.org/login','ana@example.org','demo,é\nrow','test note'])
            w.writerow(['Skip','file://test','user','ignored','bad'])

    def write(self, name, data):
        (self.p / name).write_text(json.dumps(data),encoding='utf-8')

    def test_full_profile(self):
        self.fixture()
        snap={p:p.read_bytes() for p in self.p.rglob('*') if p.is_file()}
        r=m.collect(self.p,set(m.KINDS),self.csv,seal=self.seal)
        self.assertEqual(r['migrasi.json']['counts'],dict(marks=2,tabs=1,history=2,downloads=1,extensions=1,settings=4,contacts=1,passwords=1))
        self.assertIn('2 baris CSV',r['migrasi.json']['warnings'][0])
        self.assertEqual(r['bookmark.json'][0]['folder'],'Kelas / Miniwon Tabs')
        self.assertEqual(r['brave-ext.json'],['a'*32])
        self.assertTrue(r['bookmark.json'][-1]['url'].endswith('a'*32))
        self.assertEqual([v['time'] for v in r['riwayat.json']],[20,500])
        self.assertEqual(r['unduhan.json'],[dict(path=r'C:\Books\book.pdf',host='cdn.example.org',size=85)])
        self.assertEqual([s['url'] for s in r['sesi.json']['tabs']],['madify://home','https://example.org/wiki'])
        self.assertEqual(r['sesi.json']['active'],0)
        s=r['pengaturan.json']
        self.assertTrue(s['restore'] and s['ask_dl'] and s['adblock'])
        self.assertFalse(s['bookmark_bar'] or s['drive_sync'] or s['updates'])
        self.assertEqual((s['lang'],s['engine']),(1,3))
        self.assertNotIn('proxy',s)
        contact=self.vault[r['brave-contacts.json'][0]['entry']]
        self.assertEqual(contact,{'Nama lengkap':'Ana','Email':'ana@example.org'})
        self.assertEqual(self.vault[r['brave-passwords.json'][0]['entry']]['Kata sandi'],'demo,é\nrow')
        target=m.save_new(self.out,'Brave Default',r)
        self.assertEqual(snap,{p:p.read_bytes() for p in self.p.rglob('*') if p.is_file()})
        for k,v in r.items():
            content=(target/k).read_text(encoding='utf-8')
            self.assertEqual(json.loads(content),v)
            for word in ('ignored','excluded','ana@example.org','demo,','test note','secret'):
                self.assertNotIn(word,content)

    def test_profile_list(self):
        for n in ('Profile 1','Profile 2','Guest Profile','Temp','Profile bad'):
            (self.p.parent/n).mkdir()
        self.assertEqual([p.name for p in m.profiles(self.p.parent)],['Default','Profile 1','Profile 2'])

    def test_not_overwritten(self):
        t=m.save_new(self.out,'Brave Default',{'a.json':[1]})
        for name in ('Brave Default','Brave default','Brave ../oops','Brave ','default'):
            with self.assertRaises(m.Problem):m.save_new(self.out,name,{'a.json':[2]})
        self.assertEqual(m.read_json(t/'a.json'),[1])

    def test_atomic_failure(self):
        with self.assertRaises(m.Problem):
            m.save_new(self.out,'Brave Demo',{'bookmark.json':[], '../escape.json':[]})
        self.assertFalse(list(self.out.iterdir()))
        self.assertEqual(list(self.out.parent.iterdir()),[self.out])

    def test_busy_db(self):
        self.fixture()
        (self.p/'History-wal').write_bytes(b'busy')
        with self.assertRaises(m.Problem):m.collect(self.p,{'history'})
        r=m.collect(self.p,{'history','marks'})
        self.assertTrue(r['migrasi.json']['warnings'])
        self.assertNotIn('riwayat.json',r)

    def test_explicit_selection(self):
        self.fixture()
        with patch.object(m,'db_open',side_effect=AssertionError),patch.object(m,'csv_entries',side_effect=AssertionError):
            r=m.collect(self.p,{'tabs'},self.csv)
        self.assertEqual(r['bookmark.json'],[])
        self.assertNotIn('brave-passwords.json',r)
        self.assertNotIn('brave-contacts.json',r)
        self.assertNotIn('brave-ext.json',r)

    def test_bad_csv(self):
        self.csv.write_text("url,username,username,password\nbad,foo,foo,secret")
        for export in (None,self.csv,self.p/'Preferences'):
            with self.assertRaises(m.Problem):m.collect(self.p,{'passwords'},export,seal=self.seal)
        self.assertFalse(self.vault)

    def test_invalid_links(self):
        for u in ['file:///x','https://id:pw@example.org','https://a/?%74oken=hi','https://a/#access_token=a',
                  'https://example.org:70000','javascript:alert(1)','https://[','https://bad\nurl','data:text/plain,1']:
            self.assertFalse(m.web(u),u)
        for f in ['D:foo',r'C:\..\bad',r'C:\demo:alt',r'C:\NUL',r'\\host\dir\file']:
            self.assertFalse(m.diskpath(f),f)

    def test_limit_and_fallback_schema(self):
        with closing(sqlite3.connect(self.p/'History')) as db, db:
            db.execute("CREATE TABLE urls(url TEXT,title TEXT,last_visit_time INTEGER)")
            db.executemany('INSERT INTO urls VALUES (?,?,?)', [('https://example.org','A',(m.EPOCH+t)*1000000) for t in (1,2,3)])
        with patch.object(m,'LIMIT_HISTORY',2):
            self.assertEqual([i['time'] for i in m.visits(self.p)],[2,3])

    @unittest.skipUnless(sys.platform=='win32','Requires Windows Tk')
    def test_windows_dialog(self):
        import tkinter as tk
        self.fixture()
        def inspect(root):
            try:
                root.withdraw()
                root.update_idletasks()
                self.assertIn('Pindah dari Brave',root.title())
            finally:
                root.destroy()
        with patch.dict(m.os.environ,{'LOCALAPPDATA':str(self.root)}),patch.object(tk.Tk,'mainloop',inspect):
            m.start()

    @unittest.skipUnless(sys.platform=='win32','Requires Windows DPAPI')
    def test_windows_local_vault(self):
        row={'Situs':'https://example.org','Kata sandi':'demo,é\nrow'}
        data=m.encode_record(row)
        self.assertNotIn('demo,',data)
        self.assertEqual(m.decode_record(data),row)
        damaged=bytearray(m.base64.b64decode(data))
        damaged[-1]^=1
        with self.assertRaises(m.Problem):m.decode_record(m.base64.b64encode(damaged))


if __name__=='__main__':
    unittest.main()
