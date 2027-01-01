"""Miniwon Windows migration assistant. Local, user-selected, read-only inputs."""
import base64
import csv
import ctypes as ct
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path, PureWindowsPath
from urllib.parse import urlsplit, parse_qsl

LIMIT_HISTORY = 50000
LIMIT_DL = 2000
LIMIT_TABS = 300
MAX_BYTES = 32 * 1024 * 1024
EPOCH = 11644473600
KINDS = {
    "marks": "Bookmark dan folder",
    "history": "Riwayat kunjungan",
    "downloads": "Daftar unduhan selesai",
    "settings": "Pengaturan yang cocok",
    "extensions": "Daftar ekstensi untuk ditinjau",
    "tabs": "Tab dari folder Miniwon Tabs",
    "contacts": "Alamat dan kontak tersimpan",
    "passwords": "Kata sandi dari CSV pilihanmu",
}
FIELDS = {3:"Nama depan", 4:"Nama tengah", 5:"Nama belakang", 7:"Nama lengkap",
          9:"Email", 14:"Telepon", 30:"Alamat 1", 31:"Alamat 2", 33:"Kota",
          34:"Provinsi", 35:"Kode pos", 36:"Negara", 60:"Perusahaan", 77:"Alamat"}
EXT_ID = re.compile('[a-p]{32}')
PROFILE = re.compile(r'Brave [A-Za-z0-9 _-]{1,32}')
SECRET_KEYS = {'access_token','refresh_token','id_token','token','code','password',
               'session','sessionid','auth','api_key','apikey','signature','sig'}
class Problem(Exception):
    """Only fixed UI messages, never source data."""

def plain(x, n=250):
    return ' '.join(''.join(c for c in str(x or '') if c not in '\u202e\u202d\u2066\u2067\u2068\u2069').split())[:n]

def web(u):
    if not isinstance(u,str) or not 1 <= len(u) <= 8192 or '\\' in u or any(ord(c)<33 or ord(c)==127 for c in u):
        return ''
    try:
        p=urlsplit(u)
        if p.scheme not in ('http','https') or not p.hostname or p.username is not None or p.port==0:
            return ''
        if any(k.lower() in SECRET_KEYS for q in (p.query,p.fragment)
               for k,_ in parse_qsl(q,keep_blank_values=True,max_num_fields=256)):
            return ''
        return u
    except (ValueError,UnicodeError):
        return ''

def guard(path, limit=None):
    if not path.is_file() or path.is_symlink() or (getattr(path.stat(),'st_file_attributes',0)&1024):
        raise Problem('Berkas tidak ada atau berupa tautan.')
    if limit and path.stat().st_size>limit:
        raise Problem('Berkas melampaui batas ukuran.')
    return path

def read_json(p,limit=MAX_BYTES):
    return json.loads(guard(p,limit).read_text(encoding='utf-8-sig'))

def profiles(root):
    result=[]
    if root.is_dir():
        for d in root.iterdir():
            if (re.fullmatch(r'Default|Profile [0-9]+',d.name) and d.is_dir() and
                not d.is_symlink() and not getattr(d.stat(),'st_file_attributes',0)&1024):
                result.append(d)
    return sorted(result,key=lambda x:(x.name!='Default',x.name))

def db_open(p):
    guard(p)
    for suffix in ('-wal','-journal'):
        side=p.with_name(p.name+suffix)
        if side.exists() and side.stat().st_size:
            raise Problem('Database masih aktif. Tutup Brave sepenuhnya, lalu ulangi.')
    db=sqlite3.connect(p.absolute().as_uri()+'?mode=ro&immutable=1',uri=True,timeout=1)
    try:
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA temp_store=MEMORY')
        if hasattr(db,'setlimit'):
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 2*1024*1024)
        end=time.monotonic()+35
        db.set_progress_handler(lambda: int(time.monotonic()>end),10000)
        return db
    except Exception:
        db.close()
        raise

def table(db,name):
    return bool(db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?", (name,)).fetchone())

def bookmarks(p):
    seen=set()
    rows=[]
    def walk(node,path,depth=0):
        if depth>48 or len(rows)>=50000:
            raise Problem('Terlalu banyak bookmark atau folder bertingkat.')
        if not isinstance(node,dict):return
        title=plain(node.get('name'))
        url=web(node.get('url'))
        if url and (path,url) not in seen:
            seen.add((path,url))
            rows.append(dict(url=url,title=title or urlsplit(url).hostname,folder=path))
        if node.get('children'):
            child=' / '.join(filter(None,[path,title.replace(' / ',' - ')[:80]]))
            for v in node['children']:walk(v,child,depth+1)
    for fn in ('Bookmarks','AccountBookmarks'):
        if (p/fn).is_file():
            for name,root in read_json(p/fn)['roots'].items():
                if name in ('bookmark_bar','other','synced','mobile'):
                    for item in root.get('children',[]):walk(item,'')
    return rows

def visits(p):
    with closing(db_open(p/'History')) as db:
        if not table(db,'urls'):raise Problem('Format riwayat tidak didukung.')
        sql=('SELECT u.url,u.title,v.visit_time FROM visits v JOIN urls u ON v.url=u.id ORDER BY v.visit_time DESC'
             if table(db,'visits') else 'SELECT url,title,last_visit_time FROM urls ORDER BY last_visit_time DESC')
        rows=[]; seen=set()
        for u,t,stamp in db.execute(sql+' LIMIT ?', (LIMIT_HISTORY*2,)):
            if not isinstance(stamp,int):continue
            at=stamp//1000000-EPOCH
            url=web(u)
            if url and 0<at<time.time()+86400 and (at,url) not in seen:
                rows.append(dict(url=url,title=plain(t) or urlsplit(url).hostname,time=at))
                seen.add((at,url))
                if len(rows)>=LIMIT_HISTORY:break
        return rows[::-1]

def diskpath(value):
    if not isinstance(value,str) or len(value)>1024 or any(ord(c)<32 for c in value):return ''
    p=PureWindowsPath(value)
    if not re.fullmatch(r'[A-Za-z]:',p.drive) or not p.root or not p.name or ':' in value[2:]:return ''
    reserved=getattr(os.path,'isreserved',None)
    if '..' in p.parts or (reserved(value) if reserved else p.is_reserved()):return ''
    return str(p)

def downloads(p):
    with closing(db_open(p/'History')) as db:
        if not table(db,'downloads'):return []
        cols={row[1] for row in db.execute('pragma table_info(downloads)')}
        host="d.tab_url" if 'tab_url' in cols else "''"
        if table(db,'downloads_url_chains'):
            host='(SELECT url FROM downloads_url_chains c WHERE c.id=d.id ORDER BY c.chain_index DESC LIMIT 1)'
        rows=[];seen=set()
        query=f'SELECT d.target_path,d.received_bytes,{host} FROM downloads d WHERE d.state=1 ORDER BY d.start_time DESC LIMIT ?'
        for dest,size,u in db.execute(query,(LIMIT_DL*2,)):
            path=diskpath(dest)
            if not path or path.casefold() in seen or not isinstance(size,int) or size<0:continue
            seen.add(path.casefold())
            rows.append(dict(path=path,host=urlsplit(web(u)).hostname or 'Brave',size=size))
            if len(rows)==LIMIT_DL:break
        return rows[::-1]

def prefs(p):
    src=read_json(p/'Preferences')
    out={}
    show=src.get('bookmark_bar',{}).get('show_on_all_tabs')
    if isinstance(show,bool):out['bookmark_bar']=show
    if src.get('search',{}).get('suggest_enabled') is False:out['no_complete']=True
    if src.get('download',{}).get('prompt_for_download') is True:out['ask_dl']=True
    session=src.get('session',{}).get('restore_on_startup')
    if session in (1,5):out['restore']=session==1
    locale=src.get('intl',{}).get('accept_languages','')
    langs=('en','id','es','zh','ar','vi','ru','pt')
    if isinstance(locale,str) and locale[:2].lower() in langs:out['lang']=langs.index(locale[:2].lower())
    engine=src.get('default_search_provider_data',{}).get('template_url_data',{}).get('url')
    base=urlsplit(web(engine)).hostname
    for i,h in enumerate(('www.google.com','duckduckgo.com','www.bing.com','search.brave.com','www.ecosia.org')):
        if base==h:out['engine']=i
    # Never migrate permissions, exceptions, executable paths or less restrictive download defaults.
    return out

def extensions(p):
    d=p/'Extensions'
    if not d.is_dir() or d.is_symlink():return []
    return sorted(a.name for a in d.iterdir() if EXT_ID.fullmatch(a.name) and a.is_dir() and not a.is_symlink())[:500]

def contacts(p):
    groups={}
    with closing(db_open(p/'Web Data')) as db:
        for tb in ['address_type_tokens','local_addresses_type_tokens','contact_info_type_tokens']:
            if not table(db,tb):continue
            keys=','.join('?' for _ in FIELDS)
            rows=db.execute(f'SELECT guid,type,value FROM {tb} WHERE type IN ({keys}) LIMIT 10000',tuple(FIELDS))
            for guid,k,v in rows:
                if isinstance(v,str) and v.strip() and k in FIELDS:
                    groups.setdefault(guid,{})[FIELDS[k]]=plain(v,1024)
    return list(groups.values())

def csv_entries(path,warnings=None):
    # Only an explicit export supplied in the file picker. Never query a browser password database.
    if not path or path.suffix.lower()!='.csv':raise Problem('Pilih CSV ekspor resmi Brave.')
    seen=set()
    with guard(path,16*1024*1024).open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f,strict=True)
        names=[s.strip().lower() for s in reader.fieldnames or []]
        if not {'url','username','password'}<=set(names) or len(names)!=len(set(names)):
            raise Problem('Header CSV harus memuat url, username dan password.')
        reader.fieldnames=names
        skipped=0
        for row in reader:
            u=web(row.get('url'))
            user,pw=row.get('username'),row.get('password')
            if not u or not pw or user is None or None in row or len(pw)>8192 or len(user)>2000:
                skipped+=1;continue
            a=urlsplit(u)
            origin=a.scheme+'://'+a.netloc.lower()
            key=(u,user,pw,row.get('note'))
            if key in seen:
                skipped+=1;continue
            seen.add(key)
            if len(seen)>10000:raise Problem('Batas 10.000 entri CSV per impor.')
            yield {'Situs':origin,'Pengguna':user,'Kata sandi':pw,'Catatan':(row.get('note') or '')[:4096]}

        if skipped and warnings is not None:
            warnings.append(f'{skipped} baris CSV duplikat atau tidak didukung dilewati.')

def dpapi(data,open_record=False):
    """Windows user scope. Only Miniwon's own length-bounded, purpose-bound records."""
    from ctypes import wintypes as wt
    class Blob(ct.Structure):
        _fields_=[('size',wt.DWORD),('ptr',ct.c_void_p)]
    def blob(buf):
        return Blob(len(buf.raw)-1,ct.addressof(buf))
    if not 1<=len(data)<=256*1024:raise Problem('Ukuran rekaman tidak valid.')
    crypt=ct.WinDLL('crypt32',use_last_error=True)
    free=ct.WinDLL('kernel32',use_last_error=True).LocalFree
    free.argtypes=[ct.c_void_p];free.restype=ct.c_void_p
    fn=crypt.CryptUnprotectData if open_record else crypt.CryptProtectData
    ptr=ct.POINTER(Blob)
    fn.argtypes=[ptr,ct.c_void_p,ptr,ct.c_void_p,ct.c_void_p,wt.DWORD,ptr]
    fn.restype=wt.BOOL
    src=ct.create_string_buffer(data); context=ct.create_string_buffer(b'Miniwon.local.v1')
    out=Blob()
    try:
        if not fn(ct.byref(blob(src)),None,ct.byref(blob(context)),None,None,1,ct.byref(out)):
            raise Problem('Windows tidak dapat membuka atau menyimpan data profil ini.')
        return ct.string_at(out.ptr,out.size)
    finally:
        ct.memset(ct.addressof(src),0,ct.sizeof(src))
        if out.ptr:
            ct.memset(out.ptr,0,out.size);free(out.ptr)

def encode_record(v):
    payload=json.dumps(v,ensure_ascii=False).encode('utf-8')
    return base64.b64encode(dpapi(payload)).decode('ascii')

def decode_record(v):
    return json.loads(dpapi(base64.b64decode(v,validate=True),True))

def collect(p,selected,export=None,notify=lambda _:None,seal=encode_record):
    if not selected or not set(selected)<=KINDS.keys():raise Problem('Pilih minimal satu kategori.')
    result={};counts={};warnings=[]
    marks=None
    for key in KINDS:
        if key not in selected:continue
        notify(KINDS[key])
        try:
            if key in ('marks','tabs'):
                if marks is None:marks=bookmarks(p)
                if key=='marks':
                    values=marks
                    result['bookmark.json']=list(marks)
                else:
                    values=[dict(url=b['url'],title=b['title'],pinned=False) for b in marks
                            if 'miniwon tabs' in [s.casefold() for s in b['folder'].split(' / ')]]
                    values=values[:LIMIT_TABS]
                    if values:
                        result['sesi.json']={'tabs':[dict(url='madify://home',title='Miniwon',pinned=False)]+values,'active':0}
            elif key=='history':
                values=visits(p);result['riwayat.json']=values
            elif key=='downloads':
                values=downloads(p);result['unduhan.json']=values
            elif key=='settings':
                values=prefs(p);result['pengaturan.json']=values
            elif key=='extensions':
                values=extensions(p)
                if values:
                    result['brave-ext.json']=values
                    result.setdefault('bookmark.json',[]).extend(
                        {'folder':'Ekstensi Brave','url':'https://chromewebstore.google.com/detail/'+i,'title':'Tinjau • '+i}
                        for i in values)
            else:
                if key=='passwords':
                    if not export:raise Problem('Belum memilih CSV.')
                    records=csv_entries(export,warnings)
                else:records=contacts(p)
                values=[]
                for index,entry in enumerate(records):
                    if key=='passwords':
                        label=entry['Situs']+'  /  '+entry['Pengguna']
                    else:
                        label=' • '.join(entry.get(k,'') for k in ('Nama lengkap','Nama depan','Email','Kota') if entry.get(k)) or 'Kontak '+str(index+1)
                    values.append({'label':seal({'label':label}), 'entry':seal(entry)})
                if values:result['brave-'+key+'.json']=values
            counts[key]=len(values)
            if key in ('history','downloads','extensions','tabs') and len(values)==dict(history=LIMIT_HISTORY,downloads=LIMIT_DL,extensions=500,tabs=LIMIT_TABS)[key]:
                warnings.append(KINDS[key]+' mencapai batas impor. Periksa data yang tersisa di Brave.')
            if not values:warnings.append(KINDS[key]+' tidak ditemukan atau formatnya belum didukung.')
        except Problem as e:
            warnings.append(KINDS[key]+' — '+str(e))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, sqlite3.Error, csv.Error, RecursionError):
            warnings.append(KINDS[key]+' gagal dibaca. Periksa format dan tutup Brave.')
    if not any(counts.values()):raise Problem('\n'.join(warnings) or 'Tidak ada data yang dapat dipindah.')
    settings=result.setdefault('pengaturan.json',{})
    settings.setdefault('lang',1)
    settings.update(welcomed=True,ask_dl=True,drive_sync=False,updates=False,adblock=True,dns=3)
    if 'sesi.json' in result:settings['restore']=True
    result.setdefault('bookmark.json',[])
    result['migrasi.json']={'version':1,'counts':counts,'warnings':warnings}
    return result

def save_new(root,name,package):
    if not PROFILE.fullmatch(name) or name!=name.strip():raise Problem('Nama profil tujuan tidak valid.')
    root.mkdir(parents=True,exist_ok=True)
    target=root/name
    if any(d.name.casefold()==name.casefold() for d in root.iterdir()):raise Problem('Profil sudah ada. Gunakan nama lain.')
    # Stage outside profiles so the profile menu cannot load incomplete data.
    with tempfile.TemporaryDirectory(dir=root.parent,prefix='migration-') as tmp:
        ready=Path(tmp)/'ready';ready.mkdir()
        for file,data in package.items():
            if not re.fullmatch('[a-z-]+[.]json',file):raise Problem('Nama berkas tidak valid.')
            with (ready/file).open('x',encoding='utf-8') as f:
                json.dump(data,f,ensure_ascii=False,allow_nan=False,separators=(',',':'))
                f.flush();os.fsync(f.fileno())
        if target.exists():raise Problem('Profil tujuan sudah ada.')
        ready.rename(target)
    return target

def start():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    import queue, threading

    root=tk.Tk()
    root.title('Miniwon  •  Pindah dari Brave')
    root.configure(bg='#f5f7fb')
    root.resizable(True,True)
    root.option_add('*Font','{Segoe UI} 10')
    style=ttk.Style()
    style.theme_use('clam')
    for t in ['TFrame','TLabel','TCheckbutton','TRadiobutton']:
        style.configure(t,background='#f5f7fb',foreground='#182941',font=('Segoe UI',10))
    style.configure('Head.TLabel',font=('Segoe UI',17,'bold'))
    style.configure('Bold.TLabel',font=('Segoe UI',10,'bold'))
    style.configure('Small.TLabel',foreground='#46617c',font=('Segoe UI',9))
    style.configure('TButton',font=('Segoe UI',10),padding=(10,6))
    style.configure('Go.TButton',background='#174fa4',foreground='white',borderwidth=0,padding=(15,8))
    style.map('Go.TButton',background=[('disabled','#8093ac'),('active','#153d85')])
    style.configure('TNotebook.Tab',font=('Segoe UI',10),padding=(14,8))
    wrap=ttk.Frame(root,padding=(20,15));wrap.pack(fill='both',expand=True)
    ttk.Label(wrap,text='Pindah dari Brave',style='Head.TLabel').pack(anchor='w')
    ttk.Label(wrap,text='Miniwon  /  Data lokal di PC ini     •     Profil asal tidak diubah',style='Small.TLabel').pack(anchor='w',pady=(0,10))
    book=ttk.Notebook(wrap);book.pack(fill='both',expand=True)
    page=ttk.Frame(book,padding=14);vault=ttk.Frame(book,padding=14)
    book.add(page,text='Impor profil');book.add(vault,text='Brankas lokal')
    base=Path(os.environ['LOCALAPPDATA'])
    out=base/'MiniwonBrowser'/'profiles'
    source=base/'BraveSoftware'/'Brave-Browser'/'User Data'
    found=profiles(source)
    combo=ttk.Combobox(page,state='readonly',width=26,values=[d.name for d in found])
    if found:combo.current(0)
    page.columnconfigure(0,weight=1);page.columnconfigure(1,weight=1)
    def label(row,text,style='Bold.TLabel'):
        w=ttk.Label(page,text=text,style=style,wraplength=590,justify='left')
        w.grid(row=row,column=0,columnspan=2,sticky='ew',pady=(5,3))
        return w
    label(0,'1   Pilih profil Brave')
    combo.grid(row=1,column=0,sticky='ew',padx=(0,10))
    def browse():
        folder=filedialog.askdirectory(title='Pilih folder profil Brave, misalnya Default')
        if not folder:return
        d=Path(folder)
        if not any((d/f).is_file() for f in ('Bookmarks','History','Preferences','Web Data')):
            messagebox.showwarning('Profil', 'Pilih folder profil dari brave://version, bukan folder User Data.');return
        if d not in found:found.append(d)
        combo.configure(values=[a.name if a.parent==source else str(a) for a in found])
        combo.current(found.index(d));suggest()
    ttk.Button(page,text='Pilih folder lain…',command=browse).grid(row=1,column=1,sticky='ew')
    label(2,'Di Brave, tekan Ctrl+Shift+D dan beri nama folder Miniwon Tabs jika ingin membawa tab. Setelah itu tutup semua jendela Brave.','Small.TLabel')
    label(3,'2   Data yang akan dipindah')
    choices={}
    export=None
    def toggle():
        nonlocal export
        if choices['passwords'].get():
            messagebox.showinfo('CSV pribadi','Gunakan ekspor resmi dari pengelola kata sandi Brave. CSV berisi kata sandi terbuka. Jangan unggah atau kirimkan file itu. Setelah hasil diverifikasi, hapus CSV dengan aman.')
            file=filedialog.askopenfilename(title='Pilih CSV hasil ekspor Brave',filetypes=[('CSV','*.csv')])
            export=Path(file) if file else None
            if not export:choices['passwords'].set(False)
        else:export=None
    for i,(k,text) in enumerate(KINDS.items()):
        v=tk.BooleanVar(value=k in ('marks','settings'))
        choices[k]=v
        cb=ttk.Checkbutton(page,text=text,variable=v)
        if k=='passwords':cb.configure(command=toggle)
        cb.grid(row=4+i//2,column=i%2,sticky='w',padx=(0,12),pady=3)
    label(8,'Kontak dan CSV masuk ke brankas akun Windows ini. Sesi login, kartu, passkey, dan isi penyimpanan ekstensi tidak ikut.','Small.TLabel')
    label(9,'3   Profil Miniwon baru')
    name=tk.StringVar()
    def suggest(*_):
        if combo.current()<0:return
        title=re.sub('[^a-zA-Z0-9 _-]','',found[combo.current()].name).strip()[:24] or 'Profil'
        new='Brave '+title
        i=1
        while (out/new).exists():
            i+=1;new='Brave '+title+' '+str(i)
        name.set(new)
    suggest();combo.bind('<<ComboboxSelected>>',suggest)
    ttk.Entry(page,textvariable=name).grid(row=10,column=0,columnspan=2,sticky='ew',ipady=4)
    label(11,'Awali dengan “Brave ”. Pakai huruf A–Z, angka, spasi, tanda hubung atau garis bawah.','Small.TLabel')
    status=label(12,'Klik Periksa untuk melihat jumlah data sebelum menyimpan.')
    busy=ttk.Progressbar(page,mode='indeterminate')
    busy.grid(row=13,column=0,columnspan=2,sticky='ew',pady=6)
    events=queue.Queue()
    def review():
        idx=combo.current()
        keys={key for key,v in choices.items() if v.get()}
        dest=name.get().strip()
        if idx<0 or not keys or not PROFILE.fullmatch(dest):
            messagebox.showwarning('Pilihan', 'Pilih profil, kategori dan nama tujuan yang valid.');return
        if (out/dest).exists():
            messagebox.showwarning('Profil sudah ada', 'Ubah nama tujuan. Profil lama tidak akan ditimpa.');return
        p=found[idx];file=export
        def read():
            try:events.put(('done',collect(p,keys,file,lambda s:events.put(('status',s)))))
            except Problem as e:events.put(('error',str(e)))
            except Exception:events.put(('error','Tidak dapat membaca data pilihan.'))
        go.state(['disabled']);busy.start(12)
        root.protocol('WM_DELETE_WINDOW',lambda:None)
        def finish():
            busy.stop();go.state(['!disabled']);root.protocol('WM_DELETE_WINDOW',root.destroy)
        def poll():
            try:kind,value=events.get_nowait()
            except queue.Empty:root.after(100,poll);return
            if kind=='status':
                status.configure(text='Memeriksa • '+value);root.after(30,poll);return
            finish()
            if kind=='error':
                status.configure(text='Belum ada data yang disimpan.');messagebox.showerror('Impor',value);return
            summary=value['migrasi.json']
            lines=['Sumber: '+str(p),'Tujuan: '+dest,'']
            lines.extend(KINDS[k]+'  •  '+str(n) for k,n in summary['counts'].items())
            if 'passwords' in keys and file:lines.append('CSV dipilih: '+str(file))
            lines.extend(summary['warnings'])
            if not messagebox.askyesno('Tinjau impor','\n'.join(lines)+'\n\nSimpan sebagai profil baru?'):
                status.configure(text='Dibatalkan. Tidak ada profil yang dibuat.');return
            try:save_new(out,dest,value)
            except (OSError,Problem,ValueError):
                status.configure(text='Gagal menyimpan. Periksa nama dan ruang kosong.');return
            status.configure(text='Selesai • '+dest)
            refresh(dest);suggest()
            messagebox.showinfo('Profil siap','Buka menu profil Miniwon, lalu pilih '+dest+'.\n\nPeriksa brankas jika kamu mengimpor kontak atau kata sandi. Jangan lupa menghapus CSV setelah hasil diverifikasi.')
        threading.Thread(target=read,daemon=True).start();root.after(80,poll)
    go=ttk.Button(page,text='Periksa dan lanjutkan',command=review,style='Go.TButton')
    go.grid(row=14,column=0,columnspan=2,sticky='e',pady=(6,0))

    def vlabel(text):
        ttk.Label(vault,text=text,wraplength=580,style='Small.TLabel').pack(anchor='w',pady=6)
    vlabel('Buka satu entri saat dibutuhkan. Enkripsi mengikuti akun Windows ini. Aplikasi lain yang berjalan sebagai pengguna yang sama juga dapat memiliki akses.')
    row=ttk.Frame(vault);row.pack(fill='x',pady=6)
    which=ttk.Combobox(row,state='readonly',width=21);which.pack(side='left',fill='x',expand=True)
    kindbox=ttk.Combobox(row,state='readonly',values=['Kontak','Kata sandi'],width=15)
    kindbox.pack(side='left',padx=6);kindbox.current(0)
    rows=[];selected=[]
    query=tk.StringVar()
    vlabel('Cari situs, nama atau email')
    search=ttk.Entry(vault,textvariable=query);search.pack(fill='x',ipady=4)
    area=ttk.Frame(vault);area.pack(fill='both',expand=True,pady=8)
    listing=tk.Listbox(area,height=10,activestyle='none',exportselection=False,borderwidth=0,highlightthickness=1,font=('Segoe UI',10))
    scroll=ttk.Scrollbar(area,command=listing.yview)
    listing.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y');listing.pack(side='left',fill='both',expand=True)
    def redraw(*_):
        listing.delete(0,'end');selected.clear()
        for display,encrypted in rows:
            if query.get().casefold() in display.casefold():
                listing.insert('end',display);selected.append(encrypted)
    query.trace_add('write',redraw)
    def clear(*_):
        rows.clear();query.set('');redraw()
    def refresh(prefer=''):
        clear()
        options=sorted(p.name for p in out.iterdir() if p.is_dir() and PROFILE.fullmatch(p.name) and (p/'migrasi.json').is_file()) if out.exists() else []
        which.configure(values=options)
        which.set(prefer if prefer in options else options[0] if options else '')
    def read_vault():
        clear()
        if not which.get():messagebox.showinfo('Profil','Impor ke profil baru terlebih dahulu.');return
        key='contacts' if kindbox.current()==0 else 'passwords'
        try:
            records=read_json(out/which.get()/('brave-'+key+'.json'),64*1024*1024)
            for i,encrypted in enumerate(records):
                # The label is sealed separately. Secrets are not opened while searching.
                meta=decode_record(encrypted['label'])
                rows.append((plain(meta['label']),encrypted['entry']))
            redraw()
        except Exception:
            clear();messagebox.showwarning('Brankas','Data tidak tersedia atau tidak dapat dibuka dengan akun Windows ini.')
    def view():
        if not listing.curselection():return
        try:entry=decode_record(selected[listing.curselection()[0]])
        except Exception:
            messagebox.showwarning('Brankas','Entri tidak bisa dibuka.');return
        panel=tk.Toplevel(root);panel.title('Entri lokal');panel.transient(root)
        panel.resizable(True,False)
        panel.configure(bg='#f5f7fb')
        box=ttk.Frame(panel,padding=15);box.pack(fill='both',expand=True)
        box.columnconfigure(1,weight=1)
        for i,(k,v) in enumerate(entry.items()):
            ttk.Label(box,text=k).grid(row=i,column=0,sticky='w',padx=(0,9),pady=4)
            field=ttk.Entry(box,width=44,exportselection=False)
            field.insert(0,v);field.state(['readonly'])
            field.grid(row=i,column=1,sticky='ew')
            if k=='Kata sandi':
                field.configure(show='•')
                def reveal(f=field):
                    f.configure(show='')
                    panel.after(10000,lambda:f.configure(show='•'))
                ttk.Button(box,text='Lihat 10 dtk',command=reveal).grid(row=i,column=2,padx=(5,0))
            elif kindbox.current()==0:
                def use(text=v):
                    root.clipboard_clear();root.clipboard_append(text)
                ttk.Button(box,text='Salin',command=use).grid(row=i,column=2,padx=(5,0))
        ttk.Label(box,text='Periksa domain sebelum mengisi. Panel ditutup dalam 45 detik.',style='Small.TLabel').grid(row=len(entry),columnspan=3,sticky='w',pady=10)
        panel.grab_set();panel.after(45000,panel.destroy)
    ttk.Button(row,text='Buka daftar',command=read_vault).pack(side='right')
    which.bind('<<ComboboxSelected>>',clear);kindbox.bind('<<ComboboxSelected>>',clear)
    listing.bind('<Double-1>',lambda e:view())
    ttk.Button(vault,text='Lihat entri pilihan',command=view,style='Go.TButton').pack(anchor='e')
    vlabel('Kolom kontak bisa disalin ke clipboard Windows untuk diisi secara manual. Data tidak dikirim ke halaman oleh alat ini.')
    book.bind('<<NotebookTabChanged>>',clear)
    refresh(sys.argv[1] if len(sys.argv)>1 else '')
    if len(sys.argv)>1 and which.get()==sys.argv[1]:book.select(vault)
    root.mainloop()

if __name__=='__main__':
    if sys.version_info<(3,11):raise SystemExit('Gunakan Python 3.11 atau lebih baru.')
    if sys.platform!='win32':raise SystemExit('Gunakan Windows 11 x64.')
    start()
