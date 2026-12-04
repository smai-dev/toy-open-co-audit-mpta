"""
Toy Open Co-Audit — Independent Security Properties
==================================================

Define security requirements over the current symbolic training state.

For each property P:

    P : State → Bool

The verifier checks whether P holds for all reachable states.

These requirements are independent of the configured authorization
rulesets. A configured rule may authorize a start that violates the
stronger requirement for joint approval of the current revision.

The properties inspect:
    - Current symbolic training runs and bounded approval slots.
    - Immutable treaty parties, affiliations and revision catalogues.
    - The fixed logical GPU capacity of the facility.

Important modeling boundaries:

    1. The current revision of a running training run cannot change.
       No separate deployed or executed revision is recorded in v1.
    2. Approvals are immutable once allocated; revocation is absent.
    3. Approval properties apply to running runs, not stopped runs.
    4. Resource usage is logical demand, not measured GPU activity.
    5. All properties are quantifier-free. Finite collections are
       expanded explicitly in Python.

The generic BMC and k-induction engine checks these formulas.
"""

from utils import (
    mk_and,
    mk_eq,
    mk_implies,
    mk_set_member,
    mk_ite,
    mk_plus,
    mk_le,
)
from .authorization_engine import (
    configuration_belongs_to_run,
    has_approvals,
)


# -----------------------------------------------------------------------------
# 1. AVAILABLE SECURITY PROPERTIES
#
# Each registered name identifies a state-based security requirement or
# an equivalent proof-obligation layout. property_term() returns the
# full Boolean property; property_terms() selects the obligation layout.
# -----------------------------------------------------------------------------

PROPERTIES = frozenset({
    "joint_approval_on_start",
    "joint_approval_on_start_decomposed",
    "fresh_joint_approval_on_start",
    "fresh_joint_approval_on_start_decomposed",
    "approved_configuration_on_start",
    "resource_capacity",
})

def _running_training(spec, state, property_for_run):
    """
    Apply a security requirement to every running training run.

    Let:
        Tᵢ     : Symbolic training run at fixed slot i
        Q(t)   : Security requirement for training run t

    Running(t) ≜ Status(t) = "running"

    The resulting formula is:

        ⋀ᵢ (Running(Tᵢ) ⇒ Q(Tᵢ))

    All training run identifiers are allocated initially, including
    undeclared placeholders. There is no separate training-live flag.
    The finite conjunction avoids universal SMT quantifiers.
    """

    solver = spec.solver
    d = spec.d
    requirements = []

    # -------------------------------------------------------------------------
    # 1. EXAMINE EVERY TRAINING RUN SLOT
    #
    # Running(Tᵢ) ≜ Status(Tᵢ) = "running"
    # -------------------------------------------------------------------------

    for run in state.training_runs:
        is_running = mk_eq(
            solver, d.run_status(run), solver.mkString("running"),
        )

        # ---------------------------------------------------------------------
        # 2. REQUIRE THE PROPERTY FOR RUNNING TRAINING RUNS
        #
        # Running(Tᵢ) ⇒ Q(Tᵢ)
        #
        # property_for_run(run) constructs the selected SMT predicate.
        # ---------------------------------------------------------------------

        requirements.append(mk_implies(
            solver,
            is_running,
            property_for_run(run),
        ))

    # -------------------------------------------------------------------------
    # 3. COMBINE ALL PER-RUN REQUIREMENTS
    #
    # ⋀ᵢ (Running(Tᵢ) ⇒ Q(Tᵢ))
    #
    # If no run is running, the formula is vacuously true.
    # -------------------------------------------------------------------------

    return mk_and(solver, requirements)


def joint_approval_on_start(spec, state):
    """
    Require every running training run to have an eligible approval
    from each treaty party, without requiring the same revision.

    Let Parties be the full immutable treaty party catalogue.

    JointApprovalOnStart(S) ≜
        ⋀ᵢ (Running(Tᵢ) ⇒ HasApprovals(S, Tᵢ, Parties, False))

    This is a weaker diagnostic property, not the full treaty
    requirement. It detects missing party approvals independently
    of the ruleset's required_parties field. It does not detect stale
    or mixed-revision approvals when all parties have approved.
    """

    # -------------------------------------------------------------------------
    # 1. SELECT EVERY TREATY PARTY, NOT THE CONFIGURED REQUIRED PARTIES
    #
    # Parties ≜ {p.id | p ∈ Config.TreatyParties}
    # -------------------------------------------------------------------------

    parties = frozenset(p.id for p in spec.cfg.treaty_parties)

    # -------------------------------------------------------------------------
    # 2. REQUIRE ONE ELIGIBLE APPROVAL PER PARTY
    #
    # ApprovalForRun(t,S) ≜ HasApprovals(S,t,Parties,False)
    #
    # False is a fixed formula-construction parameter of the current
    # authorization_engine.py API, not a mutable policy state variable.
    # -------------------------------------------------------------------------

    def approval_for_run(run):
        return has_approvals(
            spec,
            state,
            run,
            required_parties=parties,
            fresh=False,
        )

    # -------------------------------------------------------------------------
    # 3. APPLY THE REQUIREMENT TO ALL RUNNING TRAINING RUNS
    #
    # ⋀ᵢ (Running(Tᵢ) ⇒ ApprovalForRun(Tᵢ,S))
    # -------------------------------------------------------------------------

    return _running_training(spec, state, approval_for_run)

# -----------------------------------------------------------------------------
# FRESH JOINT APPROVAL ON START
#
# FreshJointApprovalOnStart(S) ≜
#     ⋀ᵢ ⋀_{p ∈ Parties} (
#         Running(Tᵢ) ⇒ HasApprovals(S, Tᵢ, {p}, True)
#     )
#
# Each run-party pair defines an independent verification obligation.
# -----------------------------------------------------------------------------


def joint_approval_terms(spec, state, *, fresh):
    """
    Construct the individual joint approval obligations,
    with or without revision freshness.

    Let:
        Tᵢ       : Symbolic training run at fixed slot i
        Parties  : Full immutable treaty party catalogue
        fresh    : Boolean revision freshness requirement

    Running(Tᵢ) ≜ Status(Tᵢ) = "running"

    Individual obligation:

        Pᵢₚ(S) ≜
            Running(Tᵢ) ⇒ HasApprovals(S, Tᵢ, {p}, fresh)

    Complete property:

        JointApproval(S, fresh) ≜
            ⋀ᵢ ⋀_{p ∈ Parties} Pᵢₚ(S)

    Where:
        fresh=False: Joint approval regardless of revision.
        fresh=True:  Joint approval for the current revision.

    Returns:
        A list of quantifier-free Boolean SMT terms, one for each
        training run and treaty party.
    """

    solver = spec.solver
    d = spec.d
    properties = []

    for run in state.training_runs:

        # ---------------------------------------------------------------------
        # 1. RUNNING TRAINING CONDITION
        #
        # Running(Tᵢ) ≜ Status(Tᵢ) = "running"
        # ---------------------------------------------------------------------

        running = mk_eq(
            solver,
            d.run_status(run),
            solver.mkString("running"),
        )

        for party_id in sorted(spec.party_ids):

            # -----------------------------------------------------------------
            # 2. APPROVAL FROM THE SELECTED PARTY
            #
            # Approvedᵢₚ(S) ≜ HasApprovals(S, Tᵢ, {p}, fresh)
            # -----------------------------------------------------------------

            approved = has_approvals(
                spec,
                state,
                run,
                required_parties=(party_id,),
                fresh=fresh,
            )

            # -----------------------------------------------------------------
            # 3. INDIVIDUAL SECURITY OBLIGATION
            #
            # Pᵢₚ(S) ≜ Running(Tᵢ) ⇒ Approvedᵢₚ(S)
            # -----------------------------------------------------------------

            properties.append(
                mk_implies(solver, running, approved)
            )

    return properties

def fresh_joint_approval_on_start(spec, state):
    """
    Require every running training run to retain an eligible approval
    from each treaty party for its current immutable configuration.

    FreshJointApprovalOnStart(S) ≜
        ⋀ᵢ (Running(Tᵢ) ⇒ HasApprovals(S,Tᵢ,Parties,True))

    Each approval must refer to the current revision of the same run.
    Unlike configured authorization, this property always requires
    every treaty party and always requires revision freshness.

    Example:
        Both parties approve c1. The operator updates the run to c2.
        Starting c2 using the approvals of c1 violates the property.

    Because revisions cannot change while running in v1, the current
    revision represents the logical execution revision. The property
    does not establish what is physically executing on a GPU.
    """

    # -------------------------------------------------------------------------
    # 1. SELECT THE INDEPENDENT TREATY REQUIREMENT
    #
    # Parties ≜ {p.id | p ∈ Config.TreatyParties}
    #
    # Do not consult Config.Rulesets: those rules may be defective.
    # -------------------------------------------------------------------------

    parties = frozenset(p.id for p in spec.cfg.treaty_parties)

    # -------------------------------------------------------------------------
    # 2. REQUIRE FRESH APPROVAL FROM EVERY TREATY PARTY
    #
    # ApprovalForCurrentRevision(t,S) ≜
    #     HasApprovals(S,t,Parties,True)
    #
    # True is unconditional: the configured freshness flag is ignored.
    # Approval eligibility binds each live record to the same run,
    # an authorized issuer, and the current configuration.
    # -------------------------------------------------------------------------

    def approval_for_current_revision(run):
        return has_approvals(
            spec,
            state,
            run,
            required_parties=parties,
            fresh=True,
        )

    # -------------------------------------------------------------------------
    # 3. APPLY THE REQUIREMENT TO ALL RUNNING TRAINING RUNS
    #
    # ⋀ᵢ (Running(Tᵢ) ⇒ ApprovalForCurrentRevision(Tᵢ,S))
    # -------------------------------------------------------------------------

    return _running_training(spec, state, approval_for_current_revision)


def approved_configuration_on_start(spec, state):
    """
    Require every running training run to use one of its own runnable
    configuration revisions from the fixed approved catalogue.

    ApprovedConfigurationOnStart(S) ≜
        ⋀ᵢ (Running(Tᵢ) ⇒
            (Belongs(Tᵢ,Current(Tᵢ))
             ∧ Current(Tᵢ) ∈ RunnableConfigIDs))

    RunnableConfigIDs is a ground SMT set derived from the immutable
    image/model approval catalogue and valid individual GPU demands.
    It must not be derived from the weaker training approval rulesets.

    This is an identity-level configuration invariant, not a proof of
    physical deployment integrity or model-weight authenticity.
    """

    solver = spec.solver
    d = spec.d

    # -------------------------------------------------------------------------
    # 1. DEFINE THE APPROVED REVISION REQUIREMENT
    #
    # ApprovedRevision(t) ≜ Belongs(t,Current(t))
    #                       ∧ Current(t) ∈ RunnableConfigIDs
    # -------------------------------------------------------------------------

    def approved_revision(run):
        current_configuration = d.run_current_configuration(run)
        return mk_and(solver, [
            configuration_belongs_to_run(spec, run, current_configuration),
            mk_set_member(
                solver,
                current_configuration,
                spec.runnable_configuration_id_set,
            ),
        ])

    # -------------------------------------------------------------------------
    # 2. APPLY THE REQUIREMENT TO ALL RUNNING TRAINING RUNS
    #
    # ⋀ᵢ (Running(Tᵢ) ⇒ ApprovedRevision(Tᵢ))
    # -------------------------------------------------------------------------

    return _running_training(spec, state, approved_revision)


def resource_capacity(spec, state):
    """
    Require the total logical GPU demand of running training runs
    not to exceed the immutable capacity of the covered facility.

    Let:
        Cⱼ          : Immutable configuration revision j
        GPUs(Cⱼ)    : Its configured GPU count
        Capacity    : Configured facility capacity

    Demand(t) ≜ ITE chain selecting GPUs(Cⱼ) when Current(t)=ID(Cⱼ),
                defaulting to zero if no revision matches.

    RunningDemand(S) ≜ Σᵢ ITE(Running(Tᵢ),Demand(Tᵢ),0)

    ResourceCapacity(S) ≜ RunningDemand(S) ≤ Capacity

    Valid revision identities and positive GPU demands are required
    by the model's well-formedness constraints and the approved
    configuration property. This arithmetic property alone does not
    reject an unknown revision. Resource accounting excludes declared
    or stopped runs, which consume no GPUs in the v1 abstraction.
    """

    solver = spec.solver
    d = spec.d
    zero = solver.mkInteger(0)
    total_demand = zero

    # -------------------------------------------------------------------------
    # 1. CONSTRUCT THE SYMBOLIC DEMAND FOR EVERY TRAINING RUN
    #
    # Demand(t) ≜ ITE chain over the immutable revision catalogue.
    # Revision identifiers must be unique (parser responsibility).
    # -------------------------------------------------------------------------

    for run in state.training_runs:
        demand = zero
        for configuration in spec.cfg.configurations:
            demand = mk_ite(
                solver,
                mk_eq(
                    solver,
                    d.run_current_configuration(run),
                    solver.mkString(configuration.id),
                ),
                solver.mkInteger(configuration.gpu_count),
                demand,
            )

        # ---------------------------------------------------------------------
        # 2. ADD THE DEMAND OF RUNNING TRAINING RUNS ONLY
        #
        # RunningDemand(S) ≜ Σᵢ ITE(Running(Tᵢ),Demand(Tᵢ),0)
        # ---------------------------------------------------------------------

        is_running = mk_eq(
            solver, d.run_status(run), solver.mkString("running"),
        )
        total_demand = mk_plus(
            solver,
            total_demand,
            mk_ite(solver, is_running, demand, zero),
        )

    # -------------------------------------------------------------------------
    # 3. CONSTRUCT THE SECURITY PROPERTY
    #
    # ResourceCapacity(S) ≜ RunningDemand(S) ≤ Capacity
    # -------------------------------------------------------------------------

    return mk_le(
        solver,
        total_demand,
        solver.mkInteger(spec.cfg.facility.gpu_capacity),
    )


def property_term(spec, state, name):
    """
    Construct the security property selected by its registered name.

    PropertyTerm(S, name) ≜ Properties[name](S)

    This function constructs a Boolean SMT term; it does not execute
    the verification engine.
    """

    # -------------------------------------------------------------------------
    # 1. REGISTER THE PROPERTY IMPLEMENTATIONS
    # -------------------------------------------------------------------------

    properties = {
        "joint_approval_on_start":
            joint_approval_on_start,
        "joint_approval_on_start_decomposed":
            joint_approval_on_start,
        "fresh_joint_approval_on_start":
            fresh_joint_approval_on_start,
        "fresh_joint_approval_on_start_decomposed":
            fresh_joint_approval_on_start,
        "approved_configuration_on_start":
            approved_configuration_on_start,
        "resource_capacity":
            resource_capacity,
    }

    # -------------------------------------------------------------------------
    # 2. VALIDATE THE SELECTED PROPERTY NAME
    #
    # name ∈ SupportedProperties
    # -------------------------------------------------------------------------

    if name not in properties:
        raise ValueError(f"Unknown security property: {name}")

    # -------------------------------------------------------------------------
    # 3. CONSTRUCT AND RETURN THE SELECTED SMT PROPERTY
    #
    # P(S) ≜ properties[name](spec,state)
    # -------------------------------------------------------------------------

    return properties[name](spec, state)


# -----------------------------------------------------------------------------
# PROPERTY OBLIGATIONS
#
# PropertyTerms(S, name) ≜ [P₁(S), ..., Pₙ(S)]
#
# Such that:
#
# PropertyTerm(S, name) ≡ ⋀ᵢ Pᵢ(S)
#
# The generic verifier checks each obligation independently.
# -----------------------------------------------------------------------------


def property_terms(spec, state, name):
    """
    Construct the verification obligations associated with
    the selected security property.

    PropertyTerms(S, name) ≜ [P₁(S), ..., Pₙ(S)]

    Such that:

        PropertyTerm(S, name) ≡ ⋀ᵢ Pᵢ(S)

    For decomposed joint approval properties:

        Pᵢₚ(S) ≜
            Running(Tᵢ) ⇒ HasApprovals(S, Tᵢ, {p}, fresh)

    Where:
        fresh=False: Joint approval regardless of revision.
        fresh=True:  Joint approval for the current revision.

    Decomposition preserves the original property semantics
    while enabling smaller verification obligations.

    An empty conjunction is represented by True.
    Non-decomposed properties return a singleton list.
    """

    if name == "joint_approval_on_start_decomposed":
        return (
            joint_approval_terms(spec, state, fresh=False)
            or [spec.solver.mkTrue()]
        )

    if name == "fresh_joint_approval_on_start_decomposed":
        return (
            joint_approval_terms(spec, state, fresh=True)
            or [spec.solver.mkTrue()]
        )

    return [property_term(spec, state, name)]