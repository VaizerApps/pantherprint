#!/usr/bin/python3
# GPL-3.0-only — isolated SANE worker
import ctypes as C
import json, sys, os, signal, time
from pathlib import Path
from contextlib import contextmanager
I=C.c_int; P=C.c_void_p
class Device(C.Structure):
    _fields_=[(x,C.c_char_p) for x in ('name','vendor','model','type')]
class Range(C.Structure):
    _fields_=[(x,I) for x in ('min','max','quant')]
class Constraint(C.Union):
    _fields_=[('strings',C.POINTER(C.c_char_p)),('words',C.POINTER(I)),('range',C.POINTER(Range))]
class Option(C.Structure):
    _fields_=[('name',C.c_char_p),('title',C.c_char_p),('desc',C.c_char_p),('type',I),('unit',I),('size',I),('cap',I),('constraint_type',I),('constraint',Constraint)]
class Params(C.Structure):
    _fields_=[(x,I) for x in ('format','last_frame','bytes_per_line','pixels_per_line','lines','depth')]
DL=C.POINTER(C.POINTER(Device))
class SaneError(RuntimeError): pass
class Unavailable(SaneError): pass
class Sane:
    def __init__(self):
        try: self.s=C.CDLL('libsane.so.1')
        except OSError as e: raise Unavailable(str(e)) from e
        for n,a,r in [('init',[C.POINTER(I),P],I),('get_devices',[C.POINTER(DL),I],I),('open',[C.c_char_p,C.POINTER(P)],I),('close',[P],None),('exit',[],None),('strstatus',[I],C.c_char_p),('get_option_descriptor',[P,I],C.POINTER(Option)),('control_option',[P,I,I,P,C.POINTER(I)],I),('start',[P],I),('get_parameters',[P,C.POINTER(Params)],I),('read',[P,P,I,C.POINTER(I)],I),('cancel',[P],None)]:
            f=getattr(self.s,'sane_'+n); f.argtypes=a; f.restype=r
        self.h=P()
    def check(self,rc,label):
        if rc: raise SaneError(f'{label}: {self.s.sane_strstatus(rc).decode(errors="replace")} ({rc})')
    @contextmanager
    def opened(self,dev):
        self.check(self.s.sane_init(C.byref(I()),None),'sane_init')
        try:
            ds=DL(); self.check(self.s.sane_get_devices(C.byref(ds),0),'sane_get_devices')
            self.check(self.s.sane_open(os.fsencode(dev),C.byref(self.h)),'sane_open')
            try: yield self
            finally:
                try: self.s.sane_cancel(self.h)
                finally: self.s.sane_close(self.h)
        finally: self.s.sane_exit()
    def option(self,name):
        count=I(); self.check(self.s.sane_control_option(self.h,0,0,C.byref(count),None),'option count')
        if not 0<count.value<=4096: raise SaneError('Invalid option count')
        for j in range(1,count.value):
            p=self.s.sane_get_option_descriptor(self.h,j)
            if p and p.contents.name==name.encode() and not p.contents.cap&32: return j,p.contents
        return None,None
    def choices(self,name):
        j,o=self.option(name)
        if o is None: return []
        if o.type==3 and o.constraint_type==3:
            a=o.constraint.strings; result=[]
            for k in range(4096):
                if not a[k]: return result
                result.append(a[k].decode(errors='replace'))
            raise SaneError('Invalid string list')
        if o.type in (1,2) and o.constraint_type==2:
            a=o.constraint.words; n=a[0]
            if not 0<=n<=4096: raise SaneError('Invalid word list')
            return [a[k]/(65536 if o.type==2 else 1) for k in range(1,n+1)]
        if o.type in (1,2) and o.constraint_type==1:
            r=o.constraint.range.contents; scale=65536 if o.type==2 else 1
            return [v for v in (75,100,150,200,300,400,600,1200) if r.min<=v*scale<=r.max and (not r.quant or (v*scale-r.min)%r.quant==0)]
        return []
    def get(self,name):
        j,o=self.option(name)
        if o is None or not 0<o.size<=65536: return None
        if o.type==3: b=C.create_string_buffer(o.size)
        elif o.type in (1,2) and o.size==4: b=I()
        else: return None
        self.check(self.s.sane_control_option(self.h,j,0,C.byref(b),None),name)
        return b.value.decode(errors='replace') if o.type==3 else b.value/(65536 if o.type==2 else 1)
    def set(self,name,value,required=True):
        j,o=self.option(name)
        if o is None:
            if required: raise SaneError('Missing option: '+name)
            return
        if self.get(name)==value: return
        if not o.cap&1: raise SaneError('Read-only option: '+name)
        if o.type==3 and 0<o.size<=65536: b=C.create_string_buffer(str(value).encode(),o.size)
        elif o.type in (1,2) and o.size==4: b=I(round(value*(65536 if o.type==2 else 1)))
        else: raise SaneError('Unsupported option: '+name)
        info=I(); self.check(self.s.sane_control_option(self.h,j,1,C.byref(b),C.byref(info)),name)
        if info.value&1 and required: raise SaneError('Inexact option: '+name)
    def options(self):
        result={}
        for key,name in [('modes','mode'),('sources','source'),('dpis','resolution')]:
            vals=self.choices(name); current=self.get(name)
            result[key]=vals or ([current] if current is not None else [])
        for key,name in [('x','br-x'),('y','br-y')]:
            j,o=self.option(name)
            result[key]=o.constraint.range.contents.max/(65536 if o.type==2 else 1) if o is not None and o.unit==3 and o.constraint_type==1 else None
        if not result['dpis']: raise SaneError('No resolution option')
        return result
    def scan(self,req,folder):
        from PIL import Image
        if req['source']: self.set('source',req['source'])
        if req['mode']: self.set('mode',req['mode'])
        self.set('resolution',req['dpi'])
        for axis,size in zip(('x','y'),req.get('size') or []):
            j,o=self.option('br-'+axis)
            if o is not None and o.unit==3 and o.constraint_type==1:
                scale=65536 if o.type==2 else 1; maximum=o.constraint.range.contents.max/scale
                self.set('tl-'+axis,0,False); self.set('br-'+axis,min(size,maximum),False)
        total=0
        for page in range(200):
            rc=self.s.sane_start(self.h)
            if rc==7 and req['adf'] and page: return
            self.check(rc,'sane_start')
            p=Params(); self.check(self.s.sane_get_parameters(self.h,C.byref(p)),'parameters')
            if p.format not in (0,1) or not p.last_frame or p.depth not in (1,8) or (p.format==1 and p.depth!=8): raise SaneError('Unsupported frame format/depth')
            channels=3 if p.format==1 else 1; row=(p.pixels_per_line*channels*p.depth+7)//8
            if not 0<row<=p.bytes_per_line<=10000000 or p.pixels_per_line>40000000: raise SaneError('Invalid row size')
            data=bytearray(); buf=C.create_string_buffer(65536); n=I()
            while True:
                rc=self.s.sane_read(self.h,buf,len(buf),C.byref(n))
                if not 0<=n.value<=len(buf): raise SaneError('Invalid read size')
                if rc not in (0,5): self.check(rc,'sane_read')
                data.extend(buf.raw[:n.value])
                if len(data)>128*1024*1024 or total+len(data)>256*1024*1024 or len(data)//p.bytes_per_line*p.pixels_per_line>40000000: raise SaneError('Scan size limit')
                if rc==5: break
                if not n.value: time.sleep(.02)
            h,rem=divmod(len(data),p.bytes_per_line)
            if not h or rem or (p.lines>=0 and h!=p.lines): raise SaneError('Incomplete image')
            mode='RGB' if channels==3 else ('1' if p.depth==1 else 'L')
            im=Image.frombytes(mode,(p.pixels_per_line,h),bytes(data),'raw','1;I' if p.depth==1 else mode,p.bytes_per_line,1)
            path=folder/f'page{page+1:04d}.png'; im.save(path); im.close(); total+=path.stat().st_size
            if total>256*1024*1024: raise SaneError('Batch size limit')
            if not req['adf']: return
        raise SaneError('Page limit reached')
def main():
    signal.signal(signal.SIGTERM,lambda *_: (_ for _ in ()).throw(InterruptedError('Cancelled')))
    req=json.loads(sys.argv[1]); folder=Path(sys.argv[2])
    # Reserve the original stdout exclusively for the JSON protocol.
    # Native SANE backends may write diagnostics directly to file descriptor 1,
    # including during sane_exit or C-library shutdown.
    sys.stdout.flush()
    with os.fdopen(os.dup(1), 'w', encoding='utf-8') as protocol:
        os.dup2(2, 1)
        api=Sane()
        result=None
        with api.opened(req['dev']):
            if req['action']=='options': result=api.options()
            else: api.scan(req,folder)
        if result is not None:
            print(json.dumps(result),file=protocol,flush=True)
if __name__=='__main__':
    try: main()
    except Unavailable as e: print(str(e),file=sys.stderr); sys.exit(42)
    except Exception as e: print(str(e),file=sys.stderr); sys.exit(1)
