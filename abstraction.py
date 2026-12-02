from cvc5 import Kind

def primed(solver, v):
    return solver.mkConst(v.getSort(), f"prime({v.getSymbol()})")

def unchanged(solver, prime_map, vars):
    """
    Preserve the supplied state variables.

    Frame(V, S, S′) ≜ ⋀_{v ∈ V} (v′ = v)

    The empty frame evaluates to True.
    """
    vars = list(vars)

    if not vars:
        return solver.mkTrue()

    if len(vars) == 1:
        var = vars[0]
        return solver.mkTerm(
            Kind.EQUAL,
            prime_map[var],
            var,
        )

    equalities = [
        solver.mkTerm(Kind.EQUAL, prime_map[var], var)
        for var in vars
    ]

    return solver.mkTerm(Kind.AND, *equalities)

class AbstractStateTransition:
    def __init__(self, variables, prime_map, init, trans, cex_variables):
        self.variables = variables
        self.prime_map = prime_map
        self.init = init
        self.transition = trans
        self.cex_variables = cex_variables
