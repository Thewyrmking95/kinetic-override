"""Read values from the game's tweakdb.bin by path, without a name list. Import it, or:
usage: tweakdb_read.py Items.Base_Katana.attacks [more paths]
get(id_or_path, ".field") follows record ids: get(get("Items.Base_Katana.attacks")[0], ".attackName")."""
import struct,zlib,sys
P=r"D:\SteamLibrary\steamapps\common\Cyberpunk 2077\r6\cache\tweakdb_ep1.bin"
b=open(P,"rb").read()
def fnv(s):
    h=0xcbf29ce484222325
    for c in s.encode(): h=((h^c)*0x100000001b3)&(2**64-1)
    return h
def tid(s): return zlib.crc32(s.encode())|(len(s)<<32)
def ext(t,s): return zlib.crc32(s.encode(),t&0xffffffff)|((((t>>32)&0xff)+len(s))<<32)
o=struct.unpack_from("<I",b,16)[0]; n=struct.unpack_from("<I",b,o)[0]
T={}
for i in range(n):
    h,vc,kc,off=struct.unpack_from("<QIII",b,o+4+i*20); T[h]=(vc,kc,off)
def vlq(p):
    c=b[p];p+=1;v=c&0x3f;sh=6
    if c&0x40:
        while 1:
            d=b[p];p+=1;v|=(d&0x7f)<<sh;sh+=7
            if not d&0x80:break
    return (-v if c&0x80 else v),p
def rs(p):
    l,p=vlq(p)
    if l<0:return b[p:p-l].decode("utf8","replace"),p-l
    return b[p:p+2*l].decode("utf-16le"),p+2*l
R={"Float":lambda p:(struct.unpack_from("<f",b,p)[0],p+4),"Int32":lambda p:(struct.unpack_from("<i",b,p)[0],p+4),
 "CName":rs,"String":rs,"TweakDBID":lambda p:(struct.unpack_from("<Q",b,p)[0],p+8)}
def arr(f):
    def g(p):
        c,p=vlq(p);r=[]
        for _ in range(c):
            v,p=f(p);r.append(v)
        return r,p
    return g
for t in("TweakDBID","CName","Float","String"):R["array:"+t]=arr(R[t])
DB={}
for t,f in R.items():
    if fnv(t) not in T: print("no type",t);continue
    vc,kc,off=T[fnv(t)]
    p=off+4;vals=[]
    for _ in range(struct.unpack_from("<I",b,off)[0]):
        v,p=f(p);vals.append(v)
    k=struct.unpack_from("<I",b,p)[0];p+=4;
    for _ in range(k):
        i,x=struct.unpack_from("<Qi",b,p);p+=12;DB[i]=vals[x]
def get(x,s=""):
    return DB.get(ext(x,s) if isinstance(x,int) else tid(x+s))

if __name__ == "__main__":
    for a in sys.argv[1:]:
        print(a, "=", get(a))
