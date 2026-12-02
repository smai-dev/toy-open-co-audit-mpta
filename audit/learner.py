"""Toy Open Co-Audit — Houdini-style inductive lemma learner.

Adapted from the supplied generic learner; no changes to the BMC engine.
"""

import time

from cvc5 import Kind, Solver

from utils import (
    # Boolean helpers
    mk_and,
    BOLD,
    RESET,
    GREEN_BOLD,
    RED_BOLD,
    YELLOW_BOLD
)


def _conjuncts(term):
    """
    Recursively flatten conjunctions into atomic SMT constraints.

    A ∧ (B ∧ C) → [A, B, C]

    This exposes the individual initial-state equalities
    used as candidates by the Houdini learner.
    """
    if term.getKind() == Kind.AND:
        return [
            conjunct
            for child in term
            for conjunct in _conjuncts(child)
        ]

    return [term]


"""Houdini-style invariant inference for a symbolic transition system.

The candidate set is pruned using initiation and consecution queries.
Only jointly inductive candidates are returned as optional strengthening.
On an inconclusive solver result, return True (no strengthening).
"""


def infer_inductive_lemmas(
    solver,
    system,
    proposed,
    exclude=(),
    extra_candidates=None,
    timeout_ms=5000,
):
    """Certify proposed lemmas plus optional initial-state equalities.

    Optionally include initial-state equalities as candidates. They are
    removed if transitions can invalidate them. For large bounded models,
    exclude all state variables to avoid generating these extra candidates.

    Return:
        (certified conjunction, diagnostic report)
    """

    learner_start = time.monotonic()

    def finish_learning():
        elapsed = time.monotonic() - learner_start
        print("")
        print(f"[LEARN] Learning time: {elapsed:.4f} seconds")
        print("")

    checker = Solver(solver.getTermManager())
    checker.setLogic("ALL")
    checker.setOption("incremental", "true")
    checker.setOption("produce-models", "true")
    checker.setOption("theoryof-mode", "term")
    checker.setOption("tlimit-per", str(timeout_ms))

    # ------------------------------------------------------------
    # Candidate collection
    # ------------------------------------------------------------

    candidates = {
        f"proposed_{i}": term
        for i, term in enumerate(_conjuncts(proposed))
    }

    candidates.update(extra_candidates or {})

    excluded = set(exclude)
    state_variables = set(system.variables)

    for fact in _conjuncts(system.init):
        if fact.getKind() != Kind.EQUAL:
            continue

        for variable in fact:
            if variable in state_variables and variable not in excluded:
                candidates[f"initial_{variable.getSymbol()}"] = fact
                break

    # ------------------------------------------------------------
    # Remove duplicates / literal True
    # ------------------------------------------------------------

    seen = set()
    unique_candidates = {}

    for name, term in candidates.items():
        if term in seen:
            continue

        if term.isBooleanValue() and term.getBooleanValue():
            continue

        seen.add(term)
        unique_candidates[name] = term

    candidates = unique_candidates

    # ------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------

    print()
    print(
        f"{BOLD}Learning using Houdini-style inductive invariant derivation ...{RESET}"
    )
    print()
    print("[LEARN] Starting Houdini invariant inference")
    print(f"[LEARN] timeout per solver query = {timeout_ms} ms")
    print(f"[LEARN] initial candidate count  = {len(candidates)}")
    print("[LEARN] initial candidates:")

    for name in candidates:
        print(f"[LEARN]   {name}")

    # print("[LEARN] ----------------------------------------")

    report = {
        "accepted": [],
        "removed": [],
        "status": "",
    }

    next_variables = [
        system.prime_map[v]
        for v in system.variables
    ]

    not_term = lambda term: checker.mkTerm(
        Kind.NOT,
        term,
    )

    iteration = 0

    # ------------------------------------------------------------
    # Houdini loop
    # ------------------------------------------------------------

    while candidates:
        iteration += 1

        print()
        print(f"[LEARN] iteration {iteration}")
        print(f"[LEARN] remaining candidates = {len(candidates)}")

        # Construct the conjunction of the remaining candidates.
        #
        # I(S) ≜ ⋀_{L ∈ Candidates} L(S)
        #
        # Convert dict_values to a tuple to support singleton candidates.
        joint = mk_and(
            checker,
            tuple(candidates.values()),
        )

        # --------------------------------------------------------
        # Initiation:
        #
        #     Init /\ !Candidates
        #
        # UNSAT means all current candidates hold initially.
        # --------------------------------------------------------

        base = mk_and(
            checker,
            [
                system.init,
                not_term(joint),
            ],
        )

        start = time.monotonic()
        result = checker.checkSatAssuming(base)
        elapsed = time.monotonic() - start

        print(
            f"[LEARN] initiation result = {result} "
            f"({elapsed:.4f}s)"
        )

        if result.isUnknown():
            explanation = result.getUnknownExplanation()

            print(
                "[LEARN] initiation UNKNOWN explanation = "
                f"{explanation}"
            )

            print("[LEARN] candidates at UNKNOWN:")

            for name in candidates:
                print(f"[LEARN]   {name}")

            report["status"] = (
                f"{YELLOW_BOLD}⍰ UNKNOWN in initiation; "
                f"reason={explanation}; "
                f"no optional lemmas admitted{RESET}"
            )
            finish_learning()
            return solver.mkTrue(), report

        # --------------------------------------------------------
        # Some candidate is already false in Init.
        # --------------------------------------------------------

        if result.isSat():
            bad = [
                name
                for name, term in candidates.items()
                if checker.getValue(term).isBooleanValue()
                and not checker.getValue(term).getBooleanValue()
            ]

            print(
                f"[LEARN] initiation counterexample; "
                f"removing {len(bad)} candidate(s)"
            )

            for name in bad:
                print(f"[LEARN]   remove {name}")

        # --------------------------------------------------------
        # Joint preservation:
        #
        #     I(S) ∧ Trans(S, S′) ∧ ¬I(S′)
        #
        # UNSAT:
        #     All remaining candidates are jointly inductive.
        #
        # SAT:
        #     Extract falsified candidates from the successor state
        #     and remove them before the next iteration.
        # --------------------------------------------------------

        else:
            # ----------------------------------------------------
            # 1. CONSTRUCT NEXT-STATE CANDIDATES
            #
            # Lᵢ(S′) ≜ Lᵢ(S)[v ↦ v′]
            #
            # Each current-state variable is replaced by its
            # corresponding next-state variable.
            # ----------------------------------------------------

            primed_candidates = {
                name: term.substitute(
                    list(system.variables), next_variables,
                )
                for name, term in candidates.items()
            }

            # ----------------------------------------------------
            # 2. CONSTRUCT THE JOINT NEXT-STATE INVARIANT
            #
            # I(S′) ≜ ⋀ᵢ Lᵢ(S′)
            # ----------------------------------------------------

            joint_prime = mk_and(
                checker,
                tuple(primed_candidates.values()),
            )

            # ----------------------------------------------------
            # 3. CHECK JOINT PRESERVATION
            #
            # I(S) ∧ Trans(S, S′) ∧ ¬I(S′)
            #
            # One query replaces the individual preservation
            # checks over all remaining candidates.
            # ----------------------------------------------------

            joint_step = mk_and(checker, [
                joint,
                system.transition,
                not_term(joint_prime),
            ])

            start = time.monotonic()
            step_result = checker.checkSatAssuming(joint_step)
            elapsed = time.monotonic() - start

            print(
                f"[LEARN] joint preservation = {step_result} "
                f"({elapsed:.4f}s)"
            )

            # ----------------------------------------------------
            # 4. UNSAT: ALL CANDIDATES ARE PRESERVED
            #
            # I(S) ∧ Trans(S, S′) ⇒ I(S′)
            #
            # Initiation was already proved UNSAT.
            # Therefore the joint invariant is inductive.
            # ----------------------------------------------------

            if step_result.isUnsat():
                print(
                    "[LEARN] all remaining candidates jointly preserved"
                )

                report["accepted"] = list(candidates)
                report["status"] = (
                    f"{GREEN_BOLD}✔ CERTIFIED: initiation and joint "
                    f"preservation UNSAT{RESET}"
                )

                finish_learning()
                return joint, report

            # ----------------------------------------------------
            # 5. UNKNOWN: DO NOT ADMIT UNPROVED CANDIDATES
            #
            # An inconclusive joint query does not establish
            # that the candidates are inductive.
            #
            # Return an empty optional strengthening.
            # ----------------------------------------------------

            if step_result.isUnknown():
                reason = step_result.getUnknownExplanation()

                print(
                    f"[LEARN] joint preservation UNKNOWN: {reason}"
                )

                report["status"] = (
                    f"{YELLOW_BOLD}⍰ UNKNOWN in joint preservation; "
                    f"no optional lemmas admitted{RESET}"
                )

                finish_learning()
                return solver.mkTrue(), report

            # ----------------------------------------------------
            # 6. SAT: IDENTIFY VIOLATED NEXT-STATE CANDIDATES
            #
            # The solver provides a transition satisfying:
            #
            #     I(S) ∧ Trans(S, S′) ∧ ¬I(S′)
            #
            # At least one Lᵢ(S′) must be false.
            #
            # Inspect the model to identify every candidate
            # falsified by this counterexample.
            #
            # All model values must be read before issuing
            # another satisfiability query.
            # ----------------------------------------------------

            bad = []

            for name, prime_term in primed_candidates.items():
                value = checker.getValue(prime_term)

                if value.isBooleanValue() and not value.getBooleanValue():
                    bad.append(name)

            print(
                f"[LEARN] joint counterexample; "
                f"removing {len(bad)} candidate(s)"
            )

            for name in bad:
                print(f"[LEARN]   remove {name}")


        # --------------------------------------------------------
        # Defensive check
        # --------------------------------------------------------

        if not bad:
            print(
                "[LEARN] SAT result obtained, but no falsified "
                "candidate could be extracted from the model"
            )

            report["status"] = (
                f"{YELLOW_BOLD}⍰ INCONCLUSIVE candidate evaluation; "
                f"no lemmas admitted{RESET}"
            )

            return solver.mkTrue(), report

        # --------------------------------------------------------
        # Remove refuted candidates
        # --------------------------------------------------------

        for name in bad:
            del candidates[name]

        report["removed"].extend(bad)

        print(
            f"[LEARN] candidates after removal = "
            f"{len(candidates)}"
        )

    # ------------------------------------------------------------
    # Everything was rejected.
    # ------------------------------------------------------------

    print()
    print("[LEARN] all candidates were removed")

    report["status"] = (
        f"{GREEN_BOLD}✔ CERTIFIED: empty strengthening{RESET}"
    )
    finish_learning()
    return solver.mkTrue(), report
