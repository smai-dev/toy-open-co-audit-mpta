"""
Toy Open Co-Audit Symbolic Transition Semantics
==============================================

Each action follows this structure:

    return ITE(
               request_is_this_action,
               AND(authorization_guard, operational_guards, updates,
                   unchanged(solver, prime_map, unaffected_variables)),
               unchanged(solver, prime_map, all_variables)
           )

The global transition relation explicitly selects the requested action.
An unselected action cannot satisfy the relation through its stuttering branch.

Fixed configuration data and policies are immutable. Training runs occupy
fixed slots; approvals occupy bounded slots with a live-prefix discipline.
No SMT quantifiers, sequences, or regular expressions are introduced.

Request payload:
  action             target       value                other  success
  training.declare   run ID       configuration ID      -      -
  training.update    run ID       configuration ID      -      -
  training.approve   run ID       new approval slot ID  -      -
  training.start     run ID       -                     -      -
  training.stop      run ID       -                     -      -

Canonical unused request fields are constrained by specifier.py. 
The actor identifies the principal performing the operation.
"""

from abstraction import unchanged
from utils import (
    mk_and,
    mk_or,
    mk_not,
    mk_eq,
    mk_ite,
    mk_set_member,
    mk_plus,
    mk_gt,
    mk_le,
)

from .authorization_engine import (
    configuration_belongs_to_run,
    can_declare,
    can_update,
    can_approve,
    can_start,
    can_stop,
)

# =============================================================================
# 1. TRAINING DECLARE — SYMBOLIC TRANSITION SEMANTICS
# =============================================================================
# Let S, S′ denote the current and next states, q the request,
# u = Actor(q), r = Target(q), and c = Value(q) when used.
#
# Declare(S,q,S′) ≜ ITE(Action(q) = "training.declare",
#     (r ∈ RunIDs) ∧ Eligible(S,q) ∧ RunUpdates(S,q,S′) ∧ Frame(S,S′),
#     S′ = S)
#
# Eligible(S,q) ≜ ⋁ᵢ (ID(Tᵢ) = r ∧ CanDeclare(S,u,Tᵢ)
#     ∧ Status(t) = "undeclared" ∧ Current(t) = ε ∧ Belongs(t, c))
# where t = Tᵢ within each alternative.
#
# RunUpdates(S,q,S′) ≜ ⋀ᵢ (Tᵢ′ = ITE(ID(Tᵢ) = r,
#     UpdateStatus(UpdateConfiguration(t,c), "declared"), Tᵢ)), with t = Tᵢ.
# Frame(S,S′) ≜ Approvals′ = Approvals ∧ ApprovalLive′ = ApprovalLive.
# No SMT quantifiers are introduced.
# =============================================================================

def training_declare(spec, state, request, prime_map):
    solver = spec.solver
    d = spec.d
    from .specifier import _state_terms

    actor = d.req_actor(request)
    requested_run_id = d.req_target(request)
    configuration_id = d.req_value(request)

    # -------------------------------------------------------------------------
    # 1. ACTION DISCRIMINATOR
    #
    # IsDeclare(q) ≜ Action(q) = "training.declare"
    # -------------------------------------------------------------------------

    set_request_action = mk_eq(
        solver, d.req_action(request), solver.mkString("training.declare"),
    )

    # -------------------------------------------------------------------------
    # 2. SELECT AN AUTHORIZED TRAINING RUN
    #
    # RunExists(r) ≜ r ∈ RunIDs
    # Selectedᵢ ≜ ID(Tᵢ) = r
    # Authorizedᵢ ≜ CanDeclare(S,u,Tᵢ)
    # Functionalᵢ ≜ Status(t) = "undeclared" ∧ Current(t) = ε ∧ Belongs(t, c) (t = Tᵢ)
    # Eligible(S,q) ≜ ⋁ᵢ (Selectedᵢ ∧ Authorizedᵢ ∧ Functionalᵢ)
    # -------------------------------------------------------------------------

    run_exists = mk_set_member(solver, requested_run_id, spec.run_id_set)
    run_choices = []
    run_updates = []

    for run in state.training_runs:
        selected_run = mk_eq(solver, d.run_id(run), requested_run_id)
        authorization_guard = can_declare(spec, state, actor, run)
        run_status = mk_eq(solver, d.run_status(run), solver.mkString("undeclared"))
        empty_configuration = mk_eq(solver, d.run_current_configuration(run), solver.mkString(""))
        valid_configuration = configuration_belongs_to_run(spec, run, configuration_id)

        run_choices.append(mk_and(solver, [
            selected_run,
            authorization_guard,
            run_status,
            empty_configuration,
            valid_configuration,
        ]))

        # ---------------------------------------------------------------------
        # 3. CONDITIONAL RUN UPDATE
        #
        # Tᵢ′ = ITE(Selectedᵢ, UpdateStatus(UpdateConfiguration(t,c), "declared"), Tᵢ)
        # where t = Tᵢ. Only the selected record changes.
        # ---------------------------------------------------------------------

        updated_run = d.update_run_status(
            d.update_run_current_configuration(run, configuration_id),
            solver.mkString("declared"),
        )
        run_updates.append(mk_eq(
            solver, prime_map[run],
            mk_ite(solver, selected_run, updated_run, run),
        ))

    # -------------------------------------------------------------------------
    # 4. FRAME CONDITIONS
    #
    # Frame(S,S′) ≜ Approvals′ = Approvals ∧ ApprovalLive′ = ApprovalLive
    # -------------------------------------------------------------------------

    unchanged_variables = unchanged(solver, prime_map, [
        *state.approvals,
        *state.approval_live,
    ])

    # -------------------------------------------------------------------------
    # 5. COMPLETE FACTORED TRANSITION
    #
    # ITE(IsDeclare(q), RunExists ∧ Eligible ∧ RunUpdates ∧ Frame, S′ = S)
    # -------------------------------------------------------------------------

    return mk_ite(
        solver,
        set_request_action,
        mk_and(solver, [
            run_exists,
            mk_or(solver, run_choices),
            mk_and(solver, run_updates),
            unchanged_variables,
        ]),
        unchanged(solver, prime_map, list(_state_terms(state))),
    )


# =============================================================================
# 2. TRAINING UPDATE — SYMBOLIC TRANSITION SEMANTICS
# =============================================================================
# Let S, S′ denote the current and next states, q the request,
# u = Actor(q), r = Target(q), and c = Value(q) when used.
#
# Update(S,q,S′) ≜ ITE(Action(q) = "training.update",
#     (r ∈ RunIDs) ∧ Eligible(S,q) ∧ RunUpdates(S,q,S′) ∧ Frame(S,S′),
#     S′ = S)
#
# Eligible(S,q) ≜ ⋁ᵢ (ID(Tᵢ) = r ∧ CanUpdate(S,u,Tᵢ)
#     ∧ Status(t) = "declared" ∧ Belongs(t, Current(t)) ∧ Belongs(t, c) ∧ Current(t) ≠ c)
# where t = Tᵢ within each alternative.
#
# RunUpdates(S,q,S′) ≜ ⋀ᵢ (Tᵢ′ = ITE(ID(Tᵢ) = r,
#     UpdateConfiguration(t,c), Tᵢ)), with t = Tᵢ.
# Frame(S,S′) ≜ Approvals′ = Approvals ∧ ApprovalLive′ = ApprovalLive.
# No SMT quantifiers are introduced.
# =============================================================================

def training_update(spec, state, request, prime_map):
    solver = spec.solver
    d = spec.d
    from .specifier import _state_terms

    actor = d.req_actor(request)
    requested_run_id = d.req_target(request)
    configuration_id = d.req_value(request)

    # -------------------------------------------------------------------------
    # 1. ACTION DISCRIMINATOR
    #
    # IsUpdate(q) ≜ Action(q) = "training.update"
    # -------------------------------------------------------------------------

    set_request_action = mk_eq(
        solver, d.req_action(request), solver.mkString("training.update"),
    )

    # -------------------------------------------------------------------------
    # 2. SELECT AN AUTHORIZED TRAINING RUN
    #
    # RunExists(r) ≜ r ∈ RunIDs
    # Selectedᵢ ≜ ID(Tᵢ) = r
    # Authorizedᵢ ≜ CanUpdate(S,u,Tᵢ)
    # Functionalᵢ ≜ Status(t) = "declared" ∧ Belongs(t, Current(t)) ∧ Belongs(t, c) ∧ Current(t) ≠ c (t = Tᵢ)
    # Eligible(S,q) ≜ ⋁ᵢ (Selectedᵢ ∧ Authorizedᵢ ∧ Functionalᵢ)
    # -------------------------------------------------------------------------

    run_exists = mk_set_member(solver, requested_run_id, spec.run_id_set)
    run_choices = []
    run_updates = []

    for run in state.training_runs:
        selected_run = mk_eq(solver, d.run_id(run), requested_run_id)
        authorization_guard = can_update(spec, state, actor, run)
        run_status = mk_eq(solver, d.run_status(run), solver.mkString("declared"))
        current_valid = configuration_belongs_to_run(spec, run, d.run_current_configuration(run))
        valid_configuration = configuration_belongs_to_run(spec, run, configuration_id)
        changed_configuration = mk_not(solver, mk_eq(solver, d.run_current_configuration(run), configuration_id))

        run_choices.append(mk_and(solver, [
            selected_run,
            authorization_guard,
            run_status,
            current_valid,
            valid_configuration,
            changed_configuration,
        ]))

        # ---------------------------------------------------------------------
        # 3. CONDITIONAL RUN UPDATE
        #
        # Tᵢ′ = ITE(Selectedᵢ, UpdateConfiguration(t,c), Tᵢ)
        # where t = Tᵢ. Only the selected record changes.
        # ---------------------------------------------------------------------

        updated_run = d.update_run_current_configuration(run, configuration_id)
        run_updates.append(mk_eq(
            solver, prime_map[run],
            mk_ite(solver, selected_run, updated_run, run),
        ))

    # -------------------------------------------------------------------------
    # 4. FRAME CONDITIONS
    #
    # Frame(S,S′) ≜ Approvals′ = Approvals ∧ ApprovalLive′ = ApprovalLive
    # -------------------------------------------------------------------------

    unchanged_variables = unchanged(solver, prime_map, [
        *state.approvals,
        *state.approval_live,
    ])

    # -------------------------------------------------------------------------
    # 5. COMPLETE FACTORED TRANSITION
    #
    # ITE(IsUpdate(q), RunExists ∧ Eligible ∧ RunUpdates ∧ Frame, S′ = S)
    # -------------------------------------------------------------------------

    return mk_ite(
        solver,
        set_request_action,
        mk_and(solver, [
            run_exists,
            mk_or(solver, run_choices),
            mk_and(solver, run_updates),
            unchanged_variables,
        ]),
        unchanged(solver, prime_map, list(_state_terms(state))),
    )


# =============================================================================
# 3. TRAINING APPROVE — SYMBOLIC TRANSITION SEMANTICS
# =============================================================================
# Let u = Actor(q), r = Target(q), v = Value(q).
#
# Approve(S,q,S′) ≜ ITE(Action(q) = "training.approve",
#     r ∈ RunIDs ∧ EligibleRun ∧ AvailableSlot ∧ ApprovalUpdates
#     ∧ LiveUpdates ∧ Frame, S′ = S)
#
# EligibleRun ≜ ⋁ᵢ (ID(Tᵢ) = r ∧ CanApprove(S,u,Tᵢ)
#     ∧ Status(Tᵢ) = "declared" ∧ Belongs(Tᵢ,Current(Tᵢ)))
# SelectedSlotⱼ ≜ ¬Lⱼ ∧ (j = 0 ∨ Lⱼ₋₁) ∧ v = ApprovalIDⱼ
# AvailableSlot ≜ ⋁ⱼ SelectedSlotⱼ
# Aⱼ′ = ITE(SelectedSlotⱼ, Approval(ApprovalIDⱼ,r,u,SelectedConfig,true), Aⱼ)
# Lⱼ′ = ITE(SelectedSlotⱼ,true,Lⱼ)
# Frame ≜ TrainingRuns′ = TrainingRuns
#
# The current revision is selected from the run, never from requester input.
# Duplicate approvals are permitted in v1; they cannot replace another party.
# =============================================================================

def training_approve(spec, state, request, prime_map):
    solver = spec.solver
    d = spec.d
    from .specifier import _state_terms

    actor = d.req_actor(request)
    requested_run_id = d.req_target(request)
    new_approval_id = d.req_value(request)

    # -------------------------------------------------------------------------
    # 1. ACTION DISCRIMINATOR
    #
    # IsApprove(q) ≜ Action(q) = "training.approve"
    # -------------------------------------------------------------------------

    set_request_action = mk_eq(
        solver, d.req_action(request), solver.mkString("training.approve"),
    )

    # -------------------------------------------------------------------------
    # 2. SELECT AN ELIGIBLE TRAINING RUN
    #
    # RunExists(r) ≜ r ∈ RunIDs
    # EligibleRun ≜ ⋁ᵢ (ID(Tᵢ) = r ∧ CanApprove(S,u,Tᵢ)
    #     ∧ Status(Tᵢ) = "declared" ∧ Belongs(Tᵢ,Current(Tᵢ)))
    # SelectedConfig is a finite ITE chain with empty-string default.
    # -------------------------------------------------------------------------

    run_exists = mk_set_member(solver, requested_run_id, spec.run_id_set)
    run_choices = []
    selected_configuration = solver.mkString("")

    for run in state.training_runs:
        selected_run = mk_eq(solver, d.run_id(run), requested_run_id)
        authorization_guard = can_approve(spec, state, actor, run)
        run_is_declared = mk_eq(solver, d.run_status(run), solver.mkString("declared"))
        current_configuration = d.run_current_configuration(run)
        current_valid = configuration_belongs_to_run(spec, run, current_configuration)

        run_choices.append(mk_and(solver, [
            selected_run,
            authorization_guard,
            run_is_declared,
            current_valid,
        ]))
        selected_configuration = mk_ite(
            solver, selected_run, current_configuration, selected_configuration,
        )

    eligible_run = mk_or(solver, run_choices)

    # -------------------------------------------------------------------------
    # 3. SELECT THE FIRST AVAILABLE APPROVAL SLOT
    #
    # SelectedSlotⱼ ≜ ¬Lⱼ ∧ (j = 0 ∨ Lⱼ₋₁) ∧ v = ApprovalIDⱼ
    # The live-prefix invariant is established in specifier.py.
    # -------------------------------------------------------------------------

    slot_choices = []
    approval_updates = []
    approval_live_updates = []

    for index, slot_id in enumerate(spec.approval_ids):
        slot_is_free = mk_not(solver, state.approval_live[index])
        previous_slot_used = (
            solver.mkTrue() if index == 0 else state.approval_live[index - 1]
        )
        slot_matches_request = mk_eq(solver, new_approval_id, solver.mkString(slot_id))
        selected_slot = mk_and(solver, [
            slot_is_free, previous_slot_used, slot_matches_request,
        ])
        slot_choices.append(selected_slot)

        # ---------------------------------------------------------------------
        # 4. CONDITIONAL APPROVAL UPDATE
        #
        # Aⱼ′ = ITE(SelectedSlotⱼ,
        #     Approval(ApprovalIDⱼ,r,u,SelectedConfig,true), Aⱼ)
        # Lⱼ′ = ITE(SelectedSlotⱼ,true,Lⱼ)
        # Existing records remain immutable.
        # ---------------------------------------------------------------------

        created_approval = d.new_approval(
            solver.mkString(slot_id), requested_run_id, actor,
            selected_configuration, solver.mkTrue(),
        )
        approval_updates.append(mk_eq(
            solver, prime_map[state.approvals[index]],
            mk_ite(solver, selected_slot, created_approval, state.approvals[index]),
        ))
        approval_live_updates.append(mk_eq(
            solver, prime_map[state.approval_live[index]],
            mk_ite(solver, selected_slot, solver.mkTrue(), state.approval_live[index]),
        ))

    available_approval_slot = mk_or(solver, slot_choices)

    # -------------------------------------------------------------------------
    # 5. FRAME CONDITIONS
    #
    # Frame(S,S′) ≜ TrainingRuns′ = TrainingRuns
    # -------------------------------------------------------------------------

    unchanged_variables = unchanged(solver, prime_map, list(state.training_runs))

    # -------------------------------------------------------------------------
    # 6. COMPLETE FACTORED TRANSITION
    #
    # ITE(IsApprove(q), RunExists ∧ EligibleRun ∧ AvailableSlot
    #     ∧ ApprovalUpdates ∧ LiveUpdates ∧ Frame, S′ = S)
    # -------------------------------------------------------------------------

    return mk_ite(
        solver,
        set_request_action,
        mk_and(solver, [
            run_exists,
            eligible_run,
            available_approval_slot,
            mk_and(solver, approval_updates),
            mk_and(solver, approval_live_updates),
            unchanged_variables,
        ]),
        unchanged(solver, prime_map, list(_state_terms(state))),
    )


# =============================================================================
# 4. TRAINING START — SYMBOLIC TRANSITION SEMANTICS
# =============================================================================
# Let u = Actor(q), r = Target(q), and C the fixed revision catalogue.
#
# Demand(t) ≜ finite ITE lookup of GPUCount(c) for ID(c) = Current(t).
# RunningDemand(S) ≜ Σᵢ ITE(Status(Tᵢ) = "running", Demand(Tᵢ), 0)
# Runnable(t) ≜ Belongs(t,Current(t)) ∧ Current(t) ∈ RunnableConfigIDs
# CapacityOK(S,t) ≜ Demand(t) > 0 ∧ RunningDemand(S)+Demand(t) ≤ Capacity
# Eligible(S,q) ≜ ⋁ᵢ (ID(Tᵢ) = r ∧ CanStart(S,u,Tᵢ)
#     ∧ Status(Tᵢ) = "declared" ∧ Runnable(Tᵢ) ∧ CapacityOK(S,Tᵢ))
#
# Start(S,q,S′) ≜ ITE(Action(q) = "training.start",
#     r ∈ RunIDs ∧ Eligible ∧ RunUpdates ∧ Frame, S′ = S)
# Tᵢ′ = ITE(ID(Tᵢ) = r, UpdateStatus(Tᵢ,"running"), Tᵢ)
# Frame ≜ Approvals′ = Approvals ∧ ApprovalLive′ = ApprovalLive
#
# Only configured authorization is used here. The independent treaty
# property is not included in the transition guard.
# =============================================================================

def training_start(spec, state, request, prime_map):
    solver = spec.solver
    d = spec.d
    from .specifier import _state_terms

    actor = d.req_actor(request)
    requested_run_id = d.req_target(request)

    # -------------------------------------------------------------------------
    # 1. ACTION DISCRIMINATOR
    #
    # IsStart(q) ≜ Action(q) = "training.start"
    # -------------------------------------------------------------------------

    set_request_action = mk_eq(
        solver, d.req_action(request), solver.mkString("training.start"),
    )

    # -------------------------------------------------------------------------
    # 2. SHARED RESOURCE ACCOUNTING
    #
    # Demand(Tᵢ) ≜ ITE chain over immutable configurations, default 0.
    # RunningDemand(S) ≜ Σᵢ ITE(Status(Tᵢ) = "running", Demand(Tᵢ), 0)
    # Compute once, not once for every start alternative.
    # -------------------------------------------------------------------------

    zero = solver.mkInteger(0)
    demands = []
    running_demand = zero
    for run in state.training_runs:
        demand = zero
        for configuration in spec.cfg.configurations:
            demand = mk_ite(
                solver,
                mk_eq(solver, d.run_current_configuration(run),
                      solver.mkString(configuration.id)),
                solver.mkInteger(configuration.gpu_count),
                demand,
            )
        demands.append(demand)
        running_demand = mk_plus(solver, running_demand, mk_ite(
            solver,
            mk_eq(solver, d.run_status(run), solver.mkString("running")),
            demand,
            zero,
        ))

    capacity = solver.mkInteger(spec.cfg.facility.gpu_capacity)

    # -------------------------------------------------------------------------
    # 3. SELECT AN AUTHORIZED AND RUNNABLE TRAINING RUN
    #
    # RunExists(r) ≜ r ∈ RunIDs
    # Selectedᵢ ≜ ID(Tᵢ) = r
    # Authorizedᵢ ≜ CanStart(S,u,Tᵢ)
    # Runnableᵢ ≜ Belongs(Tᵢ,Current(Tᵢ))
    #     ∧ Current(Tᵢ) ∈ RunnableConfigIDs
    # CapacityOKᵢ ≜ Demand(Tᵢ) > 0
    #     ∧ RunningDemand(S)+Demand(Tᵢ) ≤ Capacity
    # Eligible ≜ ⋁ᵢ (Selectedᵢ ∧ Authorizedᵢ ∧ Status(Tᵢ) = "declared"
    #     ∧ Runnableᵢ ∧ CapacityOKᵢ)
    # -------------------------------------------------------------------------

    run_exists = mk_set_member(solver, requested_run_id, spec.run_id_set)
    run_choices = []
    run_updates = []
    for run, demand in zip(state.training_runs, demands):
        selected_run = mk_eq(solver, d.run_id(run), requested_run_id)
        authorization_guard = can_start(spec, state, actor, run)
        run_is_declared = mk_eq(solver, d.run_status(run), solver.mkString("declared"))
        current_configuration = d.run_current_configuration(run)
        current_valid = configuration_belongs_to_run(spec, run, current_configuration)
        runnable_configuration = mk_set_member(
            solver, current_configuration, spec.runnable_configuration_id_set,
        )
        positive_demand = mk_gt(solver, demand, zero)
        capacity_available = mk_le(
            solver, mk_plus(solver, running_demand, demand), capacity,
        )

        run_choices.append(mk_and(solver, [
            selected_run,
            authorization_guard,
            run_is_declared,
            current_valid,
            runnable_configuration,
            positive_demand,
            capacity_available,
        ]))

        # ---------------------------------------------------------------------
        # 4. CONDITIONAL RUN UPDATE
        #
        # Tᵢ′ = ITE(Selectedᵢ, UpdateStatus(Tᵢ,"running"), Tᵢ)
        # The revision and ownership are unchanged.
        # ---------------------------------------------------------------------

        updated_run = d.update_run_status(run, solver.mkString("running"))
        run_updates.append(mk_eq(
            solver, prime_map[run],
            mk_ite(solver, selected_run, updated_run, run),
        ))

    # -------------------------------------------------------------------------
    # 5. FRAME CONDITIONS
    #
    # Frame(S,S′) ≜ Approvals′ = Approvals ∧ ApprovalLive′ = ApprovalLive
    # -------------------------------------------------------------------------

    unchanged_variables = unchanged(solver, prime_map, [
        *state.approvals,
        *state.approval_live,
    ])

    # -------------------------------------------------------------------------
    # 6. COMPLETE FACTORED TRANSITION
    #
    # ITE(IsStart(q), RunExists ∧ Eligible ∧ RunUpdates ∧ Frame, S′ = S)
    # -------------------------------------------------------------------------

    return mk_ite(
        solver,
        set_request_action,
        mk_and(solver, [
            run_exists,
            mk_or(solver, run_choices),
            mk_and(solver, run_updates),
            unchanged_variables,
        ]),
        unchanged(solver, prime_map, list(_state_terms(state))),
    )


# =============================================================================
# 5. TRAINING STOP — SYMBOLIC TRANSITION SEMANTICS
# =============================================================================
# Let S, S′ denote the current and next states, q the request,
# u = Actor(q), r = Target(q), and c = Value(q) when used.
#
# Stop(S,q,S′) ≜ ITE(Action(q) = "training.stop",
#     (r ∈ RunIDs) ∧ Eligible(S,q) ∧ RunUpdates(S,q,S′) ∧ Frame(S,S′),
#     S′ = S)
#
# Eligible(S,q) ≜ ⋁ᵢ (ID(Tᵢ) = r ∧ CanStop(S,u,Tᵢ)
#     ∧ Status(t) = "running")
# where t = Tᵢ within each alternative.
#
# RunUpdates(S,q,S′) ≜ ⋀ᵢ (Tᵢ′ = ITE(ID(Tᵢ) = r,
#     UpdateStatus(t,"stopped"), Tᵢ)), with t = Tᵢ.
# Frame(S,S′) ≜ Approvals′ = Approvals ∧ ApprovalLive′ = ApprovalLive.
# No SMT quantifiers are introduced.
# =============================================================================

def training_stop(spec, state, request, prime_map):
    solver = spec.solver
    d = spec.d
    from .specifier import _state_terms

    actor = d.req_actor(request)
    requested_run_id = d.req_target(request)

    # -------------------------------------------------------------------------
    # 1. ACTION DISCRIMINATOR
    #
    # IsStop(q) ≜ Action(q) = "training.stop"
    # -------------------------------------------------------------------------

    set_request_action = mk_eq(
        solver, d.req_action(request), solver.mkString("training.stop"),
    )

    # -------------------------------------------------------------------------
    # 2. SELECT AN AUTHORIZED TRAINING RUN
    #
    # RunExists(r) ≜ r ∈ RunIDs
    # Selectedᵢ ≜ ID(Tᵢ) = r
    # Authorizedᵢ ≜ CanStop(S,u,Tᵢ)
    # Functionalᵢ ≜ Status(t) = "running" (t = Tᵢ)
    # Eligible(S,q) ≜ ⋁ᵢ (Selectedᵢ ∧ Authorizedᵢ ∧ Functionalᵢ)
    # -------------------------------------------------------------------------

    run_exists = mk_set_member(solver, requested_run_id, spec.run_id_set)
    run_choices = []
    run_updates = []

    for run in state.training_runs:
        selected_run = mk_eq(solver, d.run_id(run), requested_run_id)
        authorization_guard = can_stop(spec, state, actor, run)
        run_status = mk_eq(solver, d.run_status(run), solver.mkString("running"))

        run_choices.append(mk_and(solver, [
            selected_run,
            authorization_guard,
            run_status,
        ]))

        # ---------------------------------------------------------------------
        # 3. CONDITIONAL RUN UPDATE
        #
        # Tᵢ′ = ITE(Selectedᵢ, UpdateStatus(t,"stopped"), Tᵢ)
        # where t = Tᵢ. Only the selected record changes.
        # ---------------------------------------------------------------------

        updated_run = d.update_run_status(run, solver.mkString("stopped"))
        run_updates.append(mk_eq(
            solver, prime_map[run],
            mk_ite(solver, selected_run, updated_run, run),
        ))

    # -------------------------------------------------------------------------
    # 4. FRAME CONDITIONS
    #
    # Frame(S,S′) ≜ Approvals′ = Approvals ∧ ApprovalLive′ = ApprovalLive
    # -------------------------------------------------------------------------

    unchanged_variables = unchanged(solver, prime_map, [
        *state.approvals,
        *state.approval_live,
    ])

    # -------------------------------------------------------------------------
    # 5. COMPLETE FACTORED TRANSITION
    #
    # ITE(IsStop(q), RunExists ∧ Eligible ∧ RunUpdates ∧ Frame, S′ = S)
    # -------------------------------------------------------------------------

    return mk_ite(
        solver,
        set_request_action,
        mk_and(solver, [
            run_exists,
            mk_or(solver, run_choices),
            mk_and(solver, run_updates),
            unchanged_variables,
        ]),
        unchanged(solver, prime_map, list(_state_terms(state))),
    )


# =============================================================================
# 6. COMPLETE TRANSITION RELATION — SYMBOLIC ACTION DISPATCHER
# =============================================================================
# Transition(S,q,S′) ≜ ⋁_{a ∈ Actions} (Action(q) = a ∧ Tₐ(S,q,S′))
#
# The action discriminator prevents the stuttering branch of an unselected
# action from satisfying the global transition relation. Unsupported or
# unauthorized requests admit no transition.
# The action collection is finite; no SMT quantifiers are introduced.
# =============================================================================

def transition(spec, state, request, prime_map):
    solver = spec.solver
    d = spec.d
    action = d.req_action(request)

    action_implementations = (
        ("training.declare", training_declare),
        ("training.update", training_update),
        ("training.approve", training_approve),
        ("training.start", training_start),
        ("training.stop", training_stop),
    )

    return mk_or(solver, [
        mk_and(solver, [
            mk_eq(solver, action, solver.mkString(action_name)),
            implementation(spec, state, request, prime_map),
        ])
        for action_name, implementation in action_implementations
    ])
