"""take_nth must name its own argument when the step is invalid (#678).

`take_nth` returned `islice(seq, 0, None, n)` directly, so an invalid step
leaked itertools' wording ("Step for islice() must be a positive integer or
None") instead of naming the function and the argument, and `True` was
accepted as a step of 1 because bool is an int subclass.

Precedent: `partition_all` raises a clear LookupError for an invalid length
(#603) rather than letting a lower-level error through.
"""

import pytest

from toolz import take_nth


def test_a_valid_step_still_works():
    assert list(take_nth(2, [10, 20, 30, 40, 50])) == [10, 30, 50]
    assert list(take_nth(1, "abc")) == ["a", "b", "c"]


@pytest.mark.parametrize("n", [0, -1, -5])
def test_a_non_positive_step_names_take_nth(n):
    with pytest.raises(ValueError) as excinfo:
        take_nth(n, [1, 2, 3])
    message = str(excinfo.value)
    assert "take_nth" in message
    assert "islice" not in message


@pytest.mark.parametrize("n", [True, False])
def test_a_bool_is_not_a_step(n):
    # bool is an int subclass, but it is never a step.
    with pytest.raises(TypeError):
        take_nth(n, [1, 2, 3])


def test_a_non_integer_step_is_rejected():
    with pytest.raises(TypeError):
        take_nth(1.5, [1, 2, 3])
