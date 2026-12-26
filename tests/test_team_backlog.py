"""Durable, owner-approved batches using real SQLite and disposable local projects."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import community
from agent_teams import Queue
from team_auto import Run
from team_backlog import Board, Session, stamp
from team_checkpoint import resume
from team_files import prepare
from team_usage import queue_totals


GOAL = 'Replace exactly ["before","after"]'


class Backlog(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        self.db = home / "queue.sqlite"
        self.root = home / "project"
        self.root.mkdir()
        self.source = self.root / "item.txt"
        self.source.write_text("before private marker")
        self.board = self.open_board()
        self.q = self.board.q

    def open_board(self, root=None):
        return Board(Queue(community.Workspace(root or self.root), self.db))

    def enqueue(self, level=1, **options):
        return self.board.enqueue(prepare(self.q, ["item.txt"], GOAL, **options), level)

    def by_id(self):
        return {r["job"]: r for r in self.board.rows()}

    def test_capacity_includes_active_and_excludes_history(self):
        waiting = [self.enqueue() for _ in range(32)]
        with self.assertRaisesRegex(ValueError, "QUEUE_FULL"):
            self.enqueue()
        with self.assertRaisesRegex(ValueError, "QUEUE_FULL"):
            self.q.start_many(["item.txt"], GOAL)
        self.board.remove(waiting[0])
        active = self.q.start_many(["item.txt"], GOAL)
        with self.assertRaisesRegex(ValueError, "QUEUE_FULL"):
            self.enqueue()
        self.q.stop(active)
        self.enqueue()
        self.assertEqual(len(self.board.waiting()), 32)
        self.assertEqual(self.by_id()[active]["state"], "stopped")

    def test_priority_fifo_and_changes_after_confirmation(self):
        first, second, third = self.enqueue(0), self.enqueue(2), self.enqueue(2)
        self.assertEqual([j["job"] for j in self.board.waiting()], [second, third, first])
        permit = Session(self.board, self.board.waiting(), {})
        self.board.set_priority(first, 2)
        self.board.set_priority(second, 0)
        with self.assertRaisesRegex(ValueError, "BAD_PRIORITY"):
            self.board.set_priority(third, True)
        permit.run()
        self.assertIsNone(permit.error)
        self.assertEqual([r["job"] for r in self.board.rows()], [first, third, second])
        self.assertTrue(all(r["state"] == "ready" for r in self.board.rows()))
        self.assertFalse(self.q.snapshot())
        self.assertEqual(self.source.read_text(), "before private marker")

    def test_restart_and_new_work_do_not_inherit_the_permit(self):
        first = self.enqueue()
        permit = Session(self.board, self.board.waiting(), {})
        later = self.enqueue(2)
        other = self.open_board()
        Session(other, [], {}).run()
        self.assertEqual([j["job"] for j in other.waiting()], [later, first])
        permit.run()
        self.assertEqual(self.by_id()[first]["state"], "ready")
        self.assertEqual([j["job"] for j in other.waiting()], [later])

    def test_changed_approval_cannot_claim(self):
        ident = self.enqueue()
        approved = self.board.waiting()
        approved[0]["goal"] = "different goal"
        session = Session(self.board, approved, {})
        session.run()
        self.assertEqual(session.error, "QUEUE_CHANGED")
        self.assertFalse(self.q.snapshot())
        self.assertEqual(self.board.waiting()[0]["job"], ident)

    def test_pause_between_jobs_leaves_remaining_work_unstarted(self):
        first, second = self.enqueue(), self.enqueue()
        session = Session(self.board, self.board.waiting(), {})
        park = self.board.park

        def finish(ident):
            session.pause.set()
            park(ident)

        with patch.object(self.board, "park", side_effect=finish):
            session.run()
        self.assertIsNone(session.error)
        self.assertEqual(self.by_id()[first]["state"], "ready")
        self.assertEqual([j["job"] for j in self.board.waiting()], [second])

    def test_changed_source_pauses_before_dispatch(self):
        first, second = self.enqueue(), self.enqueue()
        session = Session(self.board, self.board.waiting(), {})
        self.source.write_text("external change")
        with patch("team_backlog.Run") as runner:
            session.run()
            runner.assert_not_called()
        j = self.open_board().q.snapshot()
        self.assertEqual((j["job"], j["state"], j["stage"]), (first, "paused", "STALE_REVISION"))
        self.assertEqual(self.by_id()[second]["state"], "waiting")
        self.assertEqual(self.source.read_text(), "external change")

    def test_changed_tests_invalidate_queued_consent(self):
        test = self.root / "test.py"
        test.write_text("pass")
        self.enqueue(tests=["test.py"])
        session = Session(self.board, self.board.waiting(), {})
        test.write_text("raise AssertionError()")
        with patch("team_backlog.Run") as runner:
            session.run()
            runner.assert_not_called()
        self.assertEqual(self.q.snapshot()["stage"], "TESTS_CHANGED")

    def test_owner_inspection_apply_and_fresh_repeat(self):
        ident = self.enqueue()
        Session(self.board, self.board.waiting(), {}).run()
        board = self.open_board()
        self.assertFalse(board.q.snapshot())
        self.assertEqual(self.source.read_text(), "before private marker")
        board.inspect(ident)
        j = board.q.snapshot()
        self.assertEqual(j["state"], "ready")
        self.assertEqual(j["drafts"], {"item.txt": "after private marker"})
        with self.assertRaisesRegex(ValueError, "NOT_READY"):
            board.q.apply(ident, {"item.txt": "unreviewed"})
        board.q.apply(ident, j["drafts"])
        self.assertEqual(self.source.read_text(), "after private marker")
        self.assertEqual(self.by_id()[ident]["state"], "applied")
        self.assertTrue(self.by_id()[ident]["archived"])
        with self.assertRaisesRegex(ValueError, "QUEUE_CHANGED"):
            board.inspect(ident)
        self.source.write_text("new before")
        repeat = board.repeat(ident)
        self.assertNotEqual(repeat["job"], ident)
        self.assertNotEqual(repeat["revisions"], j["revisions"])
        self.assertEqual((repeat["calls"], repeat["drafts"], repeat["checks"]), (0, {}, []))
        self.assertFalse(board.q.snapshot())
        fresh = board.enqueue(repeat)
        Session(board, board.waiting(), {}).run()
        board.inspect(fresh)
        self.assertEqual(board.q.snapshot()["drafts"], {"item.txt": "new after"})
        self.assertEqual(self.source.read_text(), "new before")

    def test_stop_discards_drafts_and_clear_preserves_waiting(self):
        ident = self.enqueue()
        Session(self.board, self.board.waiting(), {}).run()
        other = self.enqueue()
        self.board.inspect(ident)
        self.q.stop(ident)
        self.assertEqual(self.by_id()[ident]["state"], "stopped")
        with self.q.transaction(board=True) as (_, db):
            body, = db.execute("SELECT body FROM backlog WHERE id=? AND archived=1", (ident,)).fetchone()
            self.assertNotIn("private marker", body)
            self.assertFalse({"backup", "drafts", "runner", "partial", "history", "checks"} & json.loads(body).keys())
        self.open_board().clear_history()
        self.assertEqual(list(self.by_id()), [other])
        self.assertEqual(self.source.read_text(), "before private marker")

    def test_other_project_cannot_inspect_remove_or_clear(self):
        root = self.root.parent / "other"
        root.mkdir()
        (root / "item.txt").write_text("before private marker")
        other = self.open_board(root)
        ident = self.enqueue()
        Session(self.board, self.board.waiting(), {}).run()
        self.assertFalse(other.rows())
        for action in (other.inspect, other.remove, other.repeat):
            with self.assertRaisesRegex(ValueError, "QUEUE_CHANGED"):
                action(ident)
        self.board.inspect(ident)
        self.q.stop(ident)
        other.clear_history()
        self.assertEqual(self.by_id()[ident]["state"], "stopped")

    def test_concurrent_claim_and_recovery_after_interruption(self):
        first, second = self.enqueue(), self.enqueue()
        approved = {j["job"]: stamp(j) for j in self.board.waiting()}
        barrier = threading.Barrier(2)

        def claim(board):
            barrier.wait(timeout=5)
            return board.take(approved, threading.Event())

        with ThreadPoolExecutor(max_workers=2) as pool:
            claims = list(pool.map(claim, [self.board, self.open_board()]))
        self.assertEqual([j["job"] for j in claims if j], [first])
        # Simulate the owning process disappearing between claim and first request.
        board = self.open_board()
        with patch("team_checkpoint.lost", return_value=True):
            status = board.q.call("writer", {"action": "status"})
        self.assertEqual(status["state"], "paused")
        checkpoint = board.q.snapshot()
        self.assertEqual(checkpoint["stage"], "RUN_INTERRUPTED")
        self.assertIsNone(board.take(approved, threading.Event()))
        resume(Run(board.q, first, {}), checkpoint).run()
        self.assertEqual(board.q.snapshot()["state"], "ready")
        board.park(first)
        self.assertEqual([j["job"] for j in board.waiting()], [second])
        self.assertEqual(self.source.read_text(), "before private marker")


class Counts(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(queue_totals([]),(0,0,0))
    def test_mixed(self):
        rows=[{"archived":x,"state":s} for x,s in [(False,"waiting"),(False,"paused"),(False,"ready"),(True,"applied"),(True,"stopped")]]
        self.assertEqual(queue_totals(iter(rows)),(3,1,2))
    def test_history(self):
        self.assertEqual(queue_totals([{"archived":True,"state":"waiting"}]),(0,0,1))
