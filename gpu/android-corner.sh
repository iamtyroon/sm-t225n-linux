#!/bin/sh
# Run as root on the tablet: opens the Android system that is still in the "super" partition, read-only, at /tmp/android.
# The driver and its firmware are Samsung's and stay on the tablet; nothing of them is in this repo.
cat >/tmp/lp.py <<'P'
import struct,os
f=open('/dev/disk/by-partlabel/super','rb'); f.seek(12288); b=f.read(65536*2)
magic,maj,mi,hs=struct.unpack_from('<IHHI',b); assert magic==0x414C5030
t=struct.unpack_from('<IIIIIIIIIIII',b,80); T=[t[i:i+3] for i in range(0,12,3)]
E=[struct.unpack_from('<QIQI',b,hs+T[1][0]+i*T[1][2]) for i in range(T[1][1])]
for i in range(T[0][1]):
    e=b[hs+T[0][0]+i*T[0][2]:]; n=e[:36].split(b'\0')[0].decode(); a,x,c,g=struct.unpack_from('<IIII',e,36); at=0; L=[]
    for q in E[x:x+c]:
        L.append(f"{at} {q[0]} linear /dev/disk/by-partlabel/super {q[2]}" if q[1]==0 else f"{at} {q[0]} zero"); at+=q[0]
    print(n,at//2048,'MB'); open(f'/tmp/lp.{n}','w').write('\n'.join(L)+'\n')
P
python3 /tmp/lp.py
for n in system vendor; do dmsetup info a_$n >/dev/null 2>&1 || dmsetup create -r a_$n /tmp/lp.$n; mkdir -p /mnt/a_$n; mountpoint -q /mnt/a_$n || for t in erofs ext4 f2fs; do mount -t $t -o ro /dev/mapper/a_$n /mnt/a_$n 2>/dev/null && { echo "$n is $t"; break; }; done; done
A=/tmp/android; mkdir -p $A
mountpoint -q $A || mount -t tmpfs -o mode=755 none $A
cd $A; mkdir -p system vendor apex/com.android.runtime apex/com.android.vndk.v31 apex/com.android.i18n dev proc sys data/local/tmp linkerconfig tmp
mountpoint -q system || mount --bind /mnt/a_system/system system; mountpoint -q vendor || mount --bind /mnt/a_vendor vendor
mountpoint -q proc || mount -t proc none proc; mountpoint -q sys || mount --rbind /sys sys; mountpoint -q dev || { mount --rbind /dev dev; mount --make-rslave dev; }; mount --make-rslave sys 2>/dev/null
[ -e /dev/mapper/a_system_ext ] || dmsetup create -r a_system_ext /tmp/lp.system_ext; mkdir -p /mnt/a_sext; mountpoint -q /mnt/a_sext || mount -t ext4 -o ro /dev/mapper/a_system_ext /mnt/a_sext
cat >/tmp/ax.py <<'P'
import zipfile,sys,struct
z=zipfile.ZipFile(sys.argv[1])
i=z.getinfo('apex_payload.img'); f=open(sys.argv[1],'rb'); f.seek(i.header_offset); h=f.read(30); n,e=struct.unpack_from('<HH',h,26); print(i.header_offset+30+n+e, i.compress_type)
P
am(){ mountpoint -q $A/apex/$2 && return; o=$(python3 /tmp/ax.py $1); set -- $1 $2 $o; l=$(losetup -f); losetup -r -o $3 $l $1 && mount -o ro $l $A/apex/$2 || echo "no $2 ($3 $4)"; }
am /mnt/a_system/system/apex/com.android.runtime.apex com.android.runtime
am /mnt/a_system/system/apex/com.android.i18n.apex com.android.i18n
v=$(ls /mnt/a_sext/apex/*vndk*v31* 2>/dev/null | head -1); [ -n "$v" ] && am $v com.android.vndk.v31
