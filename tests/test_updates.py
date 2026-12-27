import asyncio, io, json, pathlib, sys, tempfile, unittest, urllib.error
from unittest.mock import patch, MagicMock
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import main

def release(tag,**overrides):
    return {'tag_name':tag,'draft':False,'prerelease':False,'assets':[{'name':'NexusDeck.zip'}],**overrides}

class Updates(unittest.TestCase):
    def test_repository_validation(self):
        self.assertEqual(main.normalize_repository('https://github.com/example/NexusDeck.git/'),'example/NexusDeck')
        self.assertEqual(main.normalize_repository('example/NexusDeck'),'example/NexusDeck')
        for invalid in ('http://github.com/a/b','https://evil.test/a/b','https://github.com@evil.test/a/b','https://github.com/a/b?x=1','a/..','a/b/extra','a/b#c','/a/b',''):
            self.assertIsNone(main.normalize_repository(invalid))
    def test_compare_and_trusted_url(self):
        m=main.release_result('example/NexusDeck','0.2.6',release('v0.2.10',html_url='https://evil.test'))
        self.assertEqual(m['state'],'available')
        self.assertEqual(m['latest'],'0.2.10')
        self.assertEqual(m['release_url'],'https://github.com/example/NexusDeck/releases/tag/v0.2.10')
        for tag in ('v0.2.6','v0.2.5'):
            self.assertEqual(main.release_result('example/NexusDeck','0.2.6',release(tag))['state'],'current')
        for invalid in ('v0.2.7-test','../x','v00.2.7'):
            with self.assertRaises(ValueError): main.release_result('example/NexusDeck','0.2.6',release(invalid))
        with self.assertRaises(ValueError): main.release_result('example/NexusDeck','0.2.6',release('v0.2.7',prerelease=True))
        self.assertFalse(main.release_result('example/NexusDeck','0.2.6',release('v0.2.7',assets=[]))['has_zip'])
    def test_fetch_endpoint_and_error_handling(self):
        opener=MagicMock()
        opener.open.return_value.__enter__.return_value.read.return_value=json.dumps(release('v0.2.7')).encode()
        with patch('urllib.request.build_opener',return_value=opener):
            self.assertEqual(main.fetch_latest_release('example/NexusDeck','0.2.6')['state'],'available')
            request=opener.open.call_args.args[0]
            self.assertEqual(request.full_url,'https://api.github.com/repos/example/NexusDeck/releases/latest')
            self.assertEqual(opener.open.call_args.kwargs['timeout'],8)
            for code in (404,403,429):
                err=urllib.error.HTTPError(request.full_url,code,'error',{},io.BytesIO(b''))
                opener.open.side_effect=err
                try:
                    with self.assertRaises(RuntimeError): main.fetch_latest_release('example/NexusDeck','0.2.6')
                finally:
                    err.close()
    def test_no_repo_no_network_persist_and_manual_check(self):
        async def run(path):
            expected=main.release_result('example/NexusDeck','0.2.6',release('v0.2.10'))
            with patch.object(main,'package_metadata',return_value={'version':'0.3.2'}),patch.object(main,'audio_settings_path',return_value=path),patch.object(main,'scan',return_value=[]),patch.object(main,'fetch_latest_release',return_value=expected) as fetch:
                p=main.Plugin();await p._main()
                try:
                    self.assertFalse((await p.check_updates())['ok'])
                    fetch.assert_not_called()
                    self.assertFalse((await p.configure_updates('https://evil.test/a/b'))['ok'])
                    r=await p.configure_updates('https://github.com/example/NexusDeck')
                    self.assertTrue(r['ok']);self.assertEqual(r['state'],'available')
                    self.assertEqual((await p.status())['updates']['latest'],'0.2.10')
                    self.assertTrue((await p.check_updates())['ok'])
                    fetch.assert_called_once()
                    self.assertEqual(json.loads(path.with_name('update-settings.json').read_text()),{'repository':'example/NexusDeck'})
                finally: await p._unload()
                q=main.Plugin();await q._main()
                try:self.assertEqual((await q.status())['updates']['repository'],'example/NexusDeck')
                finally:await q._unload()
        with tempfile.TemporaryDirectory() as tmp: asyncio.run(run(pathlib.Path(tmp)/'audio.json'))
    def test_publisher_overrides_user_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=pathlib.Path(tmp)/'update.json';path.write_text('{"repository":"unofficial/other"}')
            self.assertEqual(main.load_update_repository(path,{'update_repository':'official/nexus'}),('official/nexus',True))
            self.assertEqual(main.load_update_repository(path,{}),('unofficial/other',False))

if __name__=='__main__':unittest.main()
