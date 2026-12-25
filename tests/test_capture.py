import os, subprocess, sys, pathlib, tempfile, threading, unittest
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import main

class CaptureTests(unittest.TestCase):
    def test_alias_bypasses_broken_pactl(self):
        class FakeCapture:
            def __init__(self,source,session): self.source=source
            def read(self,size,stop,timeout): return bytes(size)
        with patch.object(main,'audio_tools_ready',return_value=True), patch.object(main,'audio_session',return_value=({},'/tmp/test',True)), patch.object(main,'Capture',FakeCapture), patch.object(main,'pulse_command',side_effect=AssertionError('pactl should not be needed')):
            capture, first=main.start_capture(threading.Event())
            self.assertEqual(capture.source,'@DEFAULT_MONITOR@')
            self.assertEqual(len(first),2048)

    def test_monitor_fallback_and_no_microphone(self):
        results=[('', 'failed get-default-sink'), ('Default Sink: alsa_output.test',''), ('1 alsa_input.mic module s16le\n2 alsa_output.test.monitor module s16le','')]
        with patch.object(main,'pulse_command',side_effect=results):
            self.assertEqual(main.candidate_monitors({})[0],['alsa_output.test.monitor'])
        with patch.object(main,'pulse_command',side_effect=[('', 'failed'),('', 'failed'),('1 alsa_input.mic module s16le','')]):
            self.assertEqual(main.candidate_monitors({})[0],[])

    def test_process_reads_partial_pcm(self):
        with tempfile.TemporaryDirectory() as d:
            tool=pathlib.Path(d)/'fake_parec'
            tool.write_text('#!'+sys.executable+'\nimport os,time\nos.write(1,b"\\x01"*1000)\ntime.sleep(.02)\nos.write(1,b"\\x02"*1048)\n')
            tool.chmod(0o755)
            with patch.object(main,'tool_path',return_value=str(tool)):
                c=main.Capture('@DEFAULT_MONITOR@',{})
                try:
                    self.assertEqual(c.read(2048,threading.Event()),b'\x01'*1000+b'\x02'*1048)
                finally:c.close()

    def test_stderr_visible_on_capture_failure(self):
        with tempfile.TemporaryDirectory() as d:
            tool=pathlib.Path(d)/'fake_parec'
            tool.write_text('#!'+sys.executable+'\nimport sys\nprint("Connection refused",file=sys.stderr)\nsys.exit(1)\n')
            tool.chmod(0o755)
            with patch.object(main,'tool_path',return_value=str(tool)):
                c=main.Capture('@DEFAULT_MONITOR@',{})
                try:
                    with self.assertRaisesRegex(RuntimeError,'Connection refused'):
                        c.read(2048,threading.Event())
                finally:c.close()

    def test_cancel_prevents_capture(self):
        stop=threading.Event();stop.set()
        with patch.object(main,'audio_tools_ready',return_value=True), patch.object(main,'audio_session',return_value=({},'/tmp/test',True)), patch.object(main,'Capture',side_effect=AssertionError('cancelled')):
            self.assertEqual(main.start_capture(stop),(None,None))

if __name__=='__main__':unittest.main()
