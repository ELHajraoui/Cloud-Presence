"""Transport and helper tests without requiring OS Unix socket permission."""
import json
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_macos_reconnect import cloud_rpc

def frame(op,data):
    raw=json.dumps(data).encode()
    return struct.pack("<II",op,len(raw))+raw

class Socket:
    def __init__(self, refused=False):
        self.refused=refused
        self.closed=False
        self.sent=[]
        self.incoming=bytearray(frame(1,{"evt":"READY"}))
    def settimeout(self, timeout): pass
    def connect(self,path):
        if self.refused: raise ConnectionRefusedError(61,"Connection refused")
    def close(self): self.closed=True
    def sendall(self,data):
        op,size=struct.unpack("<II",data[:8])
        body=json.loads(data[8:])
        self.sent.append((op,body))
        if op==1:
            self.incoming.extend(frame(3,{"ping":1}))
            self.incoming.extend(frame(1,{"nonce":"unrelated","cmd":"SET_ACTIVITY"}))
            self.incoming.extend(frame(1,{"nonce":body["nonce"],"cmd":"SET_ACTIVITY","evt":None}))
    def recv(self,count):
        count=min(count,3)
        result=self.incoming[:count]
        del self.incoming[:count]
        return bytes(result)

class Tests(unittest.TestCase):
    def test_refused_socket_falls_through_and_ack(self):
        stale,live=Socket(True),Socket()
        with patch.object(cloud_rpc,"candidates",return_value=iter(["stale","live"])),patch.object(cloud_rpc.socket,"socket",side_effect=[stale,live]):
            ipc=cloud_rpc.DiscordIPC("111")
            ipc.connect()
            self.assertTrue(stale.closed)
            self.assertEqual(ipc.path,"live")
            ipc.activity({"assets":{"large_text":"Overwatch"}})
            self.assertEqual(live.sent[1][1]["args"]["pid"],os.getpid())
            self.assertEqual(live.sent[2],(4,{"ping":1}))
            ipc.activity(None)
            ipc.close()
            self.assertTrue(live.closed)
    def test_worker_process_session_ids_and_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            script=Path(directory)/"fake_worker.py"
            script.write_text("""import os, json, sys
sys.path.insert(0, """+repr(str(Path(cloud_rpc.__file__).parent))+""")
import cloud_rpc
class Fake:
    def __init__(self,client):
        self.path='discord-ipc-1'
        self.sock,self.w=os.pipe()
        self.client=client
    def connect(self): pass
    def activity(self,data):
        with open(os.environ['CLOUD_TEST_RECORD'],'a') as f:
            f.write(json.dumps([self.client,os.getpid(),data])+'\\n')
    def close(self):
        os.close(self.sock)
        os.close(self.w)
cloud_rpc.DiscordIPC=Fake
sys.exit(cloud_rpc.worker_main(sys.argv[2]))
""")
            record=Path(directory)/"record.jsonl"
            workers=[]
            with patch.dict(os.environ,{"CLOUD_TEST_RECORD":str(record)}):
                for client,game in [("111","Game A"),("222","Game B")]:
                    rpc=cloud_rpc.WorkerRPC(client,command=[sys.executable,str(script)])
                    try:
                        rpc.connect()
                        workers.append(rpc.proc)
                        rpc.update(large_text=game,large_image="steam",start=12345)
                        rpc.clear()
                    finally:
                        rpc.close()
            rows=[json.loads(line) for line in record.read_text().splitlines()]
            self.assertNotEqual(workers[0].pid,workers[1].pid)
            self.assertTrue(all(p.poll()==0 for p in workers))
            self.assertEqual(rows[0][1],workers[0].pid)
            self.assertEqual(rows[2][1],workers[1].pid)
            self.assertEqual(rows[2][2]["timestamps"]["start"],12345)
            self.assertIsNone(rows[3][2])
if __name__=="__main__": unittest.main()
