"""Smoke test for Phase 1 HeuristicPolicy running full matches on OfflinePrepSimulator."""

from pathlib import Path

from autostronghold.env import OfflinePrepSimulator
from autostronghold.policy import HeuristicConfig, HeuristicPolicy
from autostronghold.schema import KnowledgeBase, enumerate_legal_actions


def test_heuristic_completes_offline_episode() -> None:
    kb = KnowledgeBase.load(Path("data/processed/stronghold_kb.json"))
    env = OfflinePrepSimulator(kb=kb, max_rounds=8)
    policy = HeuristicPolicy(kb=kb, config=HeuristicConfig(exploration_eps=0.1, seed=42))

    state = env.reset(mode_id="mode_single_8", seed=42)
    policy.on_episode_start()

    steps = 0
    terminated = False
    while not terminated and steps < 500:
        legal = enumerate_legal_actions(state)
        assert legal, "Legal actions should never be empty before termination"
        action = policy.select_action(state, legal)
        res = env.step(action)
        state = res.state
        terminated = res.terminated
        steps += 1

    assert terminated
    assert state.global_state.round_num >= 2
    assert len(state.board_units) > 0
