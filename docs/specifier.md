# Toy Open Co-Audit — Symbolic Specification

## 1. Purpose and architecture

`specifier.py` follows the architecture of `git/specifier.py` in ToyGitHub. It connects the domain-specific symbolic model to the unchanged generic `KInductive_BMC` engine. This version implements the existing five-action model; no new actions or state fields are introduced.

```text
Configuration (validated Python dataclasses)
             |
             v
      ToyOpenCoAuditSpec
      |      |       |
      |      |       +-- properties.py: independent property
      |      +---------- semantics.py: guarded transitions and frames
      +----------------- definitions.py: explicit SMT datatypes
                         authorization_engine.py: authorization guards
             |
             v
 AbstractStateTransition + lemma term + [property]
             |
             v
      KInductive_BMC
```

The specifier constructs formulas; it does not call `checkSat` or perform verification. No SMT quantifiers, sequences, regular expressions, or additional symbolic abstractions are introduced. All indexed conjunctions, disjunctions and sets below are finite constructions.

## 2. Immutable configuration and bounded identifiers

Let $C$ denote a validated input configuration. Its treaty parties, principals, affiliations, permissions, facility, software/model catalogues, training revisions and enforcement rulesets are immutable within a verification instance.

Let $n$ be the number of configured training runs, $m$ the number of initially present approvals and $N$ the total approval capacity (`bounds.approvals`).

$$0\leq m\leq N$$

Training runs occupy fixed slots, including undeclared placeholders. `_slot_ids` preserves the initial approval identifiers and generates additional identifiers:

$$ApprovalIDs=(id_0,\ldots,id_{m-1},g_0,\ldots,g_{N-m-1})$$

where `g_i = _approval_slot_i__`. A collision is rejected rather than silently renamed. The tuple is fixed; a separate symbolic Boolean determines occupancy. Capacity counts all slots, not merely additional ones.

## 3. Fixed SMT sets

`ToyOpenCoAuditSpec.__init__` constructs ground `Set(String)` terms via `Definitions.string_set`. Ground terms are not unconstrained symbolic variables and are not registered in the transition-system variable list.

| Attribute | Meaning |
|---|---|
| `treaty_party_id_set` | All treaty party identifiers |
| `principal_id_set` | All known principal identifiers |
| `run_id_set` | Fixed training run identifiers |
| `configuration_id_set` | Immutable revision identifiers |
| `image_id_set`, `model_id_set` | Software and model catalogues |
| `approval_id_set` | All bounded approval slot identifiers |
| `status_set` | undeclared, declared, running, stopped |
| `action_id_set` | The five supported actions |
| `operator_id_set`, `approver_id_set`, `auditor_id_set` | Configured role membership |
| `operators_by_party`, `approvers_by_party` | Per-party permission sets |
| `configurations_by_run` | Revisions belonging to each run |
| `approved_image_id_set`, `approved_model_id_set` | Approved catalogue identities |
| `runnable_configuration_id_set` | Static revision eligibility |

### 3.1 Party-scoped permission sets

For each configured party $p$:

$$Operators_p=\{u.id\mid u.party=p\land u.id\in Operators\}$$

$$Approvers_p=\{u.id\mid u.party=p\land u.id\in Approvers\}$$

These sets are built from Python data, not comprehensions inside SMT. They are used directly by the authorization engine for symbolic membership tests.

### 3.2 Run-scoped revisions

For each configured training run identifier $r$:

$$Configurations_r=\{c.id\mid c.training\_run=r\}$$

A revision can belong to a run without being approved by treaty parties. This distinction must be preserved to expose stale-approval and other enforcement defects.

### 3.3 Runnable configurations

Let $K$ denote the fixed facility GPU capacity.

$$ApprovedImages=\{b.id\mid b.approved\}$$

$$ApprovedModels=\{m.id\mid m.approved\}$$

$$RunnableConfigIDs=\{c.id\mid c.image\in ApprovedImages\land c.model\in ApprovedModels\land 0<c.gpu\_count\leq K\}$$

This is only static execution eligibility. It does not check training approval or the available capacity after accounting for other runs. Those checks occur in the transition guards.

The existing Python Boolean `Ruleset.require_fresh_approval` is retained unchanged for compatibility with the current authorization engine and properties. A migration to ground SMT Boolean terms must update both callers and the predicate together; it does not require adding a state variable to this specifier.

## 4. Symbolic state template

$$S=(TrainingRuns,Approvals,ApprovalLive)$$

$$TrainingRuns=(T_0,\ldots,T_{n-1})$$

$$Approvals=(A_0,\ldots,A_{N-1})$$

$$ApprovalLive=(L_0,\ldots,L_{N-1})$$

| Field | SMT sort | Symbolic names |
|---|---|---|
| `training_runs` | TrainingRun | `training_run_i` |
| `approvals` | Approval | `approval_j` |
| `approval_live` | Bool | `approval_live_j` |

`state()` creates explicit constants of the corresponding datatype or Boolean sort. No SMT sequence or array is used. Python tuples enumerate the finite collection.

The request is a symbolic `ActionRequest` record:

$$q=(actor,action,target,value,other,success)$$

The adapter also registers an explicit string `actor` for counterexample display, following ToyGitHub. The complete registered variable list has $n+2N+2$ terms, excluding the fixed ground sets and primed copies.

## 5. Initial-state formula

Let $\epsilon$ denote the empty string. An undeclared run has an empty current revision; `Definitions.run_term` maps Python `None` to $\epsilon$.

### 5.1 Training runs

$$InitRuns(S)=\bigwedge_{i=0}^{n-1}(T_i=ConfiguredRun_i)$$

### 5.2 Approval slots

For slot $j$ define:

$$EmptyApproval_j=mkApproval(ApprovalID_j,\epsilon,\epsilon,\epsilon,false)$$

$$InitialRecord_j=\begin{cases}ConfiguredApproval_j&j<m\\EmptyApproval_j&j\geq m\end{cases}$$

$$InitApprovals(S)=\bigwedge_{j=0}^{N-1}(A_j=InitialRecord_j)$$

$$InitLive(S)=\bigwedge_{j=0}^{N-1}(L_j=(j<m))$$

The index test is evaluated in Python. `initial(state)` constructs:

$$Initial(S)=InitRuns(S)\land InitApprovals(S)\land InitLive(S)$$

It does not assert any security property.

## 6. Structural domain constraints

`domain(state)` restricts the symbolic state to the finite universe of well-formed records. It deliberately does not enforce the independent treaty approval property, execution eligibility, or aggregate resource capacity. Both good and bad authorization states must remain representable.

### 6.1 Training run identities and references

For each configured run slot $i$ let $r_i$ and $o_i$ be its fixed ID and owner. Define:

$$Undeclared(T_i)\equiv Status(T_i)=\text{undeclared}$$

$$\begin{aligned}ValidRun_i(S)\equiv {}& ID(T_i)=r_i\\ &\land Owner(T_i)=o_i\\ &\land Status(T_i)\in Statuses\\ &\land(Undeclared(T_i)\Rightarrow Current(T_i)=\epsilon)\\ &\land(\neg Undeclared(T_i)\Rightarrow Current(T_i)\in Configurations_{r_i}).\end{aligned}$$

$$RunDomain(S)=\bigwedge_{i=0}^{n-1}ValidRun_i(S)$$

The status and current revision remain mutable. Fixed identity and ownership prevent unintended changes. A declared, running or stopped run must refer to one of its own revisions, but the revision need not be jointly approved or runnable in the domain itself.

### 6.2 Approval identities and references

For approval slot $j$:

$$MatchingRevision(A_j)=\bigvee_{r\in RunIDs}(Run(A_j)=r\land Configuration(A_j)\in Configurations_r)$$

$$\begin{aligned}ValidApproval_j(S)\equiv {}&ID(A_j)=ApprovalID_j\\ &\land(L_j\Rightarrow (Run(A_j)\in RunIDs\\ &\qquad\land Issuer(A_j)\in PrincipalIDs\\ &\qquad\land MatchingRevision(A_j)))\\ &\land(\neg L_j\Rightarrow A_j=EmptyApproval_j).\end{aligned}$$

$$ApprovalDomain(S)=\bigwedge_{j=0}^{N-1}ValidApproval_j(S)$$

A live record must have a known issuer, not necessarily an authorized approver. Authorization and property predicates determine eligibility. The approved flag can be false. Approval revision freshness is not a domain constraint. Duplicate approvals with different slot identities are allowed in v1. The domain also does not assume that a live approval refers to an already declared run; stronger reachable-state facts can be considered for later inductive lemmas, subject to the initial configuration and transition rules.

### 6.3 Live-prefix discipline

$$LivePrefix(S)=\bigwedge_{j=0}^{N-2}(L_{j+1}\Rightarrow L_j)$$

Valid: `(true,true,false,false)`.

Invalid: `(true,false,true,false)`.

The initial formula establishes the prefix and approval creation occupies the first unused slot. The conjunction is true for zero or one slot.

### 6.4 Complete domain

$$\boxed{Domain(S)=RunDomain(S)\land ApprovalDomain(S)\land LivePrefix(S)}$$

This structural condition is applied at initialization and to both endpoints of every action. It is not a substitute for the independent security property or proof strengthening.

## 7. Canonical request formula

| Action | Target | Value |
|---|---|---|
| `training.declare` | Run ID | Revision ID |
| `training.update` | Run ID | Revision ID |
| `training.approve` | Run ID | Unused approval slot ID |
| `training.start` | Run ID | Empty |
| `training.stop` | Run ID | Empty |

All actions leave `other` unused and `success` false. Define:

$$UnusedValue(q)=(Action(q)=training.start)\lor(Action(q)=training.stop)$$

$$CanonicalRequest(q)=(UnusedValue(q)\Rightarrow Value(q)=\epsilon)\land Other(q)=\epsilon\land Success(q)=false$$

Action validity, actor authorization and target validity are enforced by the action dispatcher and guards. Canonicalization removes irrelevant choices; it does not decide whether a training run may execute.

## 8. Transition construction

`ToyOpenCoAuditSpec.transition` delegates to `semantics.transition` and adds structural constraints:

$$ModelTransition(S,q,S')=Domain(S)\land ActionTransition(S,q,S')\land Domain(S')$$

The primed domain is constructed by simultaneous substitution of each state term with its counterpart from `prime_map`. This uses the same variable order as `_state_terms`.

The action relation is the existing finite disjunction of five action-specific guarded transitions. Their effects and frame conditions remain entirely in `semantics.py`. A transition represents a successful modeled operation; rejected requests do not introduce stuttering edges. Stopped runs are terminal in this model.

## 9. Generic verification-engine adapter

### 9.1 Registered variables and prime map

$$V=Flatten(S)\mathbin{\|}(request,actor)$$

$$PrimeMap=\{v\mapsto primed(v)\mid v\in V\}$$

`Flatten` traverses the dataclass fields in declaration order. The generic solver supplies time-indexed copies of these registered variables. No separate unregistered symbolic action input is introduced.

### 9.2 Initial request and actor

$$EmptyRequest=mkActionRequest(\epsilon,\epsilon,\epsilon,\epsilon,\epsilon,false)$$

$$Init=Initial(S)\land Domain(S)\land request=EmptyRequest\land actor=Actor(request)$$

### 9.3 Complete transition

$$\boxed{Trans=ModelTransition(S,request',S')\land CanonicalRequest(request')\land actor'=Actor(request')}$$

Using the **next-state** request is important: the request displayed alongside $S_i$ is the operation that produced $S_i$. The initial state has an empty request. Request and actor are not preserved by infrastructure frame conditions.

### 9.4 Property

$$P(S)=PropertyTerm(S,property\_name)$$

The property is constructed independently by `properties.py`. Available names:

- `joint_approval_on_start`
- `fresh_joint_approval_on_start` (default)
- `approved_configuration_on_start`
- `resource_capacity`

For bounded verification at depth $k$ the solver checks a formula of the form:

$$Init(S_0)\land\bigwedge_{i=0}^{k-1}Trans(S_i,S_{i+1})\land\neg P(S_k)$$

A satisfiable obligation supplies a reachable violation. An unsatisfiable bounded obligation is not by itself an unbounded safety proof.

### 9.5 Counterexample variables

Default groups: `actor`, `request`, `training_runs`, `approvals`, `approval_live`. Individual names such as `training_run_0` or `approval_0` are also accepted. Unknown names are rejected and duplicates are removed in the requested order. Selection changes display, not the formulas.

### 9.6 Factory return contract and current lemma support

```python
spec = build_spec(
    "03_update_then_start",
    json_data,
    property_name="fresh_joint_approval_on_start",
    cex_vars=("actor", "request", "training_runs", "approvals"),
)

# Generic solver calls:
transition_system, lemmas, properties = spec(solver)
```

The transition system is constructed through the unchanged `abstraction.AbstractStateTransition(variables, prime_map, init, trans, cex_variables)` interface. Explicit `input_variables` and `parameter_variables` are empty. The return value contains a Boolean lemma conjunction and a list containing the selected property, as expected by `KInductive_BMC.load_specification`.

Manual mode now returns the conjunction of named candidates from `audit.lemmas.build_lemmas`. With `learn_lemmas=True`, the unchanged ToyGitHub Houdini learner filters and certifies candidates from the same pool. The initial request and actor equalities are excluded from automatic learning; other initial equalities remain eligible. The generic solver proves the strengthened property `L ∧ P`, not a property under unproved assumptions. See `lemmas.md` and `learner.md`. A dictionary input requires the future `audit.parser.parse`. A validated `Configuration` object may be supplied directly for isolated tests in the meantime.

## 10. Scalability and assurance boundaries

For $n$ runs and $N$ approval slots the symbolic infrastructure state contains $n+2N$ registered terms, plus two trace variables. This is a count of SMT constants, not primitive record fields or total formula size. Run-domain and prefix constraints grow linearly in their respective collection sizes; the run-scoped approval reference checks expand over $N\times n$ combinations. Static sets can be reused across formulas. Approval checking and resource accounting in the existing modules contribute additional complexity; actual solve times need to be measured.

Verification covers all execution lengths only when induction succeeds, and only for the chosen finite configuration and approval capacity. A full approval store can block further actions. Safety does not establish legitimate start reachability. No physical GPU execution, hardware integrity, cryptographic authenticity, approval revocation, restart, or dynamic rulesets are modeled.

## 11. Integration and validation status

Reuse ToyGitHub's `utils.py`, `abstraction.py` and `kind_bmc_solver.py`. Keep the previously generated `definitions.py`, simplified `authorization_engine.py`, `semantics.py` and `properties.py`. This specifier follows their actual interfaces; it does not modify them. The lemma and learner integration is included in this revision. The parser and CLI remain separate tasks. Python syntax compilation is not evidence that the CVC5 solver has verified a property.
