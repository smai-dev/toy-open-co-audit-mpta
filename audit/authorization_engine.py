"""Quantifier-free authorization of Toy Open Co-Audit actions.

The rulesets, grants, party affiliations and revision catalogue are immutable
PYTHON configuration data. Training runs and approval slots are symbolic.
Every policy comparison is a CVC5 Boolean term over the CURRENT State.

The specifier constructs fixed SMT sets and semantics.py
handles functional guards, updates and frame conditions. No SMT quantifiers,
policy-record datatypes, wildcard matching or request dispatch are used here.
"""
from __future__ import annotations

from utils import (
    mk_and,
    mk_or,
    mk_eq,
    mk_set_member,
)


def is_principal(spec, principal_id):
    """
    Check whether the identity belongs to the set of known principals.

    Principal(u) ≜ u ∈ Principals

    SMT encoding:
        SET_MEMBER(u, Principals)

    Where:
        u          : Symbolic principal identifier
        Principals : Fixed set of principal IDs
    """
    return mk_set_member(
        spec.solver,
        principal_id,
        spec.principal_id_set,
    )


def is_operator(spec, principal_id):
    """
    Check whether a known principal has operator permission.

    Operator(u) ≜ Principal(u) ∧ u ∈ Operators

    Where:
        Operators : Fixed set of operator IDs
    """
    s = spec.solver

    return mk_and(s, [
        is_principal(spec, principal_id),
        mk_set_member(s, principal_id, spec.operator_id_set),
    ])


def is_approver(spec, principal_id):
    """
    Check whether a known principal has approval permission.

    Approver(u) ≜ Principal(u) ∧ u ∈ Approvers

    Where:
        Approvers : Fixed set of approver IDs
    """
    s = spec.solver

    return mk_and(s, [
        is_principal(spec, principal_id),
        mk_set_member(s, principal_id, spec.approver_id_set),
    ])


def has_operator_access(spec, actor, run):
    """
    Check whether an operator may manage the selected training run.

    OperatorAccess(u, t) ≜
        Operator(u)
        ∧ ⋁_{p ∈ Parties} (
            Owner(t) = p ∧ u ∈ Operatorsₚ
          )

    Where:
        u          : Symbolic principal identifier
        t          : Symbolic training run record
        Parties    : Fixed treaty party identifiers
        Owner(t)   : Owner of training run t
        Operatorsₚ : Fixed set of operators affiliated with party p

    Party affiliation is immutable configuration data. The finite
    disjunction is expanded over the precomputed per-party sets.
    No SMT quantifiers are introduced.
    """
    s = spec.solver
    d = spec.d

    by_party = [
        mk_and(s, [
            mk_eq(s, d.run_owner(run), s.mkString(party)),
            mk_set_member(s, actor, operators),
        ])
        for party, operators in spec.operators_by_party.items()
    ]

    return mk_and(s, [
        is_operator(spec, actor),
        mk_or(s, by_party),
    ])


def configuration_belongs_to_run(spec, run, configuration_id):
    """
    Check whether a revision belongs to the selected training run.

    Belongs(t, c) ≜
        ⋁_{r ∈ RunIDs} (ID(t) = r ∧ c ∈ Configurationsᵣ)

    Where:
        t               : Symbolic training run record
        c               : Symbolic configuration identifier
        RunIDs          : Fixed training run identifiers
        Configurationsᵣ : Fixed revision IDs belonging to run r

    The disjunction is expanded over the immutable run catalogue.
    No SMT quantifiers are introduced.
    """
    s = spec.solver
    d = spec.d

    return mk_or(s, [
        mk_and(s, [
            mk_eq(s, d.run_id(run), s.mkString(run_id)),
            mk_set_member(s, configuration_id, configurations),
        ])
        for run_id, configurations in spec.configurations_by_run.items()
    ])


def _approval_is_eligible(spec, run, approval, alive, *, fresh):
    """
    Check whether an approval is eligible for the selected training run.

    EligibleApproval(t, a, l, f) ≜
        l
        ∧ Approved(a)
        ∧ Run(a) = ID(t)
        ∧ Approver(Issuer(a))
        ∧ Belongs(t, Configuration(a))
        ∧ (¬f ∨ Configuration(a) = CurrentConfiguration(t))

    Where:
        t        : Symbolic training run record
        a        : Symbolic approval record
        l        : Symbolic approval-slot liveness flag
        f        : Fixed Boolean freshness requirement
        Issuer(a): Principal that issued approval a

    If fresh=False, revision freshness is not checked.
    Party affiliation is checked separately by HasApprovals.
    No SMT quantifiers are introduced.
    """
    s = spec.solver
    d = spec.d

    # --------------------------------------------------------
    # 1. Basic approval eligibility conditions
    # --------------------------------------------------------

    conditions = [
        alive,
        d.approval_approved(approval),
        mk_eq(s, d.approval_training_run(approval), d.run_id(run)),
        is_approver(spec, d.approval_issuer(approval)),
        configuration_belongs_to_run(
            spec, run, d.approval_configuration(approval),
        ),
    ]

    # --------------------------------------------------------
    # 2. Optional configuration freshness condition
    #
    # Configuration(a) = CurrentConfiguration(t)
    # --------------------------------------------------------

    if fresh:
        conditions.append(
            mk_eq(
                s,
                d.approval_configuration(approval),
                d.run_current_configuration(run),
            )
        )

    return mk_and(s, conditions)


def has_approvals(spec, state, run, *, required_parties, fresh):
    """
    Check whether every required treaty party has an eligible approval.

    HasApprovals(S, t, R, f) ≜
        ⋀_{p ∈ R} PartyApproved(S, t, p, f)

    Where:
        PartyApproved(S, t, p, f) ≜
            ⋁_{i=0}^{N-1} (
                EligibleApproval(t, Approvalᵢ, Liveᵢ, f)
                ∧ Issuer(Approvalᵢ) ∈ Approversₚ
            )

        S          : Current symbolic state
        t          : Training run being evaluated
        R          : Fixed required party identifiers
        f          : Fixed Boolean freshness requirement
        N          : Number of bounded approval slots
        Approversₚ : Fixed set of approvers affiliated with party p

    Unlike a minimum approval count, each named party must be represented.
    Multiple approvals from the same party cannot replace a missing party.

    The conjunction and disjunction are finite expansions. An empty R
    contributes True; an empty approval tuple contributes False for each
    required party. No SMT quantifiers are introduced.
    """
    s = spec.solver
    d = spec.d

    # --------------------------------------------------------
    # 1. Evaluate each finite approval slot once
    #
    # Eligible(i) ≜ EligibleApproval(t, Approvalᵢ, Liveᵢ, f)
    # --------------------------------------------------------

    eligible = [
        _approval_is_eligible(spec, run, approval, live, fresh=fresh)
        for approval, live in zip(state.approvals, state.approval_live)
    ]

    # --------------------------------------------------------
    # 2. Require an eligible approval from every named party
    #
    # HasApprovals(S, t, R, f) ≜
    #     ⋀_{p ∈ R} ⋁ᵢ (Eligible(i) ∧ Issuer(Approvalᵢ) ∈ Approversₚ)
    # --------------------------------------------------------

    return mk_and(s, [
        mk_or(s, [
            mk_and(s, [
                condition,
                mk_set_member(
                    s,
                    d.approval_issuer(approval),
                    spec.approvers_by_party[party],
                ),
            ])
            for condition, approval in zip(eligible, state.approvals)
        ])
        for party in sorted(required_parties)
    ])


# -----------------------------------------------------------------------------
# AUTHORIZATION GUARD: training.declare
#
# CanDeclare(S, u, t) ≜ OperatorAccess(u, t)
#
# Functional preconditions are handled in semantics.py:
#     - The target run must exist and be undeclared.
#     - Its current configuration must be empty.
#     - The requested configuration must belong to the run.
# -----------------------------------------------------------------------------

def can_declare(spec, state, actor, run):
    """
    Check whether an actor is authorized to declare a training run.

    CanDeclare(S, u, t) ≜ OperatorAccess(u, t)
    """
    return has_operator_access(spec, actor, run)


# -----------------------------------------------------------------------------
# AUTHORIZATION GUARD: training.update
#
# CanUpdate(S, u, t) ≜ OperatorAccess(u, t)
#
# Functional preconditions are handled in semantics.py:
#     - The target run must exist and be declared, not running.
#     - Both current and requested revisions must belong to the run.
#     - The requested revision must differ from the current revision.
# -----------------------------------------------------------------------------

def can_update(spec, state, actor, run):
    """
    Check whether an actor is authorized to update a training run.

    CanUpdate(S, u, t) ≜ OperatorAccess(u, t)
    """
    return has_operator_access(spec, actor, run)


# -----------------------------------------------------------------------------
# AUTHORIZATION GUARD: training.approve
#
# CanApprove(S, u, t) ≜ Approver(u)
#
# Functional preconditions are handled in semantics.py:
#     - The target run must exist and be declared.
#     - Its current configuration must belong to the run.
#     - An unused approval slot must be selected.
#     - The new record binds the actor to the current configuration.
#
# An approver may approve another party's training run but may only
# represent their own party. Duplicate approvals are permitted in v1.
# -----------------------------------------------------------------------------

def can_approve(spec, state, actor, run):
    """
    Check whether an actor is authorized to approve a training run.

    CanApprove(S, u, t) ≜ Approver(u)
    """
    return is_approver(spec, actor)


# -----------------------------------------------------------------------------
# AUTHORIZATION GUARD: training.start
#
# CanStart(S, u, t) ≜
#     OperatorAccess(u, t)
#     ∧ ⋀_{r ∈ Rulesets} HasApprovals(S, t, Required(r), Fresh(r))
#
# The model contains one facility and one applicable ruleset (validated
# by parser.py). 
#
# Functional preconditions are handled in semantics.py:
#     - The target run must exist and be declared.
#     - Its current configuration must belong to the run.
#     - Its image and model must be approved.
#     - Its GPU demand must be positive and fit the facility capacity
#       after accounting for all running workloads.
#
# Stronger treaty requirements absent from the ruleset are NOT enforced
# here. They are checked independently by properties.py.
# -----------------------------------------------------------------------------

def can_start(spec, state, actor, run):
    """
    Check whether an actor is authorized to start a training run.

    CanStart(S, u, t) ≜
        OperatorAccess(u, t)
        ∧ ⋀_{r ∈ Rulesets} HasApprovals(S, t, Required(r), Fresh(r))

    Where:
        Rulesets    : Immutable rulesets of the covered facility
        Required(r) : Parties required by ruleset r
        Fresh(r)    : Freshness requirement of ruleset r

    No SMT quantifiers are introduced.
    """
    s = spec.solver

    # --------------------------------------------------------
    # 1. Require operator permission
    #
    # OperatorAccess(u, t)
    # --------------------------------------------------------

    constraints = [has_operator_access(spec, actor, run)]

    # --------------------------------------------------------
    # 2. Evaluate every immutable ruleset
    #
    # HasApprovals(S, t, Required(r), Fresh(r))
    # --------------------------------------------------------

    for rule in spec.cfg.rulesets:
        constraints.append(
            has_approvals(
                spec,
                state,
                run,
                required_parties=rule.required_parties,
                fresh=rule.require_fresh_approval,
            )
        )

    return mk_and(s, constraints)


# -----------------------------------------------------------------------------
# AUTHORIZATION GUARD: training.stop
#
# CanStop(S, u, t) ≜ OperatorAccess(u, t)
#
# Functional preconditions (run existence and running status) are
# handled in semantics.py. Stopping does not require fresh approvals.
# -----------------------------------------------------------------------------

def can_stop(spec, state, actor, run):
    """
    Check whether an actor is authorized to stop a training run.

    CanStop(S, u, t) ≜ OperatorAccess(u, t)
    """
    return has_operator_access(spec, actor, run)
