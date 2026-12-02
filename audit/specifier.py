"""Bounded, quantifier-free Toy Open Co-Audit specification.

The specifier owns the symbolic state template, fixed
SMT sets, initialization, structural domain and generic solver adapter.
Authorization, action semantics and independent properties remain separate.
"""
from __future__ import annotations

from dataclasses import dataclass, fields

from .definitions import ACTIONS, TRAINING_STATUSES, Configuration, Definitions
from .properties import PROPERTIES, property_term, property_terms
from utils import mk_and, mk_or, mk_not, mk_eq, mk_implies, mk_set_member


@dataclass(frozen=True)
class State:
    training_runs: tuple
    approvals: tuple
    approval_live: tuple


class ToyOpenCoAuditSpec:
    def __init__(self, solver, configuration: Configuration):
        """
        Initialize the immutable infrastructure catalogue and bounded slots.

        Config remains fixed for the entire verification instance.
        No symbolic state variables are created until state() is called.
        """

        # ---------------------------------------------------------------------
        # 1. INITIALIZE THE SOLVER AND CONFIGURATION
        #
        # d ≜ Definitions(solver)
        # cfg ≜ Validated immutable input configuration
        # ---------------------------------------------------------------------

        self.solver = solver
        self.cfg = configuration
        self.d = Definitions(solver)
        d = self.d

        # ---------------------------------------------------------------------
        # 2. CONSTRUCT FIXED ENTITY AND BOUNDED SLOT IDENTIFIERS
        #
        # RunIDs ≜ (ID(T₀), ..., ID(Tₙ₋₁))
        # ApprovalIDs ≜ SlotIDs(InitialApprovalIDs, ApprovalCapacity)
        #
        # Every training run has a fixed slot, including undeclared runs.
        # Approval slots contain initial records followed by unused records.
        # ---------------------------------------------------------------------

        self.party_ids = tuple(p.id for p in configuration.treaty_parties)
        self.principal_ids = tuple(p.id for p in configuration.principals)
        self.run_ids = tuple(t.id for t in configuration.training_runs)
        self.configuration_ids = tuple(c.id for c in configuration.configurations)
        self.image_ids = tuple(b.id for b in configuration.software_images)
        self.model_ids = tuple(m.id for m in configuration.models)
        self.approval_ids = self._slot_ids(
            [a.id for a in configuration.approvals],
            configuration.approval_capacity,
            "approval",
        )

        # ---------------------------------------------------------------------
        # 3. CONSTRUCT IMMUTABLE SMT SETS
        #
        # PrincipalIDs, RunIDs, ConfigIDs, ApprovalIDs, Statuses, Actions
        # Operators, Approvers, Auditors ⊆ PrincipalIDs
        #
        # All are ground Set(String) terms, not symbolic state variables.
        # ---------------------------------------------------------------------

        self.treaty_party_id_set = d.string_set(self.party_ids)
        self.principal_id_set = d.string_set(self.principal_ids)
        self.run_id_set = d.string_set(self.run_ids)
        self.configuration_id_set = d.string_set(self.configuration_ids)
        self.image_id_set = d.string_set(self.image_ids)
        self.model_id_set = d.string_set(self.model_ids)
        self.approval_id_set = d.string_set(self.approval_ids)
        self.status_set = d.string_set(TRAINING_STATUSES)
        self.action_id_set = d.string_set(ACTIONS)
        self.operator_id_set = d.string_set(configuration.access.operators)
        self.approver_id_set = d.string_set(configuration.access.approvers)
        self.auditor_id_set = d.string_set(configuration.access.auditors)

        # ---------------------------------------------------------------------
        # 4. CONSTRUCT PARTY-SCOPED PERMISSION SETS
        #
        # Operatorsₚ ≜ {u.id | u.party = p ∧ u.id ∈ Operators}
        # Approversₚ ≜ {u.id | u.party = p ∧ u.id ∈ Approvers}
        #
        # These comprehensions evaluate only concrete configuration data.
        # ---------------------------------------------------------------------

        self.operators_by_party = {
            party: d.string_set([
                u.id for u in configuration.principals
                if u.party == party and u.id in configuration.access.operators
            ])
            for party in self.party_ids
        }
        self.approvers_by_party = {
            party: d.string_set([
                u.id for u in configuration.principals
                if u.party == party and u.id in configuration.access.approvers
            ])
            for party in self.party_ids
        }

        # ---------------------------------------------------------------------
        # 5. CONSTRUCT RUN-SCOPED CONFIGURATION SETS
        #
        # Configurationsᵣ ≜ {c.id | c.training_run = r}
        #
        # Revision identities are immutable. This relation does NOT require
        # the revision to be approved or to match a current approval.
        # ---------------------------------------------------------------------

        self.configurations_by_run = {
            run_id: d.string_set([
                c.id for c in configuration.configurations
                if c.training_run == run_id
            ])
            for run_id in self.run_ids
        }

        # ---------------------------------------------------------------------
        # 6. CONSTRUCT THE RUNNABLE CONFIGURATION CATALOGUE
        #
        # ApprovedImages ≜ {b.id | b.approved}
        # ApprovedModels ≜ {m.id | m.approved}
        # RunnableConfigIDs ≜ {c.id | c.image ∈ ApprovedImages
        #       ∧ c.model ∈ ApprovedModels ∧ 0 < c.gpu_count ≤ Capacity}
        #
        # Only static catalogue eligibility is evaluated here. Joint training
        # approval and aggregate free capacity are evaluated symbolically.
        # ---------------------------------------------------------------------

        approved_images = {b.id for b in configuration.software_images if b.approved}
        approved_models = {m.id for m in configuration.models if m.approved}
        self.approved_image_id_set = d.string_set(approved_images)
        self.approved_model_id_set = d.string_set(approved_models)
        self.runnable_configuration_id_set = d.string_set([
            c.id for c in configuration.configurations
            if c.image in approved_images
            and c.model in approved_models
            and 0 < c.gpu_count <= configuration.facility.gpu_capacity
        ])

    @staticmethod
    def _slot_ids(initial_ids, capacity, kind):
        """
        SlotIDs(I,N,kind) ≜ I ⧺ (GeneratedID₀,...,GeneratedIDₙ₋ₘ₋₁)

        Preserve initial identifiers, reserve additional fixed identifiers,
        and reject collisions. N is the total capacity, not extra capacity.
        """
        ids = list(initial_ids)
        if capacity < len(ids) or len(set(ids)) != len(ids):
            raise ValueError("Invalid bounded slot capacity or duplicate IDs")
        for i in range(capacity - len(ids)):
            candidate = f"_{kind}_slot_{i}__"
            if candidate in ids:
                raise ValueError("reserved generated slot ID collides with JSON ID")
            ids.append(candidate)
        return tuple(ids)

    def state(self):
        """
        Construct the symbolic state template.

        S ≜ (TrainingRuns, Approvals, ApprovalLive)
        Tᵢ : TrainingRunSort
        Aⱼ : ApprovalSort
        Lⱼ : BoolSort

        All variables are explicit SMT constants. Python tuples enumerate
        finite slots; they are not SMT sequences or symbolic arrays.
        """
        s = self.solver
        d = self.d
        return State(
            training_runs=tuple(
                s.mkConst(d.TrainingRunSort, f"training_run_{i}")
                for i in range(len(self.run_ids))
            ),
            approvals=tuple(
                s.mkConst(d.ApprovalSort, f"approval_{i}")
                for i in range(len(self.approval_ids))
            ),
            approval_live=tuple(
                s.mkConst(d.BoolSort, f"approval_live_{i}")
                for i in range(len(self.approval_ids))
            ),
        )

    def request(self):
        """Request(q) ≜ (actor, action, target, value, other, success)."""
        return self.solver.mkConst(self.d.RequestSort, "request")

    def _empty_approval(self, slot_id):
        """EmptyApprovalⱼ ≜ mkApproval(SlotIDⱼ, ε, ε, ε, false)."""
        s = self.solver
        return self.d.new_approval(
            s.mkString(slot_id), s.mkString(""), s.mkString(""),
            s.mkString(""), s.mkFalse(),
        )

    def initial(self, state: State):
        """
        Init(S₀) ≜ InitRuns(S₀) ∧ InitApprovals(S₀) ∧ InitLive(S₀)

        Each symbolic variable equals its configured initial value.
        Configured approvals occupy the prefix of the bounded slot universe.
        Unused slots contain canonical empty records.
        """
        s = self.solver
        d = self.d
        eqs = []

        # ---------------------------------------------------------------------
        # 1. INITIALIZE TRAINING RUNS
        #
        # InitRuns(S₀) ≜ ⋀ᵢ (Tᵢ = ConfiguredRunᵢ)
        # Python None is represented by the empty SMT string.
        # ---------------------------------------------------------------------

        for run, initial_run in zip(state.training_runs, self.cfg.training_runs):
            eqs.append(mk_eq(s, run, d.run_term(initial_run)))

        # ---------------------------------------------------------------------
        # 2. INITIALIZE APPROVAL RECORDS AND LIVENESS
        #
        # Aⱼ = ITE(j < m, InitialApprovalⱼ, EmptyApprovalⱼ)
        # Lⱼ = (j < m), where m ≜ number of initial approvals
        # The index test is concrete, not an SMT branch.
        # ---------------------------------------------------------------------

        for j, slot_id in enumerate(self.approval_ids):
            occupied = j < len(self.cfg.approvals)
            record = (d.approval_term(self.cfg.approvals[j])
                      if occupied else self._empty_approval(slot_id))
            eqs.append(mk_eq(s, state.approvals[j], record))
            eqs.append(mk_eq(s, state.approval_live[j], s.mkBoolean(occupied)))

        return mk_and(s, eqs)

    def domain(self, state: State):
        """
        Domain(S) ≜ RunDomain(S) ∧ ApprovalDomain(S) ∧ LivePrefix(S)

        Structural validity only. Do not assume fresh approval, approved
        execution, aggregate capacity, or any other selected property here.
        In particular, stale/mixed approvals are representable states.
        """
        s = self.solver
        d = self.d
        checks = []

        # ---------------------------------------------------------------------
        # 1. TRAINING RUN DOMAIN INVARIANTS
        #
        # For each fixed run slot i:
        # ID(Tᵢ) = ConfiguredIDᵢ ∧ Owner(Tᵢ) = ConfiguredOwnerᵢ
        # ∧ Status(Tᵢ) ∈ Statuses
        # ∧ (Undeclared(Tᵢ) ⇒ Current(Tᵢ) = ε)
        # ∧ (¬Undeclared(Tᵢ) ⇒ Current(Tᵢ) ∈ Configurationsᵢ)
        #
        # Non-undeclared runs must reference one of their own revisions;
        # eligibility for execution is NOT a structural assumption.
        # ---------------------------------------------------------------------

        for run, configured in zip(state.training_runs, self.cfg.training_runs):
            current = d.run_current_configuration(run)
            status = d.run_status(run)
            undeclared = mk_eq(s, status, s.mkString("undeclared"))
            checks.extend([
                mk_eq(s, d.run_id(run), s.mkString(configured.id)),
                mk_eq(s, d.run_owner(run), s.mkString(configured.owner)),
                mk_set_member(s, status, self.status_set),
                mk_implies(s, undeclared, mk_eq(s, current, s.mkString(""))),
                mk_implies(s, mk_not(s, undeclared), mk_set_member(
                    s, current, self.configurations_by_run[configured.id],
                )),
            ])

        # ---------------------------------------------------------------------
        # 2. APPROVAL DOMAIN INVARIANTS
        #
        # ID(Aⱼ) = SlotIDⱼ
        # Lⱼ ⇒ (Run(Aⱼ) ∈ RunIDs ∧ Issuer(Aⱼ) ∈ PrincipalIDs
        #        ∧ ⋁ᵣ (Run(Aⱼ)=r ∧ Configuration(Aⱼ) ∈ Configurationsᵣ))
        # ¬Lⱼ ⇒ Aⱼ = EmptyApprovalⱼ
        #
        # A known issuer need not be an approver in the structural domain.
        # Authorization and property predicates check issuer eligibility.
        # Neither the approved flag nor revision freshness is assumed.
        # Duplicate approval records with different slot IDs are permitted.
        # ---------------------------------------------------------------------

        for j, approval in enumerate(state.approvals):
            live = state.approval_live[j]
            slot_id = self.approval_ids[j]
            run_id = d.approval_training_run(approval)
            revision_id = d.approval_configuration(approval)
            matching_revision = mk_or(s, [
                mk_and(s, [
                    mk_eq(s, run_id, s.mkString(r)),
                    mk_set_member(s, revision_id, revisions),
                ])
                for r, revisions in self.configurations_by_run.items()
            ])
            checks.extend([
                mk_eq(s, d.approval_id(approval), s.mkString(slot_id)),
                mk_implies(s, live, mk_and(s, [
                    mk_set_member(s, run_id, self.run_id_set),
                    mk_set_member(s, d.approval_issuer(approval), self.principal_id_set),
                    matching_revision,
                ])),
                mk_implies(s, mk_not(s, live), mk_eq(
                    s, approval, self._empty_approval(slot_id),
                )),
            ])

        # ---------------------------------------------------------------------
        # 3. LIVE-PREFIX DISCIPLINE
        #
        # LivePrefix(S) ≜ ⋀ⱼ (Lⱼ₊₁ ⇒ Lⱼ)
        #
        # This makes the first-available-slot guard unambiguous.
        # Empty and singleton collections contribute True.
        # ---------------------------------------------------------------------

        for previous, following in zip(state.approval_live, state.approval_live[1:]):
            checks.append(mk_implies(s, following, previous))

        return mk_and(s, checks)

    def transition(self, state: State, request, prime_map):
        """
        Trans(S,q,S′) ≜ Domain(S) ∧ ActionTransition(S,q,S′) ∧ Domain(S′)

        Obtain Domain(S′) by simultaneous substitution of primed terms.
        Action semantics are supplied independently by semantics.py.
        """
        from .semantics import transition

        variables = _state_terms(state)
        current_domain = self.domain(state)
        next_domain = current_domain.substitute(
            list(variables), [prime_map[v] for v in variables],
        ) if variables else current_domain
        return mk_and(self.solver, [
            current_domain,
            transition(self, state, request, prime_map),
            next_domain,
        ])

    def property(self, state: State, name: str):
        """Property(S,name) ≜ PropertyName(S), defined in properties.py."""
        return property_term(self, state, name)


# -----------------------------------------------------------------------------
# ADAPTER FOR THE GENERIC K-INDUCTION AND BMC VERIFICATION ENGINE
# -----------------------------------------------------------------------------


def _state_terms(state):
    """Variables(S) ≜ ordered concatenation of the state dataclass fields."""
    terms = []
    for state_field in fields(state):
        value = getattr(state, state_field.name)
        if isinstance(value, tuple):
            terms.extend(value)
        else:
            terms.append(value)
    return tuple(terms)


def canonical_request(spec, request):
    """
    CanonicalRequest(q) ≜
        ((Action(q) = training.start ∨ Action(q) = training.stop)
         ⇒ Value(q) = ε)
        ∧ Other(q) = ε ∧ Success(q) = false

    The actor, action, target and applicable value remain symbolic.
    Action dispatch and guards establish their admissibility.
    """
    s = spec.solver
    d = spec.d
    action = d.req_action(request)
    unused_value = mk_or(s, [
        mk_eq(s, action, s.mkString("training.start")),
        mk_eq(s, action, s.mkString("training.stop")),
    ])
    return mk_and(s, [
        mk_implies(s, unused_value, mk_eq(s, d.req_value(request), s.mkString(""))),
        mk_eq(s, d.req_other(request), s.mkString("")),
        mk_eq(s, d.req_success(request), s.mkFalse()),
    ])


def build_spec(
    json_name: str,
    json_data: dict | Configuration,
    *,
    property_name: str = "fresh_joint_approval_on_start",
    cex_vars: tuple[str, ...] | None = None,
    learn_lemmas: bool = False,
    learn_timeout_ms: int = 5000,
):
    """
    Return a specification factory:

        spec(solver) → (AbstractStateTransition, Lemmas, [Property])

    json_data normally contains a JSON dictionary, parsed by parser.parse.
    A validated Configuration can also be supplied directly for unit testing
    before the parser is implemented. No parsing is duplicated here.

    Manual lemmas are the default. With learn_lemmas=True, the unchanged
    Houdini learner certifies a jointly inductive subset of candidates.
    """
    from abstraction import AbstractStateTransition, primed

    if property_name not in PROPERTIES:
        raise ValueError(f"Unsupported Open Co-Audit property: {property_name}")

    def spec(solver):
        # ---------------------------------------------------------------------
        # 1. CONSTRUCT THE MODEL AND REGISTER SYMBOLIC VARIABLES
        #
        # Variables ≜ Variables(S) ⧺ (request, actor)
        # PrimeMap ≜ {v ↦ v′ | v ∈ Variables}
        #
        # The request and its explicit actor are recorded in the successor
        # state.
        # ---------------------------------------------------------------------

        if isinstance(json_data, Configuration):
            configuration = json_data
        else:
            from .parser import parse
            configuration = parse(json_data)

        model = ToyOpenCoAuditSpec(solver, configuration)
        current = model.state()
        request = model.request()
        actor = solver.mkConst(model.d.StringSort, "actor")
        variables = [*list(_state_terms(current)), request, actor]
        prime_map = {v: primed(solver, v) for v in variables}

        # ---------------------------------------------------------------------
        # 2. CONSTRUCT THE INITIAL STATE
        #
        # EmptyRequest ≜ mkActionRequest(ε,ε,ε,ε,ε,false)
        # Init(S₀) ≜ Initial(S₀) ∧ Domain(S₀)
        #       ∧ Request = EmptyRequest ∧ Actor = RequestActor(Request)
        # ---------------------------------------------------------------------

        empty = solver.mkString("")
        empty_request = model.d.new_request(
            empty, empty, empty, empty, empty, solver.mkFalse(),
        )
        init = mk_and(solver, [
            model.initial(current),
            model.domain(current),
            mk_eq(solver, request, empty_request),
            mk_eq(solver, actor, model.d.req_actor(request)),
        ])

        # ---------------------------------------------------------------------
        # 3. CONSTRUCT THE COMPLETE TRANSITION RELATION
        #
        # Trans(S,S′) ≜ ModelTransition(S,request′,S′)
        #       ∧ CanonicalRequest(request′) ∧ actor′ = Actor(request′)
        #
        # No frame condition is applied to request or actor: they describe
        # the operation that produced the successor state.
        # ---------------------------------------------------------------------

        next_request = prime_map[request]
        next_actor = prime_map[actor]
        transition = mk_and(solver, [
            model.transition(current, next_request, prime_map),
            canonical_request(model, next_request),
            mk_eq(solver, next_actor, model.d.req_actor(next_request)),
        ])

        # ---------------------------------------------------------------------
        # 4. SELECT COUNTEREXAMPLE DISPLAY VARIABLES
        #
        # CexVars ≜ OrderedUnion(CexGroups[name] for selected names)
        # Group selection changes presentation, not verification semantics.
        # ---------------------------------------------------------------------

        cex_groups = {
            "request": (request,),
            "actor": (actor,),
            "training_runs": current.training_runs,
            "approvals": current.approvals,
            "approval_live": current.approval_live,
        }
        for var in variables:
            cex_groups[str(var)] = (var,)
        selected_names = cex_vars if cex_vars is not None else (
            "actor", "request", "training_runs", "approvals", "approval_live",
        )
        selected_cex_vars = []
        for name in selected_names:
            if name not in cex_groups:
                raise ValueError(
                    f"Unknown counterexample variable: {name}. "
                    f"Available: {', '.join(sorted(cex_groups))}"
                )
            for var in cex_groups[name]:
                if var not in variables:
                    raise ValueError(f"{name} is not a registered symbolic variable")
                if var not in selected_cex_vars:
                    selected_cex_vars.append(var)

        # ---------------------------------------------------------------------
        # 5. CONSTRUCT THE ABSTRACT TRANSITION SYSTEM
        #
        # TS ≜ (Variables, PrimeMap, Init, Trans, CexVars)
        # Inputs = Parameters = ∅: requests are explicit state variables,
        # and fixed catalogue terms are ground SMT constants.
        # ---------------------------------------------------------------------

        transition_system = AbstractStateTransition(
            variables, prime_map, init, transition, selected_cex_vars,
        )
        transition_system.input_variables = ()
        transition_system.parameter_variables = ()

        # ---------------------------------------------------------------------
        # 6. CONSTRUCT MANUAL OR LEARNED INDUCTIVE LEMMAS
        #
        # L(S) ≜ ⋀ NamedCandidates(S)
        # Houdini checks Init ⇒ L and L ∧ Trans ⇒ L′.
        # The generic solver proves L ∧ P, never assumes manual L.
        # ---------------------------------------------------------------------

        canonical_term = canonical_request(model, request)
        if learn_lemmas:
            from .learner import infer_inductive_lemmas
            from .lemmas import lemma_candidates

            candidates = lemma_candidates(
                model, current, request, actor, empty_request, canonical_term,
            )
            lemmas, lemma_report = infer_inductive_lemmas(
                solver,
                transition_system,
                proposed=solver.mkTrue(),
                extra_candidates=candidates,
                # Exclude initial request/actor equalities: those change on
                # every action. Keep other initial equalities as candidates.
                exclude=(actor, request),
                timeout_ms=learn_timeout_ms,
            )
            transition_system.lemma_report = lemma_report
        else:
            from .lemmas import build_lemmas

            lemmas, candidate_names = build_lemmas(
                model, current, request, actor, empty_request, canonical_term,
            )
            transition_system.lemma_report = {
                "status": "Manual invariant candidates (not yet certified)",
                "accepted": candidate_names,
                "removed": [],
            }
        return (
            transition_system,
            lemmas,
            property_terms(model, current, property_name),
        )

    spec.__name__ = json_name
    return spec
