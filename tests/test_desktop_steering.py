"""Owner amendments during the handoff from the writer to Claude Desktop."""
import unittest
from unittest.mock import patch

import test_desktop_batch as fixture
import team_batch
import team_checkpoint as cp


class DesktopSteering(unittest.TestCase):
    def check_handoff(self, boundary):
        case=fixture.DesktopBatch()
        self.addCleanup(case.doCleanups)
        case.setUp()
        note="Keep the final newline"
        original=getattr(team_batch,boundary)

        def amend(run,*args,**kwargs):
            current=case.peer.snapshot()
            if current["state"]=="reviewer" and not current["notes"]:
                cp.steer(case.peer,run.job,note)
            return original(run,*args,**kwargs)

        with patch.object(team_batch,boundary,amend):
            case.launch()
            turn=case.claim()
            self.assertEqual(turn["role"],"reviewer")
            self.assertEqual(fixture.payload(turn["prompt"])["owner_updates"],[note])
            self.assertEqual([p["owner_updates"] for p in case.prompts],[[],[note]])
            self.assertEqual(case.prompts[1]["draft"],"x = 2\n")
            case.submit(turn,"approve","Checked the updated draft")
            final=case.ready(turn,"x = 2\n")
        self.assertEqual([(h["role"],h["version"]) for h in final["history"]],
                         [("writer",0),("writer",1),("reviewer",1)])
        self.assertNotIn("coverage",final)

    def test_amend_before_review_pages(self):
        self.check_handoff("inspect_set")

    def test_amend_after_review_preflight(self):
        self.check_handoff("request")
