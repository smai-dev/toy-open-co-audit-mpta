from cvc5 import Kind

# Colors
GREEN_BOLD = "\033[1;92m"
RED_BOLD = "\033[1;91m"
YELLOW_BOLD = "\033[1;33m"
RESET = "\033[0m"
BOLD = "\033[1m"

# ------------------------------------------------------------
# Helpers for boolean terms
# ------------------------------------------------------------
def mk_eq(solver, a, b):
    return solver.mkTerm(Kind.EQUAL, a, b)

def mk_and(solver, terms):
    if not terms:
        return solver.mkTrue()
    if len(terms) == 1:
        return terms[0]
    return solver.mkTerm(Kind.AND, *terms)

def mk_or(solver, terms):
    if not terms:
        return solver.mkFalse()
    if len(terms) == 1:
        return terms[0]
    return solver.mkTerm(Kind.OR, *terms)

def mk_implies(solver, a, b):
    return solver.mkTerm(Kind.IMPLIES, a, b)

def mk_not(solver, term):    
    return solver.mkTerm(Kind.NOT, term)

def mk_ite(solver, cond, then_term, else_term):
    # Optional simplifications
    if cond == solver.mkTrue():
        return then_term
    if cond == solver.mkFalse():
        return else_term
    if then_term == else_term:
        return then_term

    return solver.mkTerm(Kind.ITE, cond, then_term, else_term)

# ------------------------------------------------------------
# Helpers for arithmetic 
# ------------------------------------------------------------

def mk_plus(solver, a, b):
    return solver.mkTerm(Kind.ADD, a, b)

def mk_minus(solver, a, b):
    return solver.mkTerm(Kind.SUB, a, b)

def mk_ge(solver, a, b):
    return solver.mkTerm(Kind.GEQ, a, b)

def mk_gt(solver, a, b):
    return solver.mkTerm(Kind.GT, a, b)

def mk_le(solver, a, b):
    return solver.mkTerm(Kind.LEQ, a, b)

def mk_lt(solver, a, b):
    return solver.mkTerm(Kind.LT, a, b)

# ------------------------------------------------------------
# Helpers for Set Theory (Sort: SetSort) 
# ------------------------------------------------------------

def mk_empty_set(solver, element_sort):
    return solver.mkEmptySet(solver.mkSetSort(element_sort))

def mk_singleton(solver, element):
    return solver.mkTerm(Kind.SET_SINGLETON, element)

def mk_set_member(solver, element, symbolic_set):
    return solver.mkTerm(Kind.SET_MEMBER, element, symbolic_set)

def mk_set_insert(solver, symbolic_set, element):
    return solver.mkTerm(Kind.SET_INSERT, element, symbolic_set)

def mk_set_union(solver, set_a, set_b):
    return solver.mkTerm(Kind.SET_UNION, set_a, set_b)

def mk_set_intersect(solver, set_a, set_b):
    return solver.mkTerm(Kind.SET_INTER, set_a, set_b)

def mk_set_minus(solver, set_a, set_b):
    return solver.mkTerm(Kind.SET_MINUS, set_a, set_b)

def mk_subset(solver, set_a, set_b):
    return solver.mkTerm(Kind.SET_SUBSET, set_a, set_b)

def mk_set_card(solver, symbolic_set):
    return solver.mkTerm(Kind.SET_CARD, symbolic_set)

def mk_set_choose(solver, symbolic_set):
    return solver.mkTerm(Kind.SET_CHOOSE, symbolic_set)

def mk_set(solver, elems, elem_fn, elem_sort):
    """
    Constructs a symbolic set, optimized for empty and singleton cases 
    to match the logic pattern of mk_seq.
    """
    # Base Case: Empty Set
    if not elems:
        return solver.mkEmptySet(solver.mkSetSort(elem_sort))
    
    # Case: Singleton Set (Optimized shortcut)
    if len(elems) == 1:
        return solver.mkTerm(Kind.SET_SINGLETON, elem_fn(solver, elems[0]))
    
    # Case: Multiple elements
    s = solver.mkEmptySet(solver.mkSetSort(elem_sort))
    for e in elems:
        term = elem_fn(solver, e)
        s = solver.mkTerm(Kind.SET_INSERT, term, s)
        
    return s

# ------------------------------------------------------------
# Helpers for Sequence Theory (Sort: SequenceSort)
# ------------------------------------------------------------

def mk_empty_seq(solver, element_sort):
    return solver.mkEmptySequence(element_sort)

def mk_seq_unit(solver, element):
    return solver.mkTerm(Kind.SEQ_UNIT, element)

def mk_seq_concat(solver, seq_list):
    if not seq_list:
        return None 
    if len(seq_list) == 1:
        return seq_list[0]
    return solver.mkTerm(Kind.SEQ_CONCAT, *seq_list)

def mk_seq_contains(solver, symbolic_seq, element_seq):
    return solver.mkTerm(Kind.SEQ_CONTAINS, symbolic_seq, element_seq)

def mk_seq_at(solver, symbolic_seq, index):
    return solver.mkTerm(Kind.SEQ_AT, symbolic_seq, index)

def mk_seq_nth(solver, symbolic_seq, index):
    return solver.mkTerm(Kind.SEQ_NTH, symbolic_seq, index)

def mk_seq_length(solver, symbolic_seq):
    return solver.mkTerm(Kind.SEQ_LENGTH, symbolic_seq)

def mk_seq_extract(solver, symbolic_seq, start_index, length):
    return solver.mkTerm(Kind.SEQ_EXTRACT, symbolic_seq, start_index, length)

def mk_seq_replace(solver, s, target, replacement):
    return solver.mkTerm(Kind.SEQ_REPLACE, s, target, replacement)

def mk_seq_replace_all(solver, s, target, replacement):
    return solver.mkTerm(Kind.SEQ_REPLACE_ALL, s, target, replacement)

def mk_seq(solver, elems, elem_fn, elem_sort):
    if not elems:
        return solver.mkEmptySequence(elem_sort)
    units = [solver.mkTerm(Kind.SEQ_UNIT, elem_fn(solver, e)) for e in elems]
    if len(units) == 1:
        return units[0]
    return solver.mkTerm(Kind.SEQ_CONCAT, *units)

# ------------------------------------------------------------
# Helpers for String Theory and String-Based Sorts
# ------------------------------------------------------------

def mk_string_length(solver, string_term):
    return solver.mkTerm(Kind.STRING_LENGTH, string_term)

def mk_string_set(solver, strings):
    string_sort = solver.getStringSort()
    
    if not strings:
        return solver.mkEmptySet(solver.mkSetSort(string_sort))

    if len(strings) == 1:
        return solver.mkTerm(Kind.SET_SINGLETON, solver.mkString(strings[0]))

    s = solver.mkTerm(Kind.SET_SINGLETON, solver.mkString(strings[0]))
    
    for string_val in strings[1:]:
        string_term = solver.mkString(string_val)
        s = solver.mkTerm(Kind.SET_INSERT, string_term, s)

    return s


def mk_string_seq(solver, strings):
    StringSort = solver.getStringSort()

    if not strings:
        return solver.mkEmptySequence(StringSort)

    units = [
        solver.mkTerm(
            Kind.SEQ_UNIT,
            solver.mkString(s)
        )
        for s in strings
    ]

    if len(units) == 1:
        return units[0]

    seq = units[0]
    for u in units[1:]:
        seq = solver.mkTerm(Kind.SEQ_CONCAT, seq, u)

    return seq