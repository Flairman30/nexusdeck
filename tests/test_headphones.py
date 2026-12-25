import asyncio, pathlib, struct, sys, threading, unittest, zlib
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import main

DEVICE=dict(id='/dev/hidraw42',key='a',name='DualShock 4 V2',transport='Bluetooth',pid=0x09cc,writable=True,speaker=True,battery=65,charging='Discharging')

class HeadphoneTests(unittest.TestCase):
    def test_separate_output_and_crc(self):
        frames=[bytes([0x9c])+bytes(108)]*4
        for route, target, hw in [('speaker',2,bytes([0,0,0,8])),('headphones',0x24,bytes([8,8,0,0]))]:
            p=main.audio_control(True,8,True,route)
            self.assertEqual(p[21:25],hw)
            q=main.audio_packet(42,frames,route)
            self.assertEqual(q[5],target)
            for report in (p,q):
                self.assertEqual(report[-4:],struct.pack('<I',zlib.crc32(b'\xa2'+report[:-4])))
            self.assertEqual(main.audio_control(False,8,True,route)[21:25],bytes(4))
    def test_speaker_limit(self):
        self.assertEqual(main.safe_volume('speaker',100),79)
        self.assertEqual(main.safe_volume('speaker',-1),0)
    def test_headphone_worker_updates_both_channels_and_mutes_on_stop(self):
        packets=[];stop=threading.Event()
        def record(fd,p):
            packets.append(p)
            if len(packets)>=3: stop.set()
        encoder=main.Encoder()
        with patch.object(main,'Encoder',return_value=encoder),patch.object(main,'open_device',return_value=(DEVICE,42)),patch.object(main,'write',side_effect=record),patch.object(main.os,'close'):
            main.audio_worker(DEVICE['id'],8,False,stop,volume_reader=lambda:12,route='headphones',expected_key='a')
        self.assertEqual(packets[0][21:25],bytes([8,8,0,0]))
        self.assertEqual(packets[1][21:25],bytes([12,12,0,0]))
        self.assertEqual(packets[2][5],0x24)
        self.assertEqual(packets[-1][21:25],bytes(4))
    def test_rpc_validation_and_route_delivery(self):
        async def run():
            p=main.Plugin()
            try:
                self.assertFalse((await p.start_audio(DEVICE['id'],8,route='bad'))['ok'])
                self.assertFalse((await p.start_audio(DEVICE['id'],8,route='headphones',gain=150))['ok'])
                self.assertFalse((await p.start_audio(DEVICE['id'],8,gain=201))['ok'])
                with patch.object(main,'scan',return_value=[DEVICE.copy()]),patch.object(main,'audio_worker') as worker:
                    self.assertTrue((await p.start_audio(DEVICE['id'],8,route='headphones'))['ok'])
                    await p.stop_audio()
                    self.assertEqual(worker.call_args.args[-4:-2],('headphones',100))
                    self.assertEqual((await p.status())['audio_route'],'headphones')
            finally: await p._unload()
        asyncio.run(run())

if __name__=='__main__': unittest.main()
