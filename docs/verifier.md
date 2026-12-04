# Toy Open Co-Audit — Symbolic Specification

## 1. Purpose

The `audit/specifier.py` module connects the domain-specific symbolic model to the generic verification engine.

It constructs the symbolic state, immutable entity sets, initial conditions, structural domain constraints, transition relation, security properties and inductive strengthening terms.

```text
Validated Configuration
          |
          v
   ToyOpenCoAuditSpec
          |
          +-- definitions.py          : SMT datatypes
          +-- authorization_engine.py : Authorization predicates
          +-- semantics.py            : Symbolic transitions
          +-- properties.py           : Security requirements
          +-- lemmas.py               : Invariant candidates
          +-- learner.py              : Inductive invariant learning
          |
          v
   AbstractStateTransition
   Lemmas
   Property obligations
          |
          v
   Generic Verification Engine
          |
          +-- Bounded model checking
          +-- k-induction
          +-- Transition decomposition
          +-- Structural induction
```

The specifier constructs quantifier-free SMT formulas. When automatic lemma learning is enabled, it delegates candidate certification to the learner. Verification of security properties is performed by the generic solver.

## 2. Immutable configuration

Let $C$ denote a validated input configuration.

The following entities remain immutable within a verification instance:

- Treaty parties and principal identities.
- Party affiliations and role assignments.
- Facility and GPU capacity.
- Software-image and model catalogues.
- Training run identities and ownership.
- Configuration revisions.
- Authorization rulesets.

Let $n$ denote the number of training runs, $m$ the number of initial approval records and $N$ the total approval capacity.

The configuration satisfies:

$$
0\leq m\leq N.
$$

Training runs occupy fixed symbolic slots, including undeclared placeholders.

The `_slot_ids` function preserves initial approval identifiers and generates additional identifiers for unoccupied slots:

$$
ApprovalIDs=
(id_0,\ldots,id_{m-1},g_0,\ldots,g_{N-m-1}).
$$

Generated identifiers follow the `_approval_slot_i__` naming convention. Identifier collisions are rejected.

Approval capacity represents the total number of slots, rather than the number of additional approvals that may be created.

## 3. Immutable SMT sets

The `ToyOpenCoAuditSpec` constructor builds ground SMT sets using `Definitions.string_set`.

These sets are not unconstrained symbolic variables and are not registered as mutable state components.

| Attribute | Meaning |
|---|---|
| `treaty_party_id_set` | All treaty party identifiers |
| `principal_id_set` | All known principal identifiers |
| `run_id_set` | Fixed training run identifiers |
| `configuration_id_set` | Immutable revision identifiers |
| `image_id_set` | Software-image identifiers |
| `model_id_set` | Model identifiers |
| `approval_id_set` | Approval-slot identifiers |
| `status_set` | Supported lifecycle states |
| `action_id_set` | Supported action identifiers |
| `operator_id_set` | Authorized operators |
| `approver_id_set` | Authorized approvers |
| `auditor_id_set` | Authorized auditors |
| `operators_by_party` | Party-scoped operator sets |
| `approvers_by_party` | Party-scoped approver sets |
| `configurations_by_run` | Run-scoped revision sets |
| `approved_image_id_set` | Approved software images |
| `approved_model_id_set` | Approved models |
| `runnable_configuration_id_set` | Statically eligible revisions |

### 3.1. Party-scoped permissions

For each treaty party $p$, define:

$$
Operators_p=
\{u.id\mid u.party=p\land u.id\in Operators\}.
$$

Similarly:

$$
Approvers_p=
\{u.id\mid u.party=p\land u.id\in Approvers\}.
$$

These sets are constructed from immutable Python configuration data and used directly in symbolic authorization predicates.

### 3.2. Run-scoped configuration revisions

For each training run identifier $r$:

$$
Configurations_r=
\{c.id\mid c.training\_run=r\}.
$$

Revision ownership is independent of treaty approval and execution eligibility.

A revision may belong to a training run without being approved by all treaty parties.

### 3.3. Runnable configurations

Let $K$ denote the fixed facility GPU capacity.

The approved software-image and model sets are:

$$
ApprovedImages=
\{b.id\mid b.approved\}.
$$

$$
ApprovedModels=
\{m.id\mid m.approved\}.
$$

The runnable configuration catalogue is:

$$
\begin{aligned}
RunnableConfigIDs=\{c.id\mid {}&
c.image\in ApprovedImages\\
&\land c.model\in ApprovedModels\\
&\land 0<c.gpu\_count\leq K
\}.
\end{aligned}
$$

This catalogue establishes static execution eligibility.

It does not establish joint approval or sufficient remaining facility capacity. These requirements are checked by the training-start transition.

## 4. Symbolic state

The mutable infrastructure state is:

$$
S\triangleq
(TrainingRuns,Approvals,ApprovalLive).
$$

The training run records are:

$$
TrainingRuns=(T_0,\ldots,T_{n-1}).
$$

The approval records are:

$$
Approvals=(A_0,\ldots,A_{N-1}).
$$

Their corresponding liveness flags are:

$$
ApprovalLive=(L_0,\ldots,L_{N-1}).
$$

| Component | SMT sort | Symbolic names |
|---|---|---|
| `training_runs` | TrainingRun | `training_run_i` |
| `approvals` | Approval | `approval_j` |
| `approval_live` | Boolean | `approval_live_j` |

The `state()` function constructs explicit SMT constants of the corresponding datatype or Boolean sort.

Finite collections are represented by Python tuples rather than SMT arrays or sequences.

### 4.1. Action request

The symbolic request is represented by:

$$
q=(actor,action,target,value,other,success).
$$

The transition system also registers an explicit actor identifier $u$.

The complete registered state is therefore:

$$
X=(S,q,u).
$$

The total number of registered SMT constants is:

$$
|V|=n+2N+2.
$$

This count excludes immutable ground sets and primed copies.

## 5. Initial condition

Let $\epsilon$ denote the empty string.

An undeclared training run has an empty current configuration identifier. The datatype constructor maps an absent initial revision to $\epsilon$.

### 5.1. Initial training runs

Every training run initially equals its configured record:

$$
InitRuns(S)\triangleq
\bigwedge_{i=0}^{n-1}
(T_i=ConfiguredRun_i).
$$

### 5.2. Initial approval records

For each approval slot $j$, define the canonical inactive record:

$$
EmptyApproval_j\triangleq
mkApproval(ApprovalID_j,\epsilon,\epsilon,\epsilon,\bot).
$$

The initial record is:

$$
InitialRecord_j=
\begin{cases}
ConfiguredApproval_j,&j<m,\\
EmptyApproval_j,&j\geq m.
\end{cases}
$$

The initial approval constraints are:

$$
InitApprovals(S)\triangleq
\bigwedge_{j=0}^{N-1}
(A_j=InitialRecord_j).
$$

Initial liveness is defined by:

$$
InitLive(S)\triangleq
\bigwedge_{j=0}^{N-1}
(L_j=(j<m)).
$$

The comparison $j<m$ is evaluated during formula construction.

### 5.3. Infrastructure initialization

The complete infrastructure initialization formula is:

$$
\begin{aligned}
Initial(S)\triangleq {}&
InitRuns(S)\\
&\land InitApprovals(S)\\
&\land InitLive(S).
\end{aligned}
$$

Initialization does not assume any independent security property.

## 6. Structural domain constraints

The `domain(state)` function restricts symbolic states to structurally well-formed records.

Domain constraints enforce valid identities, references, lifecycle states and approval-slot occupancy.

They deliberately do not enforce joint approval, revision freshness, execution eligibility or aggregate resource capacity. Both secure and insecure authorization states must remain representable.

### 6.1. Training run domain

For each training run slot $i$, let $r_i$ denote its fixed identifier and $o_i$ its fixed owner.

Define:

$$
Undeclared(T_i)\triangleq
Status(T_i)=\text{undeclared}.
$$

The valid lifecycle states are:

$$
Statuses=
\{
\text{undeclared},
\text{declared},
\text{running},
\text{stopped}
\}.
$$

The domain of a training run record is:

$$
\begin{aligned}
ValidRun_i(S)\triangleq {}&
ID(T_i)=r_i\\
&\land Owner(T_i)=o_i\\
&\land Status(T_i)\in Statuses\\
&\land\left(
Undeclared(T_i)
\Rightarrow Current(T_i)=\epsilon
\right)\\
&\land\left(
\neg Undeclared(T_i)
\Rightarrow
Current(T_i)\in Configurations_{r_i}
\right).
\end{aligned}
$$

The complete training run domain is:

$$
RunDomain(S)\triangleq
\bigwedge_{i=0}^{n-1}ValidRun_i(S).
$$

Run identities and ownership remain fixed, while lifecycle status and current revision may change through authorized transitions.

A declared, running or stopped run must refer to one of its own configuration revisions.

The domain does not require that revision to be runnable or jointly approved.

### 6.2. Approval record domain

An approval must reference a revision belonging to its associated training run.

Define:

$$
\begin{aligned}
MatchingRevision(A_j)\triangleq
\bigvee_{r\in RunIDs}
\big(&Run(A_j)=r\\
&\land Configuration(A_j)\in Configurations_r
\big).
\end{aligned}
$$

The domain of approval slot $j$ is:

$$
\begin{aligned}
ValidApproval_j(S)\triangleq {}&
ID(A_j)=ApprovalID_j\\
&\land\Big(
L_j\Rightarrow
\big(
Run(A_j)\in RunIDs\\
&\qquad\land Issuer(A_j)\in PrincipalIDs\\
&\qquad\land MatchingRevision(A_j)
\big)
\Big)\\
&\land\left(
\neg L_j\Rightarrow A_j=EmptyApproval_j
\right).
\end{aligned}
$$

The complete approval domain is:

$$
ApprovalDomain(S)\triangleq
\bigwedge_{j=0}^{N-1}ValidApproval_j(S).
$$

A live approval record must have a known issuer, but the issuer need not be an authorized approver.

Similarly, the approval flag may be false and the approved revision may differ from the current revision.

Eligibility is determined by the authorization and security predicates rather than the domain constraints.

Duplicate approvals with distinct slot identifiers are permitted.

### 6.3. Live-prefix discipline

Approval slots satisfy:

$$
LivePrefix(S)\triangleq
\bigwedge_{j=0}^{N-2}
(L_{j+1}\Rightarrow L_j).
$$

For example:

```text
(true, true, false, false) : valid
(true, false, true, false) : invalid
```

The initial condition establishes the live prefix, and the approval transition preserves it by allocating the first available slot.

For zero or one approval slot, the prefix constraint is vacuously true.

This discipline reduces allocation symmetry and prevents gaps between allocated records.

### 6.4. Complete structural domain

The complete domain formula is:

$$
\begin{aligned}
Domain(S)\triangleq {}&
RunDomain(S)\\
&\land ApprovalDomain(S)\\
&\land LivePrefix(S).
\end{aligned}
$$

The domain is enforced at initialization and at both endpoints of every transition.

It establishes structural well-formedness, not security compliance.

## 7. Canonical action requests

The five supported actions use the request fields as follows:

| Action | Target | Value |
|---|---|---|
| `training.declare` | Run ID | Revision ID |
| `training.update` | Run ID | Revision ID |
| `training.approve` | Run ID | Available approval slot ID |
| `training.start` | Run ID | Empty |
| `training.stop` | Run ID | Empty |

The `other` field is unused for all actions, and the `success` field is always false.

Define:

$$
\begin{aligned}
UnusedValue(q)\triangleq {}&
Action(q)=\text{training.start}\\
&\lor Action(q)=\text{training.stop}.
\end{aligned}
$$

The canonical request constraint is:

$$
\begin{aligned}
CanonicalRequest(q)\triangleq {}&
\left(
UnusedValue(q)\Rightarrow Value(q)=\epsilon
\right)\\
&\land Other(q)=\epsilon\\
&\land Success(q)=\bot.
\end{aligned}
$$

Canonicalization removes irrelevant symbolic choices.

Action validity, target existence, parameter validity and actor authorization are enforced by the transition dispatcher and action-specific guards.

## 8. Infrastructure transition relation

The `ToyOpenCoAuditSpec.transition` function delegates operational semantics to `semantics.transition` and adds structural domain constraints.

The infrastructure transition relation is:

$$
\begin{aligned}
ModelTransition(S,q,S')\triangleq {}&
Domain(S)\\
&\land ActionTransition(S,q,S')\\
&\land Domain(S').
\end{aligned}
$$

The primed domain is constructed by simultaneous substitution of current-state variables with their corresponding next-state variables.

The action relation is the finite disjunction of five guarded transitions:

$$
ActionTransition(S,q,S')\triangleq
\bigvee_{a\in Actions}
\left(
Action(q)=a\land T_a(S,q,S')
\right).
$$

Authorization guards, functional constraints, explicit assignments and frame conditions are defined in `semantics.py`.

Rejected requests do not introduce stuttering transitions.

The transition relation is not necessarily total, because states without enabled actions may occur.

## 9. Generic verification-engine interface

### 9.1. Registered variables

The complete registered variable tuple is:

$$
V\triangleq
Flatten(S)\mathbin{\|}(request,actor).
$$

The `Flatten` operation traverses the symbolic infrastructure state in a deterministic order.

The prime map associates every registered variable with its successor-state counterpart:

$$
PrimeMap=
\{v\mapsto v'\mid v\in V\}.
$$

The generic verification engine uses this mapping to construct time-indexed states and symbolic execution paths.

No additional unregistered action input is introduced.

### 9.2. Complete initial condition

The canonical initial request is:

$$
EmptyRequest\triangleq
mkActionRequest(
\epsilon,\epsilon,\epsilon,\epsilon,\epsilon,\bot
).
$$

For the complete symbolic state $X=(S,q,u)$, define:

$$
\begin{aligned}
Init(X)\triangleq {}&
Initial(S)\\
&\land Domain(S)\\
&\land q=EmptyRequest\\
&\land u=Actor(q).
\end{aligned}
$$

The initial state contains no previously executed action.

### 9.3. Complete transition relation

Let:

$$
X=(S,q,u),
\qquad
X'=(S',q',u').
$$

The complete transition relation is:

$$
\begin{aligned}
Trans(X,X')\triangleq {}&
ModelTransition(S,q',S')\\
&\land CanonicalRequest(q')\\
&\land u'=Actor(q').
\end{aligned}
$$

The successor request $q'$ describes the operation producing the successor infrastructure state.

Consequently, a counterexample state $X_i$ records both its infrastructure state and the action that produced it.

The actor and request variables are not preserved by infrastructure frame conditions.

### 9.4. Security property construction

The `properties.py` module provides the independent security requirements.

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

The `property_terms` function constructs the selected verification obligations.

For a conventional property:

$$
\mathcal{P}=(P).
$$

For decomposed fresh joint approval:

$$
\mathcal{P}=
(P_{i,p})_{0\leq i<n,\ p\in Parties}.
$$

The corresponding global requirement is:

$$
P_{\mathrm{fresh}}(S)
\equiv
\bigwedge_{i,p}P_{i,p}(S).
$$

This interface supports both single-formula and decomposed verification without changing the underlying transition system.

Security properties are not included in the initial or structural domain constraints.

### 9.5. Inductive strengthening

The specifier supports three strengthening modes.

| Mode | Behaviour |
|---|---|
| No strengthening | Verify the selected property without auxiliary candidates |
| Manual strengthening | Construct the conjunction of named invariant candidates |
| Houdini learning | Filter candidates through initiation and joint consecution checks |

Let $L$ denote the strengthening conjunction.

For each selected property $P_i$, the strengthened obligation is:

$$
P_i^+(S)\triangleq L(S)\land P_i(S).
$$

Manual candidates are not asserted as trusted axioms.

The Houdini learner excludes automatic initial-state equalities involving `actor` and `request`, while retaining their explicitly defined consistency lemmas.

The learning report is attached to:

```python
transition_system.lemma_report
```

See `lemmas.md` and `learner.md` for the mathematical definitions and certification procedure.

### 9.6. Counterexample variables

The available counterexample groups are:

| Group | Displayed information |
|---|---|
| `actor` | Principal executing the action |
| `request` | Action and parameters |
| `training_runs` | Training run records |
| `approvals` | Approval records |
| `approval_live` | Approval-slot occupancy |

Individual symbolic variable names, such as `training_run_0` and `approval_0`, are also supported.

Unknown names are rejected and duplicates are removed.

Counterexample variable selection changes trace presentation only. It does not modify the verification formulas.

### 9.7. Specification factory

The `build_spec` function constructs a specification factory compatible with the generic verification engine.

```python
spec = build_spec(
    "03_update_then_start",
    json_data,
    property_name="fresh_joint_approval_on_start",
    cex_vars=(
        "actor",
        "request",
        "training_runs",
        "approvals",
        "approval_live",
    ),
)
```

The generic engine obtains the verification instance through:

```python
transition_system, lemmas, properties = spec(solver)
```

The transition system is constructed using the shared abstraction:

```python
AbstractStateTransition(
    variables,
    prime_map,
    init,
    trans,
    cex_variables,
)
```

Explicit input and parameter variable collections are empty.

The returned specification consists of:

- A symbolic transition system.
- A Boolean strengthening conjunction.
- A finite list of verification obligations.

Input dictionaries are validated through `audit.parser`. A validated `Configuration` object may also be supplied directly.

## 10. Verification obligations

The same symbolic specification supports bounded model checking, classical k-induction, transition-decomposed induction and structural induction.

### 10.1. Bounded model checking

For a selected property $P$, the bounded violation formula at depth $k$ is:

$$
BMC_k\triangleq
Init(X_0)
\land
\bigwedge_{i=0}^{k-1}Trans(X_i,X_{i+1})
\land
\neg P(X_k).
$$

A satisfiable formula establishes a reachable counterexample.

An unsatisfiable bounded formula does not independently establish unbounded safety.

### 10.2. Classical k-induction

The induction obligation has the form:

$$
\begin{aligned}
IND_k\triangleq {}&
\bigwedge_{i=0}^{k-1}P(X_i)\\
&\land\bigwedge_{i=0}^{k-1}Trans(X_i,X_{i+1})\\
&\land SimplePath_k\\
&\land\neg P(X_k).
\end{aligned}
$$

Successful base-case verification and inductive preservation establish safety for executions of arbitrary length within the configured symbolic model.

A satisfiable induction obligation does not necessarily represent a reachable counterexample.

### 10.3. Structural induction

The generic structural optimiser attempts to establish:

$$
Init(X)\Rightarrow P(X),
$$

and:

$$
P(X)\land Trans(X,X')
\Rightarrow P(X').
$$

The explicit assignments, conditional updates and frame conditions constructed by the domain specification support structural proof transformations.

These include assignment substitution, frame reasoning, witness preservation, datatype projection and premise reduction.

If structural induction cannot establish safety, verification falls back to bounded model checking and classical k-induction.

The specifier does not require separate encodings for these proof strategies.

## 11. Encoding complexity

For $n$ training runs and $N$ approval slots, the symbolic infrastructure state contains:

$$
n+2N
$$

registered constants.

Including the request and actor:

$$
|V|=n+2N+2.
$$

The principal structural formula-construction dimensions are:

| Component | Formula contributions |
|---|---|
| Initial training run constraints | $O(n)$ |
| Initial approval constraints | $O(N)$ |
| Initial liveness constraints | $O(N)$ |
| Training run domain | $O(n)$ |
| Approval identity constraints | $O(N)$ |
| Approval reference constraints | $O(Nn)$ |
| Live-prefix constraints | $O(N)$ |
| Request canonicalization | $O(1)$ for the fixed action catalogue |
| Registered variables and prime map | $O(n+N)$ |

The approval reference constraints contain a disjunction over the fixed training run catalogue.

Immutable SMT sets and shared symbolic terms can be reused across formulas.

These bounds describe principal formula contributions before simplification, excluding the internal construction costs of ground sets and nested predicates.

They do not represent SMT solver runtime, memory consumption or exact internal term-DAG size.

## 12. Experimental validation

The symbolic specification supports all twelve benchmark configurations under `audit/configurations/`.

The latest recorded regression experiments comprise:

- 49 SAFE outcomes.
- 10 UNSAFE outcomes.
- No UNKNOWN or ERROR outcomes.
- One unrecorded configuration-property pair.

All recorded outcomes agree with the expected security behaviour.

Configuration 07 demonstrates verification of a larger symbolic infrastructure containing:

| Dimension | Size |
|---|---:|
| Treaty parties | 2 |
| Principals | 50 |
| Training runs | 25 |
| Configuration revisions | 75 |
| Initial approvals | 50 |
| Approval slots | 150 |
| Logical GPU capacity | 256 |

The complete registered state contains:

$$
25+2(150)+2=327
$$

symbolic constants.

The decomposed fresh approval requirement produces:

$$
25\times 2=50
$$

verification obligations.

Generic structural induction establishes safety for this configuration without requiring modifications to the domain-specific encoding.

Configuration 08 uses the same infrastructure dimensions with freshness enforcement disabled. Bounded model checking identifies a reachable stale-approval violation at depth two.

These experiments demonstrate safety verification and counterexample discovery over larger configurations. They do not establish completeness or universal scalability of the verification procedure.

The complete experimental results and reproduction commands are documented in the project README and the regression logs under `tests/`.

## 13. Modelling boundaries

The symbolic specification verifies logical authorization and lifecycle management within a fixed compute facility.

Its assumptions include:

- Immutable entity catalogues and rulesets.
- Static permissions and treaty affiliations.
- Fixed training run identities and ownership.
- Bounded approval storage.
- Append-only approval records.
- Fixed logical GPU capacity.
- No approval revocation, restart or dynamic permission changes.

The model does not establish physical workload execution, hardware integrity, cryptographic authenticity or independently collected audit evidence.

A successful inductive proof establishes safety for executions of arbitrary length within the configured finite model, rather than arbitrary infrastructure sizes.

Safety alone does not establish availability, progress or legitimate training-start reachability. These require separate verification objectives.
