"""Improvement loop: failure intake, proposals, replay, promotion gate."""

from .audit import AuditEntry, AuditExport, export_loop_audit, verify_loop_audit
from .cost_per_gain import CostPerGainReport, PricedProposal, cost_per_gain_report
from .proposal_age import ProposalAgeReport, proposal_age_report
from .role_load import RoleLoad, RoleLoadReport, role_load_report
from .promotion_outcomes import PromotionOutcomeReport, promotion_outcome_report
from .case_coverage import CaseCoverageReport, case_coverage_report
from .token_burn import TokenBurnReport, token_burn_report
from .failure_trends import FailureTrendReport, failure_trend_report
from .failures import FailureRecord, FailureStore, classify_failure, redact
from .forward import ForwardReport, WindowStats, forward_validate
from .gate import PromotionGate, PromotionRecord
from .replay_margins import ReplayMargin, ReplayMarginReport, replay_margin_report
from .queue_health import QueueEntry, QueueHealthReport, queue_health
from .loop import ImprovementLoop, run_demo, run_improvement_evaluation
from .persistence import load_loop, loop_from_dict, loop_to_dict, save_loop
from .proposals import Proposal, ProposalStore, draft_proposal
from .replay import ReplayCase, ReplayReport, evaluate_replay
from .window_compare import WindowCompareReport, window_compare_report

__all__ = [
    "AuditEntry",
    "AuditExport",
    "FailureRecord",
    "CaseCoverageReport",
    "CostPerGainReport",
    "PricedProposal",
    "PromotionOutcomeReport",
    "ProposalAgeReport",
    "FailureTrendReport",
    "FailureStore",
    "ForwardReport",
    "ImprovementLoop",
    "PromotionGate",
    "QueueEntry",
    "QueueHealthReport",
    "PromotionRecord",
    "Proposal",
    "ProposalStore",
    "ReplayCase",
    "ReplayMargin",
    "ReplayMarginReport",
    "ReplayReport",
    "RoleLoad",
    "RoleLoadReport",
    "TokenBurnReport",
    "WindowStats",
    "classify_failure",
    "export_loop_audit",
    "failure_trend_report",
    "verify_loop_audit",
    "draft_proposal",
    "evaluate_replay",
    "forward_validate",
    "load_loop",
    "queue_health",
    "case_coverage_report",
    "cost_per_gain_report",
    "promotion_outcome_report",
    "proposal_age_report",
    "replay_margin_report",
    "role_load_report",
    "token_burn_report",
    "loop_from_dict",
    "loop_to_dict",
    "redact",
    "run_demo",
    "save_loop",
    "run_improvement_evaluation",
    "WindowCompareReport",
    "window_compare_report",
]
