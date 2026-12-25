import unittest, sys, pathlib, zlib, struct, asyncio
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import main
class Protocol(unittest.TestCase):
    def checkcrc(self,p):
        self.assertEqual(p[-4:],struct.pack('<I',zlib.crc32(b'\xa2'+p[:-4])))
    def test_ds4_feedback(self):
        p=main.feedback_packet(0x09cc,True,rgb=(1,2,3),rumble=(4,5))
        self.assertEqual(len(p),78);self.assertEqual(p[6:11],bytes([4,5,1,2,3]));self.checkcrc(p)
        p=main.feedback_packet(0x05c4,False,rgb=(1,2,3))
        self.assertEqual(len(p),32);self.assertEqual(p[6:9],bytes([1,2,3]))
    def test_dualsense(self):
        p=main.feedback_packet(0xce6,True,rgb=(1,2,3),trigger=30)
        self.assertEqual(len(p),78);self.assertEqual(p[0:3],bytes([0x31,0,0x10]));self.assertEqual(p[47:50],bytes([1,2,3]));self.checkcrc(p)
        p=main.feedback_packet(0xdf2,False,trigger=0)
        self.assertEqual(len(p),63);self.assertEqual(p[11],5);self.assertEqual(p[22],5)
    def test_audio(self):
        e=main.Encoder()
        try:
            frames=[e.encode(main.tone_pcm(i)) for i in range(4)]
            p=main.audio_packet(65538,frames)
            self.assertEqual(len(p),462);self.assertEqual(p[:6],bytes([0x17,0x40,0xa0,2,0,2]));self.assertEqual(p[6:115],frames[0]);self.checkcrc(p)
            self.checkcrc(main.audio_control(True,18))
            self.assertEqual(main.audio_control(False,18)[24],0)
        finally:e.close()
    def test_validation(self):
        with self.assertRaises(ValueError): main.open_device('/dev/null')
        with self.assertRaises(ValueError): main.feedback_packet(0x09cc,True,trigger=20)
        with self.assertRaises(ValueError): main.audio_packet(0,[])
    def test_backend_idle(self):
        async def run():
            p=main.Plugin();await p._main()
            self.assertFalse((await p.status())['active'])
            self.assertFalse((await p.start_audio('/dev/null',20))['ok'])
            await p._unload()
        asyncio.run(run())
if __name__=='__main__':unittest.main()
