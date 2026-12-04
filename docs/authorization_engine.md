# Toy Open Co-Audit — Authorization Engine

## 1. Purpose

`audit/authorization_engine.py` defines authorization predicates for multi-party training operations. It evaluates configured permissions, party affiliations, approval records and training authorization rulesets independently of the functional guards, state updates and frame conditions in `semantics.py`.

Immutable configuration data is represented by ground SMT sets and fixed Python catalogues. Training runs and bounded approval slots are symbolic. Every predicate returns a quantifier-free CVC5 Boolean term; the module neither asserts constraints nor invokes satisfiability checks.

## 2. Notation

| Symbol | Meaning |
|---|---|
| $S$ | Current symbolic infrastructure state |
| $u$ | Principal identifier |
| $t$ | Training run record |
| $c$ | Configuration revision identifier |
| $p$ | Treaty party identifier |
| $r$ | Run identifier |
| $a_i$, $L_i$ | Approval record and liveness flag at slot $i$ |
| $N$ | Total approval-slot capacity |
| $R$ | Set of required treaty parties |
| $f$ | Fixed Boolean freshness requirement |
| $\mathcal R$ | Immutable facility rulesets |

### Immutable sets

| Set | Specifier attribute |
|---|---|
| $Principals$ | `spec.principal_id_set` |
| $Operators$ | `spec.operator_id_set` |
| $Approvers$ | `spec.approver_id_set` |
| $Operators_p$ | `spec.operators_by_party[p]` |
| $Approvers_p$ | `spec.approvers_by_party[p]` |
| $Configurations_r$ | `spec.configurations_by_run[r]` |

$Parties$ and $RunIDs$ denote the fixed treaty party and training run identifiers, respectively.

### Symbolic record selectors

| Selector | Datatype helper |
|---|---|
| $ID(t)$ | `d.run_id(t)` |
| $Owner(t)$ | `d.run_owner(t)` |
| $Current(t)$ | `d.run_current_configuration(t)` |
| $Status(t)$ | `d.run_status(t)` |
| $Run(a)$ | `d.approval_training_run(a)` |
| $Issuer(a)$ | `d.approval_issuer(a)` |
| $Configuration(a)$ | `d.approval_configuration(a)` |
| $Approved(a)$ | `d.approval_approved(a)` |

The state provides approval records through `state.approvals` and corresponding liveness flags through `state.approval_live`.

All indexed conjunctions and disjunctions are finite expansions, not SMT quantifiers. Empty conjunctions and disjunctions evaluate to true and false, respectively. The symbol $\triangleq$ denotes a definition.

## 3. Identity and permission predicates

### `is_principal`

$$
Principal(u)\triangleq u\in Principals.
$$

### `is_operator`

$$
Operator(u)\triangleq Principal(u)\land u\in Operators.
$$

### `is_approver`

$$
Approver(u)\triangleq Principal(u)\land u\in Approvers.
$$

### `has_operator_access`

$$
OperatorAccess(u,t)\triangleq Operator(u)\land
\bigvee_{p\in Parties}
\left(Owner(t)=p\land u\in Operators_p\right).
$$

Operators may manage only training runs owned by their affiliated party.

### `configuration_belongs_to_run`

$$
Belongs(t,c)\triangleq
\bigvee_{r\in RunIDs}
\left(ID(t)=r\land c\in Configurations_r\right).
$$

This predicate checks revision ownership, independently of image approval, model approval and resource capacity.

## 4. Approval predicates

### `_approval_is_eligible`

$$
\begin{aligned}
EligibleApproval(t,a,l,f)\triangleq {}&l\land Approved(a)\\
&\land Run(a)=ID(t)\\
&\land Approver(Issuer(a))\\
&\land Belongs(t,Configuration(a))\\
&\land (\neg f\lor Configuration(a)=Current(t)).
\end{aligned}
$$

An eligible record is live, affirmative, issued by an authorized approver and bound to a revision of the selected run. When `fresh=True`, the approved revision must equal the current revision. Freshness refers to revision identity, not timestamps or expiry. The freshness flag is a fixed formula-construction parameter.

### `has_approvals`

For each approval slot, define:

$$
E_i(S,t,f)\triangleq EligibleApproval(t,a_i,L_i,f).
$$

An approval from party $p$ exists when:

$$
PartyApproved(S,t,p,f)\triangleq
\bigvee_{i=0}^{N-1}
\left(E_i(S,t,f)\land Issuer(a_i)\in Approvers_p\right).
$$

The multi-party approval predicate is:

$$
HasApprovals(S,t,R,f)\triangleq
\bigwedge_{p\in R}PartyApproved(S,t,p,f).
$$

`PartyApproved` is a mathematical subformula of `has_approvals`, not a separate Python function. Eligibility terms are constructed once per slot and reused across the required parties.

Each required party must have at least one eligible approval. Duplicate approvals are permitted but cannot compensate for a missing party. An empty required-party set imposes no approval requirement; with no approval slots, a nonempty required-party set cannot be satisfied.

## 5. Action authorization guards

| Action | Predicate | Authorization condition |
|---|---|---|
| `training.declare` | `can_declare` | $OperatorAccess(u,t)$ |
| `training.update` | `can_update` | $OperatorAccess(u,t)$ |
| `training.approve` | `can_approve` | $Approver(u)$ |
| `training.start` | `can_start` | Operator access and configured approval requirements |
| `training.stop` | `can_stop` | $OperatorAccess(u,t)$ |

Approvers may approve runs owned by other parties, but their approval represents their own party. Stopping a workload does not require additional approvals.

### `can_start`

For each ruleset $\rho\in\mathcal R$, let $Required(\rho)$ and $Fresh(\rho)$ denote its `required_parties` and `require_fresh_approval` fields.

$$
\begin{aligned}
CanStart(S,u,t)\triangleq {}&OperatorAccess(u,t)\\
&\land\bigwedge_{\rho\in\mathcal R}
HasApprovals(S,t,Required(\rho),Fresh(\rho)).
\end{aligned}
$$

The current model contains one facility and one applicable ruleset, validated by `parser.py`. The implementation conjoins the requirements of all configured rulesets.

## 6. Integration with transition semantics

For an action $\alpha$ and request $q$, the selected action branch has the logical structure:

$$
\begin{aligned}
T_\alpha(S,q,S')\triangleq {}&Match_\alpha(q)\\
&\land Authorized_\alpha(S,q)\\
&\land Functional_\alpha(S,q)\\
&\land Effect_\alpha(S,q,S')\\
&\land Frame_\alpha(S,q,S').
\end{aligned}
$$

The authorization engine supplies only the authorization predicates and their supporting helpers. `semantics.py` implements the functional conditions and updates, including:

| Action | Functional conditions and effects |
|---|---|
| Declare | Undeclared run with empty current revision; select a valid revision and set status to declared. |
| Update | Declared run with valid current and requested revisions; replace the current revision with a different one. |
| Approve | Declared run with valid revision and free approval slot; allocate a record binding the requesting actor to the current revision. |
| Start | Declared run with valid runnable revision and sufficient GPU capacity; set status to running. |
| Stop | Running run; set status to stopped. |

State well-formedness and frame conditions are handled outside the authorization engine. In particular, allocated approvals are preserved, and running revisions cannot change.

## 7. Configured authorization and independent security

The configured ruleset may be weaker than the independent treaty requirement. The authorization engine must preserve that distinction so that deficient enforcement can be detected through verification.

The property `fresh_joint_approval_on_start`, defined in `properties.py`, requires fresh approval from every treaty party for every running training run:

$$
P(S)\triangleq
\bigwedge_{j=0}^{M-1}
\left(
Status(t_j)=\text{running}
\Rightarrow HasApprovals(S,t_j,Parties,\top)
\right),
$$

where $M$ is the number of training run slots.

For example, if freshness is disabled, an update from revision C1 to C2 may leave C1 approvals eligible for starting C2. The configured authorization can therefore permit a start that violates the independent property. Enabling freshness prevents those stale records from satisfying the start guard.

## 8. Encoding size and modelling boundaries

For $N$ approval slots and $K$ required parties, one `has_approvals` call constructs $N$ eligibility terms and $KN$ party-slot contributions. Each eligibility term includes a revision-ownership disjunction over the fixed run catalogue. These are structural formula counts, not solver-runtime bounds.

The model assumes validated immutable permissions, unique party affiliations and bounded approval storage. It excludes approval revocation, expiry, mutable permissions, arbitrary new revisions and distributed approval protocols. Authentication, cryptographic evidence validation and physical workload verification are outside the symbolic authorization model.

The mathematical definitions specify logical authorization, not evidence that actual GPU execution matches an approved workload.
