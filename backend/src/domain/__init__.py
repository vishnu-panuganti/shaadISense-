"""Core ShaadiSense domain logic.

This package contains the single source of constraint rules plus the models they
operate on. Optimiser, validator, and manual-move validation must all call into
`constraints.py` rather than reimplementing rules.
"""

from .optimizer import AssignmentUnit, OptimizationResult, OptimizerConfig, optimize
from .reoptimizer import ReoptimizationResult, reoptimize
from .models import (
    Assignment,
    ConstraintResult,
    Guest,
    GuestType,
    Plan,
    PlanContext,
    ProposedMove,
    RSVP,
    SoftScoreResult,
    Table,
    Venue,
    ValidationReport,
    build_context,
)

__all__ = [
    "Assignment",
    "AssignmentUnit",
    "ConstraintResult",
    "Guest",
    "GuestType",
    "OptimizationResult",
    "OptimizerConfig",
    "Plan",
    "PlanContext",
    "ProposedMove",
    "RSVP",
    "ReoptimizationResult",
    "SoftScoreResult",
    "Table",
    "Venue",
    "ValidationReport",
    "build_context",
    "optimize",
    "reoptimize",
]
