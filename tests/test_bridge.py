import asyncio, pathlib, sys, tempfile, threading, unittest, struct, zlib
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import main
from test_headphones import DEVICE

class BridgeTests(unittest.TestCase):
    def test_input_crc_and_touch_limit(self):
        b=bytearray(range(78));b[0]=0x11;b[35]=4
        b[74:]=struct.pack('<I',zlib.crc32(b'\xa1'+b[:74])&0xffffffff)
        result=main.bridge_input(b)
        self.assertEqual(len(result),64)
        self.assertEqual(result[:33],b'\x01'+b[3:35])
        self.assertEqual(result[33],3)
        self.assertEqual(result[-3:],bytes(3))
        b[10]^=1
        self.assertIsNone(main.bridge_input(b))
        self.assertIsNone(main.bridge_input(b'\x01'+bytes(9)))
    def test_output_limits_to_effects(self):
        b=bytearray([255]*32);b[0]=5
        r=main.bridge_output(b)
        self.assertEqual(r[:4],bytes((0x11,0xc0,0,7)))
        self.assertEqual(r[6:13],bytes([255]*7))
        self.assertEqual(r[13:74],bytes(61))
        self.assertEqual(r,main.crc_packet(bytearray(r)))
        b[1]=0xf0
        self.assertIsNone(main.bridge_output(b))
    def test_calibration_reorders_and_validates(self):
        b=bytearray(range(41));b[0]=5
        b[37:]=struct.pack('<I',zlib.crc32(b'\xa3'+b[:37])&0xffffffff)
        r=main.bridge_calibration(b)
        self.assertEqual(len(r),37)
        self.assertEqual(r[7:19],b''.join(b[i:i+2] for i in (7,13,9,15,11,17)))
        b[5]^=1
        with self.assertRaises(ValueError):main.bridge_calibration(b)
    def test_uhid_feature_and_set_reject(self):
        s=main.BridgeSession(DEVICE,b'\x00')
        s.mac=b'\x02\x03\x04\x05\x06\x07'
        events=[]
        s.event=lambda kind,data=b'':events.append((kind,data))
        s.handle(struct.pack('<IIBB',9,42,0x12,0))
        self.assertEqual(events[-1][0],10)
        self.assertEqual(struct.unpack_from('<IHH',events[-1][1]),(42,0,16))
        s.handle(struct.pack('<IIBBH',13,77,0x12,0,4)+bytes(4))
        self.assertEqual(events[-1],(14,struct.pack('<IH',77,5)))
    def test_sink_not_default(self):
        calls=[]
        def pulse(args,session):
            calls.append(args)
            if args[0]=='get-default-sink':
                return ('original' if len(calls)==1 else 'nexus_deck_bridge_'+('61'*6)), ''
            if args[0]=='load-module':return '42',''
            if args[0]=='list':return '12 nexus_deck_bridge_'+('61'*6)+'.monitor other',''
            return '',''
        s=main.BridgeSession(DEVICE,b'\x00')
        with patch.object(main,'pulse_command',side_effect=pulse),patch.object(main.os,'urandom',return_value=b'a'*6),patch.object(main,'audio_session',return_value=({},'',True)):
            s.create_sink()
        self.assertIn(['set-default-sink','original'],calls)
        self.assertEqual(s.module,'42')
    def test_mode_persists_and_fallback(self):
        async def run(path):
            with patch.object(main,'audio_settings_path',return_value=path),patch.object(main,'scan',return_value=[]):
                p=main.Plugin();await p._main()
                try:
                    self.assertEqual((await p.status())['bridge']['mode'],'native')
                    self.assertTrue((await p.configure_bridge('bridge'))['ok'])
                    self.assertFalse((await p.configure_bridge('bad'))['ok'])
                    self.assertFalse((await p.capture_bridge_descriptor())['ok'])
                finally:await p._unload()
                q=main.Plugin();await q._main()
                try:
                    core=q._nexus_backend
                    self.assertEqual((await q.status())['bridge']['mode'],'bridge')
                    await core._reconcile_bridge(DEVICE)
                    self.assertIn('respaldo',core.bridge_message)
                    self.assertFalse(core._bridge_active())
                    self.assertEqual(core.bridge_mode,'bridge')
                    await q.configure_bridge('native')
                    self.assertEqual((await q.status())['bridge']['mode'],'native')
                finally:await q._unload()
        with tempfile.TemporaryDirectory() as tmp:asyncio.run(run(pathlib.Path(tmp)/'audio.json'))
    def test_bridge_audio_isolated(self):
        async def run(path):
            with patch.object(main,'audio_settings_path',return_value=path),patch.object(main,'scan',return_value=[]):
                b=main.Backend();await b._main()
                try:
                    b.bridge_mode='bridge'
                    b.bridge_session=main.BridgeSession(DEVICE,b'\x00')
                    b.bridge_session.sink='nexus_deck_bridge_test'
                    b.bridge_session.ready.set()
                    b.bridge_task=asyncio.create_task(asyncio.sleep(0.01))
                    calls=[]
                    b._start_audio_locked=lambda *a,**kw: (calls.append(a) or {'ok':True})
                    b.jack_state=False
                    await b._reconcile_audio(DEVICE)
                    self.assertEqual(calls[-1][3:6],('nexus_deck_bridge_test.monitor',False,'speaker'))
                    b.jack_state=True
                    await b._reconcile_audio(DEVICE)
                    self.assertEqual(calls[-1][3:6],('nexus_deck_bridge_test.monitor',False,'headphones'))
                finally:await b._unload()
        with tempfile.TemporaryDirectory() as tmp:asyncio.run(run(pathlib.Path(tmp)/'audio.json'))
    def test_bridge_output_preserves_audio_during_rumble(self):
        usb = bytearray(32)
        usb[0], usb[1] = 5, 3  # rumble + LED
        usb[4:11] = bytes((200, 120, 25, 110, 240, 0, 0))
        hp = main.bridge_output(bytes(usb), ('headphones', 32))
        self.assertEqual(hp[:4], bytes((0x11, 0xc0, 0xa0, 0xf3)))
        self.assertEqual(hp[6:13], bytes((200, 120, 25, 110, 240, 0, 0)))
        self.assertEqual(hp[21:25], bytes((32, 32, 0, 0)))
        sp = main.bridge_output(bytes(usb), ('speaker', 40))
        self.assertEqual(sp[:4], bytes((0x11, 0xc0, 0xa0, 0xf3)))
        self.assertEqual(sp[21:25], bytes((0, 0, 0, 40)))

if __name__=='__main__':unittest.main()
