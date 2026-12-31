import asyncio
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import main

class Detection(unittest.TestCase):
    def test_sysfs_battery_failure_does_not_hide_ds4(self):
        with tempfile.TemporaryDirectory() as tmp:
            node=pathlib.Path(tmp)/'hidraw7'
            (node/'device').mkdir(parents=True)
            (node/'device'/'uevent').write_text('HID_ID=0005:0000054C:000009CC\nHID_NAME=Wireless Controller\n')
            with patch.object(main.glob,'glob',side_effect=lambda pattern: [str(node)] if pattern=='/sys/class/hidraw/hidraw*' else []), patch.object(main,'read_battery',side_effect=RuntimeError('Battery unavailable')),patch.object(main.os,'access',return_value=True):
                report={}
                devices=main.scan(report)
                self.assertEqual(len(devices),1)
                self.assertEqual(devices[0]['name'],'DualShock 4 V2')
                self.assertTrue(devices[0]['speaker'])
                self.assertIsNone(devices[0]['battery'])
                self.assertEqual(report['sony'],1)
    def test_hidraw_fallback_filters_unknown_devices(self):
        with patch.object(main.glob,'glob',side_effect=lambda pattern: ['/dev/hidraw7','/dev/hidraw8'] if pattern=='/dev/hidraw*' else []),patch.object(main,'read_hid_info',return_value=(None,{})),patch.object(main,'ioctl_hid_info',side_effect=[(5,0x054c,0x09cc),(3,0x1234,0x5678)]),patch.object(main,'read_battery',return_value=(None,'Unknown')),patch.object(main.os,'access',return_value=False):
            report={}
            devices=main.scan(report)
            self.assertEqual([d['id'] for d in devices],['/dev/hidraw7'])
            self.assertFalse(devices[0]['writable'])
            self.assertEqual(report,dict(nodes=2,dev_nodes=2,identified=2,sony=1,bridge_hidden=0))
    def test_legacy_loader_class_and_modern_instance(self):
        async def run():
            device=dict(id='/dev/hidraw7',key='a',name='DualShock 4 V2',transport='Bluetooth',pid=0x09cc,writable=True,speaker=True,battery=None,charging='Unknown')
            for holder in (main.Plugin(), main.Plugin):
                try:
                    with patch.object(main,'scan',return_value=[device.copy()]):
                        # Status should work even if Decky did not call _main yet.
                        result=await main.Plugin.status(holder)
                        self.assertEqual(result['devices'][0]['led']['mode'],'auto')
                        self.assertTrue((await main.Plugin.set_led(holder,device['id'],'auto',[25,110,240],100))['ok'])
                        await main.Plugin._main(holder)
                        self.assertIsNotNone(holder._nexus_backend)
                finally:
                    await main.Plugin._unload(holder)
                    self.assertIsNone(holder._nexus_backend)
        asyncio.run(run())
    def test_no_hid_devices_diagnostics(self):
        async def run():
            p=main.Plugin()
            try:
                with patch.object(main.glob,'glob',return_value=[]):
                    self.assertEqual((await p.status())['devices'],[])
                    self.assertIn('Sony: 0',(await p.diagnostics())['message'])
            finally: await p._unload()
        asyncio.run(run())
    def test_detects_xbox_one_s_bluetooth_and_battery(self):
        with tempfile.TemporaryDirectory() as tmp:
            node=pathlib.Path(tmp)/'hidraw9'
            (node/'device').mkdir(parents=True)
            (node/'device'/'uevent').write_text('HID_ID=0005:0000045E:000002FD\nHID_NAME=Xbox Wireless Controller\n')
            with patch.object(main.glob,'glob',side_effect=lambda pattern: [str(node)] if pattern=='/sys/class/hidraw/hidraw*' else []), patch.object(main,'read_battery',return_value=(80,'Discharging')), patch.object(main.os,'access',return_value=True):
                devices=main.scan()
                self.assertEqual(len(devices),1)
                self.assertEqual(devices[0]['name'],'Xbox One S')
                self.assertEqual(devices[0]['transport'],'Bluetooth')
                self.assertEqual(devices[0]['battery'],80)
                self.assertFalse(devices[0]['speaker'])
                self.assertFalse(devices[0]['writable'])

if __name__=='__main__': unittest.main()
