import asyncio, pathlib, struct, sys, threading, unittest, zlib
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import main
from test_headphones import DEVICE

def packet(connected):
    p=bytearray(78)
    p[0:2]=bytes((0x11,0xc0))
    p[32]=0x20 if connected else 0x04
    p[74:]=struct.pack('<I',zlib.crc32(b'\xa1'+p[:74]))
    return bytes(p)

class AutoJackTests(unittest.TestCase):
    def test_input_crc_and_jack_bit(self):
        self.assertIs(main.jack_from_report(packet(True)),True)
        self.assertIs(main.jack_from_report(packet(False)),False)
        self.assertIsNone(main.jack_from_report(packet(True)[:-1]))
        invalid=bytearray(packet(True));invalid[32]=0
        self.assertIsNone(main.jack_from_report(invalid))
        self.assertIsNone(main.jack_from_report(bytes(10)))
    def test_stable_state_and_timeout(self):
        j=main.JackReader.__new__(main.JackReader)
        j.fd=42;j.state=None;j.candidate=None;j.changed_at=0;j.last_valid=0
        for value,when,expected in [(False,0,None),(False,.1,False),(True,.12,False),(True,.22,True),(False,.23,True),(False,.34,False)]:
            with patch.object(main.os,'read',side_effect=[packet(value),BlockingIOError()]),patch.object(main.time,'monotonic',return_value=when):
                self.assertIs(j.poll(),expected)
        with patch.object(main.os,'read',side_effect=BlockingIOError()),patch.object(main.time,'monotonic',return_value=2):
            with self.assertRaises(RuntimeError):j.poll()
    def test_live_switch_both_ways_with_separate_volumes(self):
        stop=threading.Event();reports=[];route_updates=[]
        class FakeJack:
            def __init__(self,*args):self.states=iter([False,False,True,False])
            def poll(self):return next(self.states)
            def close(self):pass
        def record(fd,p):
            reports.append(p)
            if sum(x[0]==0x17 for x in reports)>=3:stop.set()
        encoder=main.Encoder()
        with patch.object(main,'Encoder',return_value=encoder),patch.object(main,'JackReader',FakeJack),patch.object(main,'open_device',return_value=(DEVICE,42)),patch.object(main,'write',side_effect=record),patch.object(main.os,'close'):
            main.audio_worker(DEVICE['id'],18,False,stop,route='auto',route_volumes=lambda r:{'speaker':67,'headphones':8}[r],route_report=lambda r,v:route_updates.append((r,v)))
        self.assertEqual([x[5] for x in reports if x[0]==0x17],[2,0x24,2])
        self.assertEqual(route_updates,[('speaker',67),('headphones',8),('speaker',67)])
        self.assertEqual([x[21:25] for x in reports if x[0]==0x11],[bytes([0,0,0,67]),bytes(4),bytes([8,8,0,0]),bytes(4),bytes([0,0,0,67]),bytes(4)])
    def test_no_gain_and_independent_volume_validation(self):
        async def run():
            p=main.Plugin()
            try:
                self.assertFalse((await p.start_audio(DEVICE['id'],60,gain=125))['ok'])
                self.assertFalse((await p.set_audio_volume(80,'speaker'))['ok'])
                self.assertTrue((await p.set_audio_volume(67,'speaker'))['ok'])
                self.assertFalse((await p.set_audio_volume(80,'headphones'))['ok'])
                self.assertTrue((await p.set_audio_volume(40,'speaker'))['ok'])
                self.assertTrue((await p.set_audio_volume(8,'headphones'))['ok'])
                self.assertEqual((await p.status())['route_volumes'],{'speaker':40,'headphones':8})
            finally:await p._unload()
        asyncio.run(run())

if __name__=='__main__': unittest.main()
