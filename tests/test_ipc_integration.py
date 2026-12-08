"""Exercise real pypresence 4.6.2 serialization with simulated IPC streams."""
import asyncio
import json
import struct
import unittest
from unittest.mock import patch
from test_macos_reconnect import Manager, ns, A, B
from pypresence import Presence

class Writer:
    def __init__(self, reader, events):
        self.reader, self.events = reader, events
        self.client = None
    def write(self, frame):
        op, n = struct.unpack('<II', frame[:8])
        data = json.loads(frame[8:8+n])
        if op == 0:
            self.client = data['client_id']
            self.events.append(('connect', self.client))
            reply = {'cmd': 'DISPATCH', 'evt':'READY', 'data':{}}
        else:
            self.events.append(('update' if data['args'].get('activity') else 'clear', self.client))
            reply = {'cmd':'SET_ACTIVITY', 'evt':None, 'nonce':data['nonce'], 'data':{}}
        raw = json.dumps(reply).encode()
        self.reader.feed_data(struct.pack('<II', 1, len(raw))+raw)
    def close(self):
        self.events.append(('close', self.client))
        self.reader.feed_eof()
    async def wait_closed(self): pass

class Integration(unittest.TestCase):
    def test_real_pypresence_switch(self):
        events = []
        async def create_reader_writer(rpc, path):
            rpc.sock_reader = asyncio.StreamReader()
            rpc.sock_writer = Writer(rpc.sock_reader, events)
        fake = ns['Presence']
        ns['Presence'] = Presence
        m = Manager()
        try:
            with patch('pypresence.baseclient.get_ipc_path', return_value='simulated'), patch.object(Presence, 'create_reader_writer', create_reader_writer):
                m.update_presence(A)
                self.assertEqual(m._connected_client_id,'111')
                m.update_presence(B)
                self.assertEqual(m._connected_client_id,'222')
                m.update_presence(None)
                m.update_presence(A)
                self.assertEqual(m._connected_client_id,'111')
                m.close()
                self.assertEqual(events,[
                    ('connect','111'),('update','111'),('clear','111'),('close','111'),
                    ('connect','222'),('update','222'),('clear','222'),('close','222'),
                    ('connect','111'),('update','111'),('clear','111'),('close','111')])
        finally:
            m.close()
            ns['Presence'] = fake

if __name__ == '__main__': unittest.main(verbosity=2)
