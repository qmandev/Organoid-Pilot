"""Types text into the VM through QEMU's monitor (sendkey), US layout. Usage: typeinto.py 'text' [--enter]"""
import socket, sys, time, os
SPECIAL = {" ": "spc", ".": "dot", ":": "shift-semicolon", ";": "semicolon", "\\": "backslash", "/": "slash",
           "-": "minus", "_": "shift-minus", "=": "equal", ",": "comma", "'": "apostrophe", '"': "shift-apostrophe"}
def key(c):
    if c.isdigit() or ("a" <= c <= "z"): return c
    if "A" <= c <= "Z": return "shift-" + c.lower()
    return SPECIAL[c]
text = sys.argv[1]
keys = [key(c) for c in text] + (["ret"] if "--enter" in sys.argv else [])
s = socket.socket(socket.AF_UNIX); s.connect(os.path.expanduser("~/winvm/monitor.sock")); time.sleep(0.2); s.recv(65536)
for k in keys:
    s.sendall(f"sendkey {k}\n".encode()); time.sleep(0.06)
time.sleep(0.3); s.close(); print(f"typed {len(text)} characters")
