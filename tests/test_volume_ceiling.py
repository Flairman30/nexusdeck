import asyncio, pathlib, sys, unittest
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import main
from test_headphones import DEVICE

class VolumeCeiling(unittest.TestCase):
    def test_limits_on_start_and_live_update(self):
        async def run():
            p=main.Plugin()
            try:
                with patch.object(main,'scan',return_value=[DEVICE.copy()]),patch.object(main,'audio_worker') as worker:
                    self.assertFalse((await p.start_audio(DEVICE['id'],80))['ok'])
                    self.assertFalse((await p.start_audio(DEVICE['id'],80,route='headphones'))['ok'])
                    self.assertFalse((await p.start_audio(DEVICE['id'],67,route='auto',speaker_volume=80))['ok'])
                    self.assertTrue((await p.start_audio(DEVICE['id'],79,route='speaker',speaker_volume=79,headphone_volume=8))['ok'])
                    await p.stop_audio()
                    self.assertEqual(worker.call_args.args[1],79)
                    self.assertEqual((await p.status())['route_volumes'],{'speaker':79,'headphones':8})
                    self.assertFalse((await p.set_audio_volume(80,'speaker'))['ok'])
                    self.assertTrue((await p.set_audio_volume(79,'speaker'))['ok'])
            finally:await p._unload()
        asyncio.run(run())

if __name__=='__main__':unittest.main()
