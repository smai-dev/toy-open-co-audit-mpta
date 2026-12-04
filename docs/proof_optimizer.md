# `proof_optimizer.py` — Generic structural induction and proof optimisation

*Technical reference · 4 December 2026*

## 1. Purpose and relationship to the solver

`proof_optimizer.py` provides two independent generic optimisations:

1. Exhaustive transition partitioning, used by the classical k-induction driver to split its final edge.
2. A structural pre-pass attempting unrestricted one-step induction, using the syntactic structure of the transition relation and state property to discharge smaller sufficient proof obligations.

The optimiser is independent of the Open Co-Audit domain: it operates on CVC5 terms, datatype operations, explicit assignments, logical structure and registered state variables. It neither alters the model's semantics nor removes requirements. An unsupported or unproved structural obligation triggers fallback to the ordinary [BMC and k-induction engine](kind_bmc_solver.md).

**Source baseline.** The detailed algorithm below follows `structural_v4/proof_optimizer.py` (2 December 2026). Section 9 documents the generic disjunction subsumption rule added in the subsequent discussion and exercised by the 4 December logs. The archived V4 source does not yet include that rule; the latest local source after the edit was not independently inspected. The performance section reports observed execution logs, not newly executed benchmarks.

## 2. Mathematical foundation

Let $X$ and $X'$ be current and next-state variables, $I(X)$ the initial condition, $T(X,X')$ the transition relation and $Q(X)$ the checked state formula. Fixed parameters and transition inputs are implicit. If strengthening is active, $Q=L\land P$; otherwise $Q=P$.

The optimiser attempts to establish

$$I(X)\Rightarrow Q(X),$$

$$Q(X)\land T(X,X')\Rightarrow Q(X').$$

These are initiation and unrestricted one-step preservation. They are sufficient for safety for arbitrary execution lengths, without a simple-path restriction or a search bound beyond the induction step. The procedure is incomplete: failure of a sufficient proof does not demonstrate a violation or refute the possibility of a stronger inductive invariant.

The intended workflow is:

```text
State property Q and transition T
    │
    ├── Initiation (substitution or full SMT query)
    │
    └── For each exhaustive transition case
          ├── Extract explicit successor assignments
          ├── Skip unchanged property rows
          ├── Attempt witness preservation
          ├── Partition remaining guards and specialise updates
          ├── Substitute successor assignments into property rows
          ├── Project datatype selectors / check structural implications
          ├── Try dependency-reduced local SMT query
          └── Try full local SMT query
                    │
       all proved ──┴── any unproved
           SAFE          fallback to BMC / k-induction
```

## 3. Solver context and proof primitives

`StructuralInduction(solver, system, timeout_ms=10000)` creates an independent CVC5 solver using the original solver's term manager. It enables logic `ALL`, incremental solving, `theoryof-mode=term` and the per-query `tlimit-per` timeout. The optimiser keeps the current-state variable set, the prime-to-current reverse mapping, and the set of successor variables.

`prove(premises, conclusion)` attempts

$$\bigwedge_{a\in\mathrm{premises}}a\land\neg\mathrm{conclusion}.$$

A true conclusion or a conclusion already among the premises is discharged syntactically; otherwise only UNSAT establishes the query. SAT or UNKNOWN returns false to the caller, which means *not proved by this attempt*. Only successful SMT checks are cached. `last_result` stores the most recent SMT result for diagnostics. `queries` counts actual calls to `checkSatAssuming` made by this helper, not the number of logical rows, syntactic deductions or simplifier calls.

`free(term)` traverses a term DAG, collecting `Kind.CONSTANT` terms and caching the result; `substitute(term, replacements)` performs simultaneous term substitution. `simplify(term)` uses the unasserted proof solver and caches the normal form. No context-dependent equality may be cached as an unconditional rewrite.

## 4. Exhaustive transition and guard partitioning

### 4.1 Conjunct extraction

`conjuncts(F)` recursively flattens `Kind.AND` only. Disjunctions, implications and other formulas remain intact. Define $\operatorname{Conj}(F)$ as the resulting collection. The conjunction of this collection is equivalent to $F$.

### 4.2 Transition partition

`transition_partition(T)` selects one OR among the flattened top-level conjuncts:

$$T=C\land(B_1\lor\cdots\lor B_m).$$

$C$ contains every other conjunct. The implementation prefers a dispatcher in which each alternative contains an ITE whose condition is itself a branch conjunct; it otherwise scores candidate disjunctions by their number of children. If no candidate exists, the partition is a single case $T$ with no common conjuncts. Selection affects proof efficiency, not the equivalence

$$T\equiv\bigvee_{a=1}^m(C\land B_a).$$

`decompose_transition(solver,T)` returns the actual full case formulas $C\land B_a$. This is used by classical final-edge splitting; common constraints are not discarded.

### 4.3 Explicit assignment extraction

`prepare(case)` builds `(writes, guards, split)` for the branch. A Boolean ITE `ite(g, then, else)` may be replaced by its `then` body when $g$ is explicitly a conjunct of that same branch. It does not extract assignments from an arbitrary inactive ITE. From the selected body and common conjuncts, it recognises equalities $x'=f_x(X,U)$ (including reversed equality orientation), records one explicit right-hand side per state variable, and retains other terms as guards.

For sound substitution, each extracted assignment must follow from the corresponding case. Right-hand sides are intended as current-state/input expressions; the model should not rely on arbitrary cyclic or unresolved next-state dependencies. The structural routine requires explicit assignments for all state variables used by the checked formula; lack of them results in `Missing explicit assignments; fallback`. Do not fill missing updates with identity assignments unless the transition actually entails those frames.

When a branch has a local OR whose alternatives contain selectors used by the ITE updates, `prepare` identifies a candidate guard partition and selects one with maximal selector coverage and then branch count. These alternatives are exhaustive under that transition case. Without such a partition, all remaining guards are used as one guard. With a partition, proving an obligation using only a selected guard (omitting other constraints) is a stronger sufficient check.

## 5. Initiation, frames and assignment substitution

### 5.1 Initiation

`check(Q)` first rejects properties referring directly to registered primed variables. It identifies the current variables used by $Q$, extracts unconditional initial equalities $x=e_x$ with suitable right-hand sides independent of the property-used variables, and attempts

$$\models Q[e_x/x].$$

When every used variable has a valid initial assignment, this stronger check suffices because $I$ entails those equalities. If it does not succeed, the full initial condition is used:

$$I\land\neg Q\quad\text{must be UNSAT}.$$

Only after initiation succeeds does the optimiser report `[STRUCTURAL V4] Initiation proved`.

### 5.2 Row-wise preservation

The property is flattened into rows $Q=\bigwedge_r q_r$. For each transition case, the optimiser attempts a sufficient preservation proof of each row. When every relevant state variable has an identity assignment, $q_r'=q_r$ and the row is skipped. `free(row) ∩ state` determines the relevant state constants.

For nontrivial rows, under an exhaustive guard alternative $g$, the specialised assignment map is $F_g=\{x\mapsto f_x\}$. The core local obligation is

$$g\land q_r(X)\Rightarrow q_r[F_g].$$

The full case implies $g$ and the extracted assignments, and $Q$ implies $q_r$. Thus proving every such local obligation suffices for preservation of $Q$. This is stronger than using the entire invariant conjunction and full transition relation as premises; it may fail even when ordinary induction succeeds. In particular, V4's local proof routine uses the old row and selected guard, not every other row as a free assumption.

### 5.3 Guard specialisation

`literal_key`, `literal`, `literal_facts` and `normalized_selector` extract exact equality facts with Boolean, string or integer values. Common facts (for example fixed catalogue identifiers) may be substituted into selector equalities. `specialize(writes,guard)` resolves an ITE right-hand side when its condition or negation is a guard conjunct, or when normalised equality selectors identify equal or distinct literals of the same kind. Otherwise the ITE remains intact.

For example, if the guard establishes $request=t_i$, then the selector for $t_i$ may choose its update while selectors for other distinct identifiers choose their existing-state branch. This avoids repeatedly solving a large collection of conditional record updates. Specialisation must be justified by the original case and selected guard; an unresolved selector is never guessed.

## 6. Witness preservation

Many safety requirements have the form

$$q(X)=A(X)\Rightarrow\bigwedge_i\bigvee_j W_{ij}(X),$$

where each $W_{ij}$ is a conjunction describing an eligible witness. `preserve_witnesses(row,writes)` handles implication rows whose antecedent's state variables are unchanged. For every disjunctive witness in every consequent clause, it calls `witness_preserved`.

Let $\Delta_W$ be the set of state variables occurring in witness $W$ whose assigned expression is not syntactically identical to the current variable. If $\Delta_W$ is empty, the witness is preserved by frame reasoning. Otherwise the helper considers Boolean constant conjuncts $G$ of $W$ as candidate gates. It attempts the sufficient check

$$G\Rightarrow\bigwedge_{x\in\Delta_W}(f_x=x).$$

Since $W\Rightarrow G$, the check proves that all changed variables relevant to $W$ retain their values whenever that witness holds. Together with unchanged variables and fixed context, $W\Rightarrow W[F]$ follows. If every witness is preserved and the antecedent is unchanged, the implication row is preserved. Failure of this test merely leaves the row pending for ordinary local verification.

### Example: append-only approval slots

A live approval witness may contain $L_j$ (slot is live) and predicates over record $A_j$. In an append-only update, a live record is preserved. A sufficient obligation is

$$L_j\Rightarrow(L'_j=L_j\land A'_j=A_j).$$

This reusable fact can discharge many witnesses for different training runs and parties. The optimiser does not know what an approval is: it identifies Boolean gates and checks preservation equations with CVC5. Proof caching can avoid repeating the same preservation check across rows.

## 7. Datatype projection and local formula construction

Explicit assignments may substitute record constructors or updaters into selector terms, making a familiar expression syntactically large or different. `project_atom(term)` and `project_selectors(term)` recover compact, equivalent projections.

For a selector over an updater, candidate replacements are the same selector applied to the pre-update record and the assigned field value (when sorts match). For a selector over a constructor, sort-compatible constructor arguments are candidates. A candidate is accepted only if the unasserted solver simplifies its equality to true or proves the equality; a candidate simplified to false is skipped. If no candidate is accepted, the existing solver simplification may be used. The result is cached. This avoids treating a field as unchanged without justification and does not rely on hardcoded record field names.

Typical identities, when valid for the datatype operations, are

$$\operatorname{sel}_a(\operatorname{update}_b(r,v))=\operatorname{sel}_a(r)\quad(a\ne b),$$

$$\operatorname{sel}_b(\operatorname{update}_b(r,v))=v.$$

`project_selectors` traverses shared subterms, gathers replacement projections and applies them simultaneously. The purpose is to retain term sharing and restore identities already present in the guards, without normalising the entire large formula.

## 8. Structural reasoning and SMT fallback

### 8.1 Existing propositional rules (V4)

`known_true(term, known)` and `known_false(term, known)` operate over a set $K$ of established conjuncts, initially from the selected guard and old property row. They return true only when they establish the requested truth or falsity by a sufficient rule. Otherwise they return false, indicating no conclusion.

| Term shape | Sufficient truth rule | Sufficient falsity rule |
|---|---|---|
| Boolean constants / known terms | True or exact membership in $K$ | False or explicit negation in $K$ |
| AND | Every conjunct established true | Any conjunct established false |
| OR | Any disjunct established true (also section 9 after edit) | Every disjunct established false |
| Implication $A\Rightarrow B$ | $A$ false, or $B$ true under $K\cup\operatorname{Conj}(A)$ | No dedicated rule in V4 |
| NOT | Operand established false | Operand established true |
| Equality / distinct | Ground simplification to true | Ground simplification to false; conflicting known same-sort literals for equality |

These are sufficient propositional and literal checks, not a complete decision procedure. The known set must contain only facts valid in the current proof context.

### 8.2 Local proof sequence

`prove_local(guard,row,after)` attempts the following in order:

1. Construct $K=\operatorname{Conj}(guard)\cup\operatorname{Conj}(row)$.
2. Project selectors in the substituted antecedent and consequent (or the full substituted row). A proved-false antecedent or proved-true consequent suffices for an implication.
3. Simplify a small antecedent (equality, distinct or negation with at most two children) where appropriate; avoid rewriting the entire large requirement.
4. Apply `known_true` to the projected goal.
5. Form a dependency-reduced query using guard conjuncts whose current-state variables are a subset of the goal's relevant current-state variables. Attempt it only if some guard terms were removed:

$$q_r\land\bigwedge_{a\in G_{local}}a\land\neg goal.$$

6. If needed, attempt the full local query with the original substituted row:

$$q_r\land g\land\neg q_r[F_g].$$

A successful reduced query is sufficient: dropping premises strengthens the implication. A failed reduced query gives no negative conclusion. The full local query still proves a sufficient condition for the selected transition branch, not necessarily every possible inductive proof. If it cannot be discharged, the optimiser returns false and the generic driver falls back.

The logs distinguish `reduced SMT query`, `full local SMT query` and the result of an unproved obligation, including CVC5's UNKNOWN explanation. The query counter is not a count of the syntactic rule applications.

## 9. Structural disjunction subsumption (4 December extension)

### 9.1 Motivation

In Case 07, the start guard requires fresh approvals. The weaker joint approval property requires approvals from the same parties but does not require the current revision. For one run-party pair with $N$ approval slots, the predicates have the conceptual form

$$F=\bigvee_{j=1}^N(E_j\land R_j),\qquad J=\bigvee_{j=1}^NE_j,$$

where $E_j$ is eligibility and $R_j$ the revision-match predicate. Although $F\Rightarrow J$ is propositional, the original `known_true` only tested exact membership and individual OR disjuncts. It could not recognise that an established stronger disjunction entails a weaker disjunction. This led to large local SMT queries in `training.start`, including a timeout for the decomposed property before the new rule.

### 9.2 General sufficient rule

For arbitrary Boolean conjunctions, write

$$A=\bigvee_i\bigwedge_{a\in A_i}a,\qquad B=\bigvee_j\bigwedge_{b\in B_j}b.$$

If

$$\forall i\;\exists j:\quad B_j\subseteq A_i,$$

then $A\Rightarrow B$.

**Proof.** Whenever $A$ holds, at least one source row $A_i$ holds. Every conjunct in a target row $B_j\subseteq A_i$ then holds, hence that target row holds and therefore $B$ holds. This is purely propositional and does not rely on the theory of the atomic terms or any domain-specific meaning. Source coverage is universal; checking only one matching source row would be unsound. A failed subset check does not imply $A\not\Rightarrow B$.

### 9.3 Integration in `StructuralInduction`

Add the following method immediately before `known_true`. It uses the existing module-level `conjuncts` helper and CVC5 `Kind`:

```python
def disjunction_implies(self, source, target):
    """Sufficient implication by disjunct-wise conjunct subsumption."""
    if source == target:
        return True
    if source.getKind() != Kind.OR:
        return False
    if target.getKind() != Kind.OR:
        return False

    target_rows = [frozenset(conjuncts(row)) for row in target]

    for row in source:
        source_atoms = frozenset(conjuncts(row))
        if not any(target_atoms <= source_atoms
                   for target_atoms in target_rows):
            return False
    return True
```

Replace only the OR branch in `known_true` with:

```python
if kind == Kind.OR:
    for premise in known:
        if premise.getKind() == Kind.OR:
            if self.disjunction_implies(premise, term):
                return True
    return any(self.known_true(t, known) for t in term)
```

Here the premise $A$ is a known conjunct, so $K\Rightarrow A$ and $A\Rightarrow B$ establish $K\Rightarrow B$. Existing exact-membership and other propositional rules remain unchanged. The method is deliberately limited to explicit OR terms and exact syntactic subset matching; it does not distribute arbitrary formulas, normalise semantically equivalent atoms or infer a new assumption. Recursive AND flattening handles the eligibility conjunctions. If singleton disjunctions are normalised away, the existing rules or SMT fallback remain available; the new helper itself is not a complete subsumption checker.

The naïve row comparison is at most quadratic in the two disjunction widths (with set-subset tests per pair), but avoids potentially much more expensive theory-level search on large approval formulas. Indexing or memoisation could improve repeated comparisons; neither is part of the documented extension.

## 10. Caching, result interpretation and failure modes

| Cache | Key / value |
|---|---|
| `free_cache` | Term → free constant set. |
| `proof_cache` | Ordered premise tuple and conclusion → successful proof. |
| `simplify_cache` | Term → unasserted-solver normal form. |
| `projection_atom_cache` | Selector term → equivalent projection. |
| `projection_cache` | Formula → formula with normalised selectors. |

The enclosing `KInductive_BMC` also caches the result of the structural batch attempt (the conjunction of registered property fragments). A successful batch proves every fragment, explaining the subsequent `covered by the certified structural proof` messages in later logs. Here *certified* means established by the implemented proof routine, not a separately checked formal proof certificate.

| Diagnostic | Meaning / response |
|---|---|
| `Initiation not proved; fallback` | Initial condition check failed or was undecided. Use BMC for reachable violations. |
| `Missing explicit assignments; fallback` | Not all relevant successor assignments were extracted. Inspect transition encoding and branch extraction; do not assume frames. |
| `... reduced SMT query` | Attempt at a stronger dependency-local obligation. |
| `... full local SMT query` | Fallback to the complete local guard/row query. |
| `... unknown (TIMEOUT); fallback` | Structural query exceeded its per-query time limit. No safety conclusion from that failed attempt. |
| `Case i/m proved` | The structural proof of that transition case has succeeded. |
| `SAFE: initiation and 1-step preservation` | Every structural obligation was discharged. No classical fallback is required. |

Failure to prove is not an UNSAFE classification. Even a SAT local obligation can arise from dropped constraints or a stronger-than-necessary obligation. Only a reachable BMC violation is reported as UNSAFE by the generic driver.

## 11. Experimental evidence: Case 07

The large secure configuration contains 50 principals, 25 training runs, 75 immutable revisions, 150 approval slots and a logical capacity of 256 GPUs; two treaty parties yield 50 run-party obligations when decomposed.

| Property representation | Engine version | Solving time (s) | SMT queries | Outcome |
|---|---|---:|---:|---|
| Joint approval | Original V4 | 469.1422 | 376 | SAFE |
| Fresh joint approval | Original V4 | 8.9351 | 376 | SAFE |
| Fresh joint approval, decomposed | Original V4 | 12.1468 | 376 | SAFE |
| Joint approval, decomposed | V4 + subsumption | 10.9336 | 351 | SAFE* |
| Joint approval | V4 + subsumption | 9.1260 | 351 | SAFE |

*The 10.9336-second log begins partway through Case 1 and omits the property header; its identification as the decomposed joint approval run follows the immediately preceding test discussion. It records a successful structural batch proof followed by 49 cache-hit checks. The non-decomposed 9.1260-second log explicitly includes the command and property.*

For the monolithic joint property, the observed solving-time ratio is $469.1422/9.1260\approx51.4$ and the reduction is about 98.05%. The new monolithic run is about 16.5% shorter than the new decomposed run. This demonstrates that property decomposition alone was not sufficient to address the observed bottleneck; the stronger-to-weaker structural implication rule is a plausible explanation for the improved proof path. All five transition cases, including all 25 start guards, were proved without classical fallback in the latest run.

The new command explicitly uses `--no-lemmas`, `--depth 1`, structural and split flags and a 10000 ms per-query structural timeout. Historical measurements are from the archived regression output. These are individual observed solving times, not repeated controlled measurements of identical environments; the timings exclude specification construction. A controlled ablation should use the same model, flags, solver version, hardware and property layout with only the new rule toggled. No claim is made that the same speedup generalises to all models.

## 12. Function and method index

| Function / method | Responsibility |
|---|---|
| `conjuncts` | Flatten ANDs while preserving other terms. |
| `transition_partition`, `decompose_transition` | Exhaustive case construction with common constraints. |
| `StructuralInduction.__init__` | Configure helper solver, state mapping, caches and prepared cases. |
| `free`, `substitute`, `simplify` | Term analysis and transformations. |
| `prove` | Check and cache sufficient implication queries. |
| `project_atom`, `project_selectors` | Equivalent record-selector projection. |
| `known_false`, `known_true` | Sufficient contradiction / truth checks. |
| `disjunction_implies` (extension) | Disjunct-wise syntactic conjunct subsumption. |
| `prove_local` | Structural checks, reduced SMT and full local fallback. |
| `literal`, `literal_key`, `literal_facts` | Exact literal identity and known equality extraction. |
| `prepare` | Extract writes, guards and guard partition candidates. |
| `normalized_selector`, `specialize` | Resolve justified ITE update selections. |
| `witness_preserved`, `preserve_witnesses` | Preservation of witness-based invariant rows. |
| `check` | Prove initiation and every case's sufficient preservation obligations. |

## 13. Regression and soundness validation

The original generic patch includes `test_proof_optimizer.py`, with tests for witness preservation, rejection of an unsafe example, transition partition equivalence, final-edge split equivalence at k=2, and guard specialisation. If that test module is installed in the project root, run:

```bash
python -m unittest test_proof_optimizer -v
```

For the new rule, add focused tests before relying on it in other domains. The following cases exercise both directions and incomplete coverage:

| Source premise | Target | Structural result |
|---|---|---|
| $(a\land x)\lor(b\land y)$ | $a\lor b$ | True |
| $a\lor b$ | $(a\land x)\lor(b\land y)$ | False (not established) |
| $(a\land x)\lor(c\land y)$ | $a\lor b$ | False (uncovered source row) |
| $(x\land a)\lor(y\land b)$ | $b\lor a$ | True (order independent) |

For every positive structural implication test, independently check `source AND NOT target` with CVC5 and require UNSAT. Include nested ANDs, reordered terms and unrelated disjunctions in the known set. An end-to-end unsafe test should confirm that a missing approval cannot become SAFE through incorrect subsumption or caching. Re-run the Open Co-Audit regression suite after both property registration and optimiser changes:

```bash
bash tests/run_all.sh
```

If both decomposed joint and fresh joint properties are included alongside the original properties, there are six registered property layouts across twelve configurations, hence 72 expected checks. Verify that every intended configuration-property pair occurs exactly once and has a final status; a successful script exit alone does not establish coverage. Case 01 should violate both joint and fresh approval; Cases 02–04 and 08 should violate freshness but not joint approval; Cases 05–07 and 09–12 should establish both under the current model. These are regression expectations, not new measured results. The historical regression had 59 recorded checks out of 60; the original fresh check in Case 08 was missing. A complete new regression has not been supplied.

### Trust boundary

The propositional subsumption rule itself has a straightforward soundness argument. System-wide assurance still requires justified exhaustive partitions, valid explicit assignments and simultaneous substitution, sound selector specialisation, correct dependency analysis, valid term simplification and cache scoping. The structural algorithm is a sufficient proof procedure for the supported quantifier-free encoding shapes, not a complete prover for arbitrary relational transitions, nor a fully certified proof kernel. The source review is documentation rather than a mechanical verification of the optimiser. The engine verifies logical requirements of the encoded system, not its physical implementation or deployment integrity.
