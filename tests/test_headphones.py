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

    def test_headphone_pcm_limiter(self):
        # Normal-level samples (within -6 dBFS) pass through untouched.
        normal = struct.pack('<5h', -16384, -4096, 0, 4096, 16384)
        self.assertEqual(main.limit_headphone_pcm(normal), normal)
        # Loud peaks and full-scale bass are smoothly compressed below ceiling.
        loud = struct.pack('<6h', -32768, -28000, -20000, 20000, 28000, 32767)
        limited = struct.unpack('<6h', main.limit_headphone_pcm(loud))
        for val in limited:
            self.assertLessEqual(abs(val), main.HP_LIMIT_CEILING)
        # Monotonic and sign-preserving.
        self.assertTrue(limited[0] < limited[1] < limited[2] < 0 < limited[3] < limited[4] < limited[5])
        self.assertGreater(limited[5], main.HP_LIMIT_THRESHOLD)
        self.assertLess(limited[0], -main.HP_LIMIT_THRESHOLD)

    def test_live_headphone_worker_applies_limiter_only_for_headphones(self):
        peak_pcm = struct.pack('<1024h', *([32767, -32768] * 512))
        for route, expect_limited in (('headphones', True), ('speaker', False)):
            seen = []
            stop = threading.Event()
            class FakeCap:
                source = 'fake.monitor'
                def read(self, size, stop_ev, timeout=5): return peak_pcm
                def close(self): pass
            class FakeEnc:
                def encode(self, chunk):
                    seen.append(chunk)
                    return bytes([0x9c]) + bytes(108)
                def close(self): pass
            def record(fd, p):
                if p[0] == 0x17: stop.set()
            with patch.object(main, 'Encoder', return_value=FakeEnc()), \
                 patch.object(main, 'open_device', return_value=(DEVICE, 42)), \
                 patch.object(main, 'start_capture', return_value=(FakeCap(), peak_pcm)), \
                 patch.object(main, 'write', side_effect=record), \
                 patch.object(main.os, 'close'):
                main.audio_worker(DEVICE['id'], 8, True, stop, route=route, expected_key='a')
            self.assertEqual(len(seen), 4)
            encoded_pcm = b''.join(seen)
            if expect_limited:
                self.assertEqual(encoded_pcm, main.limit_headphone_pcm(peak_pcm))
            else:
                self.assertEqual(encoded_pcm, peak_pcm)

    def test_mute_deck_on_headphones_uses_silent_sink_and_restores(self):
        cmds = []
        captured_sources = []
        stop = threading.Event()
        peak_pcm = struct.pack('<1024h', *([1000, -1000] * 512))
        def fake_pulse(args):
            cmds.append(args)
            if args == ['get-default-sink']: return 'alsa_output.deck', ''
            if args[:2] == ['load-module', 'module-null-sink']: return '77', ''
            if args == ['list', 'short', 'sink-inputs']: return '12\t0\t5\tfloat32le', ''
            return '', ''
        class FakeCap:
            source = 'Nexus_Deck_Silent.monitor'
            def read(self, size, stop_ev, timeout=5): return peak_pcm
            def close(self): pass
        def fake_start_capture(stop_ev, src):
            captured_sources.append(src)
            return FakeCap(), peak_pcm
        def record(fd, p):
            if p[0] == 0x17: stop.set()
        encoder = main.Encoder()
        with patch.object(main, 'Encoder', return_value=encoder), \
             patch.object(main, 'open_device', return_value=(DEVICE, 42)), \
             patch.object(main, 'start_capture', side_effect=fake_start_capture), \
             patch.object(main, 'write', side_effect=record), \
             patch.object(main.os, 'close'), \
             patch.object(main, 'pulse_command', side_effect=fake_pulse):
            main.audio_worker(DEVICE['id'], 8, True, stop, route='headphones', expected_key='a', mute_deck_reader=lambda: True)
        self.assertEqual(captured_sources, ['Nexus_Deck_Silent.monitor'])
        self.assertIn(['set-default-sink', 'Nexus_Deck_Silent'], cmds)
        self.assertIn(['move-sink-input', '12', 'Nexus_Deck_Silent'], cmds)
        self.assertIn(['set-default-sink', 'alsa_output.deck'], cmds)
        self.assertIn(['move-sink-input', '12', 'alsa_output.deck'], cmds)
        self.assertIn(['unload-module', '77'], cmds)

    def test_touchpad_dpad_volume_shortcut(self):
        def make_report(tpad, dpad):
            p = bytearray(78)
            p[0], p[1] = 0x11, 0xc0
            p[7] = dpad & 0x0f
            p[9] = 0x02 if tpad else 0x00
            p[32] = 0x20
            p[74:78] = struct.pack('<I', zlib.crc32(b'\xa1' + bytes(p[:74])))
            return bytes(p)
        self.assertEqual(main.volume_shortcut_from_report(make_report(True, 0)), 1)
        self.assertEqual(main.volume_shortcut_from_report(make_report(True, 4)), -1)
        self.assertEqual(main.volume_shortcut_from_report(make_report(False, 0)), 0)
        self.assertEqual(main.volume_shortcut_from_report(make_report(True, 8)), 0)
        self.assertIsNone(main.volume_shortcut_from_report(bytes(10)))

if __name__=='__main__': unittest.main()
