# Checks that sway never makes a mouse click of a touch on the outermost row (see tablet.conf), turned as on the tablet.
# Open the idle clock, then as root on the tablet: python3 test-touch-edge.py   The clock must close on the last tap.
import fcntl,os,struct,time
f=os.open('/dev/uinput',os.O_WRONLY); io=lambda n,v:fcntl.ioctl(f,0x40045500|n,v)
for t in(1,3):io(100,t)
io(101,330)
for a in(0,1,47,53,54,57):io(103,a)
io(110,1)
m=[0]*64
for a,v in((0,799),(1,1339),(47,9),(53,799),(54,1339),(57,65535)):m[a]=v
z=[0]*64
os.write(f,struct.pack('80sHHHHI256i',b'fake-two',3,1,1,1,0,*(m+z+z+z))); fcntl.ioctl(f,0x5501); time.sleep(1.5)
def ev(*l):
    for t,c,v in l+((0,0,0),):os.write(f,struct.pack('qqHHi',0,0,t,c,v))
def down(s,k,x,y): ev((3,47,s),(3,57,k),(1,330,1),(3,53,799-y),(3,54,x)); time.sleep(.08)
def up(s): ev((3,47,s),(3,57,-1)); time.sleep(.08)
down(0,1,39,799); down(1,2,600,400); up(0); up(1); time.sleep(.5)
down(0,3,670,300); up(0); time.sleep(1.5)
