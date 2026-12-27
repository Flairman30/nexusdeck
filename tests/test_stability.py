import asyncio, errno, os, pathlib, sys, tempfile, threading, unittest
from unittest.mock import patch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import main
from test_headphones import DEVICE


class StabilityTests(unittest.TestCase):
    def test_write_retries_blocking_io_error(self):
        attempts = []

        def fake_write(fd, data):
            attempts.append(len(data))
            if len(attempts) < 3:
                raise BlockingIOError(errno.EAGAIN, 'busy')
            return len(data)

        with patch.object(main.os, 'write', side_effect=fake_write), \
             patch.object(main.select, 'select', return_value=([], [1], [])):
            main.write_with_timeout(1, b'\x11' * 4, 0.1)
        self.assertEqual(len(attempts), 3)

        with patch.object(main.os, 'write', side_effect=BlockingIOError(errno.EAGAIN, 'busy')), \
             patch.object(main.select, 'select', return_value=([], [], [])):
            with self.assertRaises(BlockingIOError):
                main.write_with_timeout(1, b'\x11' * 4, 0.0)

    def test_stop_audio_allowed_in_bridge_fallback_and_blocked_when_active(self):
        async def run(path):
            with patch.object(main, 'audio_settings_path', return_value=path), \
                 patch.object(main, 'scan', return_value=[]):
                b = main.Backend()
                await b._main()
                try:
                    b.bridge_mode = 'bridge'
                    b.auto_jack = True
                    b.speaker_on = True
                    res = await b.stop_audio()
                    self.assertTrue(res['ok'])
                    self.assertFalse(b.auto_jack)
                    self.assertFalse(b.speaker_on)

                    b.bridge_session = main.BridgeSession(DEVICE, b'\x00')
                    b.bridge_session.ready.set()
                    b.bridge_task = asyncio.create_task(asyncio.sleep(0.5))
                    try:
                        res = await b.stop_audio()
                        self.assertFalse(res['ok'])
                    finally:
                        b.bridge_task.cancel()
                        try:
                            await b.bridge_task
                        except asyncio.CancelledError:
                            pass
                        b.bridge_task = None
                        b.bridge_session = None
                finally:
                    await b._unload()

        with tempfile.TemporaryDirectory() as tmp:
            asyncio.run(run(pathlib.Path(tmp) / 'audio.json'))

    def test_effect_releases_lock_and_guards_conflicts(self):
        async def run(path):
            writes = []
            with patch.object(main, 'audio_settings_path', return_value=path), \
                 patch.object(main, 'scan', return_value=[DEVICE.copy()]), \
                 patch.object(main, 'open_device', side_effect=lambda p: (DEVICE.copy(), os.open('/dev/null', os.O_WRONLY))), \
                 patch.object(main, 'write', side_effect=lambda fd, pkt: writes.append(pkt)):
                b = main.Backend()
                await b._main()
                try:
                    task = asyncio.create_task(b.effect(DEVICE['id'], 'rumble', 40))
                    await asyncio.sleep(0.05)
                    self.assertTrue(b.effect_active)
                    self.assertFalse(b.lock.locked())
                    self.assertFalse((await b.effect(DEVICE['id'], 'rumble', 20))['ok'])
                    self.assertFalse((await b.set_led(DEVICE['id'], 'manual', [1, 2, 3], 50))['ok'])
                    self.assertFalse((await b.start_audio(DEVICE['id'], 10))['ok'])
                    b.effect_stop.set()
                    res = await task
                    self.assertTrue(res['ok'])
                    self.assertFalse(b.effect_active)
                    self.assertEqual(len(writes), 2)
                finally:
                    await b._unload()

        with tempfile.TemporaryDirectory() as tmp:
            asyncio.run(run(pathlib.Path(tmp) / 'audio.json'))

    def test_start_audio_validation_preserves_stop_event(self):
        async def run(path):
            with patch.object(main, 'audio_settings_path', return_value=path), \
                 patch.object(main, 'scan', return_value=[DEVICE.copy()]):
                b = main.Backend()
                await b._main()
                try:
                    original = b.stop_event
                    res = b._start_audio_locked(DEVICE['id'], 10, speaker_volume=999)
                    self.assertFalse(res['ok'])
                    self.assertIs(b.stop_event, original)
                finally:
                    await b._unload()

        with tempfile.TemporaryDirectory() as tmp:
            asyncio.run(run(pathlib.Path(tmp) / 'audio.json'))


if __name__ == '__main__':
    unittest.main()
