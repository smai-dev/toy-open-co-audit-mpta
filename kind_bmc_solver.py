from cvc5 import Solver, Kind
from utils import BOLD, RED_BOLD, GREEN_BOLD, YELLOW_BOLD, RESET


def at_time(solver, v, t):
    return solver.mkConst(v.getSort(), f"{v.getSymbol()} @ {t}")


class KInductive_BMC:
    def __init__(self, the_depth=None, use_lemmas=True, step_cex_vars=None,
                 *, base_k_step=1, k_step=1, max_k_step=None,
                 split_induction=False, structural_induction=False,
                 structural_timeout_ms=10000):
        if the_depth is not None and max_k_step is not None and the_depth != max_k_step:
            raise ValueError("the_depth and max_k_step specify different limits")
        limit = max_k_step if max_k_step is not None else the_depth
        if limit is None:
            limit = 50
        if base_k_step < 1 or k_step < 1 or limit < 0:
            raise ValueError("base_k_step and k_step must be positive; max_k_step must be nonnegative")
        # Existing PDR code constructs this helper with depth=0 for utilities.
        if limit != 0 and base_k_step > limit:
            raise ValueError("base_k_step must not exceed max_k_step")
        self.solver = Solver()
        self.solver.setLogic("ALL")
        self.solver.setOption("produce-models", "true")
        self.solver.setOption("theoryof-mode", "term")
        self.solver.setOption("incremental", "true")
        self.cex = []
        self.subs_cache = {}
        self.input_subs_cache = {}
        self.trans_cache = {}
        self.input_variables = []
        self.depth = limit  # Compatibility alias; inclusive transition bound.
        self.base_k_step = base_k_step
        self.k_step = k_step
        self.max_k_step = limit
        self.use_lemmas = use_lemmas
        self.step_cex_vars = step_cex_vars
        self.split_induction = split_induction
        self.structural_induction = structural_induction
        if structural_timeout_ms < 1:
            raise ValueError("structural_timeout_ms must be positive")
        self.structural_timeout_ms = structural_timeout_ms
        self._structural = None
        self._structural_batch_result = None

    @staticmethod
    def _free_constants(formula):
        constants, seen, pending = set(), set(), [formula]
        while pending:
            term = pending.pop()
            if term in seen:
                continue
            seen.add(term)
            if term.getKind() == Kind.CONSTANT:
                constants.add(term)
            pending.extend(term)
        return constants

    def _and(self, terms):
        terms = list(terms)
        if not terms:
            return self.solver.mkTrue()
        return terms[0] if len(terms) == 1 else self.solver.mkTerm(Kind.AND, *terms)

    def load_specification(self, spec):
        """Load a callable returning (transition_system, lemmas, properties)."""
        if not callable(spec):
            raise ValueError("Specification must be a callable")
        self.system, self.lemmas, self.properties = spec(self.solver)
        self.subs_cache.clear()
        self.input_subs_cache.clear()
        self.trans_cache.clear()
        self.cex = []
        self._structural = None
        self._structural_batch_result = None
        # In IAM, T-only non-state constants are transition choices/witnesses.
        # Explicit input_variables overrides this inference. Fixed T-only
        # symbolic parameters must be declared in parameter_variables.
        state_constants = set(self.system.variables) | set(self.system.prime_map.values())
        parameters = set(getattr(self.system, "parameter_variables", ()))
        for formula in [self.system.init, self.lemmas, *self.properties]:
            parameters.update(self._free_constants(formula) - state_constants)
        declared_inputs = getattr(self.system, "input_variables", None)
        if declared_inputs is None:
            inputs = self._free_constants(self.system.transition) - state_constants - parameters
        else:
            inputs = set(declared_inputs)
            if inputs & (state_constants | parameters):
                raise ValueError("Transition inputs cannot also be state variables or fixed parameters")
        self.input_variables = sorted(inputs, key=lambda v: v.getId())
        if self.use_lemmas:
            # Prove the strengthened property; do not assume its lemmas true.
            self.properties = [self._and([self.lemmas, p]) for p in self.properties]

    def load_traces(self, trace_func_name):
        trace_func = globals().get(trace_func_name)
        if trace_func is None:
            raise ValueError(f"Trace function '{trace_func_name}' not found")
        if not callable(trace_func):
            raise TypeError(f"'{trace_func_name}' is not a callable function")
        return trace_func()

    def solve(self, formula):
        result = self.solver.checkSatAssuming(formula)
        if result.isSat():
            literals = [self.solver.mkTerm(Kind.EQUAL, v, self.solver.getValue(v))
                        for v in self.system.variables]
            return self.solver.simplify(self._and(literals))
        if not result.isUnsat():
            raise RuntimeError(f"Solver returned UNKNOWN: {result.getUnknownExplanation()}")
        return None

    def get_subs(self, i):
        # mkConst is fresh even when the same printed name is supplied twice.
        # Cache only the requested timestamp; never overwrite a cached i+1.
        if i not in self.subs_cache:
            self.subs_cache[i] = {
                v: at_time(self.solver, v, i) for v in self.system.variables
            }
        return self.subs_cache[i]

    def _at(self, formula, t):
        substitutions = self.get_subs(t)
        return formula.substitute(list(substitutions), list(substitutions.values()))

    def get_trans(self, t_prev, t_curr):
        edge = (t_prev, t_curr)
        if edge not in self.trans_cache:
            previous = self.get_subs(t_prev)
            current = self.get_subs(t_curr)
            inputs = {
                v: self.solver.mkConst(v.getSort(), f"{v} @ input {t_prev}:{t_curr}")
                for v in self.input_variables
            }
            self.input_subs_cache[edge] = inputs
            substitutions = dict(previous)
            substitutions.update({self.system.prime_map[v]: current[v]
                                  for v in self.system.variables})
            substitutions.update(inputs)
            self.trans_cache[edge] = self.system.transition.substitute(
                list(substitutions), list(substitutions.values()))
        return self.trans_cache[edge]

    def get_unrolling(self, k):
        return self._and(self.get_trans(i, i + 1) for i in range(k))

    def get_simple_path(self, k):
        path = []
        for i in range(k + 1):
            for j in range(i + 1, k + 1):
                equalities = [self.solver.mkTerm(Kind.EQUAL,
                              self.get_subs(i)[v], self.get_subs(j)[v])
                              for v in self.system.variables]
                path.append(self.solver.mkTerm(Kind.NOT, self._and(equalities)))
        return self._and(path)

    def get_k_hypothesis(self, prop, k):
        return self._and(self._at(prop, i) for i in range(k))

    def get_bmc(self, prop, k):
        # Exact-depth query. The driver checks every depth from 0 through k.
        return self._and([
            self._at(self.system.init, 0),
            self.get_unrolling(k),
            self.solver.mkTerm(Kind.NOT, self._at(prop, k)),
        ])

    def get_k_induction(self, prop, k):
        # No Init constraint here: the starting state must remain arbitrary.
        return self._and([
            self.get_unrolling(k),
            self.get_k_hypothesis(prop, k),
            self.get_simple_path(k),
            self.solver.mkTerm(Kind.NOT, self._at(prop, k)),
        ])

    def get_k_induction_cases(self, prop, k):
        """Split only the final edge; retain all common k-induction premises."""
        from proof_optimizer import decompose_transition
        if k < 1:
            raise ValueError("Induction depth must be positive")
        context = self._and([
            self.get_unrolling(k - 1),
            self.get_k_hypothesis(prop, k),
            self.get_simple_path(k),
            self.solver.mkTerm(Kind.NOT, self._at(prop, k)),
        ])
        return [self._and([context, case]) for case in
                decompose_transition(self.solver, self.get_trans(k - 1, k))]

    def check_k_induction(self, prop, k):
        """Return SAT on any SAT case; UNSAT only when every case is UNSAT."""
        if not self.split_induction:
            return self.solver.checkSatAssuming(self.get_k_induction(prop, k))
        cases = self.get_k_induction_cases(prop, k)
        print(f"[K-IND] Split into {len(cases)} obligations", flush=True)
        unknown = None
        for i, query in enumerate(cases, 1):
            print(f"[K-IND] Checking obligation {i}/{len(cases)}", flush=True)
            result = self.solver.checkSatAssuming(query)
            if result.isSat():
                return result  # Preserve the countermodel for diagnostics.
            if not result.isUnsat():
                unknown = result
        return unknown if unknown is not None else result

    def try_structural_induction(self, prop):
        """Optional sufficient 1-induction proof before costly BMC queries."""
        if not self.structural_induction or self.max_k_step < 1:
            return False
        from proof_optimizer import StructuralInduction, conjuncts
        try:
            if self._structural is None:
                self._structural = StructuralInduction(
                    self.solver, self.system, timeout_ms=self.structural_timeout_ms)
            if prop in self.properties:
                # Prove the conjunction once, even when the specification
                # returns independent run/party or other property fragments.
                if self._structural_batch_result is None:
                    rows = list(dict.fromkeys(
                        row for p in self.properties for row in conjuncts(p)))
                    self._structural_batch_result = self._structural.check(self._and(rows))
                return self._structural_batch_result
            return self._structural.check(prop)
        except (RuntimeError, ValueError, TypeError, NotImplementedError) as exc:
            print(f"[STRUCTURAL] Unsupported proof shape: {exc}; fallback", flush=True)
            self._structural_batch_result = False
            return False

    def print_trace(self, k):
        print("\033[1mTrace\033[0m:")
        print("")
        for i in range(k+1):
            subs_i = self.get_subs(i)
            for var in self.system.cex_variables:
                var_at_time = subs_i[var]
                val = self.solver.getValue(var_at_time)
                if i < k:
                    print(f"  /\\ (= {var} {val})")
                else:
                    print(f"{RED_BOLD}  /\\ (= {var} {val}){RESET}")
            
            if i < k:
                print("")
                print("   --->")
                print("")


    def check_property(self, prop):
        print(f"{BOLD}Verifying using BMC and k-induction ...{RESET}")

        print("[LEMMAS] " + self.system.lemma_report["status"])
        print("[LEMMAS] Retained %d candidates; removed %d." % (
            len(self.system.lemma_report["accepted"]),
            len(self.system.lemma_report["removed"]),
        ))

        print(
            f"[K-IND] first k={self.base_k_step}, "
            f"increment={self.k_step}, maximum k={self.max_k_step}"
        )

        # ------------------------------------------------------------
        # Incremental BMC and k-induction.
        #
        # At every depth:
        #   1. Check BMC.
        #   2. If scheduled, check the k-induction step.
        #   3. Optionally display induction counterexample values.
        #
        # An actual BMC counterexample terminates verification.
        # When diagnostics are enabled, inspect the induction step
        # at that depth before returning UNSAFE.
        # ------------------------------------------------------------

        # ------------------------------------------------------------
        # STRUCTURAL INDUCTION AND CACHED PROOF REUSE
        #
        # Attempt structural induction before BMC exploration.
        # A successful proof of the complete property conjunction
        # establishes every individual property obligation.
        #
        # Previously established proofs are reused to avoid
        # redundant verification.
        # ------------------------------------------------------------

        cached = self._structural_batch_result is True

        if self.try_structural_induction(prop):

            if cached:
                print(
                    f"{GREEN_BOLD}✔ SAFE: covered by the "
                    f"certified structural proof.{RESET}"
                )
            else:
                print(
                    f"{GREEN_BOLD}✔ SAFE: initial state and "
                    f"structural induction at k=1 are proved.{RESET}"
                )

            return "SAFE"

        for depth in range(self.max_k_step + 1):

            # --------------------------------------------------------
            # 1. BOUNDED MODEL CHECKING
            # --------------------------------------------------------

            if depth == 0:
                print("[BMC]   Checking initial state", flush=True)
            else:
                print(
                    f"[BMC]   Checking state at depth {depth}",
                    flush=True
                )

            result = self.solver.checkSatAssuming(
                self.get_bmc(prop, depth)
            )

            # --------------------------------------------------------
            # 2. REACHABLE COUNTEREXAMPLE
            # --------------------------------------------------------

            if result.isSat():

                print(
                    f"{RED_BOLD}✘ Checked property violated "
                    f"at depth {depth}{RESET}"
                )

                # Print the reachable BMC counterexample first.
                # This must happen before another solver query.
                self.print_trace(depth)

                # Optional induction diagnostic.
                # Enabled exclusively by --show-step-cex-on.
                if (
                    self.step_cex_vars is not None
                    and depth >= self.base_k_step
                    and (depth - self.base_k_step) % self.k_step == 0
                ):

                    print(
                        f"[K-IND] Checking inductive step k={depth}",
                        flush=True
                    )

                    step_result = self.check_k_induction(prop, depth)

                    if step_result.isSat():

                        print(
                            f"[K-IND] SAT at k={depth}: "
                            "induction counterexample"
                        )

                        for t in range(depth + 1):
                            self.print_state_vars(t)

                    elif step_result.isUnsat():

                        print(
                            f"[K-IND] UNSAT at k={depth}: "
                            "no induction counterexample"
                        )

                    else:

                        print(
                            f"[K-IND] UNKNOWN at k={depth}: "
                            f"{step_result.getUnknownExplanation()}"
                        )

                # BMC has established a reachable violation.
                return "UNSAFE"

            # --------------------------------------------------------
            # 3. BMC UNKNOWN
            # --------------------------------------------------------

            if not result.isUnsat():

                print(
                    f"[BMC] UNKNOWN at depth {depth}: "
                    f"{result.getUnknownExplanation()}"
                )

                return "UNKNOWN"

            # --------------------------------------------------------
            # 4. INDUCTION SCHEDULE
            # --------------------------------------------------------

            if (
                depth < self.base_k_step
                or (depth - self.base_k_step) % self.k_step != 0
            ):
                continue

            # --------------------------------------------------------
            # 5. K-INDUCTION STEP
            # --------------------------------------------------------

            print(
                f"[K-IND] Checking inductive step k={depth}",
                flush=True
            )

            result = self.check_k_induction(prop, depth)

            # --------------------------------------------------------
            # 6. INDUCTION UNSAT: PROPERTY PROVEN
            # --------------------------------------------------------

            if result.isUnsat():

                print(
                    f"{GREEN_BOLD}✔ SAFE: base cases through "
                    f"depth {depth} and induction at "
                    f"k={depth} are UNSAT.{RESET}"
                )

                return "SAFE"

            # --------------------------------------------------------
            # 7. INDUCTION SAT: OPTIONAL COUNTEREXAMPLE
            # --------------------------------------------------------

            if result.isSat():

                # No diagnostic output unless explicitly requested.
                if self.step_cex_vars is not None:

                    print(
                        f"[K-IND] SAT at k={depth}: "
                        "potential spurious counterexample"
                    )

                    # Print every state in the induction window:
                    # S_0, S_1, ..., S_k
                    for t in range(depth + 1):
                        self.print_state_vars(t)

                # SAT induction does not prove the property.
                # Continue checking larger induction depths.
                continue

            # --------------------------------------------------------
            # 8. INDUCTION UNKNOWN
            # --------------------------------------------------------

            print(
                f"[K-IND] UNKNOWN at k={depth}: "
                f"{result.getUnknownExplanation()}"
            )

            # A later induction depth may still succeed.

        # ------------------------------------------------------------
        # 9. MAXIMUM DEPTH REACHED
        # ------------------------------------------------------------

        print(
            f"{YELLOW_BOLD}⍰ No counterexample through depth "
            f"{self.max_k_step}; induction did not establish "
            f"safety.{RESET}"
        )

        return "UNKNOWN"

    def print_state_vars(self, t):
        print(f"[State @ {t}]")
        symbols = {str(v.getSymbol()): v for v in self.system.variables}
        names = symbols if self.step_cex_vars is None else sorted(self.step_cex_vars)
        for name in names:
            if name not in symbols:
                print(f"  [Warning] Variable '{name}' not found. Skipping.")
                continue
            value = self.solver.getValue(self.get_subs(t)[symbols[name]])
            print(f"  {name:<25} = {value}")
