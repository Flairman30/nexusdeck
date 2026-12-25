"""Regression: Bluetooth controllers may be hosted by UHID (BlueZ userspace HID)."""
import pathlib, sys, tempfile, unittest, asyncio
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import main

class UhidDetection(unittest.TestCase):
    def test_real_and_bridge_devices_share_uhid_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            nodes=[]
            # A real Bluetooth DS4 V2, Nexus' USB bridge and another unrelated
            # USB HID device can all have virtual/misc/uhid in their sysfs path.
            for i,bus,phys in [(7,5,'11:22:33:44:55:66'),(8,3,main.BRIDGE_PHYS),(9,3,'other/virtual'),(10,5,None)]:
                dest=root/'devices'/'virtual'/'misc'/'uhid'/f'{bus:04X}:054C:09CC.{i:04X}'
                dest.mkdir(parents=True)
                (dest/'uevent').write_text(f'HID_ID={bus:04X}:0000054C:000009CC\nHID_UNIQ=controller-{i}\n'+(f'HID_PHYS={phys}\n' if phys is not None else ''))
                node=root/'class'/'hidraw'/f'hidraw{i}'
                node.mkdir(parents=True)
                (node/'device').symlink_to(dest,target_is_directory=True)
                nodes.append(str(node))
            with patch.object(main.glob,'glob',side_effect=lambda p:nodes if p=='/sys/class/hidraw/hidraw*' else []),patch.object(main,'read_battery',return_value=(65,'Discharging')),patch.object(main.os,'access',return_value=True):
                report={}
                devices=main.scan(report)
                self.assertEqual({d['id'] for d in devices},{'/dev/hidraw7','/dev/hidraw9','/dev/hidraw10'})
                self.assertEqual({d['id'] for d in devices if d['speaker']},{'/dev/hidraw7','/dev/hidraw10'})
                self.assertEqual(report['sony'],3)
                self.assertEqual(report['identified'],4)
                self.assertEqual(report['bridge_hidden'],1)

if __name__=='__main__':unittest.main()
