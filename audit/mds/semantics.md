# Toy Open Co-Audit — Symbolic Transition Semantics

## 1. Purpose

The `audit/semantics.py` module defines the symbolic operational semantics of multi-party training authorization.

The model supports five actions:

- `training.declare`
- `training.update`
- `training.approve`
- `training.start`
- `training.stop`

Each action is encoded as a quantifier-free SMT formula combining request selection, authorization guards, functional preconditions, state updates and frame conditions.

Configured rulesets, principal permissions, facility capacity and configuration catalogues are immutable. Training runs occupy fixed symbolic slots, while approval records occupy bounded append-only slots.

Independent security requirements are defined separately in `properties.py` and are not imposed as transition constraints.

Throughout this document, $\triangleq$ denotes a definition, and a prime denotes the successor state.

## 2. Symbolic state and requests

### 2.1. State representation

The mutable infrastructure state is:

$$
S\triangleq(TrainingRuns,Approvals,ApprovalLive).
$$

| Component | Representation | Meaning |
|---|---|---|
| `training_runs` | $T_0,\ldots,T_{N_T-1}$ | Symbolic training run records |
| `approvals` | $A_0,\ldots,A_{N_A-1}$ | Symbolic approval records |
| `approval_live` | $L_0,\ldots,L_{N_A-1}$ | Approval-slot occupancy flags |

Training run identifiers and ownership remain invariant.

Each immutable configuration revision has a unique identifier, belongs to one training run, and specifies a software image, model and logical GPU demand.

Each approval slot has a fixed unique identifier $v_j$. Initially allocated approvals occupy a live prefix.

The symbolic transition system also records the actor and action request.

### 2.2. Action request

An action request is represented by:

$$
q\triangleq
(Actor(q),Action(q),Target(q),Value(q),Other(q),Success(q)).
$$

| Action | Target | Value |
|---|---|---|
| `training.declare` | Run ID | Revision ID |
| `training.update` | Run ID | Revision ID |
| `training.approve` | Run ID | Approval slot ID |
| `training.start` | Run ID | Unused |
| `training.stop` | Run ID | Unused |

Unused string fields are constrained to the empty string $\epsilon$, and unused Boolean fields are constrained to $\bot$ through `canonical_request`.

The `Other` and `Success` fields are unused by all five actions. The `Success` field does not represent the verification outcome or whether a transition is authorized.

### 2.3. Basic predicates

Run selection is defined by:

$$
Selected_i(q)\triangleq ID(T_i)=Target(q).
$$

Target existence is defined by:

$$
RunExists(q)\triangleq Target(q)\in RunIDs.
$$

A stuttering infrastructure transition preserves every state component:

$$
Stutter(S,S')\triangleq
\bigwedge_{x\in StateVars}x'=x.
$$

For a set $M$ of modified variables, the frame condition is:

$$
Frame_M(S,S')\triangleq
\bigwedge_{x\in StateVars\setminus M}x'=x.
$$

All indexed conjunctions, disjunctions and sums are finite syntactic expansions.

No SMT quantifiers are introduced.

Empty collections satisfy:

$$
\bigwedge\varnothing=\top,\qquad
\bigvee\varnothing=\bot,\qquad
\sum\varnothing=0.
$$

## 3. General transition structure

For an action $a$, the symbolic transition has the form:

$$
T_a(S,q,S')\triangleq
ITE\left(
Action(q)=a,
Auth_a\land Func_a\land Update_a\land Frame_a,
Stutter(S,S')
\right).
$$

Authorization predicates are supplied by `authorization_engine.py`.

Functional guards enforce lifecycle constraints, configuration ownership, approval capacity and resource requirements.

For actions modifying training runs, define:

$$
\begin{aligned}
Eligible_a(S,q)\triangleq
\bigvee_{i=0}^{N_T-1}
\big(&Selected_i(q)\\
&\land Can_a(S,Actor(q),T_i)\\
&\land Func_a(S,q,T_i)\big).
\end{aligned}
$$

The corresponding run updates are:

$$
RunUpdates_a(S,q,S')\triangleq
\bigwedge_{i=0}^{N_T-1}
\left(
T_i'=ITE(Selected_i(q),Updated_a(T_i,q),T_i)
\right).
$$

The selected action branch therefore satisfies:

$$
RunExists(q)\land Eligible_a(S,q)
\land RunUpdates_a(S,q,S')
\land Frame_a(S,S').
$$

Fixed, unique run identifiers ensure that exactly one run is selected.

For actions modifying training runs, approval records and their liveness flags are preserved through the common frame:

$$
Frame_{\mathrm{runs}}(S,S')\triangleq
Approvals'=Approvals
\land ApprovalLive'=ApprovalLive.
$$

## 4. Training declaration — `training.declare`

Let:

$$
u=Actor(q),\qquad
r=Target(q),\qquad
c=Value(q).
$$

### 4.1. Authorization

$$
CanDeclare(S,u,t).
$$

The actor must be an authorized operator of the party owning the selected run.

### 4.2. Functional guards

$$
\begin{aligned}
Func_{\mathrm{declare}}(S,q,t)\triangleq {}&
Status(t)=\text{undeclared}\\
&\land Current(t)=\epsilon\\
&\land Belongs(t,c).
\end{aligned}
$$

The selected run must be undeclared, and the requested revision must belong to it.

Declaration does not constitute approval of the selected configuration.

### 4.3. State updates

$$
Updated_{\mathrm{declare}}(t,q)\triangleq
UpdateStatus(
UpdateConfiguration(t,c),
\text{declared}
).
$$

For every training run:

$$
T_i'=ITE(
Selected_i(q),
Updated_{\mathrm{declare}}(T_i,q),
T_i
).
$$

Run identity and ownership remain unchanged.

### 4.4. Complete transition

$$
\begin{aligned}
Declare(S,q,S')\triangleq
ITE\big(&Action(q)=\text{training.declare},\\
&RunExists(q)
\land Eligible_{\mathrm{declare}}\\
&\land RunUpdates_{\mathrm{declare}}
\land Frame_{\mathrm{runs}},\\
&Stutter(S,S')\big).
\end{aligned}
$$

## 5. Configuration update — `training.update`

Let $u=Actor(q)$, $r=Target(q)$ and $c=Value(q)$.

### 5.1. Authorization

$$
CanUpdate(S,u,t).
$$

Only an authorized operator of the owning party can update a training run.

### 5.2. Functional guards

$$
\begin{aligned}
Func_{\mathrm{update}}(S,q,t)\triangleq {}&
Status(t)=\text{declared}\\
&\land Belongs(t,Current(t))\\
&\land Belongs(t,c)\\
&\land Current(t)\neq c.
\end{aligned}
$$

A configuration update is permitted only while the run is declared.

Running and stopped workloads cannot be updated.

### 5.3. State updates

$$
Updated_{\mathrm{update}}(t,q)\triangleq
UpdateConfiguration(t,c).
$$

For every training run:

$$
T_i'=ITE(
Selected_i(q),
Updated_{\mathrm{update}}(T_i,q),
T_i
).
$$

Existing approval records retain their original revision identities.

When freshness is enforced, approvals for a different revision cannot authorize the updated configuration.

Returning to a previously approved immutable revision may reuse its existing approvals. The model does not impose time-based expiry or reapproval after every update event.

### 5.4. Complete transition

$$
\begin{aligned}
Update(S,q,S')\triangleq
ITE\big(&Action(q)=\text{training.update},\\
&RunExists(q)
\land Eligible_{\mathrm{update}}\\
&\land RunUpdates_{\mathrm{update}}
\land Frame_{\mathrm{runs}},\\
&Stutter(S,S')\big).
\end{aligned}
$$

## 6. Training approval — `training.approve`

Let:

$$
u=Actor(q),\qquad
r=Target(q),\qquad
v=Value(q).
$$

The request value $v$ identifies an available approval slot, not a configuration revision.

### 6.1. Authorization and functional guards

$$
\begin{aligned}
EligibleRun(S,q)\triangleq
\bigvee_{i=0}^{N_T-1}
\big(&Selected_i(q)\\
&\land CanApprove(S,u,T_i)\\
&\land Status(T_i)=\text{declared}\\
&\land Belongs(T_i,Current(T_i))\big).
\end{aligned}
$$

The actor must have approval permission, and the selected run must be declared with a valid current configuration.

Each approval represents the issuer's treaty party.

Duplicate approvals are permitted, but cannot substitute for approval from another party.

### 6.2. Current revision selection

The approved revision is selected directly from the current symbolic state using a finite conditional expression:

$$
c^{(0)}=\epsilon,
$$

$$
c^{(i+1)}=
ITE(
Selected_i(q),
Current(T_i),
c^{(i)}
).
$$

The selected revision is:

$$
SelectedConfig(S,q)\triangleq c^{(N_T)}.
$$

The requesting principal cannot independently choose the approved revision or issuer identity.

### 6.3. Approval slot allocation

Approval slots satisfy the live-prefix invariant:

$$
LivePrefix(S)\triangleq
\bigwedge_{j=1}^{N_A-1}
(L_j\Rightarrow L_{j-1}).
$$

Define:

$$
PrevUsed_0\triangleq\top,
$$

and, for $j>0$:

$$
PrevUsed_j\triangleq L_{j-1}.
$$

An approval slot is selected when:

$$
SelectedSlot_j(q)\triangleq
\neg L_j
\land PrevUsed_j
\land v=v_j.
$$

Slot availability is defined by:

$$
AvailableSlot(S,q)\triangleq
\bigvee_{j=0}^{N_A-1}SelectedSlot_j(q).
$$

Together with the live-prefix invariant and unique slot identifiers, these constraints select the first unused approval slot.

A full approval store blocks further approval allocation.

### 6.4. State updates

The new approval record is:

$$
CreatedApproval_j\triangleq
Approval(v_j,r,u,SelectedConfig(S,q),\top).
$$

Approval records are updated through:

$$
\begin{aligned}
ApprovalUpdates(S,q,S')\triangleq
\bigwedge_{j=0}^{N_A-1}
\big(
A_j'=ITE(
SelectedSlot_j(q),
CreatedApproval_j,
A_j
)
\big).
\end{aligned}
$$

Liveness flags are updated through:

$$
LiveUpdates(S,q,S')\triangleq
\bigwedge_{j=0}^{N_A-1}
\left(
L_j'=ITE(SelectedSlot_j(q),\top,L_j)
\right).
$$

Every previously allocated approval remains live and unchanged:

$$
L_j\Rightarrow(L_j'\land A_j'=A_j).
$$

The newly created approval binds the actual issuer, selected training run and current immutable configuration revision.

### 6.5. Frame conditions

Training runs are preserved:

$$
Frame_{\mathrm{approve}}(S,S')\triangleq
TrainingRuns'=TrainingRuns.
$$

### 6.6. Complete transition

$$
\begin{aligned}
Approve(S,q,S')\triangleq
ITE\big(&Action(q)=\text{training.approve},\\
&RunExists(q)
\land EligibleRun(S,q)\\
&\land AvailableSlot(S,q)\\
&\land ApprovalUpdates
\land LiveUpdates\\
&\land Frame_{\mathrm{approve}},\\
&Stutter(S,S')\big).
\end{aligned}
$$

## 7. Training start — `training.start`

Let $u=Actor(q)$ and $r=Target(q)$.

### 7.1. Authorization

$$
CanStart(S,u,t).
$$

The authorization predicate checks operator access and the configured rulesets.

It does not impose the independent security requirement that all treaty parties must approve the current configuration. Consequently, defective rulesets remain capable of producing reachable security violations.

### 7.2. Configuration eligibility

Define:

$$
\begin{aligned}
Runnable(t)\triangleq {}&
Belongs(t,Current(t))\\
&\land Current(t)\in RunnableConfigIDs.
\end{aligned}
$$

The runnable configuration catalogue is derived from approved software-image and model identities and valid GPU demands.

### 7.3. Resource accounting

Let the immutable configuration catalogue be:

$$
C_0,\ldots,C_{N_C-1}.
$$

The GPU demand of a training run is constructed using a finite conditional expression:

$$
D^{(0)}(t)=0,
$$

$$
D^{(j+1)}(t)=
ITE(
Current(t)=ID(C_j),
GPUCount(C_j),
D^{(j)}(t)
).
$$

The resulting demand is:

$$
Demand(t)\triangleq D^{(N_C)}(t).
$$

The aggregate demand of all running workloads is:

$$
RunningDemand(S)\triangleq
\sum_{i=0}^{N_T-1}
ITE(
Status(T_i)=\text{running},
Demand(T_i),
0
).
$$

The capacity requirement for starting the selected run is:

$$
\begin{aligned}
CapacityOK(S,t)\triangleq {}&
Demand(t)>0\\
&\land RunningDemand(S)+Demand(t)
\leq Capacity.
\end{aligned}
$$

The selected run is declared, so its demand is not yet included in the running total.

Demand expressions and aggregate resource accounting are shared across the target-specific start guards.

### 7.4. Functional guards

$$
\begin{aligned}
Func_{\mathrm{start}}(S,q,t)\triangleq {}&
Status(t)=\text{declared}\\
&\land Runnable(t)\\
&\land CapacityOK(S,t).
\end{aligned}
$$

Starting a run therefore requires a valid lifecycle state, a runnable configuration and sufficient logical GPU capacity.

### 7.5. State updates

$$
Updated_{\mathrm{start}}(t,q)\triangleq
UpdateStatus(t,\text{running}).
$$

For every training run:

$$
T_i'=ITE(
Selected_i(q),
Updated_{\mathrm{start}}(T_i,q),
T_i
).
$$

The start action changes only the status of the selected run. Its current revision, existing approvals and immutable catalogue data remain unchanged.

### 7.6. Complete transition

$$
\begin{aligned}
Start(S,q,S')\triangleq
ITE\big(&Action(q)=\text{training.start},\\
&RunExists(q)
\land Eligible_{\mathrm{start}}\\
&\land RunUpdates_{\mathrm{start}}
\land Frame_{\mathrm{runs}},\\
&Stutter(S,S')\big).
\end{aligned}
$$

## 8. Training stop — `training.stop`

Let $u=Actor(q)$ and $r=Target(q)$.

### 8.1. Authorization

$$
CanStop(S,u,t).
$$

Only an authorized operator of the owning party can stop the run.

No additional approval is required.

### 8.2. Functional guards

$$
Func_{\mathrm{stop}}(S,q,t)\triangleq
Status(t)=\text{running}.
$$

### 8.3. State updates

$$
Updated_{\mathrm{stop}}(t,q)\triangleq
UpdateStatus(t,\text{stopped}).
$$

For every training run:

$$
T_i'=ITE(
Selected_i(q),
Updated_{\mathrm{stop}}(T_i,q),
T_i
).
$$

The run's configuration revision and approval records are retained.

Once stopped, the run no longer contributes to aggregate running demand.

The stopped state is terminal in the current model.

### 8.4. Complete transition

$$
\begin{aligned}
Stop(S,q,S')\triangleq
ITE\big(&Action(q)=\text{training.stop},\\
&RunExists(q)
\land Eligible_{\mathrm{stop}}\\
&\land RunUpdates_{\mathrm{stop}}
\land Frame_{\mathrm{runs}},\\
&Stutter(S,S')\big).
\end{aligned}
$$

## 9. Symbolic action dispatcher

Let $\mathcal{A}$ denote the fixed set of supported actions.

The action dispatcher is defined by:

$$
ActionTransition(S,q,S')\triangleq
\bigvee_{a\in\mathcal{A}}
\left(
Action(q)=a\land T_a(S,q,S')
\right).
$$

Expanding the five action alternatives gives:

$$
\begin{aligned}
ActionTransition(S,q,S')\triangleq {}&
(Action(q)=\text{training.declare}\land Declare)\\
&\lor(Action(q)=\text{training.update}\land Update)\\
&\lor(Action(q)=\text{training.approve}\land Approve)\\
&\lor(Action(q)=\text{training.start}\land Start)\\
&\lor(Action(q)=\text{training.stop}\land Stop).
\end{aligned}
$$

The explicit action discriminator in every disjunct prevents inactive action branches from admitting unintended stuttering transitions.

An unsupported or unauthorized request admits no transition.

The dispatcher does not introduce a default no-op. The transition system is therefore not necessarily total: states without enabled actions may occur.

## 10. Transition system integration

The `specifier.py` module combines the action dispatcher with state-domain constraints, request canonicalization and actor consistency.

Let $X=(S,u,q)$ denote the complete symbolic state, including infrastructure state, actor and request.

The complete transition relation has the structure:

$$
\begin{aligned}
Trans(X,X')\triangleq {}&
Domain(S)\land Domain(S')\\
&\land CanonicalRequest(q')\\
&\land u'=Actor(q')\\
&\land ActionTransition(S,q',S').
\end{aligned}
$$

The successor request $q'$ describes the operation producing the successor infrastructure state.

Domain constraints enforce:

- Fixed run identities and ownership.
- Valid lifecycle states and configuration references.
- Fixed approval-slot identities.
- Well-formed live approval records.
- Canonical inactive approval records.
- Live-prefix discipline.

Independent security requirements are not included in the domain constraints. Otherwise, reachable violations could be excluded by construction.

## 11. Frame conditions

| Action | Training runs | Approval records | Liveness flags |
|---|---|---|---|
| Declare | Selected revision and status updated | Preserved | Preserved |
| Update | Selected revision updated | Preserved | Preserved |
| Approve | Preserved | First free slot initialized | Selected flag set true |
| Start | Selected status updated | Preserved | Preserved |
| Stop | Selected status updated | Preserved | Preserved |

Every non-selected record is explicitly preserved.

The inactive branch of each action uses `unchanged()` over the complete infrastructure state.

The frame conditions are important both for semantic correctness and for generic structural induction, which exploits unchanged variables, explicit assignments and preserved witnesses.

## 12. Lifecycle invariants

The supported lifecycle is:

```text
undeclared --declare--> declared --start--> running --stop--> stopped
                           |
                           +--update--> declared
                           |
                           +--approve-> declared
```

The lifecycle prevents:

- Approval before declaration.
- Configuration updates while running.
- Restart of stopped workloads.
- Return to the undeclared state.
- Modification or deletion of existing approval records.

These structural guarantees support the inductive invariant candidates defined in `lemmas.py`.

They do not, by themselves, establish the independent security requirements.

## 13. Experimental validation

The operational semantics support the twelve configurations in `audit/configurations/`.

The regression experiments recorded 49 SAFE and 10 UNSAFE outcomes across 59 completed configuration-property checks. No UNKNOWN or ERROR outcomes were recorded.

The observed approval violations are:

| Configuration | Counterexample | Depth |
|---|---|---:|
| 01 | Start with a missing treaty party approval | 1 |
| 02 | Start using stale approvals | 1 |
| 03 | Update an approved configuration and start using old approvals | 2 |
| 04 | Start using mixed-revision approvals | 1 |
| 08 | Stale approval violation in a larger configuration | 2 |

### Example: stale approval counterexample

Configuration 03 demonstrates the distinction between configured authorization and independent security requirements.

| State | Current revision | Party A approval | Party B approval | Status |
|---|---|---|---|---|
| $S_0$ | C1 | C1 | C1 | declared |
| $S_1$ | C2 | C1 | C1 | declared |
| $S_2$ | C2 | C1 | C1 | running |

The reachable counterexample follows:

$$
S_0
\xrightarrow{\mathrm{training.update}}
S_1
\xrightarrow{\mathrm{training.start}}
S_2.
$$

Because freshness enforcement is disabled, the start guard accepts approvals referring to C1 even though the current revision is C2.

The resulting state satisfies joint approval but violates fresh joint approval:

$$
P_{\mathrm{joint}}(S_2)
\land\neg P_{\mathrm{fresh}}(S_2).
$$

### Example: legitimate training lifecycle

Configuration 06 represents an initially undeclared run without approval records.

The intended legitimate execution is:

$$
S_0
\xrightarrow{\mathrm{declare}}
S_1
\xrightarrow{\mathrm{approve}_A}
S_2
\xrightarrow{\mathrm{approve}_B}
S_3
\xrightarrow{\mathrm{start}}
S_4.
$$

A separate reachability check is required to establish this witness experimentally. Safety verification alone does not establish that a legitimate start is reachable.

The complete regression outputs are recorded in `tests/results.txt` and `tests/summary.txt`.

## 14. Encoding complexity

Let:

- $N_T$ denote the number of training runs.
- $N_A$ denote the approval capacity.
- $N_P$ denote the number of treaty parties.
- $N_C$ denote the number of immutable configuration revisions.

The principal formula-construction dimensions are:

| Component | Formula contributions |
|---|---|
| Run selection | $O(N_T)$ |
| Conditional run updates | $O(N_T)$ |
| Approval slot selection | $O(N_A)$ |
| Approval record and liveness updates | $O(N_A)$ |
| Selected revision lookup | $O(N_T)$ |
| GPU demand lookup across all runs | $O(N_TN_C)$ |
| Multi-party approval checks across all runs | $O(N_TN_PN_A)$ |

These counts describe the principal formula contributions before simplification, excluding additional costs from nested predicates such as configuration ownership and identity membership.

They do not represent solver-runtime bounds or the exact size of the internal SMT term DAG.

The explicit transition structure supports generic proof transformations, including transition partitioning, assignment substitution, frame reasoning, witness preservation and premise reduction.

## 15. Modelling boundaries

The transition semantics describe logical authorization and lifecycle management within a fixed compute facility.

The current model assumes:

- Static principals, permissions and treaty affiliations.
- Immutable configuration revisions and rulesets.
- Bounded training run and approval populations.
- Append-only approval records.
- Fixed logical GPU capacity.
- No approval revocation, restart or dynamic permission changes.

Revision freshness refers to approval of the exact immutable configuration, rather than timestamps or approval expiry.

The model does not represent physical GPU execution, hardware attestation, cryptographic evidence, distributed agreement protocols or independent auditor observations.

An inductive safety proof establishes correctness for executions of arbitrary length within the configured symbolic model. It does not establish correctness for arbitrary infrastructure sizes or correspondence with an actual deployed compute facility.
