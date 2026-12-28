import asyncio, os, pathlib, sys, tempfile, threading, unittest
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import main
from test_headphones import DEVICE

async def wait_for(predicate,timeout=2):
    end=asyncio.get_running_loop().time()+timeout
    while not predicate():
        if asyncio.get_running_loop().time()>end: raise AssertionError("timeout esperando cambio de audio")
        await asyncio.sleep(.02)

class BackgroundAudio(unittest.TestCase):
    def test_policy(self):
        for auto,speaker,jack,want in [
            (True,False,False,None),(True,False,True,'headphones'),
            (True,False,None,None),(True,True,False,'speaker'),
            (True,True,True,'headphones'),(False,True,True,'speaker'),
            (False,False,True,None)]:
            self.assertEqual(main.desired_audio_route(auto,speaker,jack),want)
    def test_background_starts_and_stops_without_frontend(self):
        async def run(path):
            plugged=[False]; calls=[]; closed=[]
            class Reader:
                def __init__(self,*args):pass
                def poll(self):return plugged[0]
                def close(self):closed.append(True)
            def worker(device,volume,live,stop,*args,**kwargs):
                route=args[5]
                calls.append((route,volume))
                stop.wait(5)
            with patch.object(main,'audio_settings_path',return_value=path),patch.object(main,'scan',return_value=[DEVICE.copy()]),patch.object(main,'open_device',side_effect=lambda path:(DEVICE.copy(),os.open('/dev/null',os.O_RDONLY))),patch.object(main,'JackReader',Reader),patch.object(main,'audio_worker',side_effect=worker):
                p=main.Plugin()
                await p._main()
                core=p._nexus_backend
                try:
                    await wait_for(lambda:core.jack_state is False)
                    self.assertFalse((await p.status())['active'])
                    self.assertTrue((await p.set_audio_volume(25,'headphones'))['ok'])
                    plugged[0]=True
                    await wait_for(lambda:len(calls)==1)
                    self.assertEqual(calls[0],('headphones',25))
                    plugged[0]=False
                    await wait_for(lambda:core.task.done())
                    self.assertFalse((await p.status())['active'])
                    self.assertEqual(len(calls),1)
                    await p.set_audio_volume(50,'speaker')
                    await p.configure_audio(device=DEVICE['id'],speaker_on=True)
                    await wait_for(lambda:len(calls)==2)
                    self.assertEqual(calls[-1],('speaker',50))
                    plugged[0]=True
                    await wait_for(lambda:len(calls)==3)
                    self.assertEqual(calls[-1],('headphones',25))
                    plugged[0]=False
                    await wait_for(lambda:len(calls)==4)
                    self.assertEqual(calls[-1],('speaker',50))
                    await p.configure_audio(device=DEVICE['id'],speaker_on=False)
                    await wait_for(lambda:core.task.done())
                    self.assertFalse((await p.status())['active'])
                    self.assertEqual((await p.status())['route_volumes'],{'speaker':50,'headphones':25})
                finally: await p._unload()
                self.assertTrue(core.jack_task.done())
                self.assertTrue(closed)
        with tempfile.TemporaryDirectory() as tmp: asyncio.run(run(pathlib.Path(tmp)/'audio.json'))
    def test_persist_volumes_and_auto_pref_but_not_speaker(self):
        async def run(path):
            with patch.object(main,'audio_settings_path',return_value=path),patch.object(main,'scan',return_value=[]):
                p=main.Plugin();await p._main()
                await p.set_audio_volume(67,'speaker')
                await p.set_audio_volume(79,'headphones')
                self.assertFalse((await p.set_audio_volume(80,'headphones'))['ok'])
                await p.configure_audio(auto_jack=False)
                await p._unload()
                q=main.Plugin();await q._main()
                try:
                    status=await q.status()
                    self.assertEqual(status['route_volumes'],{'speaker':67,'headphones':79})
                    self.assertFalse(status['auto_jack'])
                    self.assertFalse(status['speaker_on'])
                finally:await q._unload()
        with tempfile.TemporaryDirectory() as tmp: asyncio.run(run(pathlib.Path(tmp)/'audio.json'))
    def test_settings_clamps_invalid_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=pathlib.Path(tmp)/'audio.json'
            path.write_text('{"speaker":255,"headphones":-3,"auto_jack":"bad","mute_deck_on_headphones":"bad"}')
            self.assertEqual(main.load_audio_settings(path),{'speaker':79,'headphones':0,'auto_jack':True,'mute_deck_on_headphones':False})

if __name__=='__main__':unittest.main()
