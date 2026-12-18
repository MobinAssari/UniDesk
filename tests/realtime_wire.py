"""Optional actual TCP transport smoke test (not ASGI simulation)."""
import asyncio
import json
import socket
import threading
import time
import unittest

import httpx
import uvicorn
import websockets

import test_realtime as suite
import auth


class Wire(unittest.TestCase):
    def test_wire(self):
        fixture = suite.Realtime()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        listener = socket.socket()
        listener.bind(('127.0.0.1',0))
        port=listener.getsockname()[1]
        base=f'http://127.0.0.1:{port}'
        server=uvicorn.Server(uvicorn.Config(fixture.app,log_level='error',access_log=False,ws_max_size=4096,ws_max_queue=4))
        thread=threading.Thread(target=server.run,kwargs={'sockets':[listener]},daemon=True)
        thread.start()
        def shutdown():
            server.should_exit=True
            thread.join(10)
            listener.close()
        self.addCleanup(shutdown)
        until=time.monotonic()+8
        while not server.started and time.monotonic()<until:
            time.sleep(.02)
        self.assertTrue(server.started)
        async def run():
            headers={'Cookie':f'{auth.cookie}={fixture.raw[fixture.b]}'}
            async with websockets.connect(f'ws://127.0.0.1:{port}/api/realtime/class/{suite.RID}',
                 origin=base,additional_headers=headers) as ws:
                await ws.send(fixture.token(fixture.b))
                self.assertEqual(json.loads(await asyncio.wait_for(ws.recv(),5)),{'type':'ready'})
                async with httpx.AsyncClient(trust_env=False,base_url=base,headers={'Origin':base,'X-UD-Page':fixture.token(fixture.a)},cookies={auth.cookie:fixture.raw[fixture.a]}) as client:
                    r=await client.post(f'/api/chat/{suite.RID}/act',json={'op':'send','text':'wire','nonce':'nonce-real-wire-1234'})
                    self.assertEqual(r.status_code,200,r.text)
                self.assertEqual(json.loads(await asyncio.wait_for(ws.recv(),5)),{'type':'changed'})
        asyncio.run(run())

if __name__=='__main__':unittest.main()
