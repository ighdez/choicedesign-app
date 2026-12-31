"""Optimises a model with one call to the package, as in a script on the user's computer."""

import contextlib
import io

from choicedesign.design import EffDesign


def run(model, callback=None):
    """Return the design, the final value of the criterion and the number of iterations."""
    design = EffDesign(X=model.X, ncs=model.situations)
    with contextlib.redirect_stdout(io.StringIO()):  # the package prints a progress bar
        initial = design.gen_initdesign(cond=model.conditions or None, seed=model.options['seed'])
        optimal, _, final, n_iter, _ = design.optimise(initial, model.V, callback=callback, **model.options)
    return optimal, float(final), int(n_iter)
