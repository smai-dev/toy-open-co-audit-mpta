"""Toy Open Co-Audit command-line adapter for the shared generic solver.

This module does not implement BMC or k-induction. It constructs an Open Co-Audit
specification with the same return contract as iam.specifier.build_spec(), and
passes it straight to the shared KInductive_BMC instance.

Run from the workspace root:
    python -m audit.verifier audit/configurations/03_update_then_start.json \\
        --property fresh_joint_approval_on_start --depth 3
"""
import argparse
import json
import sys
import time
from pathlib import Path

from kind_bmc_solver import KInductive_BMC
from audit.specifier import PROPERTIES, build_spec


def make_argument_parser():
    parser = argparse.ArgumentParser(prog="python -m audit.verifier")
    parser.add_argument("input_file", help="Toy Open Co-Audit v1 JSON configuration")
    parser.add_argument("--property", choices=sorted(PROPERTIES),
                        default="fresh_joint_approval_on_start", help="Property external to JSON")
    parser.add_argument("--engine", choices=("kind",), default="kind")
    parser.add_argument("--depth", type=int, help="Inclusive maximum transition depth")
    parser.add_argument("--base-k-step", type=int, default=1)
    parser.add_argument("--k-step", type=int, default=1)
    parser.add_argument("--max-k-step", type=int,
                        help="Inclusive maximum induction depth (alias --depth)")
    parser.add_argument("--no-lemmas", action="store_true",
                        help="Disable inductive lemma strengthening")
                        
    parser.add_argument("--show-step-cex-on", metavar="a,b,c",
                        help="Names of state variables in induction diagnostics")
    parser.add_argument("--cex-vars",
                        type=str,
                        default=None,
                        metavar="VAR1,VAR2,...",
                        help="Comma-separated symbolic variables or groups to display in counterexamples",
                    )
    parser.add_argument(
        "--learn-lemmas",
        action="store_true",
        help="Enable Houdini-style inductive invariant inference",
    )

    parser.add_argument(
        "--learn-timeout-ms",
        type=int,
        default=5000,
        help="Time limit per Houdini SMT query in milliseconds",
    )
    parser.add_argument("--split-induction", action="store_true",
                        help="Split final transition in classical k-induction")
    parser.add_argument("--structural-induction", action="store_true",
                        help="Try generic structural 1-induction before BMC")
    parser.add_argument("--structural-timeout-ms", type=int, default=10000,
                        help="Timeout per structural proof query in milliseconds")
    return parser



def main(argv=None):
    """
    Execute the Toy Open Co-Audit verification workflow.

    Verification pipeline:

        CLI Arguments
            ↓
        Parse and validate verification options
            ↓
        Load infrastructure configuration (JSON)
            ↓
        Build symbolic specification
            ↓
        Initialize BMC and k-induction engine
            ↓
        Verify selected security properties
            ↓
        Report verification outcome

    The verifier operates over a symbolic transition system:

        TS ≜ (Variables, Init, Trans, Lemmas, Properties)

    For a property P, BMC searches for a reachable violation:

        BMC(k) ≜
            Init(S₀)
            ∧ ⋀_{i=0}^{k-1} Trans(Sᵢ, Sᵢ₊₁)
            ∧ ¬P(Sₖ)

    K-induction attempts to establish the property inductively,
    optionally using strengthening lemmas.

    The verification engine performs the actual SMT checks.
    This function configures and orchestrates the verification.
    """

    try:

        # ---------------------------------------------------------------------
        # 0. PARSE COMMAND-LINE ARGUMENTS
        #
        # make_argument_parser() defines the supported CLI options,
        # including:
        #
        #     --depth               Maximum verification depth
        #     --max-k-step          Alternative maximum k bound
        #     --base-k-step         Initial k-induction bound
        #     --k-step              Increment between induction bounds
        #     --property            Security property to verify
        #     --no-lemmas           Disable strengthening lemmas
        #     --learn-lemmas        Learn a jointly inductive subset
        #     --learn-timeout-ms    Time limit per learner SMT query
        #     --cex-vars            Counterexample display variables
        #     --show-step-cex-on    Step-counterexample display variables
        #
        # parse_args(argv) converts the arguments into a namespace.
        #
        # If argv is None, argparse reads the process command line.
        # ---------------------------------------------------------------------

        args = make_argument_parser().parse_args(argv)

        # ---------------------------------------------------------------------
        # 1. VALIDATE INVARIANT LEARNING OPTIONS
        #
        # Houdini learning and disabling lemmas are mutually exclusive.
        # The learner timeout must be strictly positive.
        # ---------------------------------------------------------------------

        if args.learn_lemmas and args.no_lemmas:
            raise ValueError(
                "--learn-lemmas and --no-lemmas cannot be combined"
            )

        if args.learn_timeout_ms < 1:
            raise ValueError(
                "--learn-timeout-ms must be positive"
            )

        # ---------------------------------------------------------------------
        # 2. VALIDATE THE MAXIMUM VERIFICATION DEPTH
        #
        # The options --depth and --max-k-step represent the same
        # maximum verification bound.
        #
        # If both are specified, they must agree:
        #
        #     depth = max_k_step
        #
        # Otherwise, the configuration is ambiguous and rejected.
        # ---------------------------------------------------------------------

        if args.depth is not None and args.max_k_step is not None \
                and args.depth != args.max_k_step:
            raise ValueError("--depth and --max-k-step specify different limits")

        # ---------------------------------------------------------------------
        # 3. RESOLVE THE VERIFICATION BOUND
        #
        # MaxDepth ≜
        #     max_k_step, if explicitly provided
        #     depth,      otherwise if explicitly provided
        #     50,         otherwise
        #
        # The selected bound limits the depth explored by the
        # combined BMC and k-induction verification engine.
        #
        # It does not alter the initial infrastructure state S₀.
        # ---------------------------------------------------------------------

        depth = args.max_k_step if args.max_k_step is not None else args.depth

        if depth is None:
            depth = 50

        # ---------------------------------------------------------------------
        # 4. VALIDATE THE INDUCTION PARAMETERS
        #
        # Required constraints:
        #
        #     MaxDepth ≥ 1
        #     BaseKStep ≥ 1
        #     KStep ≥ 1
        #     BaseKStep ≤ MaxDepth
        #
        # The induction engine begins at BaseKStep and increases
        # its bound by KStep, without exceeding MaxDepth.
        #
        # Example:
        #
        #     MaxDepth  = 5
        #     BaseKStep = 1
        #     KStep     = 1
        #
        # Candidate induction bounds: k = 1, 2, 3, 4, 5.
        # ---------------------------------------------------------------------

        if depth < 1 or args.base_k_step < 1 or args.k_step < 1:
            raise ValueError("Depth, base-k-step, and k-step must be positive")

        if args.base_k_step > depth:
            raise ValueError("base-k-step cannot exceed the maximum depth")

        # ---------------------------------------------------------------------
        # 5. LOAD THE INFRASTRUCTURE CONFIGURATION
        #
        # Read the JSON scenario from the specified input file.
        #
        # The JSON describes the initial audited infrastructure configuration:
        #
        #     - Treaty parties and principals
        #     - Facility and access permissions
        #     - Software images and model identities
        #     - Immutable training configuration revisions
        #     - Training runs and approval records
        #     - Training authorization rulesets
        #     - Bounded approval capacity
        #
        # json.loads() produces Python data structures.
        #
        # The subsequent build_spec() call performs the
        # configuration parsing and symbolic specification setup.
        # ---------------------------------------------------------------------

        data = json.loads(Path(args.input_file).read_text(encoding="utf-8"))

        # ---------------------------------------------------------------------
        # 6. CONSTRUCT THE SYMBOLIC SPECIFICATION FACTORY
        #
        # build_spec() prepares a callable:
        #
        #     spec(solver) →
        #         (AbstractStateTransition, Lemmas, [Property])
        #
        # The specification includes:
        #
        #     Init(S)       Initial infrastructure constraints
        #     Domain(S)     Structural state invariants
        #     Trans(S, S′)  Symbolic action transitions
        #     P(S)          Selected security property
        #
        # Configuration-specific parameters are forwarded to
        # the symbolic model.
        #
        # --cex-vars selects the symbolic variables displayed
        # in ordinary BMC counterexample traces.
        #
        # Example:
        #
        #     --cex-vars actor,request,training_runs,approvals,approval_live
        #
        # The comma-separated argument is converted into a tuple
        # of stripped, nonempty names.
        #
        # If omitted, None allows build_spec() to use its defaults.
        # ---------------------------------------------------------------------

        spec = build_spec(
            Path(args.input_file).stem,
            data,
            property_name=args.property,
            cex_vars=(
                tuple(x.strip() for x in args.cex_vars.split(",") if x.strip())
                if args.cex_vars is not None
                else None
            ),
            # Enable Houdini-style inductive invariant inference.
            learn_lemmas=args.learn_lemmas,
            # Maximum time allowed per Houdini SMT query (milliseconds).
            learn_timeout_ms=args.learn_timeout_ms,
        )

        # ---------------------------------------------------------------------
        # 7. CONFIGURE INDUCTIVE-STEP COUNTEREXAMPLE DISPLAY
        #
        # --show-step-cex-on controls the variables selected for
        # counterexamples generated during inductive-step checks.
        #
        # Example:
        #
        #     --show-step-cex-on actor,request,training_run_0,approval_0,approval_live_0
        #
        # Convert the comma-separated names into a Python set.
        #
        # selected = None:
        #     No explicit step-counterexample selection was requested.
        #
        # selected = {...}:
        #     Forward individual SMT variable names to the engine.
        #     Unlike --cex-vars, this option does not expand group names.
        #
        # This option is distinct from --cex-vars, which controls
        # the ordinary counterexample variable selection in build_spec().
        # ---------------------------------------------------------------------

        selected = None

        if args.show_step_cex_on:
            selected = {v.strip() for v in args.show_step_cex_on.split(",") if v.strip()}

        # ---------------------------------------------------------------------
        # 8. INITIALIZE THE GENERIC VERIFICATION ENGINE
        #
        # KInductive_BMC combines:
        #
        #     - Bounded Model Checking (BMC)
        #     - K-induction
        #     - Optional inductive strengthening lemmas
        #     - Optional final-transition decomposition
        #     - Optional generic structural 1-induction pre-pass
        #
        # Parameters:
        #
        #     depth:
        #         Maximum verification bound.
        #
        #     use_lemmas:
        #         Enable strengthening unless --no-lemmas is specified.
        #         The unchanged engine checks L ∧ P when enabled.
        #
        #     step_cex_vars:
        #         Requested inductive-step counterexample variables.
        #
        #     base_k_step:
        #         Initial induction bound.
        #
        #     k_step:
        #         Increment used when increasing the induction bound.
        #
        #     split_induction:
        #         Decompose the final k-induction transition into cases.
        #     structural_induction:
        #         Try sufficient frame, assignment and witness proofs first.
        #     structural_timeout_ms:
        #         Time limit per structural SMT query; not a global limit.
        #
        # The verification engine is independent of the infrastructure
        # semantics defined in the symbolic specification.
        # ---------------------------------------------------------------------

        verifier = KInductive_BMC(
            depth,
            use_lemmas=not args.no_lemmas,
            step_cex_vars=selected,
            base_k_step=args.base_k_step,
            k_step=args.k_step,
            split_induction=args.split_induction,
            structural_induction=args.structural_induction,
            structural_timeout_ms=args.structural_timeout_ms,
        )

        # ---------------------------------------------------------------------
        # 9. LOAD THE SYMBOLIC SPECIFICATION
        #
        # load_specification(spec) invokes the specification factory
        # using the engine's solver instance.
        #
        # The resulting transition system supplies:
        #
        #     - State variables and their primed counterparts
        #     - Initial-state formula
        #     - Transition relation
        #     - Candidate strengthening lemmas
        #     - Properties to verify
        #
        # The engine then prepares the SMT verification obligations.
        # ---------------------------------------------------------------------
        verifier.load_specification(spec)

        # ---------------------------------------------------------------------
        # 10. VERIFY THE SELECTED PROPERTIES
        #
        # For each property P:
        #
        #     Result(P) ≜ CheckProperty(P)
        #
        # The engine performs BMC and k-induction according to
        # its internal verification procedure.
        #
        # BMC(k) searches for a reachable counterexample of depth k.
        #
        # K-induction attempts to establish that the property
        # is preserved across all modeled transitions.
        #
        # check_property() returns a verification status:
        #
        #     SAFE      Checked formula established by the engine
        #     UNSAFE    Reachable counterexample to the checked formula found
        #
        # With strengthening enabled, the checked formula is L ∧ P.
        # A violation of L alone need not violate P. Use --no-lemmas
        # to isolate the original property if a strengthened check fails.
        #     UNKNOWN   Verification remains inconclusive
        #
        # Results are collected for final status aggregation.
        # ---------------------------------------------------------------------

        results = []

        for prop in verifier.properties:

            # Record the start time for the current property.
            started = time.monotonic()

            # Execute the verification procedure.
            result = verifier.check_property(prop)
            results.append(result)

            # Report elapsed wall-clock time for this property.
            print(f"\n[SOLVE] Solving time: {time.monotonic() - started:.4f} seconds\n")

            # -----------------------------------------------------------------
            # EARLY TERMINATION ON REACHABLE COUNTEREXAMPLE
            #
            # For a conjunctive security property:
            #
            #     P ≜ P₁ ∧ ... ∧ Pₙ
            #
            # A reachable violation of any individual obligation Pᵢ
            # establishes a violation of the complete checked formula.
            #
            # Therefore, the remaining obligations need not be checked.
            # An UNKNOWN result does not justify early termination.
            # -----------------------------------------------------------------

            if result == "UNSAFE":
                break

        # ---------------------------------------------------------------------
        # 11. AGGREGATE VERIFICATION RESULTS
        #
        # Define the overall outcome with the following precedence:
        #
        #     UNSAFE > UNKNOWN > SAFE
        #
        # Rules:
        #
        #     ∃r ∈ Results : r = UNSAFE
        #         ⇒ Outcome = UNSAFE
        #
        #     No UNSAFE ∧ ∃r ∈ Results : r = UNKNOWN
        #         ⇒ Outcome = UNKNOWN
        #
        #     Results ≠ ∅ ∧ ∀r ∈ Results : r = SAFE
        #         ⇒ Outcome = SAFE
        #
        #     Otherwise:
        #         Outcome = ERROR
        #
        # Corresponding process exit codes:
        #
        #     SAFE    → 0
        #     UNSAFE  → 1
        #     UNKNOWN → 2
        #     ERROR   → 3
        #
        # These codes allow scripts and CI pipelines to distinguish
        # verified properties, counterexamples, inconclusive checks,
        # and execution errors.
        # ---------------------------------------------------------------------

        if "UNSAFE" in results:
            outcome, code = "UNSAFE", 1

        elif "UNKNOWN" in results:
            outcome, code = "UNKNOWN", 2

        elif results and all(r == "SAFE" for r in results):
            outcome, code = "SAFE", 0

        else:
            outcome, code = "ERROR", 3

        # ---------------------------------------------------------------------
        # 12. REPORT THE FINAL VERIFICATION OUTCOME
        #
        # Print the shared engine outcome as a machine-readable result:
        #
        #     SOLVER_RESULT=SAFE
        #     SOLVER_RESULT=UNSAFE
        #     SOLVER_RESULT=UNKNOWN
        #     SOLVER_RESULT=ERROR
        #
        # Return the corresponding process exit code.
        # ---------------------------------------------------------------------

        print(f"SOLVER_RESULT={outcome}")
        return code

    # -------------------------------------------------------------------------
    # 13. HANDLE VERIFICATION ERRORS
    #
    # Catch exceptions raised during:
    #
    #     - Argument validation
    #     - JSON loading and configuration parsing
    #     - Symbolic specification construction
    #     - Verification engine initialization
    #     - SMT verification
    #
    # An exception produces:
    #
    #     SOLVER_RESULT=ERROR
    #
    # Argument syntax errors are handled separately by argparse (exit 2).
    # Exit code 3 indicates that the verification could not
    # complete normally. It must not be interpreted as UNSAFE
    # or as proof that the selected property holds.
    # -------------------------------------------------------------------------

    except Exception as exc:
        print("SOLVER_RESULT=ERROR")
        print(f"[Error] {exc}")
        return 3


if __name__ == "__main__":
    sys.exit(main())
