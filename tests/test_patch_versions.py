"""Offline update selection, including patch releases between numbered betas."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import updates


def release(version,language="en"):
    tag="v"+version
    name=f"HelioTail-Community-{version}-x64-{language}.msi"
    asset=dict(name=name,browser_download_url=updates.BASE+tag+"/"+name,
               digest="sha256:"+"a"*64,size=42)
    return dict(tag_name=tag,prerelease="-" in version,assets=[asset])


class PatchVersions(unittest.TestCase):
    def test_numeric_order_and_legacy_keys(self):
        self.assertEqual(updates.version("1.0.0-beta.17"),(1,0,0,1,17))
        self.assertEqual(updates.version("1.0.0"),(1,0,0,3,0))
        chain=["1.0.0-alpha.9","1.0.0-beta.17","1.0.0-beta.18",
               "1.0.0-beta.18.1","1.0.0-beta.18.2","1.0.0-beta.18.10",
               "1.0.0-beta.19","1.0.0-rc.1","1.0.0","1.0.1"]
        for older,newer in zip(chain,chain[1:]):
            with self.subTest(older=older,newer=newer):
                result=updates.select([release(newer),release(older)],older,"en")
                self.assertEqual(result[1],"v"+newer)
                self.assertIsNone(updates.select([release(older),release(newer)],newer,"en"))

    def test_newest_verified_patch_in_requested_language(self):
        newest=release("1.0.0-beta.18.10","ru")
        draft=release("1.0.0-beta.19","ru")
        draft["draft"]=True
        bad_digest=release("1.0.0-beta.18.11","ru")
        bad_digest["assets"][0]["digest"]=None
        wrong_url=release("1.0.0-beta.18.12","ru")
        wrong_url["assets"][0]["browser_download_url"]="https://example.invalid/"
        releases=[draft,newest,bad_digest,release("1.0.0-beta.18.2","ru"),
                  wrong_url,release("1.0.0-beta.18.13","en")]
        result=updates.select(releases,"1.0.0-beta.18.1","ru")
        self.assertEqual(result[1:],("v1.0.0-beta.18.10",
                         "HelioTail-Community-1.0.0-beta.18.10-x64-ru.msi","a"*64,42))

    def test_stable_channel_skips_even_mislabeled_prereleases(self):
        beta=release("1.1.0-beta.18.1")
        beta["prerelease"]=False
        preview=release("1.0.2")
        preview["prerelease"]=True
        releases=[beta,preview,release("1.0.1")]
        self.assertEqual(updates.select(releases,"1.0.0","en")[1],"v1.0.1")

    def test_malformed_tags_cannot_hide_a_valid_patch(self):
        invalid=["1.0.0-beta.18."+suffix for suffix in
                 ("","1.1","01","100000","١","+1","-1","1\n","1/foo")]
        invalid+=["1.0.0-beta..1","1.0.0-beta.018.1","1.0.0.1",
                  "1.0.0-rc.1.2","1.0.0-alpha.1.1","1.0.0-beta.19+build"]
        for value in invalid:
            with self.subTest(value=value), self.assertRaisesRegex(ValueError,"VERSION"):
                updates.version(value)
        releases=[{},None,dict(tag_name=None),dict(tag_name=19),dict(tag_name="1.0.0-beta.19")]
        releases.extend(release(value) for value in invalid)
        releases.append(release("1.0.0-beta.18.1"))
        self.assertEqual(updates.select(releases,"1.0.0-beta.18","en")[1],"v1.0.0-beta.18.1")


if __name__=="__main__":
    unittest.main()
