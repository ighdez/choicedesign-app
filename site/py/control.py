"""Fixed example design, used to check that the browser gives the same results as the package.

It knows nothing about the browser: the tests run this same file locally.
"""

import contextlib
import io

from choicedesign.design import EffDesign
from choicedesign.expressions import Attribute, Parameter
from choicedesign.parsing import parse_utility

LEVELS = {'A': [1, 2, 3], 'B': [1, 2, 3], 'C': [0, 3, 5], 'D': [0, 1, 2]}
PRIORS = {'bA2': -0.1, 'bA3': -0.4, 'bB2': -0.02, 'bB3': -0.01, 'bC': 0.1, 'bD': 0.15}
UTILITY = ('bA2*(alt{j}_A==2) + bA3*(alt{j}_A==3) + bB2*(alt{j}_B==2) + bB3*(alt{j}_B==3)'
           ' + bC*alt{j}_C + bD*alt{j}_D')
CONDITIONS = ['if alt1_A > 2 then alt1_C > 0', 'if alt2_A > 2 then alt2_C > 0']


def run(algorithm, iterations, seed, callback=None):
    """Optimise the example with one call to ``EffDesign.optimise``.

    Returns the design, the final D-error and the number of iterations.
    """
    X = [Attribute(f'alt{j}_{name}', levels) for j in (1, 2) for name, levels in LEVELS.items()]
    params = [Parameter(name, prior) for name, prior in PRIORS.items()]
    V = {j: parse_utility(UTILITY.format(j=j), X, params) for j in (1, 2)}

    design = EffDesign(X=X, ncs=18)
    init = design.gen_initdesign(cond=CONDITIONS, seed=seed)
    with contextlib.redirect_stdout(io.StringIO()):  # the package prints a progress bar
        optimal, _, final, n_iter, _ = design.optimise(
            init, V, algorithm=algorithm, iter_lim=iterations, seed=seed, callback=callback)
    return optimal, float(final), int(n_iter)
