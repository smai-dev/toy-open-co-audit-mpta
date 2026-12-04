"""Generic structural induction pre-pass for quantifier-free transition systems (V4).

A successful pass proves initiation and unrestricted 1-step preservation.
Unproved or unsupported shapes fall back to the ordinary k-induction driver.
No domain names, state-record types or action identifiers are hard-coded.
"""
from cvc5 import Solver, Kind
from utils import mk_and, mk_eq, mk_not


def conjuncts(term):
    if term.getKind() == Kind.AND:
        for child in term:
            yield from conjuncts(child)
    else:
        yield term


def transition_partition(transition):
    """Return common conjuncts and an exhaustive set of alternatives.

    Prefer a dispatcher whose branches contain a guarded ITE. Otherwise
    choose a top-level disjunction; absence of one gives a single case.
    Flatten AND only: never distribute or discard a disjunctive premise.
    """
    terms = list(conjuncts(transition))
    candidates = [i for i, t in enumerate(terms) if t.getKind() == Kind.OR]
    if not candidates:
        return [], [transition]

    def tagged(branch):
        parts = set(conjuncts(branch))
        return any(t.getKind() == Kind.ITE and t[0] in parts for t in parts)

    def score(i):
        t = terms[i]
        return (all(tagged(b) for b in t), t.getNumChildren())

    i = max(candidates, key=score)
    return terms[:i] + terms[i+1:], list(terms[i])


def decompose_transition(solver, transition):
    """T ≡ OR(C AND B_i); retain every common constraint."""
    common, cases = transition_partition(transition)
    return [mk_and(solver, [*common, case]) for case in cases]


class StructuralInduction:
    def __init__(self, solver, system, *, timeout_ms=10000):
        self.system = system
        self.s = Solver(solver.getTermManager())
        self.s.setLogic('ALL')
        self.s.setOption('incremental', 'true')
        self.s.setOption('theoryof-mode', 'term')
        self.s.setOption('tlimit-per', str(timeout_ms))
        self.state = set(system.variables)
        self.reverse = {p: v for v, p in system.prime_map.items()}
        self.primes = set(self.reverse)
        self.free_cache = {}
        self.proof_cache = {}
        self.simplify_cache = {}
        self.projection_cache = {}
        self.projection_atom_cache = {}
        self.progress = ""
        self.last_result = None
        self.queries = 0
        common, cases = transition_partition(system.transition)
        self.fixed = self.literal_facts(common)
        self.common = common
        self.cases = [self.prepare(case) for case in cases]

    def free(self, term):
        if term not in self.free_cache:
            seen, result, stack = set(), set(), [term]
            while stack:
                t = stack.pop()
                if t in seen:
                    continue
                seen.add(t)
                if t.getKind() == Kind.CONSTANT:
                    result.add(t)
                stack.extend(t)
            self.free_cache[term] = frozenset(result)
        return self.free_cache[term]

    @staticmethod
    def substitute(term, replacements):
        if not replacements:
            return term
        return term.substitute(list(replacements), list(replacements.values()))

    def prove(self, premises, conclusion):
        """Only UNSAT certifies a sufficient obligation; cache proved queries."""
        self.last_result = None
        if conclusion == self.s.mkTrue() or conclusion in premises:
            return True
        key = (tuple(premises), conclusion)
        if key in self.proof_cache:
            return self.proof_cache[key]
        query = mk_and(self.s, [*premises, mk_not(self.s, conclusion)])
        self.queries += 1
        result = self.s.checkSatAssuming(query)
        self.last_result = result
        ok = result.isUnsat()
        if ok:
            self.proof_cache[key] = True
        return ok

    def simplify(self, term):
        """Normalize a term using the unasserted proof solver."""
        if term not in self.simplify_cache:
            self.simplify_cache[term] = self.s.simplify(term)
        return self.simplify_cache[term]

    def project_atom(self, term):
        """Find an exact, solver-certified projection of a record update.

        Prefer the original selector term or the assigned field value over
        a general simplifier's potentially different normal form. No datatype
        axioms are assumed: every nontrivial replacement is proved equal.
        """
        if term in self.projection_atom_cache:
            return self.projection_atom_cache[term]
        result = term
        if term.getKind() == Kind.APPLY_SELECTOR and term.getNumChildren() == 2:
            record = term[1]
            candidates = []
            if record.getKind() == Kind.APPLY_UPDATER and record.getNumChildren() == 3:
                # Most selectors refer to an unchanged field.
                candidates.append(self.s.mkTerm(Kind.APPLY_SELECTOR, term[0], record[1]))
                value = record[2]
                if value.getSort() == term.getSort():
                    candidates.append(value)
            elif record.getKind() == Kind.APPLY_CONSTRUCTOR:
                candidates.extend(v for v in list(record)[1:] if v.getSort() == term.getSort())
            # A small projection equation is much cheaper than rewriting the
            # entire property. Use simplification as a fast equality check,
            # then a certified SMT check if necessary. A failed candidate is
            # never used as a rewrite.
            for candidate in candidates:
                equality = mk_eq(self.s, term, candidate)
                normalized = self.simplify(equality)
                if normalized == self.s.mkFalse():
                    continue
                if normalized == self.s.mkTrue() or self.prove([], equality):
                    result = self.project_atom(candidate)
                    break
            if result == term and candidates:
                result = self.simplify(term)
        self.projection_atom_cache[term] = result
        return result

    def project_selectors(self, term):
        """Normalize individual record projections, retaining shared terms."""
        if term in self.projection_cache:
            return self.projection_cache[term]
        replacements = {}
        seen, stack = set(), [term]
        while stack:
            t = stack.pop()
            if t in seen:
                continue
            seen.add(t)
            if t.getKind() == Kind.APPLY_SELECTOR and t.getNumChildren() == 2:
                projected = self.project_atom(t)
                if projected != t:
                    replacements[t] = projected
                    continue
            stack.extend(t)
        result = self.substitute(term, replacements)
        self.projection_cache[term] = result
        return result

    def known_false(self, term, known):
        """Sufficient contradiction checks using only established premises."""
        if term == self.s.mkFalse() or mk_not(self.s, term) in known:
            return True
        kind = term.getKind()
        if kind == Kind.AND:
            return any(self.known_false(t, known) for t in term)
        if kind == Kind.OR:
            return all(self.known_false(t, known) for t in term)
        if kind == Kind.NOT:
            return self.known_true(term[0], known)
        if kind == Kind.EQUAL and term.getNumChildren() == 2:
            a, b = term[0], term[1]
            if self.literal(a):
                a, b = b, a
            if self.literal(b):
                fixed = self.literal_facts(known)
                if a in fixed:
                    x, y = self.literal_key(fixed[a]), self.literal_key(b)
                    if x is not None and y is not None and x[0] == y[0] and x != y:
                        return True
        if kind in (Kind.EQUAL, Kind.DISTINCT) and not self.free(term):
            return self.simplify(term) == self.s.mkFalse()
        return False
    def disjunction_implies(self, source, target):
        """
        Sufficient structural implication between disjunctions
        of conjunctions.

        Let:

            A ≜ ⋁ᵢ (⋀ₖ Aᵢₖ)
            B ≜ ⋁ⱼ (⋀ₗ Bⱼₗ)

        If:

            ∀i ∃j : Conjuncts(Bⱼ) ⊆ Conjuncts(Aᵢ)

        Then:

            A ⇒ B

        Failure to establish subsumption does not imply
        that the implication is false.
        """

        if source == target:
            return True

        if source.getKind() != Kind.OR:
            return False

        if target.getKind() != Kind.OR:
            return False

        target_rows = [
            frozenset(conjuncts(row))
            for row in target
        ]

        for row in source:

            source_atoms = frozenset(conjuncts(row))

            if not any(
                target_atoms <= source_atoms
                for target_atoms in target_rows
            ):
                return False

        return True
    
    def known_true(self, term, known):
        """Sufficient propositional checks over established conjuncts."""
        if term in known or term == self.s.mkTrue():
            return True
        kind = term.getKind()
        if kind == Kind.AND:
            return all(self.known_true(t, known) for t in term)
        if kind == Kind.OR:

            # Structural disjunction subsumption:
            #
            # A ∈ Known ∧ (A ⇒ term)
            # establishes Known ⇒ term.

            for premise in known:
                if premise.getKind() == Kind.OR:
                    if self.disjunction_implies(premise, term):
                        return True

            return any(
                self.known_true(t, known)
                for t in term
            )
        if kind == Kind.IMPLIES:
            return (self.known_false(term[0], known) or
                    self.known_true(term[1], known | set(conjuncts(term[0]))))
        if kind == Kind.NOT:
            return self.known_false(term[0], known)
        if kind in (Kind.EQUAL, Kind.DISTINCT) and not self.free(term):
            return self.simplify(term) == self.s.mkTrue()
        return False



    def prove_local(self, guard, row, after):
        """Discharge frame-reduced obligations without full-formula rewriting.

        First normalize record projections introduced by assignment
        substitution. If the consequent is already a guard conjunct, or
        the new antecedent simplifies to false, the implication is proved.
        Otherwise try a dependency-reduced query and the original local
        query. Failure of either sufficient proof is not a violation.
        """
        self.last_result = None
        parts = list(conjuncts(guard))
        known = set(parts) | set(conjuncts(row))
        if after.getKind() == Kind.IMPLIES:
            antecedent = self.project_selectors(after[0])
            if self.known_false(antecedent, known):
                return True
            consequent = self.project_selectors(after[1])
            if self.known_true(consequent, known):
                return True
            goal = self.s.mkTerm(Kind.IMPLIES, antecedent, consequent)
        else:
            goal = self.project_selectors(after)
        if goal.getKind() == Kind.IMPLIES:
            # Only simplify the antecedent if it is small. This is often
            # a single status test; do not rewrite a large antecedent.
            antecedent = goal[0]
            if antecedent.getKind() in (Kind.EQUAL, Kind.DISTINCT, Kind.NOT) and antecedent.getNumChildren() <= 2:
                a = self.simplify(antecedent)
                if a == self.s.mkFalse():
                    return True
                if a == self.s.mkTrue():
                    goal = goal[1]
        if self.known_true(goal, known):
            return True
        relevant = self.free(goal) & self.state
        local = [t for t in parts if (self.free(t) & self.state) <= relevant]
        if len(local) < len(parts):
            print(f'[STRUCTURAL] {self.progress}: reduced SMT query', flush=True)
            if self.prove([row, *local], goal):
                return True
        print(f'[STRUCTURAL] {self.progress}: full local SMT query', flush=True)
        return self.prove([guard, row], after)

    @staticmethod
    def literal(term):
        # Distinct string, integer and Boolean values are provably unequal.
        return StructuralInduction.literal_key(term) is not None

    @staticmethod
    def literal_key(term):
        if term.isStringValue():
            return ("string", term.getStringValue())
        if term.isBooleanValue():
            return ("boolean", term.getBooleanValue())
        if term.isIntegerValue() and term.getSort().isInteger():
            return ("integer", term.getIntegerValue())
        return None

    def literal_facts(self, terms):
        """Extract exact term = literal facts from unconditional conjuncts."""
        out = {}
        for t in terms:
            if t.getKind() != Kind.EQUAL or t.getNumChildren() != 2:
                continue
            a, b = t[0], t[1]
            if self.literal(a):
                a, b = b, a
            if self.literal(b) and not self.literal(a):
                out[a] = b
        return out

    def prepare(self, case):
        """Extract assignments entailed by a branch, never from an inactive ITE."""
        parts = list(conjuncts(case))
        known = set(parts)
        body = []
        for t in parts:
            if t.getKind() == Kind.ITE and t[0] in known:
                body.extend(conjuncts(t[1]))
            else:
                body.append(t)
        writes, guards = {}, []
        for t in [*body, *self.common]:
            if t.getKind() == Kind.EQUAL and t.getNumChildren() == 2:
                a, b = t[0], t[1]
                if b in self.reverse and a not in self.reverse:
                    a, b = b, a
                if a in self.reverse:
                    v = self.reverse[a]
                    if v not in writes:
                        writes[v] = b
                        continue
            guards.append(t)
        # Pick an exhaustive guard partition whose alternatives select ITEs.
        selectors = {rhs[0] for rhs in writes.values()
                     if rhs.getKind() == Kind.ITE}
        candidates = []
        # Restrict to branch-local guards: domain ORs are not action choices.
        for t in body:
            if t.getKind() == Kind.OR:
                alternatives = list(t)
                matches = [set(conjuncts(g)) & selectors for g in alternatives]
                if all(matches):
                    covered = set().union(*matches)
                    candidates.append((len(covered), t.getNumChildren(), t))
        split = max(candidates, key=lambda x: x[:2])[2] if candidates else None
        return writes, guards, split

    def normalized_selector(self, t):
        if t.getKind() != Kind.EQUAL or t.getNumChildren() != 2:
            return None
        a, b = [self.substitute(x, self.fixed) for x in t]
        if self.literal(a) and not self.literal(b):
            a, b = b, a
        if self.literal(b) and not self.literal(a):
            return a, b
        return None

    def specialize(self, writes, guard):
        """Use guard conjuncts and common literal facts to resolve ITE selectors."""
        facts = set(conjuncts(guard))
        chosen = {}
        for f in facts:
            pair = self.normalized_selector(f)
            if pair is not None:
                chosen[pair[0]] = pair[1]
        result = {}
        for v, rhs in writes.items():
            if rhs.getKind() == Kind.ITE:
                cond = rhs[0]
                if cond in facts:
                    rhs = rhs[1]
                elif mk_not(self.s, cond) in facts:
                    rhs = rhs[2]
                else:
                    pair = self.normalized_selector(cond)
                    if pair is not None and pair[0] in chosen:
                        value = chosen[pair[0]]
                        a = self.literal_key(value)
                        b = self.literal_key(pair[1])
                        if a is not None and b is not None and a[0] == b[0]:
                            rhs = rhs[1] if a == b else rhs[2]
            result[v] = rhs
        return result

    def witness_preserved(self, witness, writes):
        """A conjunct gate G can certify preservation of all changed free vars.

        W => G and G => (v' = v) for all changed v in FV(W) imply W => W'.
        Cache each (G, v, rhs) result across all property rows and parties.
        """
        changed = sorted((v for v in self.free(witness) & self.state if writes[v] != v),
                         key=lambda v: v.getId())
        if not changed:
            return True
        gates = [g for g in conjuncts(witness)
                 if g.getKind() == Kind.CONSTANT and g.getSort().isBoolean()]
        for gate in gates:
            if self.prove([gate], mk_and(self.s, [
                    mk_eq(self.s, writes[v], v) for v in changed])):
                return True
        return False

    def preserve_witnesses(self, row, writes):
        if row.getKind() != Kind.IMPLIES:
            return False
        antecedent, consequent = row[0], row[1]
        if any(writes[v] != v for v in self.free(antecedent) & self.state):
            return False
        # A => AND_i OR_j W_ij. Singleton ORs are permitted.
        for clause in conjuncts(consequent):
            witnesses = list(clause) if clause.getKind() == Kind.OR else [clause]
            if not all(self.witness_preserved(w, writes) for w in witnesses):
                return False
        return True

    def check(self, prop):
        """Prove Init => P and P => WP(T,P); return True only on proof."""
        start = self.queries
        if self.free(prop) & self.primes:
            return False
        rows = list(conjuncts(prop))
        used = self.free(prop) & self.state
        # Init entails every extracted equality. Checking only these
        # equalities is a stronger, sound initiation check.
        initial = {}
        for t in conjuncts(self.system.init):
            if t.getKind() == Kind.EQUAL and t.getNumChildren() == 2:
                a, b = t[0], t[1]
                if b in used and a not in used:
                    a, b = b, a
                if a in used and not (self.free(b) & used):
                    initial.setdefault(a, b)
        if used <= initial.keys():
            base_ok = self.prove([], self.substitute(prop, initial))
        else:
            base_ok = False
        if not base_ok and not self.prove([self.system.init], prop):
            print('[STRUCTURAL] Initiation not proved; fallback', flush=True)
            return False
        print('[STRUCTURAL V4] Initiation proved', flush=True)
        for i, (writes, guards, split) in enumerate(self.cases, 1):
            print(f'[STRUCTURAL] Checking case {i}/{len(self.cases)}', flush=True)
            if not used <= writes.keys():
                print('[STRUCTURAL] Missing explicit assignments; fallback', flush=True)
                return False
            pending = []
            for row in rows:
                relevant = self.free(row) & self.state
                if all(writes[v] == v for v in relevant):
                    continue
                if not self.preserve_witnesses(row, writes):
                    pending.append((row, relevant))
            if pending:
                # Guard partition covers the branch. Without a partition,
                # use the full remaining guard. Dropped constraints only
                # strengthen the sufficient proof obligations.
                alternatives = list(split) if split is not None else [mk_and(self.s, guards)]
                for j, guard in enumerate(alternatives, 1):
                    print(f'[STRUCTURAL] Case {i}, guard {j}/{len(alternatives)}', flush=True)
                    updates = self.specialize(writes, guard)
                    for h, (row, relevant) in enumerate(pending, 1):
                        changes = {v: updates[v] for v in relevant if updates[v] != v}
                        if not changes:
                            continue
                        self.progress = f"Case {i}, guard {j}/{len(alternatives)}, row {h}/{len(pending)}"
                        after = self.substitute(row, changes)
                        if not self.prove_local(guard, row, after):
                            result = self.last_result
                            detail = str(result) if result is not None else "unproved"
                            if result is not None and result.isUnknown():
                                detail += f" ({result.getUnknownExplanation()})"
                            print(f'[STRUCTURAL] Case {i}, guard {j}/{len(alternatives)}, '
                                  f'row {h}/{len(pending)}: {detail}; fallback', flush=True)
                            return False
            print(f'[STRUCTURAL] Case {i}/{len(self.cases)} proved', flush=True)
        print(f'[STRUCTURAL] SAFE: initiation and 1-step preservation; '
              f'{self.queries - start} SMT queries', flush=True)
        return True
