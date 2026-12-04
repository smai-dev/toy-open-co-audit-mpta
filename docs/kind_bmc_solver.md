# `kind_bmc_solver.py` — Generic BMC and k-induction engine

*Technical reference · 4 December 2026*

## 1. Purpose and architecture

`KInductive_BMC` checks state-based safety properties of a symbolic transition system using CVC5. It is independent of the domain encoding: the specification constructs state variables, initial states, transitions, candidate invariants and properties; the engine constructs and solves proof obligations. The optional structural pre-pass is implemented in [`proof_optimizer.py`](proof_optimizer.md).

```text
Domain specification factory
        │  (system, lemmas, properties)
        ▼
KInductive_BMC.load_specification()
        │
        ▼
Optional structural induction ── proved ──► SAFE
        │ not proved / unsupported
        ▼
Exact-depth BMC + scheduled k-induction
        ├── reachable counterexample ─────► UNSAFE
        ├── base + induction proved ──────► SAFE
        └── exhausted bound / unknown ────► UNKNOWN
```

This reference is based on the `kind_bmc_solver.py` in `generic_induction_patch.zip` (2 December 2026), the associated project README and the subsequent execution logs. The archived driver does not contain every later diagnostic print or CLI aggregation change; those differences are identified below. This is documentation, not a new verification or modification of the executable source.

## 2. Symbolic specification contract

Let the transition system be

$$\mathcal M=(X,X',I,T),$$

where $X=(x_1,\ldots,x_n)$ denotes current-state constants, $X'$ their successor constants, $I(X;\Theta)$ the initial condition, and $T(X,X';U,\Theta)$ the transition relation. $U$ denotes fresh transition choices and $\Theta$ fixed symbolic parameters. A state property $P(X;\Theta)$ is a Boolean formula; the goal is $\forall s\in\operatorname{Reach}(\mathcal M):P(s)$.

`load_specification(spec)` expects a callable taking the engine's solver and returning `(system, lemmas, properties)`. The system exposes:

| Attribute | Meaning |
|---|---|
| `variables` | Ordered state constants; together they determine a state. |
| `prime_map` | Current-to-successor variable mapping, sort preserving. |
| `init` | Initial-state formula. |
| `transition` | Complete transition relation, including guards, effects and frames. |
| `cex_variables` | State constants selected for reachable counterexample display. |
| `lemma_report` | Diagnostic status, accepted and removed invariant candidates. |
| `input_variables` (optional) | Explicit transition-local symbolic inputs. |
| `parameter_variables` (optional) | Fixed symbolic parameters, including transition-only parameters. |

`lemmas` is a Boolean formula $L$ (a conjunction of candidates) and `properties` is a list of Boolean terms. All terms must share a compatible CVC5 term manager. State and input symbols must have the intended semantics; the engine does not infer a complete Markov state from arbitrary formulas.

### 2.1 Classification of constants

`_free_constants()` traverses the term DAG, collecting `Kind.CONSTANT` terms. Let $C(F)$ denote that set and $C_X=X\cup X'$. Parameters are inferred as

$$\Theta=\Theta_{\mathrm{declared}}\cup\bigl(C(I)\cup C(L)\cup\bigcup_j C(P_j)\bigr)\setminus C_X,$$

where the set difference applies to inferred constants. If explicit inputs are absent, the engine infers

$$U=C(T)\setminus(C_X\cup\Theta).$$

Explicit inputs override that inference and must be disjoint from state variables and parameters. A transition-only fixed parameter must be declared in `parameter_variables`; otherwise it may be incorrectly freshened at each edge. Conversely, transition choices appearing in state predicates need careful modelling; they must not accidentally become fixed parameters. This is a specification obligation, not a theorem proved by the engine.

### 2.2 Inductive strengthening

If `use_lemmas=True`, each selected formula is replaced by

$$Q_j(X)=L(X)\land P_j(X).$$

If disabled, $Q_j=P_j$. The engine proves the conjunction; it does not treat the candidates as unconditionally true axioms. A proof of $Q_j$ establishes $P_j$. A reachable violation of $Q_j$ may be a violation of $L$ alone, not of $P_j$. Use `--no-lemmas` to isolate the original property. Houdini candidate learning belongs to the domain's specification/learner layer, not this solver module. Diagnostic candidate counts do not themselves establish that strengthening was enabled or that candidates are inductive.

## 3. Solver configuration and time indexing

The constructor creates a CVC5 solver with logic `ALL`, model production enabled, `theoryof-mode=term` and incremental mode enabled. It uses `checkSatAssuming` to check formulas rather than permanently accumulating them as assertions.

### 3.1 State substitution

`at_time(solver, v, t)` constructs a fresh constant of the same sort, with a printable name `v @ t`. Since two calls to `mkConst` can create different constants with identical names, `get_subs(t)` memoises exactly one substitution map per time index:

$$\sigma_t=\{x\mapsto x_t\mid x\in X\}.$$

`_at(F,t)` applies this simultaneous substitution to a state formula. Fixed parameters are not renamed.

`get_trans(i,j)` constructs and caches an edge formula using $\sigma_i$ for current state, $X'\mapsto X_j$ for next state and fresh $U_{i,j}$ for transition inputs:

$$T_{i,j}=T(X_i,X_j;U_{i,j},\Theta).$$

Fresh inputs per edge allow nondeterministic choices to vary between transitions. `get_unrolling(k)` builds

$$\mathcal U_k=\bigwedge_{i=0}^{k-1}T_{i,i+1},\qquad \mathcal U_0=\top.$$

### 3.2 Caches and specification lifecycle

| Cache | Key / value |
|---|---|
| `subs_cache` | Time index → current-state substitution map. |
| `input_subs_cache` | Edge pair → fresh transition inputs. |
| `trans_cache` | Edge pair → substituted transition formula. |
| `_structural` | Structural induction helper for the loaded model. |
| `_structural_batch_result` | Result of attempting the conjunction of loaded properties. |

`load_specification()` clears these caches and the stored counterexample list. They are scoped to a loaded specification. Mutating a system or properties in place without invalidation is unsupported; reload the specification when its semantics or assumptions change. Formula construction is reused, but the code does not implement a persistent external proof database.

## 4. Bounded model checking (BMC)

For a checked formula $Q$, `get_bmc(Q,k)` constructs an **exact-depth** counterexample query:

$$\operatorname{BMC}_k=I(X_0)\land\mathcal U_k\land\neg Q(X_k).$$

At depth zero this is $I(X_0)\land\neg Q(X_0)$. The classical driver checks every depth from zero through its inclusive bound, so it detects violations that occur before the configured maximum as well as at that maximum.

| SMT result | Meaning |
|---|---|
| SAT | A reachable violation of the checked formula at depth $k$. |
| UNSAT | No violating execution of exactly that length. |
| UNKNOWN | This bounded obligation has not been decided. |

`print_trace(k)` retrieves the model's values for `cex_variables` at all times $0,\ldots,k$, with transitions separated by `--->`. It must be called before a subsequent solver query can overwrite the model. The selected display variables are a projection of the counterexample, not necessarily every symbolic input or state field. With sequential exhaustive BMC, the first SAT depth is minimal in transition count for that checked formula, assuming preceding depths returned UNSAT.

## 5. k-induction

### 5.1 Induction hypotheses and simple paths

`get_k_hypothesis(Q,k)` constructs

$$H_k=\bigwedge_{i=0}^{k-1}Q(X_i).$$

`get_simple_path(k)` requires distinct complete states at every pair of time indices:

$$SP_k=\bigwedge_{0\leq i<j\leq k}\neg\Bigl(\bigwedge_{x\in X}x_i=x_j\Bigr).$$

This excludes paths with repeated states. Its construction has $\binom{k+1}{2}$ disequality-of-state obligations, each over all registered state variables. The shortest-counterexample argument justifies excluding cycles for a time-homogeneous transition system with complete state, fixed parameters and independently selectable transition inputs. The property must be state-based; temporal/history dependencies must be represented in the state if needed.

### 5.2 Inductive step

`get_k_induction(Q,k)` constructs

$$\operatorname{IND}_k=\mathcal U_k\land H_k\land SP_k\land\neg Q(X_k).$$

There is deliberately **no initial-state constraint** in this query: the induction window starts from an arbitrary state. UNSAT establishes the simple-path step; together with the required UNSAT base cases it establishes safety for arbitrary execution lengths within the model. A SAT induction query alone is not a reachable counterexample, since its first state need not be reachable.

### 5.3 Transition-decomposed induction

If `split_induction=True`, `get_k_induction_cases()` splits only the final transition using the generic partitioner in `proof_optimizer.py`. If

$$T_{k-1,k}=C\land\bigvee_{a=1}^{m}B_a,$$

then with $D_k=\mathcal U_{k-1}\land H_k\land SP_k\land\neg Q(X_k)$ the obligations are

$$\operatorname{IND}_{k,a}=D_k\land C\land B_a.$$

Their disjunction is equivalent to the original induction query. Every case must be UNSAT to establish the step; one SAT case suffices to refute the step. If no case is SAT but any case is UNKNOWN, the combined step is UNKNOWN. `check_k_induction()` returns immediately on SAT, preserving that model for diagnostics. Earlier edges remain unrestricted; this avoids enumerating all $m^k$ action sequences. BMC itself is unchanged.

## 6. Verification driver and result interpretation

`check_property(Q)` first attempts `try_structural_induction(Q)` if enabled and the maximum bound permits one step. If that proves safety, no BMC is needed. Otherwise the ordinary driver is used:

```text
for depth = 0 ... max_k_step:
    r = SAT?(BMC_depth)
    if r = SAT:     print reachable trace; return UNSAFE
    if r = UNKNOWN: return UNKNOWN
    if depth is a scheduled induction depth:
        r = SAT?(IND_depth), optionally split
        if r = UNSAT: return SAFE
        otherwise:    continue (optional induction diagnostics)
return UNKNOWN
```

The induction schedule is $k=b+j\Delta$ with $j\ge0$, $b=$ `base_k_step`, $\Delta=$ `k_step`, and $k\le$ `max_k_step`. BMC is checked at every depth regardless of this schedule. Depth zero alone cannot prove inductive safety in this driver. The defaults are $b=1$, $\Delta=1$ and bound 50 if neither depth argument is set. Both positive schedule values and a nonnegative maximum are required; a nonzero bound cannot be below the first induction depth. `the_depth` and `max_k_step` may not specify conflicting limits.

If `step_cex_vars` is supplied, `print_state_vars(t)` displays the selected induction-state values; on a reachable BMC violation the trace is printed before any optional step diagnostic. SAT or UNKNOWN induction can be followed by a larger induction depth; BMC UNKNOWN terminates this archived driver rather than skipping a base case. An exception or an external process timeout must not be interpreted as a safety proof.

### 6.1 Property decomposition and structural batch reuse

A specification can return $[Q_1,\ldots,Q_m]$ where the intended requirement is $\bigwedge_j Q_j$. Classical verification attempts the fragments individually. Independent inductiveness can be more demanding than joint inductiveness because other conjuncts may be needed as hypotheses. `try_structural_induction()` flattens top-level ANDs across the registered properties, deduplicates them and attempts their conjunction once:

$$Q_{\mathrm{batch}}=\bigwedge_j Q_j.$$

If initiation and preservation of this batch are proved, every constituent follows. The cached batch result is reused for subsequent constituents; no new solver work is necessary. A failed batch attempt is not UNSAFE and falls back to classical verification. For a property outside the registered list the helper checks it directly. The cache is in-process and scoped to the loaded system, not a proof of an unrelated property or changed model. Runtime/value/type/not-implemented exceptions caught by the archived helper result in fallback, not success.

## 7. API reference

| Function / method | Role |
|---|---|
| `at_time(solver,v,t)` | Construct one time-indexed constant. |
| `KInductive_BMC(...)` | Configure solver, depth schedule, strengthening and optimisations. |
| `_free_constants(F)`, `_and(terms)` | Collect constants; construct conjunction (empty = true). |
| `load_specification(spec)` | Build system, infer inputs, strengthen properties, reset caches. |
| `get_subs(t)`, `_at(F,t)` | Cache state symbols and instantiate state formulas. |
| `get_trans(i,j)`, `get_unrolling(k)` | Instantiate and cache edges; compose paths. |
| `get_simple_path(k)`, `get_k_hypothesis(Q,k)` | Build simple-path and induction hypotheses. |
| `get_bmc(Q,k)` | Exact-depth violation query. |
| `get_k_induction(Q,k)` | Monolithic induction step. |
| `get_k_induction_cases(Q,k)` | Equivalent final-edge partitions. |
| `check_k_induction(Q,k)` | Solve and aggregate induction cases. |
| `try_structural_induction(Q)` | Attempt sufficient unrestricted 1-induction / reuse batch proof. |
| `check_property(Q)` | Main verification driver; returns status string. |
| `print_trace(k)`, `print_state_vars(t)` | Reachable trace and optional induction diagnostic. |
| `solve(F)` | Auxiliary query: returns current-state model conjunction on SAT, `None` on UNSAT, raises on UNKNOWN. |
| `load_traces(name)` | Legacy global-callable trace lookup; not part of proof construction. |

## 8. Command-line integration

The Open Co-Audit adapter `audit/verifier.py` selects a property, builds the specification, calls the generic engine and reports an aggregate result. The public CLI is domain-specific; the engine API above is generic.

| CLI option | Effect |
|---|---|
| `--property NAME` | Select registered requirement or obligation layout. |
| `--depth N`, `--max-k-step N` | Inclusive maximum bound; compatible aliases. |
| `--base-k-step N`, `--k-step N` | First induction depth and increment. |
| `--no-lemmas` | Check original formula rather than strengthen with $L$. |
| `--learn-lemmas`, `--learn-timeout-ms N` | Domain learner settings; not a solver pre-pass. |
| `--structural-induction` | Attempt unrestricted structural 1-induction. |
| `--structural-timeout-ms N` | Per structural SMT query limit (default 10000 ms). |
| `--split-induction` | Split final edge of classical induction only. |
| `--cex-vars ...` | Select reachable trace fields/groups. |
| `--show-step-cex-on ...` | Enable induction countermodel diagnostics. |

The timeout applies to the structural solver's individual SMT checks, not the entire invocation, Python-side transformations or classical fallback. Use an external process limit for a total execution budget and record a timeout as an unresolved run.

```bash
# Reachable mixed-version counterexample.
python -u -m audit.verifier \
    audit/configurations/04_mixed_version_approvals.json \
    --property fresh_joint_approval_on_start \
    --depth 1 --no-lemmas \
    --cex-vars actor,request,training_runs,approvals,approval_live

# Large instance: unrestricted structural proof, classical fallback enabled.
python -u -m audit.verifier \
    audit/configurations/07_large_secure.json \
    --property joint_approval_on_start \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --structural-timeout-ms 10000 \
    --cex-vars actor,request,training_runs,approvals,approval_live
```

The CLI reports `SOLVER_RESULT=SAFE|UNSAFE|UNKNOWN|ERROR` with exit codes 0, 1, 2 and 3. Any reachable violation dominates UNKNOWN, and SAFE requires all selected obligations to be proved. The archived adapter checks all properties; the later README describes short-circuiting on first UNSAFE. The recent logs show later messages for successful structural proofs and cache hits. These are reporting/driver-version differences rather than different safety definitions. `[SOLVE]` timings are around each `check_property` call, excluding prior specification construction; sum relevant calls for decomposed checks. They are not end-to-end runtime.

## 9. Soundness and scope

A `SAFE` result requires a sound initial condition and transition encoding, correct time-indexing, complete state for simple-path reasoning, and valid proof transformations. A proof does not establish that the encoded transition model faithfully represents a deployed system. The solver is an experimental engine, not a fully certified proof kernel; generic transformations and cache boundaries should be tested independently. `UNKNOWN` means unresolved, never unsafe or safe by default. Liveness, unmodelled physical behaviour, and arbitrary growth of configured finite entity catalogues are outside these state-safety guarantees. Quantifier-free finite expansion does not imply that the overall SMT state space is finite (for example, unconstrained integers or strings may be unbounded).

For the optional structural algorithm, sufficient proof rules, their limitations and Case 07 benchmarking results, see [Structural induction and proof optimisation](proof_optimizer.md).
