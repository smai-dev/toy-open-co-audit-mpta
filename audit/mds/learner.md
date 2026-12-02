# Toy Open Co-Audit — Houdini-style Lemma Learning

## 1. Overview

The `learner.py` module implements a generic Houdini-style algorithm for filtering inductive invariant candidates. It operates independently of domain-specific entities, properties and actions, using the `AbstractStateTransition` interface and CVC5 terms.

The algorithm identifies a jointly inductive subset of candidate lemmas to strengthen security properties during verification.

## 2. Interface

```python
infer_inductive_lemmas(
    solver, system, proposed, exclude=(),
    extra_candidates=None, timeout_ms=5000,
)
```

The function returns a Boolean strengthening term and a diagnostic report containing `accepted`, `removed` and `status`.

The learner constructs a separate checker using the original solver's term manager. The candidate pool consists of:

- Flattened proposed conjuncts.
- Named extra candidates.
- Eligible initial-state equalities.

Duplicate terms and literal $\top$ are removed.

## 3. Houdini algorithm

For a finite candidate set $C$, define the strengthening invariant:

$$
I_C(S) \triangleq \bigwedge_{c\in C} c(S).
$$

### Initiation

Check the satisfiability of:

$$
Init(S)\land\neg I_C(S).
$$

- **UNSAT:** Every remaining candidate holds initially; proceed to consecution.
- **SAT:** Remove candidates falsified by the initial-state model and repeat.
- **UNKNOWN:** Return $\top$, without optional strengthening.

For a satisfying model $\mathcal{M}$, candidate elimination is defined as:

$$
C \leftarrow \{c\in C\mid \mathcal{M}\models c(S)\}.
$$

### Joint consecution

Construct $I_C(S')$ by simultaneous substitution using the transition system's prime map.

Check:

$$
I_C(S)\land Trans(S,S')\land\neg I_C(S').
$$

- **UNSAT:** Initiation and joint preservation are established; return $I_C$.
- **SAT:** Remove candidates falsified in the successor state and repeat.
- **UNKNOWN:** Return $\top$.

For a satisfying transition model $\mathcal{M}$:

$$
C \leftarrow \{c\in C\mid \mathcal{M}\models c(S')\}.
$$

If no falsified candidate can be identified, the learner conservatively returns $\top$. An empty candidate set also yields:

$$
I_{\varnothing}(S)=\top.
$$

### Inductive guarantee

Upon successful termination, the retained conjunction satisfies:

$$
Init(S)\Rightarrow I_C(S),
$$

and

$$
I_C(S)\land Trans(S,S')\Rightarrow I_C(S').
$$

The conjunction may be jointly inductive even when individual candidates are not inductive independently.

Houdini filters a supplied candidate pool. It does not synthesize arbitrary predicates or guarantee that the retained lemmas suffice to prove the selected security property.

The timeout applies to each SMT query rather than the complete learning phase. All candidate formulas and transition constraints remain quantifier-free.

## 4. Integration

The `specifier.py` module supports manual and automatically learned inductive strengthening.

Manual mode constructs candidates through `build_lemmas`. Learning mode obtains named candidates through `lemma_candidates` and invokes:

```python
lemmas, lemma_report = infer_inductive_lemmas(
    solver, transition_system,
    proposed=solver.mkTrue(),
    extra_candidates=candidates,
    exclude=(actor, request),
    timeout_ms=learn_timeout_ms,
)
```

Initial-state equalities involving `actor` and `request` are excluded because these variables change during normal execution. Their explicit consistency lemmas remain eligible.

Other initial-state equalities are automatically considered as candidates.

The diagnostic report is attached to:

```python
transition_system.lemma_report
```

The specification factory returns:

```python
(transition_system, lemmas, properties)
```

For a selected security property $P$, the strengthened verification obligation is:

$$
P^{+}(S)\triangleq P(S)\land I_C(S).
$$

The selected security property must still be verified independently of lemma certification.

Manual candidates are not assumed to be inductive. In learning mode, successful initiation and consecution checks establish the inductiveness of the retained conjunction.

An inconclusive learning query does not establish or refute the selected security property.

## 5. Running

Enable automatic lemma learning through:

```bash
python -m audit.verifier \
    audit/configurations/11_diag_approval_slots24.json \
    --property fresh_joint_approval_on_start \
    --depth 1 \
    --learn-lemmas \
    --learn-timeout-ms 5000
```

The three strengthening strategies are:

| Strategy | CLI option |
|---|---|
| No strengthening | `--no-lemmas` |
| Manual candidates | Default |
| Houdini-filtered candidates | `--learn-lemmas` |

## 6. Experimental evaluation

The evaluation compares the three strengthening strategies under identical configurations, properties, verification depths and resource budgets.

Relevant metrics include:

- Number of proposed, accepted and removed candidates.
- Number of learning iterations.
- Learning time.
- Verification time.
- Total execution time.
- Induction depth.
- Verification outcome.

Let $T_L$ denote the learning time and $T_V$ the subsequent verification time. The combined learning and verification time is:

$$
T_{LV}=T_L+T_V.
$$

This distinction is necessary because reducing verification time does not necessarily reduce overall execution time once learning overhead is considered.

A controlled comparison of strengthening strategies remains a separate experimental objective from the structural induction regression suite.
