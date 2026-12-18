"""Improvement loop: failure intake, proposals, replay, promotion gate."""

from .failures import FailureRecord, FailureStore, classify_failure, redact
from .forward import ForwardReport, WindowStats, forward_validate
from .gate import PromotionGate, PromotionRecord
from .loop import ImprovementLoop, run_demo, run_improvement_evaluation
from .proposals import Proposal, ProposalStore, draft_proposal
from .replay import ReplayCase, ReplayReport, evaluate_replay

__all__ = [
    "FailureRecord",
    "FailureStore",
    "ForwardReport",
    "ImprovementLoop",
    "PromotionGate",
    "PromotionRecord",
    "Proposal",
    "ProposalStore",
    "ReplayCase",
    "ReplayReport",
    "WindowStats",
    "classify_failure",
    "draft_proposal",
    "evaluate_replay",
    "forward_validate",
    "redact",
    "run_demo",
    "run_improvement_evaluation",
]
