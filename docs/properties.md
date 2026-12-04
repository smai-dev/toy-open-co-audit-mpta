# Toy Open Co-Audit — Independent Security Properties

## 1. Objective

The `audit/properties.py` module defines independent security requirements for the symbolic training authorization model.

Each property is a Boolean predicate over the symbolic state:

$$
P: State\rightarrow\mathbb{B}.
$$

The verification engine checks whether the selected property holds in every reachable state of the transition system.

Configured authorization determines permitted behaviour, whereas security properties define the independent requirements against which this behaviour is verified. In particular, approval properties do not derive their requirements from the configured rulesets.

The model defines four security requirements and five registered property names, including two logically equivalent representations of fresh joint approval.

## 2. Notation

| Symbol | Meaning |
|---|---|
| $S$ | Current symbolic state |
| $T_i$ | Training run at index $i$ |
| $A_j$ | Approval record at index $j$ |
| $L_j$ | Approval-slot liveness flag |
| $N_T$ | Number of training runs |
| $N_A$ | Total approval capacity |
| $N_C$ | Number of configuration revisions |
| $N_P$ | Number of treaty parties |
| $Parties$ | Set of all treaty parties |
| $Approvers_p$ | Authorized approvers of party $p$ |
| $Current(t)$ | Current revision of training run $t$ |
| $Status(t)$ | Lifecycle status of training run $t$ |
| $C_j$ | Immutable configuration revision |
| $RunnableConfigIDs$ | Set of runnable configuration identifiers |
| $Capacity$ | Facility logical GPU capacity |

All indexed conjunctions, disjunctions and sums are finite syntactic expansions. No SMT quantifiers are introduced.

## 3. Common property scope

The helper `_running_training(spec, state, property_for_run)` applies a security requirement to every running training run.

Define:

$$
Running(t)\triangleq Status(t)=\text{running}.
$$

For a requirement $Q$ over a training run:

$$
RunningTraining(S,Q)\triangleq
\bigwedge_{i=0}^{N_T-1}
\left(Running(T_i)\Rightarrow Q(T_i)\right).
$$

All training run slots exist initially, including undeclared placeholders. Therefore, no separate run-liveness flag is required.

A state without running workloads satisfies this predicate vacuously. A separate reachability check is required to establish that legitimate training can start.

## 4. Shared approval predicates

The security properties reuse the lower-level predicates defined in `authorization_engine.py`, without relying on the configured start authorization guard.

### 4.1. Configuration ownership

$$
Belongs(t,c)\triangleq
\bigvee_{r\in RunIDs}
\left(ID(t)=r\land c\in Configurations_r\right).
$$

A configuration revision must belong to the selected training run.

### 4.2. Approval eligibility

For a fixed Boolean freshness requirement $f$:

$$
\begin{aligned}
Eligible(t,A_j,L_j,f)\triangleq {}&
L_j\land Approved(A_j)\\
&\land Run(A_j)=ID(t)\\
&\land Approver(Issuer(A_j))\\
&\land Belongs(t,Config(A_j))\\
&\land(\neg f\lor Config(A_j)=Current(t)).
\end{aligned}
$$

An eligible approval must be live, affirmative, associated with the selected run and issued by an authorized approver.

When freshness is required, the approved revision must equal the current revision.

The parameter $f$ is a fixed Python Boolean. The implementation specializes the symbolic formula during construction.

### 4.3. Party approval

$$
\begin{aligned}
PartyApproved(S,t,p,f)\triangleq
\bigvee_{j=0}^{N_A-1}
\big(&Eligible(t,A_j,L_j,f)\\
&\land Issuer(A_j)\in Approvers_p\big).
\end{aligned}
$$

Each treaty party must be represented by at least one eligible approval from an authorized representative of that party.

### 4.4. Multi-party approval

For a required party set $R$:

$$
HasApprovals(S,t,R,f)\triangleq
\bigwedge_{p\in R}PartyApproved(S,t,p,f).
$$

Multiple approvals from the same party cannot substitute for a missing party.

## 5. Security properties

### 5.1. Joint approval — `joint_approval_on_start`

$$
P_{\mathrm{joint}}(S)\triangleq
\bigwedge_{i=0}^{N_T-1}
\left(
Running(T_i)\Rightarrow
HasApprovals(S,T_i,Parties,\bot)
\right).
$$

Every running training run must have an eligible approval from every treaty party.

This property does not require approvals to refer to the current revision. It detects missing-party authorization but does not detect stale or mixed-revision approvals.

### 5.2. Fresh joint approval — `fresh_joint_approval_on_start`

$$
P_{\mathrm{fresh}}(S)\triangleq
\bigwedge_{i=0}^{N_T-1}
\left(
Running(T_i)\Rightarrow
HasApprovals(S,T_i,Parties,\top)
\right).
$$

Every running training run must have an eligible approval from every treaty party for its current immutable configuration revision.

Expanding the approval predicates gives:

$$
\begin{aligned}
P_{\mathrm{fresh}}(S)\triangleq
\bigwedge_{i=0}^{N_T-1}
\Bigg(
Running(T_i)\Rightarrow
\bigwedge_{p\in Parties}
\bigvee_{j=0}^{N_A-1}
\Big(&L_j\land Approved(A_j)\\
&\land Run(A_j)=ID(T_i)\\
&\land Approver(Issuer(A_j))\\
&\land Issuer(A_j)\in Approvers_p\\
&\land Belongs(T_i,Config(A_j))\\
&\land Config(A_j)=Current(T_i)
\Big)
\Bigg).
\end{aligned}
$$

Both the required party set and freshness requirement are independent of the configured ruleset.

The fresh approval property implies the weaker joint approval property:

$$
P_{\mathrm{fresh}}(S)\Rightarrow
P_{\mathrm{joint}}(S).
$$

The converse does not hold. A training run may have approvals from every party while those approvals refer to obsolete revisions.

Because configuration updates are prohibited while running, the current revision represents the logical execution revision throughout the running phase.

### 5.3. Decomposed fresh joint approval — `fresh_joint_approval_on_start_decomposed`

The fresh joint approval requirement can be decomposed into individual obligations for each training run and treaty party.

Define:

$$
P_{i,p}(S)\triangleq
Running(T_i)\Rightarrow
HasApprovals(S,T_i,\{p\},\top).
$$

The decomposed representation is:

$$
P_{\mathrm{fresh}}^{\mathrm{dec}}(S)\triangleq
\bigwedge_{i=0}^{N_T-1}
\bigwedge_{p\in Parties}
P_{i,p}(S).
$$

The original and decomposed representations are logically equivalent:

$$
P_{\mathrm{fresh}}(S)
\equiv
P_{\mathrm{fresh}}^{\mathrm{dec}}(S).
$$

The decomposition produces:

$$
N_TN_P
$$

individual verification obligations.

For example, configuration 07 contains 25 training runs and two treaty parties, yielding 50 obligations.

A safety proof requires establishing every obligation:

$$
SAFE(P_{\mathrm{fresh}}^{\mathrm{dec}})
\iff
\bigwedge_{i,p} SAFE(P_{i,p}),
$$

where $SAFE(P)$ denotes semantic safety over all reachable states, rather than the result of a particular incomplete verification procedure.

A reachable violation of any individual obligation is sufficient to establish unsafety of the complete property.

The decomposition changes the organization of proof obligations without changing the security requirement or transition semantics.

Independent inductiveness of the individual obligations is not guaranteed. The structural induction optimiser may instead establish their conjunction through a shared proof.

### 5.4. Approved configuration — `approved_configuration_on_start`

Define:

$$
\begin{aligned}
ApprovedRevision(t)\triangleq {}&
Belongs(t,Current(t))\\
&\land Current(t)\in RunnableConfigIDs.
\end{aligned}
$$

The security property is:

$$
P_{\mathrm{config}}(S)\triangleq
\bigwedge_{i=0}^{N_T-1}
\left(
Running(T_i)\Rightarrow ApprovedRevision(T_i)
\right).
$$

Every running workload must use a configuration revision belonging to its training run and included in the runnable configuration catalogue.

The catalogue is constructed independently of the training authorization rules, using approved software-image and model identities and valid GPU demands.

This property verifies logical configuration integrity, not the authenticity of deployed binaries or model weights.

### 5.5. Resource capacity — `resource_capacity`

For the immutable revision catalogue

$$
C_0,\ldots,C_{N_C-1},
$$

define the GPU demand through a finite conditional expression:

$$
D_{-1}(t)=0,
$$

$$
D_j(t)=
ITE\left(
Current(t)=ID(C_j),
GPUs(C_j),
D_{j-1}(t)
\right).
$$

The demand of a training run is:

$$
Demand(t)\triangleq D_{N_C-1}(t).
$$

The aggregate demand of all running workloads is:

$$
RunningDemand(S)\triangleq
\sum_{i=0}^{N_T-1}
ITE\left(Running(T_i),Demand(T_i),0\right).
$$

The capacity property is:

$$
P_{\mathrm{capacity}}(S)\triangleq
RunningDemand(S)\leq Capacity.
$$

Only running workloads contribute to resource consumption.

The arithmetic encoding relies on valid configuration references and GPU demands. An unknown revision contributes zero to the conditional demand expression. Consequently, resource capacity must not be interpreted independently as a guarantee of configuration integrity.

The property verifies logical resource accounting rather than measured physical GPU utilization.

## 6. Property registry and integration

The registered property names are:

```python
PROPERTIES = frozenset({
    "joint_approval_on_start",
    "fresh_joint_approval_on_start",
    "fresh_joint_approval_on_start_decomposed",
    "approved_configuration_on_start",
    "resource_capacity",
})
```

The `property_term(spec, state, name)` function constructs the corresponding Boolean SMT formula.

The `property_terms(spec, state, name)` function returns the selected verification obligations. For the decomposed fresh approval property, it returns one obligation per training run and treaty party. Other property names return a single obligation.

The specification factory exposes:

```python
(transition_system, lemmas, properties)
```

The generic verification engine consumes these obligations using bounded model checking, k-induction and optional structural proof optimisation.

Property functions construct symbolic formulas but do not invoke the solver.

Security properties must not be asserted as state-domain constraints, because doing so could exclude the reachable violations that verification is intended to discover.

## 7. Experimental results

The regression suite evaluates the five registered property names across twelve configurations.

| Case | Joint approval | Fresh approval | Decomposed fresh approval | Approved configuration | Resource capacity |
|---|---|---|---|---|---|
| 01 | UNSAFE | UNSAFE | UNSAFE | SAFE | SAFE |
| 02 | SAFE | UNSAFE | UNSAFE | SAFE | SAFE |
| 03 | SAFE | UNSAFE | UNSAFE | SAFE | SAFE |
| 04 | SAFE | UNSAFE | UNSAFE | SAFE | SAFE |
| 05 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 06 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 07 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 08 | SAFE | Not recorded | UNSAFE | SAFE | SAFE |
| 09 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 10 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 11 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 12 | SAFE | SAFE | SAFE | SAFE | SAFE |

The recorded regression results comprise:

- 49 SAFE outcomes.
- 10 UNSAFE outcomes.
- No UNKNOWN or ERROR outcomes.
- One unrecorded configuration-property pair.

All recorded outcomes agree with the expected security behaviour.

The approval violations correspond to the following reachable counterexamples:

| Configuration | Violation | Counterexample depth |
|---|---|---:|
| 01 | Missing treaty party approval | 1 |
| 02 | Stale approvals | 1 |
| 03 | Configuration update followed by unauthorized start | 2 |
| 04 | Mixed-revision approvals | 1 |
| 08 | Stale approval in a larger configuration | 2 |

The original fresh approval property was not independently executed or recorded for configuration 08. Its unsafety follows from the reachable violation of the logically equivalent decomposed representation.

The approved configuration and resource capacity properties hold in all recorded experiments. However, the current benchmarks do not deliberately weaken catalogue or capacity enforcement. Additional defective configurations are required to evaluate counterexample discovery for these requirements.

### Running an unsafe configuration

```bash
python -u -m audit.verifier \
    audit/configurations/03_update_then_start.json \
    --property fresh_joint_approval_on_start \
    --depth 2 --no-lemmas \
    --cex-vars actor,request,training_runs,approvals,approval_live
```

### Running a large secure configuration

```bash
python -u -m audit.verifier \
    audit/configurations/07_large_secure.json \
    --property fresh_joint_approval_on_start_decomposed \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --structural-timeout-ms 10000
```

### Running the complete regression suite

```bash
bash tests/run_all.sh
```

The complete experimental outputs and aggregate results are recorded in `tests/results.txt` and `tests/summary.txt`.

## 8. Encoding complexity

The number of party-slot contributions in either fresh approval representation grows as:

$$
O(N_TN_PN_A).
$$

The underlying approval eligibility and configuration ownership predicates introduce additional formula-construction costs.

The decomposed representation produces:

$$
O(N_TN_P)
$$

individual obligations, each containing up to $N_A$ approval-slot contributions.

The approved configuration property contains one requirement per training run, together with the corresponding configuration ownership predicates.

The resource capacity property constructs:

$$
O(N_TN_C)
$$

conditional demand contributions.

These bounds describe symbolic formula construction rather than solver runtime, memory consumption or the exact size of the internal SMT term DAG.

Property decomposition does not necessarily reduce overall formula size or verification time. Its effectiveness depends on the proof strategy, structural simplifications and reuse of intermediate proof results.

## 9. Modelling boundaries

The security properties are relative to the encoded transition system and its fixed configuration, including entity catalogues and approval capacity.

The current model assumes:

- Static treaty parties, principals and role assignments.
- Immutable configuration revisions.
- Preservation of existing approval records.
- No approval revocation or deletion.
- No configuration updates while running.
- No restart of stopped training runs.
- A single facility with fixed logical GPU capacity.

The properties constrain reachable running states rather than retaining historical execution guarantees for stopped workloads.

Bounded absence of a counterexample does not establish unbounded safety. Successful inductive verification establishes safety for executions of arbitrary length within the configured model.

The model verifies logical authorization, configuration integrity and resource accounting. It does not establish correspondence with physical execution, hardware integrity, cryptographic measurements or independently collected audit evidence.
