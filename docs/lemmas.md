# Toy Open Co-Audit — Inductive Lemmas

## 1. Purpose

The `properties.py` module defines independent security requirements, while `lemmas.py` provides auxiliary inductive invariant candidates intended to strengthen verification.

With strengthening enabled, the solver verifies the conjunction of the selected property and the candidate lemmas:

$$
P^*(S)\triangleq L(S)\land P(S).
$$

Manual lemmas are not assumed as axioms. A violation of a candidate lemma can therefore produce an `UNSAFE` result even when the selected security property holds. In this case, inspect the violated conjunct or repeat verification using `--no-lemmas`.

## 2. Notation

The mutable infrastructure state is:

$$
S=(TrainingRuns,Approvals,ApprovalLive).
$$

The symbolic transition system also records the actor and action request.

| Symbol | Meaning |
|---|---|
| $T_i$ | Training run record at index $i$ |
| $A_j$ | Approval record at index $j$ |
| $Live_j$ | Liveness flag of approval slot $j$ |
| $n$ | Number of training runs |
| $m$ | Number of initial approval records |
| $N$ | Total approval capacity |
| $A_j^0$ | Initial approval record at index $j$ |
| $Approvers$ | Fixed set of authorized approvers |
| $Actions$ | Fixed set of supported actions |
| $EmptyRequest$ | Canonical initial request |

All indexed conjunctions and disjunctions are finite syntactic expansions. No SMT quantifiers are introduced.

Empty collections satisfy:

$$
\bigwedge\varnothing=\top,\qquad
\bigvee\varnothing=\bot.
$$

## 3. Structural lemmas

### 3.1. State domain — `domain_lemma`

$$
L_{\mathrm{domain}}(S)\triangleq Domain(S).
$$

The domain constraints defined in `specifier.py` enforce fixed identities and ownership, valid lifecycle states and revision references, canonical inactive records, and live-prefix discipline.

- **Initiation:** The initial condition includes $Domain(S)$.
- **Consecution:** The transition relation includes $Domain(S')$.

Although already enforced by the specification, the domain is retained as an explicit invariant candidate for inductive strengthening.

### 3.2. Initial approval preservation — `initial_approvals_preserved`

$$
L_{\mathrm{initial}}(S)\triangleq
\bigwedge_{j=0}^{m-1}
\left(Live_j\land A_j=A_j^0\right).
$$

Initially occupied approval slots remain live, and their records remain immutable.

- **Initiation:** Initial slots contain the configured approval records and are marked live.
- **Consecution:** The approval action allocates only an inactive slot. All other actions preserve existing approval records and liveness flags.

This invariant prevents induction from considering states in which initial approval records have been arbitrarily replaced.

It does not establish that the initial approvals are eligible or fresh.

### 3.3. Authorized approval issuers — `generated_approvals_have_authorized_issuers`

$$
L_{\mathrm{issuer}}(S)\triangleq
\bigwedge_{j=m}^{N-1}
\left(
Live_j\Rightarrow
\left(
Approved(A_j)\land
Issuer(A_j)\in Approvers
\right)
\right).
$$

Every live approval generated during execution has an authorized issuer and a positive approval flag.

- **Initiation:** All slots with $j\geq m$ are initially inactive.
- **Consecution:** The approval guard checks approver permission, and the action constructs a positive approval record. Existing records and role assignments remain unchanged.

Initial approval records are excluded because the input configuration may contain ineligible approvals.

This lemma does not enforce joint approval or revision freshness.

### 3.4. Approval references — `generated_approvals_reference_declared_runs`

Define:

$$
DeclaredRun(t)\triangleq
Status(t)\neq\text{undeclared}.
$$

The corresponding invariant is:

$$
L_{\mathrm{reference}}(S)\triangleq
\bigwedge_{j=m}^{N-1}
\left(
Live_j\Rightarrow
\bigvee_{i=0}^{n-1}
\left(
Run(A_j)=ID(T_i)
\land DeclaredRun(T_i)
\right)
\right).
$$

Every generated live approval refers to a run that has passed the declaration phase. Declared, running and stopped runs satisfy this condition.

- **Initiation:** All newly allocatable approval slots are inactive.
- **Consecution:** Approval requires a declared run. No supported action returns a run to the undeclared state, and run identities remain fixed.

The invariant deliberately does not require the approved revision to equal the current revision. Stale approvals remain expressible.

## 4. Request lemmas

### 4.1. Actor consistency — `actor_matches_request`

$$
L_{\mathrm{actor}}(S)\triangleq
Actor(S)=RequestActor(Request(S)).
$$

The recorded actor matches the actor identified by the request.

Both the initial condition and the transition relation enforce this consistency. The successor state's request represents the operation producing that successor.

### 4.2. Request well-formedness — `well_formed_request`

$$
\begin{aligned}
L_{\mathrm{request}}(S)\triangleq {}&
Request(S)=EmptyRequest\\
&\lor\left(
Action(Request(S))\in Actions
\land CanonicalRequest(Request(S))
\right).
\end{aligned}
$$

The initial state contains an empty request. Subsequent requests identify supported actions and satisfy the canonical request-field constraints.

Action-specific authorization and parameter validity are enforced separately by the transition guards.

## 5. Inductive strengthening

The complete manual strengthening formula is:

$$
\begin{aligned}
L(S)\triangleq {}&
L_{\mathrm{domain}}(S)
\land L_{\mathrm{initial}}(S)\\
&\land L_{\mathrm{issuer}}(S)
\land L_{\mathrm{reference}}(S)\\
&\land L_{\mathrm{actor}}(S)
\land L_{\mathrm{request}}(S).
\end{aligned}
$$

The `lemma_candidates(...)` function returns the named candidate formulas. The `build_lemmas(...)` function constructs their conjunction and returns the candidate names.

Manual strengthening and Houdini-style learning share the same domain-specific candidate pool.

For a selected security property $P$, verification operates on:

$$
P^*(S)\triangleq L(S)\land P(S).
$$

An inductive invariant $L$ must satisfy initiation:

$$
Init(S)\Rightarrow L(S),
$$

and consecution:

$$
L(S)\land Trans(S,S')\Rightarrow L(S').
$$

Equivalently, certification requires both of the following SMT queries to be unsatisfiable:

$$
Init(S)\land\neg L(S),
$$

$$
L(S)\land Trans(S,S')\land\neg L(S').
$$

Manual candidates are not automatically certified. Houdini-style learning checks initiation and joint consecution to retain an inductive subset.

None of the independent security requirements is introduced as a lemma. In particular, joint approval and revision freshness remain verification objectives rather than assumptions.

## 6. Encoding complexity

For $n$ training runs, $N$ approval slots and $m$ initially occupied slots, the principal formula-construction costs are:

| Lemma | Formula contributions |
|---|---|
| State domain | Reuses existing constraints |
| Initial approval preservation | $O(m)$ |
| Authorized approval issuers | $O(N-m)$ |
| Approval references | $O(n(N-m))$ |
| Actor consistency | $O(1)$ |
| Request well-formedness | $O(1)$ for the fixed action catalogue |

Excluding the reused domain constraints, the additional formula contributions grow as:

$$
O\left(m+(N-m)+n(N-m)\right).
$$

These bounds describe formula construction before simplification, not SMT solving time or memory consumption.

## 7. Modelling boundaries

The invariant candidates depend on the current operational semantics and immutable configuration data.

In particular, they rely on:

- Immutable run identities and ownership.
- Static role assignments and party affiliations.
- Preservation of existing approval records.
- Absence of approval revocation and deletion.
- Absence of run restart or return to the undeclared state.

Extending the transition system requires reconsidering the affected invariant candidates.

The initiation and consecution arguments presented here are mathematical proof sketches. They do not constitute solver certificates or establish correspondence with physical infrastructure behaviour.

The performance benefits of inductive strengthening must be assessed experimentally against verification without lemmas. Successful certification of auxiliary invariants does not, by itself, establish the selected security property.
