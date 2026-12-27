"""Offline role, consent and checkpoint tests. No CLI, account or network required."""
from contextlib import contextmanager
import json
import math
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import community
from agent_teams import Queue
from team_auto import Run
import team_backlog as backlog
import team_batch as batch
import team_budget as budget
import team_checkpoint as checkpoint
from team_clients import ProviderError
import team_files
import team_handoff
import team_metrics
import team_planner
import team_room as room
import team_usage


class ClaudePool(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        self.root = home / "project"
        self.root.mkdir()
        self.sources = {"one.py": "x=1\n", "two.py": "y=1\n"}
        for path, body in self.sources.items():
            (self.root / path).write_bytes(body.encode())
        self.q = Queue(community.Workspace(self.root), home / "queue.sqlite")
        self.sent = []
        self.remaining = 87
        self.revise = False

    @contextmanager
    def connect(self, provider, binary, stop):
        self.assertEqual(binary, provider)
        case = self

        class Agent:
            usage = dict(inputTokens=3, cachedReadTokens=7, outputTokens=2, totalTokens=12)

            def prepare(self, model="", effort=""):
                self.model = model or provider
                self.effort = effort

            def limits(self):
                left = case.remaining if provider == "Claude" else 90
                return {k: [left, time.time()+900] for k in ("week", "5h")}

            def ask(self, prompt):
                case.sent.append((provider, self.model, self.effort))
                if "Chat history: " in prompt:
                    return "Ready"
                if prompt.startswith("Plan a minimal edit"):
                    return '{"items":[{"path":"one.py","provider":"Claude","task":"Update x"}]}'
                if "Propose a concise implementation plan" in prompt:
                    return '{"content":"Change constants"}'
                data = json.loads(prompt.splitlines()[-1])
                if "drafts" in data:
                    return '{"edits":[]}'
                if "files" in data:
                    if case.revise:
                        case.revise = False
                        return '{"decision":"revise","reason":"retry","files":["one.py"]}'
                    return '{"decision":"approve","reason":"ok"}'
                return json.dumps(dict(content=data["original"].replace("=1", "=2")))

        yield Agent()

    def runner(self, job):
        return Run(self.q, job, {p: p for p in backlog.providers(self.q.snapshot())}, self.connect)

    def test_codex_claude_both_directions(self):
        for writer, reviewer in (("Claude", "Codex"), ("Codex", "Claude")):
            job = self.q.start_many(["one.py"], "edit", writer=writer, reviewer=reviewer)
            self.runner(job).run()
            j = self.q.snapshot()
            self.assertEqual(j["state"], "ready", j["stage"])
            self.assertEqual(j["drafts"], {"one.py": "x=2\n"})
            self.assertEqual((self.root / "one.py").read_bytes(), b"x=1\n")
            self.assertEqual([(h["role"], h["provider"]) for h in j["history"]],
                             [("writer", writer), ("reviewer", reviewer)])
            stats = team_metrics.summary(j)
            self.assertEqual({a["provider"] for a in stats["agents"]}, {"Codex", "Claude"})
            self.assertEqual(stats["tokens"], 24)
            self.assertEqual(team_usage.usage_label(j["history"], "en"), "Tokens: 24")
            self.q.stop(job)

    def test_named_team_chat_queue_and_repeat(self):
        team = [room.member("Plan", "architect", "Claude", "🐼", "haiku"),
                room.member("First", "writer", "Codex", "🦊"),
                room.member("Second", "writer", "Gemini", "🐧"),
                room.member("Merge", "integrator", "Claude", "🐙", "sonnet", "high"),
                room.member("Review", "reviewer", "Codex", "🦉")]
        room.save(self.q, "Team", team)
        self.assertEqual(room.select(self.q, "Team"), team)
        self.assertEqual(room.identity(team[0]), "Plan · Claude / haiku")
        room.discuss(self.q, team, "Merge", "Hi", {"Claude": "Claude"}, 10,
                     threading.Event(), self.connect)
        self.assertEqual(room.history(self.q)["messages"][-1]["model"], "Claude / sonnet / high")
        self.assertEqual(self.sent, [("Claude", "sonnet", "high")])
        j = team_files.prepare(self.q, list(self.sources), "edit", lineup=team, resources=dict(mode="auto"))
        self.assertEqual(backlog.providers(j), {"Claude", "Codex", "Gemini"})
        self.assertIn("Claude", j["forecast"]["key"])
        board = backlog.Board(self.q)
        job = board.enqueue(j)
        session = backlog.Session(board, board.waiting(), {p: p for p in backlog.providers(j)}, self.connect)
        session.run()
        self.assertIsNone(session.error)
        board.inspect(job)
        result = self.q.snapshot()
        self.assertEqual(result["state"], "ready", result["stage"])
        self.assertEqual(result["assignments"], {"one.py": "Codex", "two.py": "Gemini"})
        rows = [r for r in result["history"] if r["provider"] == "Claude"]
        self.assertEqual([r["role"] for r in rows], ["architect", "integrator"])
        self.assertEqual(team_usage.member_label(rows[-1],display=True), "Merge · Claude Code / sonnet / high")
        self.q.stop(job)
        self.assertEqual(backlog.providers(board.repeat(job)), backlog.providers(j))

    def test_split_requires_explicit_opt_in_even_for_auto_balance_and_planning(self):
        sources = {f"{i}.py": "x=1\n" for i in range(8)}
        options = dict(writer="Split", reviewer="Codex", parallel=3)
        for mode in budget.MODES:
            selected = budget.select(sources, "edit", options, dict(mode=mode))
            self.assertEqual(set(selected["assignments"].values()), {"Codex", "Gemini"})
            explicit = dict(options, overrides={"1.py": "Claude"})
            selected = budget.select(sources, "edit", explicit, dict(mode=mode))
            self.assertEqual([k for k, v in selected["assignments"].items() if v == "Claude"], ["1.py"])
        def plan(writer):
            return team_planner.refine([dict(path="one.py", size=4)], "edit", writer, "Claude",
                                       "Claude", 10, threading.Event(), "en", self.connect, self.q)
        with self.assertRaisesRegex(ProviderError, "BAD_PLAN"):
            plan("Split")
        items, receipt = plan("Claude")
        self.assertEqual((items[0]["provider"], receipt["provider"]), ("Claude", "Claude"))

    def test_handoff_requires_explicit_profile_and_is_in_approval_set(self):
        target = room.member("Expert", "writer", "Claude", "🐼", "sonnet", "high")
        self.revise = True
        job = self.q.start_many(["one.py"], "edit", stronger=target)
        self.assertEqual(backlog.providers(self.q.snapshot()), {"Claude", "Codex", "Gemini"})
        self.runner(job).run()
        j = self.q.snapshot()
        self.assertEqual(j["state"], "ready", j["stage"])
        self.assertEqual(j["assignments"]["one.py"], "Claude")
        self.assertIn(("Claude", "sonnet", "high"), self.sent)
        for change in (dict(model="--help"), dict(effort="other"), dict(provider="Unknown")):
            with self.assertRaisesRegex(ValueError, "BAD_HANDOFF"):
                team_handoff.validate(dict(target, **change))
            with self.assertRaises(ValueError):
                room.validate([dict(target, **change), room.member("Check", "reviewer", "Codex", "🦉")])
        with self.assertRaisesRegex(ValueError, "BAD_HANDOFF"):
            team_handoff.validate(dict(target, effort=""))

    def test_legacy_profile_and_checkpoint_do_not_change_scope(self):
        legacy = dict(mode="custom", cap=0, floors={"Codex": 5, "Gemini": 8},
                      alerts={"Codex": 27, "Gemini": 24})
        with self.q.transaction(room=True) as data:
            data["resources"] = legacy
        upgraded = budget.profile(self.q)
        self.assertEqual(upgraded["floors"], dict(legacy["floors"], Claude=0))
        self.assertEqual(upgraded["alerts"], dict(legacy["alerts"], Claude=25))
        original = team_files.prepare(self.q, list(self.sources), "edit", writer="Split")
        original["resources"] = legacy
        board = backlog.Board(self.q)
        job = board.enqueue(original)
        pending = board.waiting()[0]
        self.assertEqual(backlog.providers(pending), {"Codex", "Gemini"})
        self.assertEqual(board.take({job: backlog.stamp(pending)}, threading.Event())["job"], job)
        checkpoint.pause(self.q, job)
        checkpoint.resume(self.runner(job), self.q.snapshot()).run()
        self.assertEqual(self.q.snapshot()["state"], "ready")
        self.assertEqual({p for p, _, _ in self.sent}, {"Codex", "Gemini"})

    def test_claude_floor_stops_before_prompt(self):
        self.remaining = 18
        job = self.q.start_many(["one.py"], "edit", writer="Claude", reviewer="Codex",
                                resources={"floors": {"Claude": 18}})
        self.runner(job).run()
        self.assertEqual(self.q.snapshot()["stage"], "RESERVE_REACHED")
        self.assertEqual(self.sent, [])

    def test_sibling_quota_sample_cannot_replace_the_callers_model_limit(self):
        # Reproduce the parallel preflight order without relying on thread scheduling.
        team = [room.member("First", "writer", "Claude", "🐼", "opus", "high"),
                room.member("Second", "writer", "Claude", "🐙", "sonnet", "high"),
                room.member("Review", "reviewer", "Codex", "🦉")]
        job = self.q.start_many(list(self.sources), "edit", lineup=team, reserve=10)
        run = self.runner(job)
        with self.connect("Claude", "Claude", run) as first, self.connect("Claude", "Claude", run) as second:
            room.prepare(first, team[0])
            room.prepare(second, team[1])
            self.remaining = 11
            first_sample = batch.sample(run, "Claude", first, "writer")
            self.remaining = 90
            batch.sample(run, "Claude", second, "writer")
            prompt = batch.writer_prompt(self.q.snapshot(), self.sources, "one.py")
            with budget.slot(self.q, "Claude", second.limits(), 10):
                with self.assertRaisesRegex(ProviderError, "QUOTA_BUSY"):
                    batch.request(run, first, "Claude", "writer", "one.py", prompt, first_sample)
            self.assertEqual(self.sent, [])
            self.assertEqual(self.q.snapshot()["calls"], 0)
            batch.request(run, first, "Claude", "writer", "one.py", prompt, first_sample)
            self.assertEqual(self.sent, [("Claude", "opus", "high")])

    def test_explicit_repair_provider_missing_stops_queue_before_first_prompt(self):
        expert = room.member("Expert", "writer", "Claude", "🐼", "sonnet", "high")
        board = backlog.Board(self.q)
        board.enqueue(team_files.prepare(self.q, ["one.py"], "edit", stronger=expert))
        bins = {"Codex": "Codex", "Gemini": "Gemini"}
        session = backlog.Session(board, board.waiting(), bins, self.connect)
        session.run()
        self.assertIsNone(session.error)
        self.assertEqual(self.q.snapshot()["stage"], "CHECK_CLI_PATH")
        self.assertEqual(self.sent, [])

    def test_cached_usage_reserved_once_at_exact_cap(self):
        roles = dict(writer="Claude", reviewer="Codex")
        f = team_files.prepare(self.q, ["one.py"], "edit", **roles)["forecast"]
        cap = math.ceil(f["high"] / f["first"]) + 12
        job = self.q.start_many(["one.py"], "edit", **roles, resources=dict(cap=cap-1))
        self.runner(job).run()
        paused = self.q.snapshot()
        self.assertEqual((paused["stage"], paused["calls"]), ("TOKEN_BUDGET", 1))
        checkpoint.resume(self.runner(job), paused, raised_cap=cap).run()
        self.assertEqual(self.q.snapshot()["state"], "ready")
        self.assertEqual([p for p, _, _ in self.sent], ["Claude", "Codex"])
