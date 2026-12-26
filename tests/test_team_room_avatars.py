"""Profile pictures stay local, bounded and independent of the source file."""
import base64
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
import team_avatar as avatar
import team_room
from team_auto import Run
import test_team_room


class Pictures(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"my picture"

    def test_formats(self):
        for fmt in ("PNG","JPEG","WEBP"):
            with self.subTest(fmt=fmt):
                im=Image.new("RGB",(340,160),"red")
                im.paste("blue",(90,0,250,160))
                exif=Image.Exif()
                exif[270]="PRIVATE"
                exif[274]=6
                im.save(self.path,fmt,exif=exif)
                token=avatar.load(self.path)
                self.path.unlink()
                out=avatar.decode(token)
                self.assertEqual(out.size,(112,112))
                self.assertFalse(out.getexif())
                self.assertEqual(out.getpixel((0,0))[3],0)
                self.assertGreater(out.getpixel((56,56))[2],240)
                self.assertNotIn(b"PRIVATE",base64.b64decode(token[4:]))

    def test_rotation_and_alpha(self):
        im=Image.new("RGBA",(120,120),(20,30,40,120))
        im.paste("red",(0,0,120,60))
        exif=Image.Exif()
        exif[274]=6
        im.save(self.path,"PNG",exif=exif)
        out=avatar.decode(avatar.load(self.path))
        self.assertEqual(out.getpixel((25,56))[3],120)
        self.assertEqual(out.getpixel((87,56))[0],255)

    def test_invalid_images(self):
        self.path.write_bytes(b"not an image")
        with self.assertRaises(ValueError):
            avatar.load(self.path)
        im=Image.new("RGB",(160,150))
        im.save(self.path,"GIF")
        with self.assertRaises(ValueError):
            avatar.load(self.path)
        im.save(self.path,"PNG",save_all=True,append_images=[Image.new("RGB",im.size,"blue")])
        with self.assertRaises(ValueError):
            avatar.load(self.path)
        im.save(self.path,"PNG")
        for key in ("MAX_PIXELS","MAX_BYTES"):
            with patch.object(avatar,key,1), self.assertRaises(ValueError):
                avatar.load(self.path)
        for token in ("png:!", "png:"+"a"*72001, "png:"+base64.b64encode(self.path.read_bytes()).decode()):
            with self.assertRaises(ValueError):
                avatar.decode(token)

    def test_private_and_deduplicated(self):
        case=test_team_room.Rooms()
        case.setUp()
        self.addCleanup(case.doCleanups)
        Image.new("RGB",(80,100),"blue").save(self.path,"PNG")
        token=avatar.load(self.path)
        case.team[1]["avatar"]=token
        team_room.save(case.q,"Team",case.team)
        self.path.unlink()
        self.assertEqual(team_room.select(case.q,"Team"),case.team)
        case.chat("Fox")
        case.chat("Fox")
        (case.project/"x.txt").write_text("unchanged")
        job=case.q.start_many(["x.txt"],"edit",lineup=case.team,rounds=1)
        Run(case.q,job,case.bins,case.client).run()
        self.assertEqual(case.q.snapshot()["state"],"ready")
        self.assertFalse(any(token in text or str(self.path) in text for text in case.sent))
        with case.q.transaction(room=True) as db:
            self.assertEqual(len(db["pictures"]),1)
        team_room.select(case.q,"Team",remove=True)
        self.assertEqual(team_room.history(case.q)["messages"][-1]["avatar"],token)
        team_room.clear(case.q)
        with case.q.transaction(room=True) as db:
            self.assertNotIn("pictures",db)
