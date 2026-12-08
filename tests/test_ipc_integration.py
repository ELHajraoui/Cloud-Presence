"""Real local Unix sockets, a simulated Discord server, real child PIDs."""
import json
import os
import socket
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from test_macos_reconnect import Manager, A, B, cloud_rpc

def read_exact(conn, n):
    data = bytearray()
    while len(data) < n:
        chunk = conn.recv(n-len(data))
        if not chunk:
            raise EOFError
        data.extend(chunk)
    return bytes(data)

def read_frame(conn):
    op,n = struct.unpack("<II",read_exact(conn,8))
    return op,json.loads(read_exact(conn,n))

def send_frame(conn, op, data):
    body=json.dumps(data).encode()
    frame=struct.pack("<II",op,len(body))+body
    # Fragment the response to exercise exact reads.
    conn.sendall(frame[:3])
    conn.sendall(frame[3:])

class Server:
    def __init__(self, path):
        self.server=socket.socket(socket.AF_UNIX)
        self.server.bind(path)
        self.server.listen()
        self.server.settimeout(.1)
        self.events=[]
        self.stopped=False
        self.drop_next=False
        self.error=None
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()
    def run(self):
        while not self.stopped:
            try: conn,_=self.server.accept()
            except socket.timeout: continue
            except OSError: return
            try:
                with conn:
                    conn.settimeout(3)
                    op,data=read_frame(conn)
                    assert op==0
                    client=data["client_id"]
                    self.events.append(("connect",client))
                    send_frame(conn,1,{"cmd":"DISPATCH","evt":"READY","data":{}})
                    while True:
                        op,data=read_frame(conn)
                        assert op==1
                        args=data["args"]
                        self.events.append(("update" if args["activity"] else "clear",client,args))
                        if self.drop_next:
                            self.drop_next=False
                            break
                        send_frame(conn,3,{"ping":"test"})
                        assert read_frame(conn)==(4,{"ping":"test"})
                        send_frame(conn,1,{"cmd":"SET_ACTIVITY","nonce":"unrelated","evt":None})
                        send_frame(conn,1,{"cmd":"SET_ACTIVITY","nonce":data["nonce"],"evt":None,"data":{}})
            except (EOFError,ConnectionResetError,BrokenPipeError): pass
            except Exception as exc:
                self.error=exc
                return
    def close(self):
        self.stopped=True
        self.server.close()
        self.thread.join(4)

class Integration(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="cp-")
        self.addCleanup(self.temp.cleanup)
        self.env=patch.dict(os.environ,{"XDG_RUNTIME_DIR":self.temp.name,"TMPDIR":self.temp.name})
        self.env.start()
        self.addCleanup(self.env.stop)
        # Leave an actual refused socket at index 0.
        try:
            stale=socket.socket(socket.AF_UNIX)
        except PermissionError:
            self.skipTest("Unix sockets blocked in this test environment")
        stale.bind(os.path.join(self.temp.name,"discord-ipc-0"))
        stale.close()
        self.server=Server(os.path.join(self.temp.name,"discord-ipc-1"))
        self.addCleanup(self.server.close)
        real=cloud_rpc.WorkerRPC
        self.factory=patch.object(cloud_rpc,"WorkerRPC",side_effect=lambda client:real(client,command=[sys.executable,cloud_rpc.__file__]))
        self.factory.start()
        self.addCleanup(self.factory.stop)
        self.m=Manager()
        self.addCleanup(self.m.close)
    def test_stale_socket_and_game_switch(self):
        self.m.update_presence(A)
        first=self.m.rpc.proc.pid
        self.m.update_presence(A)
        self.assertEqual(self.m.rpc.proc.pid,first)
        self.m.update_presence(B)
        second=self.m.rpc.proc.pid
        self.assertNotEqual(first,second)
        self.m.update_presence(None)
        self.assertIsNone(self.m.rpc)
        self.assertEqual([(e[0],e[1]) for e in self.server.events],[
            ("connect","111"),("update","111"),("update","111"),("clear","111"),
            ("connect","222"),("update","222"),("clear","222")])
        updates=[e[2] for e in self.server.events if e[0]=="update"]
        self.assertEqual([x["pid"] for x in updates],[first,first,second])
        self.assertEqual(updates[-1]["activity"]["assets"]["large_text"],"Game B")
        self.assertIsNone(self.server.error)
    def test_closed_pipe_reconnect(self):
        self.m.update_presence(A)
        first=self.m.rpc.proc.pid
        start=self.m.current_game_start_time
        self.server.drop_next=True
        self.m.update_presence(A)
        self.assertIsNone(self.m.rpc)
        self.m.update_presence(A)
        self.assertNotEqual(self.m.rpc.proc.pid,first)
        self.assertEqual(self.m.current_game_start_time,start)
        self.assertIsNone(self.server.error)

if __name__=="__main__":
    unittest.main(verbosity=2)
