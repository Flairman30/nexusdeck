import asyncio, pathlib, sys, tempfile, threading, unittest
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import main

DEVICE=dict(id='/dev/hidraw42',key='a',name='DualShock 4 V2',transport='Bluetooth',pid=0x09cc,writable=True,speaker=True,battery=42,charging='Discharging')

class NewFeatures(unittest.TestCase):
    def test_battery_only_associated_hid_device(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=pathlib.Path(tmp)
            hid=base/'controller'; bat=hid/'power_supply'/'sony'; bat.mkdir(parents=True)
            (bat/'capacity').write_text('42'); (bat/'status').write_text('Charging')
            other=base/'elsewhere'/'BAT0'; other.mkdir(parents=True);(other/'capacity').write_text('99')
            self.assertEqual(main.read_battery(hid,[other]),(42,'Charging'))
            (bat/'capacity').write_text('101')
            self.assertEqual(main.read_battery(hid,[other]),(None,'Unknown'))
    def test_battery_boundaries_and_rgb(self):
        for level, color in [(0,(255,0,0)),(20,(255,0,0)),(21,(240,160,0)),(50,(240,160,0)),(51,(0,220,40)),(100,(0,220,40))]:
            self.assertEqual(main.battery_color(level),color)
        self.assertIsNone(main.battery_color(None))
        self.assertEqual(main.scaled_rgb((255,100,20),50),(128,50,10))
        self.assertFalse(main.valid_rgb([True,0,0]))
        self.assertFalse(main.valid_rgb([256,0,0]))
    def test_game_mode_no_hid_writes(self):
        async def run():
            p=main.Backend();await p._main()
            try:
                with patch.object(main,'scan',return_value=[DEVICE.copy()]),patch.object(main,'open_device',side_effect=AssertionError('auto must not open HID')):
                    self.assertTrue((await p.set_led(DEVICE['id'],'auto',[25,110,240],100))['ok'])
                    self.assertEqual((await p.status())['devices'][0]['led']['mode'],'auto')
                    self.assertFalse(p._apply_led(DEVICE,p._settings(DEVICE)))
            finally: await p._unload()
        asyncio.run(run())
    def test_manual_and_battery_deduplicate_packets(self):
        async def run():
            p=main.Backend();await p._main()
            try:
                with patch.object(main,'scan',return_value=[DEVICE.copy()]),patch.object(main,'open_device',return_value=(DEVICE,5)),patch.object(main,'write') as w,patch.object(main.os,'close'):
                    self.assertTrue((await p.set_led(DEVICE['id'],'battery',[10,20,30],50))['ok'])
                    self.assertEqual(w.call_args.args[1][8:11],bytes((120,80,0)))
                    self.assertFalse(p._apply_led(DEVICE,p._settings(DEVICE)))
                    d=dict(DEVICE,battery=15)
                    self.assertTrue(p._apply_led(d,p._settings(DEVICE)))
                    self.assertEqual(w.call_args.args[1][8:11],bytes((128,0,0)))
                    self.assertTrue((await p.set_led(DEVICE['id'],'manual',[12,34,56],100))['ok'])
                    self.assertEqual(w.call_args.args[1][8:11],bytes((12,34,56)))
                    self.assertEqual(w.call_count,3)
            finally: await p._unload()
        asyncio.run(run())
    def test_audio_preserves_led_and_legacy_fallback(self):
        self.assertEqual(main.audio_control(True,18,True)[3],0xf0)
        self.assertEqual(main.audio_control(True,18,False)[3],0xf3)
        self.assertEqual(main.audio_control(False,0,True)[24],0)
    def test_explicit_source_no_microphone(self):
        for s in ('@DEFAULT_SOURCE@','alsa_input.microphone','bad name.monitor','--device=x.monitor'):
            self.assertFalse(main.valid_source(s))
        self.assertTrue(main.valid_source('alsa_output.pci-1.monitor'))
        self.assertTrue(main.valid_source('@DEFAULT_MONITOR@'))
        class Fake:
            def __init__(self,source,session):self.source=source
            def read(self,size,stop,timeout):return bytes(size)
        with patch.object(main,'audio_session',return_value=({},'/test',True)),patch.object(main,'audio_tools_ready',return_value=True),patch.object(main,'Capture',Fake),patch.object(main,'pulse_command',side_effect=AssertionError('explicit source')):
            c, pcm=main.start_capture(threading.Event(),'alsa_output.pci-1.monitor')
            self.assertEqual(c.source,'alsa_output.pci-1.monitor')
            self.assertEqual(len(pcm),2048)
    def test_live_volume_state_and_validation(self):
        async def run():
            p=main.Backend();await p._main()
            try:
                self.assertTrue((await p.set_audio_volume(25))['ok'])
                self.assertFalse((await p.set_audio_volume(99))['ok'])
                self.assertEqual((await p.status())['audio_volume'],25)
            finally: await p._unload()
        asyncio.run(run())
    def test_audio_worker_volume_updates_without_reopen(self):
        stop=threading.Event(); packets=[]
        def record(fd,packet):
            packets.append(packet)
            if len(packets)>=4: stop.set()
        encoder=main.Encoder()
        with patch.object(main,'Encoder',return_value=encoder),patch.object(main,'open_device',return_value=(DEVICE,9)),patch.object(main,'write',side_effect=record),patch.object(main.os,'close'):
            main.audio_worker(DEVICE['id'],18,False,stop,volume_reader=lambda:25,expected_key='a')
        self.assertEqual(packets[0][24],18)
        self.assertEqual(packets[1][24],25)
        self.assertEqual(packets[2][0],0x17)
        self.assertEqual(packets[-1][24],0)

if __name__=='__main__': unittest.main()
