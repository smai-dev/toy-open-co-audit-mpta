# Toy Open Co-Audit — Symbolic Verification of Multi-Party Training Authorization

A research prototype for verifying security requirements governing AI training in a multi-party compute facility. The model translates training authorization policies, lifecycle operations and independent security requirements into quantifier-free SMT formulas, using CVC5 as the reasoning backend.

The project is motivated by Andrew Dickson's *Open Co-Audit* proposal, particularly §8.1, which requires advance declaration and approval of training runs by all treaty parties. This prototype models a restricted part of that proposal: **a training run may execute only when every treaty party has authorized its current configuration revision**. The revision-specific interpretation is a modelling choice intended to prevent stale and mixed-revision approvals from satisfying joint authorization.

The objective is twofold:

- Detect reachable security violations caused by incomplete or defective authorization rules.
- Establish inductive safety guarantees efficiently through reusable, domain-independent proof-obligation transformations.

This is a logical authorization model, not an implementation of the complete Open Co-Audit protocol or a verification of physical GPU workloads.

## Workspace structure

```text
abstraction.py               # Shared symbolic transition-system abstraction
utils.py                     # CVC5 term-construction helpers
kind_bmc_solver.py           # Generic BMC and k-induction engine
proof_optimizer.py           # Generic structural induction optimiser
audit/                      # Open Co-Audit domain specification
   definitions.py            # Python entities and explicit SMT datatypes
   parser.py                 # Configuration parsing and structural validation
   authorization_engine.py   # Authorization guards and ruleset translation
   semantics.py              # Five explicit symbolic action transitions
   specifier.py              # State, initial condition, domain and solver interface
   properties.py             # Independent security properties and decomposition
   lemmas.py                 # Named invariant candidates
   learner.py                # Houdini-style inductive invariant learning
   verifier.py               # Command-line adapter to the generic solver
   configurations/           # Twelve secure, defective and scaling scenarios
   mds/                      # Mathematical specifications of domain modules
tests/                      # Per-configuration scripts and run_all.sh
README.md
```

The root-level verification engine and proof optimiser are independent of the infrastructure model. All domain-specific semantics reside under `audit/`. The command-line adapter builds the symbolic specification and delegates verification to the shared engine. The same transition system is used by the different proof strategies.

## Symbolic model

The model represents one covered compute facility, a finite catalogue of treaty parties and principals, static role assignments, approved software-image and model identities, and immutable training configuration revisions. Each revision has a unique identifier, belongs to one run and specifies its logical GPU demand.

The mutable infrastructure state is

$$S = (TrainingRuns, Approvals, ApprovalLive).$$

| State component | Representation |
|---|---|
| `training_runs` | Fixed-identity symbolic records with a current revision and lifecycle status |
| `approvals` | Bounded records containing an ID, run, issuer, revision and approval flag |
| `approval_live` | Boolean occupancy flags for the approval slots |
| `actor`, `request` | Operation recorded in the successor state for trace reconstruction |

Training run slots are allocated initially, including undeclared placeholders. Approval slots form a live prefix, and a new approval occupies the first free slot. Existing approvals are not overwritten or revoked. The number of records and the immutable entity catalogues are finite model parameters; execution length need not be bounded when an inductive proof succeeds.

Explicit SMT datatypes, strings, Booleans, integers and sets of identifiers represent entities and access relationships. Finite conjunctions, disjunctions and sums are expanded in Python rather than introducing SMT quantifiers.

### Authorization rules and independent requirements

Operators manage runs belonging to their treaty party. Authorized approvers act on behalf of their own party. Auditors have no training mutation privileges. Role memberships and affiliations are fixed in the current model.

For run $t$, required parties $R$ and a fixed freshness flag $f$:

$$HasApprovals(S,t,R,f) = \bigwedge_{p\in R}\bigvee_j Witness(S,t,p,j,f).$$

A witness is a live approving record for the run, issued by an authorized representative of party $p$, referring to a revision belonging to that run. If freshness is required, the record must refer to the current revision.

The configured ruleset determines which parties must approve and whether freshness is enforced. The independent security property instead requires **all** treaty parties, regardless of the configured ruleset. Several examples intentionally relax the enforcement rules to expose violations. A minimum count of approvals is not sufficient: repeated approvals from one party cannot substitute for approval from another.

## Operational semantics

The model defines five actions, with authorization guards separated from functional preconditions and explicit state updates.

| Action | Authorization | Functional effect |
|---|---|---|
| `training.declare` | Operator access to the run | Select a valid revision and move an undeclared run to `declared` |
| `training.update` | Operator access to the run | Change the revision of a declared run |
| `training.approve` | Authorized approver | Append an approval for the current revision of a declared run |
| `training.start` | Operator access and configured party approvals | Check runnable configuration and available GPU capacity; move to `running` |
| `training.stop` | Operator access to the run | Move a running run to `stopped` |

A running revision cannot change. A stopped run is terminal in this model. Approval, declaration and update are subject to their lifecycle preconditions. Approval allocation is bounded; a full approval store blocks further allocation rather than overwriting evidence.

Each action has the following encoding pattern:

```python
return mk_ite(
    solver,
    action_selected,
    mk_and(solver, [
        authorization_guard,
        functional_guard,
        updates,
        frame_conditions,
    ]),
    unchanged(solver, prime_map, variables),
)
```

This is a schematic representation of the explicit action formulas. In the actual implementation, target-specific guards and conditional record assignments are expanded over the finite run and approval slots.

The dispatcher explicitly includes the action discriminator in each disjunct:

```text
ActionTransition(S,q,S') = OR_a (Action(q) = a AND T_a(S,q,S'))
```

This prevents the inactive branch of an unrelated action from admitting a denied request as a stuttering transition. The complete transition relation also enforces the current and successor state domains, canonical request fields and the link between the recorded actor and the request.

The specification factory returns `(transition_system, lemmas, properties)` to the generic solver. Counterexample variable selection changes trace presentation only, not the symbolic transition relation.

## Security properties

The security requirements in `audit/properties.py` are defined independently of the configured enforcement rulesets. They reuse low-level approval and configuration predicates, but do not assume that `can_start()` establishes the intended security requirement.

| CLI property name | Requirement |
|---|---|
| `joint_approval_on_start` | Every running run has an eligible approval from every treaty party, without requiring the same revision |
| `fresh_joint_approval_on_start` | Every running run has an eligible approval from every party for its current revision |
| `fresh_joint_approval_on_start_decomposed` | The same fresh-approval requirement, expressed as one obligation per run and party |
| `approved_configuration_on_start` | Every running run uses a revision belonging to that run and present in the runnable configuration catalogue |
| `resource_capacity` | Total logical GPU demand of running workloads does not exceed the fixed facility capacity |

There are four distinct security requirements and five registered property names. The decomposed property is an alternative representation, not an additional security requirement.

For the fresh-approval property, define

$$P_{i,p}(S) = Running(T_i) \Rightarrow HasApprovals(S,T_i,\{p\},true).$$

The original global formula and the conjunction of decomposed obligations are logically equivalent:

$$P_{fresh}(S) = \bigwedge_i\left(Running(T_i)\Rightarrow HasApprovals(S,T_i,Parties,true)\right) \equiv \bigwedge_{i,p} P_{i,p}(S).$$

Fresh joint approval also implies the weaker joint-approval property. Independent checks of all three representations are useful for measuring proof performance, but are redundant as security guarantees once fresh joint approval is established.

These are state invariants: they constrain all reachable states in which a run is running, not only the transition that starts it. Stopped runs are outside the approval requirements. Safety alone does not establish that a legitimate run can eventually start.

## Verification methodology

### Bounded model checking and k-induction

Let $I(S)$ be the initial condition, $T(S,S')$ the transition relation and $P(S)$ the selected property. The generic engine searches for reachable violations through exact-depth BMC queries:

$$BMC_k = I(S_0) \land \bigwedge_{i=0}^{k-1}T(S_i,S_{i+1}) \land \neg P(S_k).$$

The driver checks the base cases from depth zero through the relevant bound. A satisfiable BMC query establishes a reachable counterexample. An unsatisfiable bounded query alone does not establish unbounded safety.

The k-induction step checks the property over arbitrary starting states:

$$IND_k = \bigwedge_{i=0}^{k-1}P(S_i) \land \bigwedge_{i=0}^{k-1}T(S_i,S_{i+1}) \land SimplePath_k \land \neg P(S_k).$$

Successful base and induction checks establish safety for executions of arbitrary length within the configured finite model. A satisfiable induction step, by itself, is not a reachable counterexample.

### Property decomposition

The decomposed fresh-approval property returns $R\times P$ obligations for $R$ training runs and $P$ treaty parties. Configuration 07 therefore supplies 50 obligations rather than one global formula. Every obligation must be proved for the conjunction to be safe; a reachable violation of any conjunct is sufficient for unsafety.

Independent inductiveness may be harder to establish than joint inductiveness. Accordingly, the original global representation is retained as a separate CLI option. The structural pre-pass can prove the conjunction of the registered obligations once and reuse the result, while the classical driver can check them individually. The CLI stops on the first `UNSAFE` result, but continues after `UNKNOWN`.

### Transition-decomposed k-induction

With `--split-induction`, the final transition in a k-induction query is partitioned into exhaustive alternatives, while retaining all common constraints:

$$T = C \land \bigvee_a T_a.$$

For each alternative, the engine checks

$$IND_{k,a} = H_k \land C(S_{k-1},S_k) \land T_a(S_{k-1},S_k) \land \neg P(S_k),$$

where $H_k$ contains the induction hypotheses, simple-path constraints and the first $k-1$ unrestricted transitions. The monolithic query is unsatisfiable exactly when every partitioned query is unsatisfiable. Splitting only the final edge avoids enumerating all action sequences. BMC is unchanged.

### Generic structural induction

With `--structural-induction`, `proof_optimizer.py` attempts a sufficient, unrestricted **1-induction** proof before classical BMC and k-induction:

$$I \Rightarrow P, \qquad P\land T \Rightarrow P'.$$

The optimiser operates on SMT term structure and explicit next-state assignments, rather than domain-specific action identifiers or record fields. Its proof transformations include:

| Technique | Purpose |
|---|---|
| Transition and guard partitioning | Isolate exhaustive alternatives and conditional record updates |
| Assignment extraction and simultaneous substitution | Replace successor-state variables with their explicit defining expressions |
| Frame reasoning | Skip obligations whose relevant variables are unchanged |
| Witness preservation | Prove that existing witnesses remain valid, reusing preservation facts across obligations |
| Datatype projection | Recover unchanged fields or assigned field values after record updates |
| Premise reduction | Attempt stronger local obligations with irrelevant guard conjuncts omitted |
| Structural implication and contradiction checks | Discharge simple logical consequences without large SMT queries |
| Proof caching | Reuse established obligations and batch-level safety results |

For example, the approval action preserves every existing live record. A sufficient local obligation for slot $j$ is

$$L_j \Rightarrow (L'_j \land A'_j=A_j).$$

Together with unchanged run records, this preserves existing approval witnesses without repeatedly solving the full relational approval predicate for each run and party. The same generic rule can apply to other witness-based properties.

Another example is the update action: a declared run remains declared after changing its revision. Its running-state approval requirement is therefore vacuously satisfied for that step. The start action preserves revision identity and establishes the required approval evidence through its guard.

The optimiser attempts sufficient proof conditions; these need not be complete. Unsupported formula shapes or unproved obligations fall back to ordinary BMC and k-induction. An unproved structural obligation is never classified as a reachable violation. The structural pre-pass itself is restricted to 1-induction; arbitrary k remains supported by the fallback. `--split-induction` controls the fallback's induction strategy, not the structural pre-pass.

The intended soundness argument relies on exhaustive partitions, valid explicit assignments, justified substitutions, and discharge of sufficient obligations. This implementation is an experimental verifier, not a fully certified proof kernel; generic proof transformations still require systematic soundness review and regression tests beyond the current domain.

## Inductive strengthening and Houdini

`audit/lemmas.py` provides six named manual invariant candidates:

- State-domain well-formedness.
- Preservation of initially allocated approvals.
- Authorized issuers and approving flags for generated approvals.
- Generated approvals reference non-undeclared runs.
- Consistency of the recorded actor and request.
- Well-formed action requests.

The engine does not blindly assume manual candidates: with strengthening enabled it checks the conjunction $L\land P$. A reachable violation of a manual candidate can therefore produce `UNSAFE` even if $P$ alone holds. Use `--no-lemmas` to isolate the original property.

With `--learn-lemmas`, the Houdini-style learner combines manual candidates with candidate initial-state equalities (excluding the changing actor and request). It checks initiation and joint preservation, removes refuted candidates using countermodels, and retains a jointly inductive subset when certified. Learning occurs during specification construction, before verification, and the result is reused across properties. The per-query timeout is not a total learning budget. Transition splitting does not currently change the learner's preservation queries.

## Running the verifier

Install CVC5 in the active Python environment, then run from the project root:

```bash
python -m pip install cvc5
python -m audit.verifier --help
```

Reachable stale-approval counterexample:

```bash
python -u -m audit.verifier \
    audit/configurations/03_update_then_start.json \
    --property fresh_joint_approval_on_start \
    --depth 2 --base-k-step 2 --no-lemmas \
    --cex-vars actor,request,training_runs,approvals,approval_live
```

Scalable safety proof using the generic structural optimiser:

```bash
python -u -m audit.verifier \
    audit/configurations/07_large_secure.json \
    --property fresh_joint_approval_on_start_decomposed \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --structural-timeout-ms 10000 \
    --cex-vars actor,request,training_runs,approvals,approval_live
```

Houdini with classical decomposed verification:

```bash
python -u -m audit.verifier \
    audit/configurations/12_diag_training_runs8.json \
    --property fresh_joint_approval_on_start_decomposed \
    --depth 1 --learn-lemmas --learn-timeout-ms 5000
```

| Option | Meaning |
|---|---|
| `--property` | Select one registered property or representation |
| `--depth`, `--max-k-step` | Inclusive maximum verification bound |
| `--base-k-step`, `--k-step` | Initial induction depth and increment |
| `--no-lemmas` | Disable property strengthening |
| `--learn-lemmas` | Enable Houdini-style learning; incompatible with `--no-lemmas` |
| `--learn-timeout-ms` | Time limit per learner SMT query (default 5000 ms) |
| `--split-induction` | Partition the final edge of classical k-induction |
| `--structural-induction` | Attempt the generic structural pre-pass |
| `--structural-timeout-ms` | Time limit per structural SMT query (default 10000 ms) |
| `--cex-vars` | Select state-variable groups for reachable counterexamples |
| `--show-step-cex-on` | Select individual variables for induction diagnostics |

Neither SMT timeout option limits the entire execution or the classical fallback. Without the structural and split flags, the baseline BMC/k-induction algorithm is used.

The final machine-readable outcome is `SOLVER_RESULT=SAFE`, `UNSAFE`, `UNKNOWN` or `ERROR`, with exit codes 0, 1, 2 and 3, respectively. `SAFE` refers to an established proof; `UNKNOWN` denotes an inconclusive verification, not a violation. With strengthening, results refer to the checked strengthened formula.

## Configurations and regression scripts

The twelve JSON configurations exercise missing approvals, stale approvals, legitimate lifecycle behaviour and scalability. The table gives the expected fresh-approval outcomes; observed outcomes and timings are reported in the next section.

| Configuration | Scenario | Expected fresh-approval result |
|---|---|---|
| `01_missing_party_approval` | Ruleset omits a treaty party | UNSAFE at depth 1 |
| `02_stale_approval` | Both approvals refer to an older revision | UNSAFE at depth 1 |
| `03_update_then_start` | Update a previously approved revision and start | UNSAFE at depth 2 |
| `04_mixed_version_approvals` | Different parties approve different revisions | UNSAFE at depth 1 |
| `05_secure_baseline` | All parties and current revision required | SAFE |
| `06_declare_approve_start` | Undeclared run with no initial approvals | SAFE |
| `07_large_secure` | Large restrictive configuration | SAFE |
| `08_large_stale_approval` | Same as 07 with freshness disabled | UNSAFE at depth 2 |
| `09_diag_principals20` | Increase principal catalogue | SAFE |
| `10_diag_configurations12` | Increase immutable revisions | SAFE |
| `11_diag_approval_slots24` | Increase approval capacity | SAFE |
| `12_diag_training_runs8` | Increase runs and dependent entities | SAFE |

Scaling configurations (all have two treaty parties):

| Case | Principals | Runs | Revisions | Initial approvals | Approval slots | GPU capacity |
|---|---:|---:|---:|---:|---:|---:|
| 05 | 4 | 1 | 2 | 2 | 4 | 16 |
| 06 | 4 | 1 | 2 | 0 | 4 | 16 |
| 07 / 08 | 50 | 25 | 75 | 50 | 150 | 256 |
| 09 | 20 | 1 | 2 | 2 | 4 | 16 |
| 10 | 4 | 1 | 12 | 2 | 4 | 16 |
| 11 | 4 | 1 | 2 | 2 | 24 | 16 |
| 12 | 4 | 8 | 16 | 16 | 32 | 16 |

The per-configuration shell scripts under `tests/` are designed to exercise the five property names, selecting counterexample variables relevant to each requirement. They switch to the project root and continue after an individual verifier reports `UNSAFE` or `UNKNOWN`. The master script runs the numbered scripts sequentially and records the output.

```bash
# Run one configuration.
bash tests/07_large_secure.sh

# Run the regression suite and capture its output.
bash tests/run_all.sh
```

The master script produces `tests/results.txt` (full solver output, traces and timings) and `tests/summary.txt` (configuration-property outcomes). The scripts have no external process timeout. Inspect both logs for coverage; a completed script does not imply that every planned property was tested. The recorded run contains one missing configuration-property pair, described below.

## Experimental results

### Regression coverage

The regression run recorded on 2 December 2026 in `tests/results.txt` and `tests/summary.txt` contains **59 completed verification checks out of 60 planned** (twelve configurations and five registered property names). The two logs agree for every recorded configuration-property pair.

| Outcome | Recorded checks |
|---|---:|
| SAFE | 49 |
| UNSAFE | 10 |
| UNKNOWN | 0 |
| ERROR | 0 |
| Not recorded | 1 |
| Planned total | 60 |

All 59 recorded outcomes agree with the model-derived expectations. All 49 SAFE outcomes report successful structural initiation and one-step preservation using V4; all ten UNSAFE outcomes report reachable BMC counterexamples. These are configuration-property checks, not counts of individual SMT queries or independent security requirements. The suite uses the no-strengthening test strategy; its logs do not independently record the full command lines or solver version.

One planned check, `08_large_stale_approval` with `fresh_joint_approval_on_start` (original representation), is absent from both logs. Its expected result is UNSAFE, but it is not counted as an observed result. The equivalent decomposed representation was tested and returned UNSAFE at depth 2. Thus the missing check does not leave the underlying fresh-approval requirement untested, but the independent original-representation experiment remains outstanding.

### Observed outcomes

The column names correspond to the five CLI property names defined above. `d` is the depth of a reachable counterexample. Every recorded SAFE outcome was established at k=1 by the structural pre-pass.

| Case | Joint | Fresh (original) | Fresh (decomposed) | Approved configuration | Resource capacity |
|---|---|---|---|---|---|
| 01 | UNSAFE (d=1) | UNSAFE (d=1) | UNSAFE (d=1) | SAFE | SAFE |
| 02 | SAFE | UNSAFE (d=1) | UNSAFE (d=1) | SAFE | SAFE |
| 03 | SAFE | UNSAFE (d=2) | UNSAFE (d=2) | SAFE | SAFE |
| 04 | SAFE | UNSAFE (d=1) | UNSAFE (d=1) | SAFE | SAFE |
| 05 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 06 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 07 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 08 | SAFE | Not recorded | UNSAFE (d=2) | SAFE | SAFE |
| 09 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 10 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 11 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 12 | SAFE | SAFE | SAFE | SAFE | SAFE |

The missing-party scenario violates both approval requirements. Stale and mixed-revision scenarios violate fresh joint approval while preserving the weaker joint-approval requirement. All twelve configurations satisfy the approved-configuration and resource-capacity properties in the recorded run. All seven restrictive configurations (05–07 and 09–12) satisfy every tested requirement.

The original and decomposed fresh-approval representations agree on all eleven configurations for which both checks were recorded.

### Reported solving times

All times below are in seconds, as reported by `[SOLVE]` in the detailed log. For a decomposed property, the entry is the sum of the reported per-obligation times up to completion or early termination. Cached zero-duration results do not represent separate SMT proofs. The measurements exclude specification construction and other work outside the per-property timer; they are not end-to-end wall-clock or memory measurements.

| Case | Joint | Fresh (original) | Fresh (decomposed) | Approved configuration | Resource capacity |
|---|---:|---:|---:|---:|---:|
| 01 | 0.0219 | 0.0224 | 0.0630 | 0.0104 | 0.0178 |
| 02 | 0.0112 | 0.0239 | 0.0187 | 0.0093 | 0.0162 |
| 03 | 0.0112 | 0.1024 | 0.0994 | 0.0088 | 0.0174 |
| 04 | 0.0112 | 0.0194 | 0.0179 | 0.0092 | 0.0201 |
| 05 | 0.0216 | 0.0131 | 0.0132 | 0.0092 | 0.0171 |
| 06 | 0.0229 | 0.0111 | 0.0129 | 0.0085 | 0.0168 |
| 07 | 469.1422 | 8.9351 | 12.1468 | 1.1543 | 70.1917 |
| 08 | 8.9335 | — | 71.0057 | 1.1691 | 68.5513 |
| 09 | 0.0378 | 0.0137 | 0.0144 | 0.0092 | 0.0226 |
| 10 | 0.0358 | 0.0128 | 0.0133 | 0.0103 | 0.0252 |
| 11 | 0.1009 | 0.0387 | 0.0455 | 0.0245 | 0.0510 |
| 12 | 1.0885 | 0.2434 | 0.2886 | 0.0664 | 0.8883 |

The sum of reported solving times over the 59 recorded checks is **714.9388 s** (approximately 11 min 55 s). This is an aggregate of the verifier's timers, not the elapsed time of the entire regression suite.

### Large-instance verification

Cases 07 and 08 each contain two treaty parties, 50 principals, 25 training runs, 75 configuration revisions and 150 approval slots. Their freshness enforcement policies differ.

| Case | Property | Result | Reported time (s) | Structural SMT queries |
|---|---|---|---:|---:|
| 07 | Fresh (original) | SAFE | 8.9351 | 376 |
| 07 | Fresh (decomposed) | SAFE | 12.1468 | 376 |
| 07 | Joint | SAFE | 469.1422 | 376 |
| 07 | Approved configuration | SAFE | 1.1543 | 226 |
| 07 | Resource capacity | SAFE | 70.1917 | 401 |
| 08 | Fresh (decomposed) | UNSAFE, depth 2 | 71.0057 | — (BMC) |
| 08 | Joint | SAFE | 8.9335 | 351 |
| 08 | Approved configuration | SAFE | 1.1691 | 226 |
| 08 | Resource capacity | SAFE | 68.5513 | 401 |

In case 07 the structural optimiser establishes the complete fresh-approval invariant, including all 50 run-party obligations. The original representation was faster than the decomposed representation in this particular run, so decomposition is not uniformly faster. The weaker joint-approval property is substantially more expensive under the restrictive freshness policy, despite a successful proof and the same reported query count. Query count alone does not determine solving cost; the additional logical implication between fresh and non-fresh approval predicates is a plausible contributor, rather than a separately measured cause.

Case 08 preserves joint approval, approved configuration and resource capacity, but admits a reachable stale-approval violation. Its BMC trace records:

```text
S0: t1 declared; current revision t1-c1; existing approvals for t1-c1
S1: training.update(t1, t1-c2); existing approvals unchanged
S2: training.start(t1); t1 running at t1-c2 with stale approvals
```

This confirms that the freshness enforcement rule is necessary for the stronger security requirement in this modeled configuration. Case 03 exhibits the same type of violation at a smaller scale. The counterexamples show modeled authorization failures, not observed physical training events.

### Scalability observations and evaluation limitations

For case 12 (eight runs, 32 approval slots), the structural optimiser proves the original and decomposed fresh-approval properties in 0.2434 s and 0.2886 s, respectively, reporting 105 SMT queries for each. The single-dimension diagnostics (09–11) are all resolved in less than 0.11 s per recorded check. The large-instance resource-capacity and joint-approval proofs remain significant performance bottlenecks.

This run demonstrates that the implemented proof strategy resolves the recorded instances, including the larger model, and that BMC detects the intended security failures. It does not isolate the effect of every optimisation or establish a controlled speedup over classical k-induction. Unsafe checks in this run were handled by BMC, so these results do not independently exercise the structural optimiser's rejection of every defective policy.

For the article, the next steps are to repeat measurements with pinned source and Python/CVC5 versions, identical hardware and timeout policy; collect end-to-end time and peak memory; compare the monolithic, decomposed and structural strategies under the same settings; evaluate manual and Houdini strengthening separately; and run structural-induction regressions on unsafe configurations. A soundness review of the generic transformations remains necessary.

## Modelling boundaries and validation

- The model establishes logical authorization over configured identities and modeled actions. It does not establish the authenticity of model weights or images, actual GPU utilization, hardware integrity, workload classification or the absence of covert execution.
- Approval revocation, mutable role assignments, restart, inter-facility scheduling, network attacks and auditor interference are not modeled. A single fixed facility and immutable catalogues are assumed.
- The bounded entity population and approval storage are part of the verified model. Safety for arbitrary execution length is not safety for arbitrary numbers of entities.
- Independent security properties share low-level SMT predicates with the authorization engine. Their independence is from configurable enforcement policy; this does not eliminate common implementation errors.
- The secure lifecycle in case 06 requires a separate reachability check (declare, approve by each party, start) to establish non-vacuous operation. A safety proof does not itself prove availability or liveness.
- The regression results provide evidence for 59 recorded configuration-property checks, not comprehensive validation of the generic optimiser. Complete the missing independent check, perform unsafe structural-induction regressions and broader soundness checks, and repeat controlled performance experiments before treating the prototype as a general-purpose assurance tool.

The mathematical module notes under `audit/mds/` explain the domain formulas. Some may describe the initial encoding or CLI and should be reconciled with the current source before publication. This README documents the current model, the generic V4 optimiser, the two property representations and the recorded regression run. The source revision and execution environment should be recorded with the article to make the measurements reproducible.
