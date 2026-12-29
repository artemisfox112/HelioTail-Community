"""Regression tests for incremental reviews and beta.17 page receipts."""
import json
from contextlib import contextmanager
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import community
import agent_teams
import team_auto
import team_changes as delta
import team_checkpoint as cp


class Review(unittest.TestCase):
    original="".join("line %010d\n"%i for i in range(7000))
    draft=original[:56000]+"new test value\n"+original[56000:]

    def check_coverage(self,a,b):
        # Anything skipped on either side must be identical and in order.
        old=new=0
        pages=delta.pages({"x":a},{"x":b})
        for page in pages:
            self.assertLessEqual(sum(len(json.dumps(d,ensure_ascii=False)) for d in page),delta.PAGE)
            for row in page:
                x,y=row["old_offset"],row["new_offset"]
                self.assertGreaterEqual(x,old)
                self.assertGreaterEqual(y,new)
                self.assertEqual(a[old:x],b[new:y])
                self.assertTrue(a.startswith(row["before"],x))
                self.assertTrue(b.startswith(row["after"],y))
                old=x+len(row["before"])
                new=y+len(row["after"])
        self.assertEqual(a[old:],b[new:])
        return pages

    def test_insert_delete_and_context(self):
        for a,b in [(self.original,self.draft),(self.draft,self.original)]:
            self.assertEqual(len(delta.pages({"x":a},{"x":b},legacy=True)),10)
            pages=self.check_coverage(a,b)
            self.assertEqual(len(pages),1)
            row,=pages[0]
            self.assertEqual(len(row["before"])+len(row["after"]),495)
            self.assertEqual((row["old_offset"],row["new_offset"]),(55880,55880))

    def test_edges_repeated_unicode_crlf_and_moves(self):
        a="строка 🦊\r\n"*9000
        for b in ["start\n"+a,a+"end",a[:-2],a[:950]+"new\r\n"+a[950:],
                  a.replace("🦊","x",1)+a,a[:700]+"X\n"*31000+a[700:],""]:
            self.check_coverage(a,b)
            self.check_coverage(b,a)
        a=self.original
        b="header\n"+a[:3000]+a[8000:]+a[3000:8000]+"tail\n"
        self.check_coverage(a,b)
        self.check_coverage(b,a)
        pages=self.check_coverage(a,"first\n"+self.draft+"last\n")
        self.assertEqual(len(pages),1)
        self.assertEqual(len(pages[0]),3)

    def test_shift_without_line_count_change(self):
        a=self.original
        b="inserted\n"+a[:-16]
        self.assertEqual(len(delta.pages({"x":a},{"x":b},legacy=True)),10)
        for old,new in ((a,b),(b,a)):
            self.assertEqual(len(self.check_coverage(old,new)),1)
        # Two edits in an otherwise identical generated file must stay small.
        repeated="abcde\n"*12000
        edited="first\n"+repeated[6:-6]+"last!\n"
        self.assertEqual(len(self.check_coverage(repeated,edited)),1)

    def test_legacy_reviewer_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp).resolve()
            root=home/"scope"
            root.mkdir()
            path="big.txt"
            (root/path).write_bytes(self.original.encode())
            q=agent_teams.Queue(community.Workspace(root),home/"q.sqlite")
            job=q.start_many([path],"insert one line",rounds=1)
            with q.transaction() as j:
                j["partial"]={path:self.draft}
            seen=[]

            @contextmanager
            def factory(provider,binary,stop):
                class Client:
                    model=provider
                    usage=None
                    def prepare(self):pass
                    def limits(self):return {k:[80,time.time()+900] for k in ("week","5h")}
                    def ask(self,text):
                        data=json.loads(text.rsplit("\n",1)[1])
                        page=data["changes"]
                        if "drafts" in data:
                            return '{"edits":[]}'
                        n=page["number"]
                        seen.append(n)
                        if n==1:
                            return '{"decision":"revise","reason":"first page","files":["big.txt"]}'
                        if n==2 and len(seen)==2:
                            raise ConnectionResetError()
                        return '{"decision":"approve","reason":"ok"}'
                yield Client()

            def run():
                return team_auto.Run(q,job,{"Codex":True,"Gemini":True},factory)

            pages=delta.pages
            with patch.object(delta,"pages",lambda a,b,**kw:pages(a,b,legacy=True)):
                run().run()
            with q.transaction() as j:
                self.assertEqual(j["stage"],"ConnectionResetError")
                self.assertEqual(j["coverage"]["next"],2)
                j["coverage"]={k:v for k,v in j["coverage"].items() if k!="layout"}  # beta.17 had no layout marker
            snapshot=q.snapshot()
            cp.resume(run(),snapshot).run()
            final=q.snapshot()
            self.assertEqual(final["state"],"limit",final["stage"])
            self.assertIn("first page",final["feedback"])
            self.assertEqual(seen,[1,2]+list(range(2,11)))
            self.assertEqual(final["page_credit"],snapshot["page_credit"])


if __name__=="__main__":
    unittest.main()
