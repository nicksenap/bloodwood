import pty,os,time,termios,sys
b=sys.argv[1]
pid,fd=pty.fork()
if pid==0: os.execv(b,[b,'pick'])
time.sleep(.5); canon=termios.tcgetattr(fd)[3]&termios.ICANON
for k in (b'j',b'\x1b[A',b'q'): os.write(fd,k); time.sleep(.2)
out=b''
try:
    while True:
        d=os.read(fd,999)
        if not d: break
        out+=d
except OSError: pass
print(out,'canonical while picking:',bool(canon),'exit',os.waitpid(pid,0)[1])
