"""Vietnamese voiceover: on-device preset voices only. Python 3.12 x64 + VieNeu 3.8.7."""
import argparse, os, pathlib, queue, re, sys, tempfile, threading, unicodedata, subprocess

class Cancelled(Exception): pass

def split_script(text, cap=142):
    text=unicodedata.normalize("NFC",text.replace("\r\n","\n").replace("\r","\n")).strip()
    rows=[]
    for paragraph in re.split(r'\n\s*\n',text):
        paragraph=' '.join(paragraph.split())
        if not paragraph: continue
        segs=[]
        for sentence in re.split(r'(?<=[.!?…])\s+',paragraph):
            while len(sentence)>cap:
                candidates=[m.end() for m in re.finditer(r'[,;:]\s+',sentence) if 64<=m.end()<=cap]
                i=candidates[-1] if candidates else sentence.rfind(' ',0,cap+1)
                if i<1: raise ValueError("Có một từ quá dài. Hãy tách URL hoặc chuỗi ký tự đó.")
                segs.append((sentence[:i].strip(),.15)); sentence=sentence[i:].strip()
            if sentence: segs.append((sentence,.24))
        if segs:
            segs[-1]=(segs[-1][0],.45)
            rows.extend(segs)
    return rows

def engine():
    os.environ.setdefault('OMP_NUM_THREADS','2')
    os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY','1')
    os.environ.setdefault('HF_HUB_DISABLE_XET','1')
    from vieneu import Vieneu
    args=dict(mode='v3turbo',backend='onnx',device='cpu',precision=os.environ.get('VNGIONG_PRECISION','int8'),threads=min(4,max(1,(os.cpu_count() or 2)//2)))
    local=os.environ.get('VNGIONG_LOCAL_MODELS')
    if local:
        # A predownloaded model/codec directory, for an offline workstation or tests.
        import functools
        from vieneu._v3_turbo_engine import onnx_runtime_lite as e
        path=pathlib.Path(local).resolve()
        if not (path/'codec').is_dir() or not (path/'turbo/onnx_int8').is_dir():
            raise ValueError('Thư mục model cục bộ thiếu codec hoặc turbo/onnx_int8.')
        e.OnnxV3LiteEngine=functools.partial(e.OnnxV3LiteEngine,codec_dir=str(path/'codec'))
        args.update(backbone_repo=str(path/'turbo'),onnx_dir=str(path/'turbo/onnx_int8'))
    return Vieneu(**args)

def export(model, text, voice, dest, pause_scale=1.0, report=lambda *a:None, cancelled=lambda:False, temperature=.65, *, prepared_rows=None):
    import numpy as np
    import soundfile as sf
    dest=pathlib.Path(dest)
    if dest.suffix.lower()!='.wav': raise ValueError('Chọn tệp đích có đuôi .wav.')
    if len(text)>50000: raise ValueError('Một lần tối đa 50.000 ký tự. Hãy chia chương.')
    rows=split_script(text) if prepared_rows is None else prepared_rows
    if not rows: raise ValueError('Chưa có kịch bản.')
    allowed={key for _,key in model.list_preset_voices()}
    if voice not in allowed: raise ValueError('Giọng không có trong danh sách cài sẵn.')
    sr=int(model.sample_rate)
    fd, temporary=tempfile.mkstemp(prefix='.giong-',suffix='.wav',dir=dest.parent);os.close(fd)
    try:
        with sf.SoundFile(temporary,'w',samplerate=sr,channels=1,subtype='PCM_16',format='WAV') as out:
            for i,(s,gap) in enumerate(rows,1):
                if cancelled(): raise Cancelled
                report(i,len(rows),s)
                s=re.sub(r'[“”„«»]','',s).strip().replace('…','.')
                if not s: continue
                if s[-1] not in '.?!': s=s.rstrip(',;:—–')+'.'
                y=np.asarray(model.infer(s,voice=voice,temperature=temperature,top_p=.93,repetition_penalty=1.15,max_chars=160,max_new_frames=620,silence_p=.22),dtype=np.float32).reshape(-1)
                if y.size<sr*.15 or not np.isfinite(y).all() or np.max(np.abs(y))<.009:
                    raise RuntimeError(f'Đoạn {i} không tạo được âm thanh hợp lệ. Tệp cũ không bị ghi đè.')
                hop=max(1,sr//100)
                env=(np.mean(y[:(y.size//hop)*hop].reshape(-1,hop)**2,axis=1))**.5
                active=np.flatnonzero(env>max(.003,env.max()*.016))
                if active.size:
                    l=max(0,int(active[0]*hop-sr*.065));r=min(y.size,int((active[-1]+1)*hop+sr*.09))
                    y=y[l:r].copy()
                n=min(y.size//4,max(1,int(sr*.012)))
                y[:n]*=np.linspace(0,1,n);y[-n:]*=np.linspace(1,0,n)
                out.write(np.clip(y*.95,-.99,.99))
                out.write(np.zeros(int(sr*gap*pause_scale),np.float32))
        if cancelled(): raise Cancelled
        os.replace(temporary,dest)
    finally:
        pathlib.Path(temporary).unlink(missing_ok=True)
    return dest

def convert_audio(wav, output, speed=1., gain=0., rate=160, cancelled=lambda:False):
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        import shutil
        ffmpeg = shutil.which('ffmpeg')
        if not ffmpeg: raise RuntimeError('Thiếu bộ xuất MP3. Hãy chạy lại launcher để cài imageio-ffmpeg.')
    wav,output=pathlib.Path(wav),pathlib.Path(output)
    ext=output.suffix.lower()
    if not .75<=speed<=1.35 or not -9<=gain<=6 or rate not in (128,160,192):
        raise ValueError('Tốc độ 0,75–1,35x; âm lượng -9 tới +6 dB; MP3 128/160/192 kbps.')
    if ext not in ('.mp3','.wav'):
        raise ValueError('Chọn phần mở rộng .mp3 hoặc .wav.')
    fd,tmp=tempfile.mkstemp(prefix='.xuat-',suffix=ext,dir=output.parent)
    os.close(fd)
    cmd=[ffmpeg,'-v','error','-nostdin','-xerror','-y','-i',str(wav),'-vn',
         '-af', f'atempo={speed:.4f},volume={gain:.2f}dB,alimiter=limit=0.87:level=0:latency=1',
         '-ar','48000','-ac','1']
    cmd += (['-c:a','libmp3lame','-b:a',f'{rate}k'] if ext=='.mp3' else ['-c:a','pcm_s16le']) + [tmp]
    try:
        if cancelled(): raise Cancelled
        opts={'creationflags':subprocess.CREATE_NO_WINDOW} if sys.platform=='win32' else {}
        proc=subprocess.run(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,**opts)
        if proc.returncode or pathlib.Path(tmp).stat().st_size<256:
            raise RuntimeError('Không xuất được âm thanh: '+proc.stderr.decode('utf-8','replace')[-1200:])
        if cancelled(): raise Cancelled
        os.replace(tmp,output)
    finally:
        pathlib.Path(tmp).unlink(missing_ok=True)
    return output

PRESETS={
    'Kể chuyện':(.94,1.15,0,'Cân bằng'),
    'Giải thích rõ':(.90,1.4,1,'Ổn định'),
    'Bản tin gọn':(1.07,.73,0,'Ổn định'),
    'Tự nhiên':(1.,1.,0,'Cân bằng'),
}
TEMP={'Ổn định':.48,'Cân bằng':.65,'Biến hóa hơn':.78}
SUGGESTED={'Kể chuyện':'Minh Đức','Giải thích rõ':'Mai Anh','Bản tin gọn':'Minh Đức','Tự nhiên':'Hải Đăng'}

def produce(model,text,voice,output,pause_scale,speed,gain,rate,temperature,report=lambda *a:None,cancelled=lambda:False, *, prepared_rows=None):
    output=pathlib.Path(output)
    if output.suffix.lower() not in ('.mp3','.wav'): raise ValueError('Hãy chọn .mp3 hoặc .wav.')
    with tempfile.TemporaryDirectory(prefix='giong-doc-') as work:
        wav=pathlib.Path(work)/'voice.wav'
        export(model,text,voice,wav,pause_scale,report,cancelled,temperature,prepared_rows=prepared_rows)
        report(0,0,'Đang mã hóa âm thanh…')
        return convert_audio(wav,output,speed,gain,rate,cancelled)

DEMO_LINE = 'Bạn có biết lúc nào lòng người lộ rõ nhất không? Đôi khi, chỉ một lựa chọn nhỏ cũng kể được cả câu chuyện.'

def preview_text(script, use_script=False):
    if not use_script or not script.strip():
        return DEMO_LINE
    return ' '.join(s for s,_ in split_script(script[:620])[:2])

def gui():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox,font as tkfont
    import shutil,wave
    root=tk.Tk()
    root.title('Giọng Đọc Việt Studio')
    root.geometry('1080x700');root.minsize(820,620)
    bg='#F0F3FA'; ink='#15233B'; muted='#47607A'; white='#FFFFFF'; accent='#344DC9'
    root.configure(bg=bg)
    style=ttk.Style(root); style.theme_use('clam')
    default_ui_font=tkfont.Font(root=root,name='StudioDefaultFont',family='Segoe UI',size=10)
    root.option_add('*Font',str(default_ui_font))
    style.configure('TButton',padding=(11,7),foreground=ink,background='#E8EDF8',borderwidth=0)
    style.map('TButton',background=[('disabled','#F0F2F7'),('active','#DBE3F7')])
    style.configure('Primary.TButton',background=accent,foreground=white,font=('Segoe UI',11,'bold'),padding=(14,10))
    style.map('Primary.TButton',background=[('disabled','#E3E8F6'),('active','#273BA9')],foreground=[('disabled','#67768D')])
    style.configure('Horizontal.TProgressbar',troughcolor='#DCE5F6',background='#5974EB',borderwidth=0)
    style.configure('TCombobox',padding=4,fieldbackground=white)
    def label(w,t='',fg=ink,b=white,f=('Segoe UI',10),**kw):
        return tk.Label(w,text=t,fg=fg,bg=b,font=f,anchor='w',**kw)
    hero=tk.Frame(root,bg='#152348',padx=24,pady=14);hero.pack(fill='x')
    label(hero,'GIỌNG ĐỌC VIỆT',white,'#152348',('Segoe UI',22,'bold')).pack(anchor='w')
    label(hero,'Studio lời thoại   /   TIẾNG VIỆT   /   CHẠY TRÊN MÁY','#C8D6F7','#152348',('Segoe UI',10)).pack(anchor='w',pady=(2,0))
    work=tk.Frame(root,bg=bg,padx=18,pady=12);work.pack(fill='both',expand=True)
    work.columnconfigure(0,weight=1);work.columnconfigure(1,minsize=305);work.rowconfigure(0,weight=1)
    left=tk.Frame(work,bg=white,padx=15,pady=13,highlightbackground='#DDE5F3',highlightthickness=1);left.grid(row=0,column=0,sticky='nsew',padx=(0,10))
    right=tk.Frame(work,bg=white,padx=15,pady=13,highlightbackground='#DDE5F3',highlightthickness=1);right.grid(row=0,column=1,sticky='nsew')
    top=tk.Frame(left,bg=white);top.pack(fill='x',pady=(0,8))
    label(top,'01   Kịch bản',ink,white,('Segoe UI',15,'bold')).pack(side='left')
    ttk.Button(top,text='Mở .txt',command=lambda:open_txt()).pack(side='right')
    label(left,'Dán lời thoại vào đây. Xuống dòng trống để tách đoạn.',muted).pack(fill='x',pady=(0,8))
    textwrap=tk.Frame(left,bg='#F7F9FD',highlightbackground='#DDE5F3',highlightthickness=1)
    textwrap.pack(fill='both',expand=True)
    edit=tk.Text(textwrap,wrap='word',undo=True,background='#F7F9FD',foreground=ink,insertbackground=accent,selectbackground='#DCE6FF',selectforeground=ink,font=('Segoe UI',12),relief='flat',padx=12,pady=10,spacing3=3)
    sb=ttk.Scrollbar(textwrap,command=edit.yview);sb.pack(side='right',fill='y')
    edit.configure(yscrollcommand=sb.set);edit.pack(side='left',fill='both',expand=True)
    count=tk.StringVar(value='0 ký tự');label(left,fg=muted,textvariable=count).pack(fill='x',pady=(6,0))
    def record_count(event=None):
        if edit.edit_modified():
            n=len(edit.get('1.0','end-1c'))
            count.set(f'{n:,} ký tự'.replace(',','.'))
            edit.edit_modified(False)
    edit.bind('<<Modified>>',record_count)
    label(right,'02   Giọng & cách đọc',ink,white,('Segoe UI',15,'bold')).pack(fill='x',pady=(0,7))
    voice=tk.StringVar(); preset=tk.StringVar(value='Kể chuyện')
    speed=tk.StringVar(value='0.94');gap=tk.StringVar(value='1.15');gain=tk.StringVar(value='0')
    stab=tk.StringVar(value='Cân bằng');rate=tk.StringVar(value='160');use_script=tk.BooleanVar(value=False)
    status=tk.StringVar(value='Đang nạp model giọng… Lần đầu cần kết nối Internet.')
    pstatus=tk.StringVar(value='Nghe thử trước, rồi mới xuất cả bài.')
    label(right,'Giọng đọc',muted).pack(fill='x')
    chooser=ttk.Combobox(right,state='disabled',textvariable=voice,width=30);chooser.pack(fill='x',pady=(2,7))
    pbox=tk.Frame(right,bg='#EEF2FF',padx=9,pady=8);pbox.pack(fill='x',pady=(0,8))
    pr=tk.Frame(pbox,bg='#EEF2FF');pr.pack(fill='x')
    preview=ttk.Button(pr,text='▶  Nghe thử',style='Primary.TButton',command=lambda:listen_preview(),state='disabled');preview.pack(side='left',fill='x',expand=True)
    stop_audio=ttk.Button(pr,text='Dừng phát',command=lambda:stop_preview(),state='disabled');stop_audio.pack(side='left',padx=(6,0))
    tk.Checkbutton(pbox,text='Đọc thử đoạn đầu kịch bản',variable=use_script,bg='#EEF2FF',fg=ink,activebackground='#EEF2FF',anchor='w',highlightthickness=0).pack(fill='x',pady=(6,0))
    label(pbox,fg=muted,b='#EEF2FF',wraplength=232,justify='left',textvariable=pstatus).pack(fill='x',pady=(1,0))
    label(right,'Cấu hình gợi ý',muted).pack(fill='x',pady=(0,2))
    psel=ttk.Combobox(right,state='readonly',textvariable=preset,values=list(PRESETS),width=20);psel.pack(fill='x',pady=(0,7))
    knobs=tk.Frame(right,bg=white);knobs.pack(fill='x');knobs.columnconfigure(1,weight=1)
    def knob(i,title,var,lo,hi,step):
        label(knobs,title,muted).grid(row=i,column=0,sticky='w',pady=2,padx=(0,8))
        ttk.Spinbox(knobs,from_=lo,to=hi,increment=step,textvariable=var,width=6).grid(row=i,column=1,sticky='e',pady=2)
    knob(0,'Tốc độ ×',speed,.75,1.35,.05)
    knob(1,'Ngắt nghỉ ×',gap,.6,1.8,.1)
    knob(2,'Âm lượng dB',gain,-9,6,1)
    label(knobs,'Độ biến hóa',muted).grid(row=3,column=0,sticky='w',pady=2)
    ttk.Combobox(knobs,state='readonly',textvariable=stab,values=list(TEMP),width=12).grid(row=3,column=1,sticky='e',pady=2)
    label(knobs,'MP3 · kbps',muted).grid(row=4,column=0,sticky='w',pady=2)
    ttk.Combobox(knobs,state='readonly',textvariable=rate,values=['128','160','192'],width=6).grid(row=4,column=1,sticky='e',pady=2)
    foot=tk.Frame(root,bg=white,padx=18,pady=10);foot.pack(fill='x',side='bottom')
    action=tk.Frame(foot,bg=white);action.pack(fill='x')
    export_btn=ttk.Button(action,text='Tạo và lưu MP3',style='Primary.TButton',state='disabled',command=lambda:render_all());export_btn.pack(side='left')
    open_btn=ttk.Button(action,text='Mở tệp vừa xuất',state='disabled',command=lambda:open_last());open_btn.pack(side='left',padx=8)
    cancel_btn=ttk.Button(action,text='Dừng xử lý',state='disabled',command=lambda:abort());cancel_btn.pack(side='right')
    label(foot,fg=muted,textvariable=status,wraplength=790,justify='left').pack(anchor='w',pady=(5,3))
    progress=ttk.Progressbar(foot,maximum=100);progress.pack(fill='x')
    jobs=queue.Queue();cancel=threading.Event();temp=tempfile.TemporaryDirectory(prefix='giong-nghe-thu-')
    cache={};labels={};model=None;busy='load';last=None;player=None;stop_id=None;closing=False
    def preset_changed(event=None):
        x,y,z,k=PRESETS[preset.get()]
        speed.set(str(x));gap.set(str(y));gain.set(str(z));stab.set(k)
        name=next((a for a,b in labels.items() if b==SUGGESTED[preset.get()]),None)
        if name:voice.set(name)
    psel.bind('<<ComboboxSelected>>',preset_changed)
    def open_txt():
        p=filedialog.askopenfilename(filetypes=[('Kịch bản UTF-8','*.txt')])
        if not p:return
        try:t=pathlib.Path(p).read_text(encoding='utf-8-sig')
        except (OSError,UnicodeError) as e:messagebox.showerror('Không đọc được tệp',str(e));return
        if edit.get('1.0','end-1c').strip() and not messagebox.askyesno('Thay kịch bản?','Thay nội dung trong ô bằng tệp vừa chọn?'):return
        edit.delete('1.0','end');edit.insert('1.0',t)
    def settings():
        try:
            a=float(speed.get().replace(',','.'));b=float(gap.get().replace(',','.'));c=float(gain.get().replace(',','.'))
            if not (.75<=a<=1.35 and .6<=b<=1.8 and -9<=c<=6):raise ValueError()
            return b,a,c,int(rate.get()),TEMP[stab.get()]
        except (ValueError,KeyError):
            messagebox.showerror('Thông số không hợp lệ','Tốc độ 0,75–1,35×; ngắt nghỉ 0,6–1,8×; âm lượng −9 tới +6 dB.')
    def stop_preview(say=True):
        nonlocal player,stop_id
        if stop_id is not None:root.after_cancel(stop_id);stop_id=None
        if sys.platform=='win32':
            import winsound
            try:winsound.PlaySound(None,0)
            except RuntimeError:pass
        elif player is not None and player.poll() is None:
            player.terminate()
        player=None;stop_audio.configure(state='disabled')
        if say:pstatus.set('Đã dừng mẫu giọng.')
    def play_sample(path,name):
        nonlocal player,stop_id
        stop_preview(False)
        try:
            with wave.open(str(path),'rb') as wav: ms=int(1000*wav.getnframes()/wav.getframerate())
            if sys.platform=='win32':
                import winsound
                winsound.PlaySound(str(path),winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_NODEFAULT)
            else:
                exe=shutil.which('ffplay')
                if not exe:raise RuntimeError('Không tìm thấy trình phát mẫu trên máy.')
                player=subprocess.Popen([exe,'-nodisp','-autoexit','-loglevel','error',str(path)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            pstatus.set('Đang phát mẫu • '+name)
            stop_audio.configure(state='normal')
            stop_id=root.after(ms+250,lambda:stop_preview(False) or pstatus.set('Đã phát xong mẫu.'))
        except (RuntimeError,OSError,wave.Error) as e:messagebox.showerror('Không phát được mẫu',str(e))
    def sync():
        enabled='normal' if model and labels and not busy else 'disabled'
        preview.configure(state=enabled);export_btn.configure(state=enabled)
        cancel_btn.configure(state='normal' if busy in ('preview','export') else 'disabled')
    def do_work(kind,text,key,dest,s,cache_key=None):
        try:
            result=produce(model,text,key,dest,*s,report=lambda i,n,_:jobs.put(('progress',(kind,i,n))),cancelled=cancel.is_set)
            jobs.put((kind,(result,cache_key)))
        except Cancelled:jobs.put(('cancelled',kind))
        except Exception as e:jobs.put(('error',(kind,str(e))))
    def start(kind,text,key,dest,s,cache_key=None):
        nonlocal busy
        stop_preview(False);cancel.clear();busy=kind;progress['value']=0;sync()
        if kind=='preview':pstatus.set('Đang tạo mẫu của '+key+'…')
        threading.Thread(target=do_work,args=(kind,text,key,dest,s,cache_key),daemon=True).start()
    def listen_preview():
        if busy or not model or voice.get() not in labels:return
        s=settings()
        if not s:return
        try:t=preview_text(edit.get('1.0','end-1c'),use_script.get())
        except ValueError as e:messagebox.showerror('Không đọc được mẫu',str(e));return
        k=labels[voice.get()]; ck=(k,s,t)
        if ck in cache:play_sample(cache[ck],k);return
        start('preview',t,k,pathlib.Path(temp.name)/f'mau_{len(cache):03d}.wav',s,ck)
    def render_all():
        if busy or not model or voice.get() not in labels:return
        t=edit.get('1.0','end-1c').strip()
        if not t:messagebox.showinfo('Thiếu kịch bản','Dán kịch bản vào ô bên trái trước nhé.');return
        s=settings()
        if not s:return
        p=filedialog.asksaveasfilename(title='Lưu lời đọc',defaultextension='.mp3',filetypes=[('MP3','*.mp3'),('WAV','*.wav')],initialfile='loi-doc')
        if p:start('export',t,labels[voice.get()],p,s)
    def open_last():
        if not last:return
        try:
            if sys.platform=='win32':os.startfile(str(last))
            else:messagebox.showinfo('Tệp đã lưu',str(last))
        except OSError as e:messagebox.showerror('Không mở được tệp',str(e))
    def abort():
        cancel.set();status.set('Đang dừng sau đoạn hiện tại…');cancel_btn.configure(state='disabled')
    def init():
        try:jobs.put(('model',engine()))
        except Exception as e:jobs.put(('loaderror',str(e)))
    def refresh():
        nonlocal model,labels,busy,last
        while True:
            try:k,v=jobs.get_nowait()
            except queue.Empty:break
            if k=='progress':
                kind,i,n=v;progress['value']=((i-1)/n*100 if n else 98)
                status.set(f'Đang đọc đoạn {i}/{n}…' if n else 'Đang mã hóa âm thanh…')
                continue
            busy=None
            if closing:temp.cleanup();root.destroy();return
            if k=='model':
                model=v
                labels={str(name):key for name,key in model.list_preset_voices()}
                if labels:
                    chooser.configure(values=list(labels),state='readonly')
                    voice.set(next(iter(labels)));preset_changed();status.set('Sẵn sàng • Xử lý trên máy, không dùng credit.')
                else:status.set('Không có giọng cài sẵn. Kiểm tra kết nối rồi mở lại.')
            elif k=='preview':
                path,key=v;cache[key]=path;play_sample(path,key[0])
                status.set('Mẫu tạm • Không xuất ra thư mục kịch bản.');progress['value']=100
            elif k=='export':
                last=v[0];open_btn.configure(state='normal');progress['value']=100
                status.set('Đã lưu: '+str(last))
            elif k=='cancelled':
                if v=='preview':pstatus.set('Đã dừng tạo mẫu.')
                status.set('Đã dừng xử lý. Tệp cũ không bị ghi đè.');progress['value']=0
            else:
                if k=='error' and v[0]=='preview':pstatus.set('Không tạo được mẫu. Thử lại sau khi kiểm tra giọng.')
                error=v[1] if k=='error' else v
                status.set('Không hoàn thành. '+error[:130]);messagebox.showerror('Lỗi Studio',error)
            sync()
        root.after(100,refresh)
    def close():
        nonlocal closing
        stop_preview(False)
        if busy in ('preview','export'):
            if not messagebox.askyesno('Đóng Studio?','Dừng việc đang chạy và đóng Studio?'):return
            closing=True;abort();return
        temp.cleanup();root.destroy()
    root.protocol('WM_DELETE_WINDOW',close)
    threading.Thread(target=init,daemon=True).start();root.after(100,refresh);root.mainloop()

if __name__=='__main__':
    ap=argparse.ArgumentParser(description='Tạo MP3 hoặc WAV tiếng Việt trên CPU')
    ap.add_argument('--input',type=pathlib.Path,help='Kịch bản TXT UTF-8')
    ap.add_argument('--output',type=pathlib.Path,help='Tệp MP3 hoặc WAV đầu ra (CLI sẽ thay nếu đã có)')
    ap.add_argument('--voice',default='Minh Đức');ap.add_argument('--voices',action='store_true')
    ap.add_argument('--speed',type=float,default=1.0);ap.add_argument('--pause',type=float,default=1.0)
    ap.add_argument('--gain',type=float,default=0);ap.add_argument('--bitrate',type=int,choices=(128,160,192),default=160)
    ap.add_argument('--variation',choices=('steady','balanced','varied'),default='balanced')
    arg=ap.parse_args()
    if arg.voices:
        for label,key in engine().list_preset_voices():print(f'{key}\t{label}')
    elif arg.input or arg.output:
        if not arg.input or not arg.output:ap.error('cần cả --input và --output')
        if not .75<=arg.speed<=1.35 or not .6<=arg.pause<=1.8 or not -9<=arg.gain<=6:ap.error('Thông số ngoài khoảng cho phép')
        result=produce(engine(),arg.input.read_text(encoding='utf-8-sig'),arg.voice,arg.output,arg.pause,arg.speed,arg.gain,arg.bitrate,{'steady':.48,'balanced':.65,'varied':.78}[arg.variation],report=lambda i,n,s:print(f'{i}/{n}: {s}',flush=True))
        print(result)
    else:gui()
