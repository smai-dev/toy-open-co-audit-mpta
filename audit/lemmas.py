"""Manually supplied, quantifier-free Toy Open Co-Audit inductive lemmas.

properties.py defines independent security requirements;
lemmas.py defines structural and historical reachable-state candidates.
The shared solver proves the conjunction of the lemmas and the property;
no unproved lemma is asserted as an assumption.
"""

from utils import (
    mk_and,
    mk_or,
    mk_not,
    mk_eq,
    mk_implies,
    mk_set_member,
)


def domain_lemma(spec, state):
    """All symbolic slots have valid identities, references and live-prefixes.

    L_domain(S) ≜ Domain(S)
    """
    return spec.domain(state)


def initial_approvals_preserved(spec, state):
    """Initially occupied approval slots remain live and unchanged.

    Let m be the number of initial approval records and A⁰ⱼ the configured
    initial record at index j.

    L_initial(S) ≜ ⋀_{0 ≤ j < m} (Liveⱼ ∧ Aⱼ = A⁰ⱼ)

    Init: the specifier installs initial approvals in a contiguous prefix.
    Step: training.approve writes only to a free slot; every other action
    frames both approvals and liveness. There is no revocation in v1.
    This preserves even initially defective records; it does not certify
    their issuer, approved flag or freshness.
    """
    solver = spec.solver
    d = spec.d
    return mk_and(solver, [
        mk_and(solver, [
            state.approval_live[j],
            mk_eq(solver, state.approvals[j], d.approval_term(initial)),
        ])
        for j, initial in enumerate(spec.cfg.approvals)
    ])


def generated_approvals_have_authorized_issuers(spec, state):
    """Every newly created live approval is positive and issued by an approver.

    Let m be the initial approval count and N the total approval capacity.

    L_issuer(S) ≜ ⋀_{m ≤ j < N}
        (Liveⱼ ⇒ (Approved(Aⱼ) ∧ Issuer(Aⱼ) ∈ Approvers))

    Init: all slots with j ≥ m are inactive.
    Step: training.approve requires approver membership and creates a positive
    record. Existing records and fixed permissions remain unchanged.
    Initial records are deliberately excluded: they are input observations,
    not necessarily records created by the model's approval transition.
    """
    solver = spec.solver
    d = spec.d
    m = len(spec.cfg.approvals)
    assertions = []

    for approval, live in zip(state.approvals[m:], state.approval_live[m:]):
        valid_issuer = mk_set_member(
            solver, d.approval_issuer(approval), spec.approver_id_set,
        )
        assertions.append(mk_implies(solver, live, mk_and(solver, [
            d.approval_approved(approval),
            valid_issuer,
        ])))

    return mk_and(solver, assertions)


def generated_approvals_reference_declared_runs(spec, state):
    """Every newly created live approval references a run that was declared.

    DeclaredRun(t) ≜ Status(t) ≠ "undeclared"

    L_reference(S) ≜ ⋀_{m ≤ j < N} (Liveⱼ ⇒
        ⋁ᵢ (Run(Aⱼ) = ID(Tᵢ) ∧ DeclaredRun(Tᵢ)))

    Init: newly allocatable slots are inactive.
    Step: approval creation requires a declared run. No action returns a
    run to undeclared. Fixed run identities and the status domain are
    guaranteed by the specifier. Stale approvals remain representable.
    """
    solver = spec.solver
    d = spec.d
    m = len(spec.cfg.approvals)
    assertions = []

    for approval, live in zip(state.approvals[m:], state.approval_live[m:]):
        matching_declared_run = mk_or(solver, [
            mk_and(solver, [
                mk_eq(solver, d.approval_training_run(approval), d.run_id(run)),
                mk_not(solver, mk_eq(
                    solver, d.run_status(run), solver.mkString("undeclared"),
                )),
            ])
            for run in state.training_runs
        ])
        assertions.append(mk_implies(solver, live, matching_declared_run))

    return mk_and(solver, assertions)


def actor_matches_request(spec, request, actor):
    """Require the symbolic actor to match the request actor.

    L_actor(S) ≜ Actor(S) = RequestActor(Request(S))
    """
    return mk_eq(spec.solver, actor, spec.d.req_actor(request))


def well_formed_request(spec, request, empty_request, canonical_term):
    """Require an initial empty request or a supported canonical action.

    L_request(S) ≜
        Request(S) = EmptyRequest
        ∨ (Action(Request(S)) ∈ Actions ∧ CanonicalRequest(Request(S)))

    Init: empty request.
    Step: explicit action dispatch and canonical-request constraints.
    """
    solver = spec.solver
    valid_action = mk_set_member(
        solver, spec.d.req_action(request), spec.action_id_set,
    )
    return mk_or(solver, [
        mk_eq(solver, request, empty_request),
        mk_and(solver, [valid_action, canonical_term]),
    ])


def request_lemma_candidates(spec, request, actor, empty_request, canonical_term):
    """Construct named candidates for request consistency."""
    return {
        "actor_matches_request": actor_matches_request(spec, request, actor),
        "request_well_formed": well_formed_request(
            spec, request, empty_request, canonical_term,
        ),
    }


def lemma_candidates(spec, state, request, actor, empty_request, canonical_term):
    """Construct the same named candidates for manual and Houdini modes.

    L(S) ≜ L_domain ∧ L_initial ∧ L_issuer ∧ L_reference
        ∧ L_actor ∧ L_request

    The candidates do NOT contain joint approval, revision freshness,
    approved execution or resource capacity requirements.
    """
    return {
        "finite_domain": domain_lemma(spec, state),
        "initial_approvals_preserved": initial_approvals_preserved(spec, state),
        "generated_approvals_have_authorized_issuers":
            generated_approvals_have_authorized_issuers(spec, state),
        "generated_approvals_reference_declared_runs":
            generated_approvals_reference_declared_runs(spec, state),
        **request_lemma_candidates(spec, request, actor, empty_request, canonical_term),
    }


def build_lemmas(spec, state, request, actor, empty_request, canonical_term):
    """Return (manual lemma conjunction, candidate names).

    L(S) ≜ ⋀_{name ∈ Candidates} Candidates[name]

    The generic engine must prove L ∧ P; returning L is not certification.
    """
    candidates = lemma_candidates(
        spec, state, request, actor, empty_request, canonical_term,
    )
    return mk_and(spec.solver, list(candidates.values())), list(candidates)
