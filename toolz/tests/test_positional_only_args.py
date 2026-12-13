import inspect
import itertools
import operator
import sqlite3
import types

import pytest

from toolz.curried import operator as curried_operator
from toolz.functoolz import (
    PYPY,
    curry,
    has_keywords,
    is_arity,
    is_partial_args,
    is_valid_args,
    memoize,
)
from toolz.utils import no_default, raises


def test_has_keywords_positional_only_defaults():
    def pos_only_req(x, /):
        return x

    def pos_only_opt(x=1, /):
        return x

    def pos_only_mixed(x, y=1, /):
        return x + y

    def pos_only_and_kw_opt(x, y=1, /, z=2):
        return x + y + z

    def pos_only_and_kwonly(x, y=1, /, *, z):
        return x + y + z

    def pos_only_and_varkw(x, y=1, /, **kwargs):
        return x, y, kwargs

    assert has_keywords(pos_only_req) is False
    assert has_keywords(pos_only_opt) is False
    assert has_keywords(pos_only_mixed) is False
    assert has_keywords(pos_only_and_kw_opt) is True
    assert has_keywords(pos_only_and_kwonly) is True
    assert has_keywords(pos_only_and_varkw) is True

    # Builtins whose only optional parameters are positional-only
    for builtin in (
        format,
        list,
        tuple,
        set,
        frozenset,
        input,
        itertools.tee,
        operator.length_hint,
    ):
        assert has_keywords(builtin) is False


def test_is_arity_with_positional_only_parameters():
    def pos_only_1(x, /):
        return x

    def pos_only_2(x, y, /):
        return x + y

    def pos_only_opt(x=1, /):
        return x

    def pos_only_mixed(x, y=1, /):
        return x + y

    assert is_arity(1, pos_only_1) is True
    assert is_arity(2, pos_only_1) is False
    assert is_arity(2, pos_only_2) is True
    assert is_arity(0, pos_only_opt) is False
    assert is_arity(1, pos_only_opt) is False
    assert is_arity(1, pos_only_mixed) is False
    assert is_arity(2, pos_only_mixed) is False
    expected_mixed_arity = None if PYPY else False
    assert is_arity(0, list) is expected_mixed_arity
    assert is_arity(1, format) is expected_mixed_arity

    # memoize must not collapse (1,) and (1, 2) onto the same cache entry,
    # and must still reject invalid keyword arguments after a cache hit.
    calls = []

    @memoize
    def add_pos_only(x, y=10, /):
        calls.append((x, y))
        return x + y

    assert add_pos_only(1) == 11
    assert add_pos_only(1, 2) == 3
    assert add_pos_only(1) == 11
    assert calls == [(1, 10), (1, 2)]
    assert raises(TypeError, lambda: add_pos_only(1, y=2))
    assert raises(TypeError, lambda: add_pos_only(1, z=3))

    # Even if positional args match a tuple/frozenset shape, kwargs must not
    # collide with cached positional entries.
    @memoize
    def pair_pos_only(x, y=10, /):
        return (x, y)

    assert pair_pos_only((1,), frozenset({('y', 2)})) == (
        (1,), frozenset({('y', 2)})
    )
    assert raises(TypeError, lambda: pair_pos_only(1, y=2))

    # Custom key function must still receive (args, kwargs) unchanged.
    seen = []

    @memoize(key=lambda args, kwargs: (seen.append((args, kwargs)) or args[0]))
    def custom_keyed(x, y=1, /):
        return x + y

    assert custom_keyed(5) == 6
    assert seen == [((5,), {})]


def test_is_valid_and_partial_args_positional_only_without_varkw():
    def f_req(x, y, /):
        return x + y

    def f_opt(x=1, y=2, /):
        return x + y

    def f_mixed(x, y=2, /, z=3):
        return x + y + z

    # Passing any positional-only parameter by keyword without **kwargs
    # can never become valid
    assert is_valid_args(f_req, (), {'x': 1}) is False
    assert is_valid_args(f_req, (), {'y': 2}) is False
    assert is_partial_args(f_req, (), {'x': 1}) is False
    assert is_partial_args(f_req, (), {'y': 2}) is False

    assert is_valid_args(f_opt, (), {'x': 1}) is False
    assert is_valid_args(f_opt, (), {'y': 2}) is False
    assert is_partial_args(f_opt, (), {'x': 1}) is False
    assert is_partial_args(f_opt, (), {'y': 2}) is False

    assert is_valid_args(f_mixed, (), {'y': 2}) is False
    assert is_partial_args(f_mixed, (), {'y': 2}) is False
    assert is_partial_args(f_mixed, (), {'z': 3}) is True
    assert is_valid_args(f_mixed, (1,), {'z': 3}) is True

    # Builtin positional-only callables
    assert is_partial_args(operator.add, (), {'a': 1}) is False
    assert is_partial_args(operator.add, (), {'b': 2}) is False
    assert is_partial_args(format, (), {'format_spec': 'd'}) is False

    # Curried positional-only callables must reject invalid keywords eagerly
    assert raises(TypeError, lambda: curry(f_req)(y=2))
    assert raises(TypeError, lambda: curry(f_opt)(y=2))
    assert raises(TypeError, lambda: curry(f_mixed)(y=2))
    assert raises(TypeError, lambda: curry(format)(format_spec='d'))
    assert raises(TypeError, lambda: curried_operator.add(b=2))
    assert raises(TypeError, lambda: curried_operator.sub(b=2))


def test_is_valid_and_partial_args_positional_only_with_varkw():
    def f_req_kw(x, /, **kwargs):
        return x, kwargs

    def f_two_req_kw(x, y, /, z=3, **kwargs):
        return x, y, z, kwargs

    def f_opt_kw(x=1, y=2, /, **kwargs):
        return x, y, kwargs

    # Missing required positional-only args even when same name is in kwargs
    assert is_valid_args(f_req_kw, (), {'x': 1}) is False
    assert is_partial_args(f_req_kw, (), {'x': 1}) is True
    assert is_valid_args(f_req_kw, (10,), {'x': 1}) is True
    assert is_valid_args(f_req_kw, (x for x in [10]), {'x': 1}) is True
    assert is_valid_args(
        f_req_kw, (), types.MappingProxyType({'x': 1})
    ) is False

    assert is_valid_args(f_two_req_kw, (), {'x': 1, 'y': 2}) is False
    assert is_valid_args(f_two_req_kw, (10,), {'x': 1, 'y': 2}) is False
    assert is_partial_args(f_two_req_kw, (10,), {'x': 1, 'y': 2}) is True
    assert is_valid_args(f_two_req_kw, (10, 20), {'x': 1, 'y': 2}) is True

    # Optional positional-only args with **kwargs: keyword goes to **kwargs
    assert is_valid_args(f_opt_kw, (), {'y': 99}) is True
    assert is_partial_args(f_opt_kw, (), {'y': 99}) is True

    # curry must bind x=1 into **kwargs and wait for positional x
    cf = curry(f_req_kw)
    assert cf(x=1)(42) == (42, {'x': 1})
    assert cf(42, x=1) == (42, {'x': 1})
    assert raises(TypeError, lambda: cf(x=1)(42, 99))

    cf2 = curry(f_two_req_kw)
    assert cf2(x=1, y=2)(10)(20) == (10, 20, 3, {'x': 1, 'y': 2})

    # Genuine TypeError inside body must still propagate once args are valid
    @curry
    def f_raises(x, /, **kwargs):
        raise TypeError('body error')

    with pytest.raises(TypeError, match='body error'):
        f_raises(x=1)(42)

    # Non-iterable args / non-mapping kwargs should still return False
    assert is_valid_args(f_req_kw, 123, {'x': 1}) is False
    assert is_partial_args(f_req_kw, 123, {'x': 1}) is False


def test_sig_args_duck_typed_mappings_and_ambiguous_bool():
    def f_kwonly(x, /, *, z):
        return x, z

    def f_posonly(x, /):
        return x

    def f_empty():
        return True

    # sqlite3.Row supports keys() + __getitem__ (Python ** unpacking)
    # but `k in row` tests values rather than keys.
    conn = sqlite3.connect(':memory:')
    try:
        conn.row_factory = sqlite3.Row
        row_z = conn.execute("SELECT 'val' AS z").fetchone()
        row_x = conn.execute("SELECT 1 AS x").fetchone()
    finally:
        conn.close()

    assert is_valid_args(f_kwonly, (1,), row_z) is True
    assert is_partial_args(f_kwonly, (), row_z) is True
    assert is_valid_args(f_posonly, (), row_x) is False
    assert is_partial_args(f_posonly, (), row_x) is False

    # Duck-typed mapping with keys() + __getitem__ and no __contains__
    class KeysOnlyMapping:
        def __init__(self, data):
            self._data = data

        def keys(self):
            return self._data.keys()

        def __getitem__(self, key):
            return self._data[key]

    assert is_valid_args(f_kwonly, (1,), KeysOnlyMapping({'z': 2})) is True
    assert is_partial_args(f_posonly, (), KeysOnlyMapping({'x': 1})) is False
    assert is_valid_args(f_empty, (), KeysOnlyMapping({})) is True

    # Objects whose __bool__ raises ValueError (like NumPy arrays) must not
    # leak ValueError when passed as kwargs.
    class AmbiguousBool:
        def __bool__(self):
            raise ValueError('truth value is ambiguous')

    assert is_valid_args(f_posonly, (1,), AmbiguousBool()) is False
    assert is_partial_args(f_posonly, (1,), AmbiguousBool()) is False

    class AmbiguousBoolDict(dict):
        def __bool__(self):
            raise ValueError('truth value is ambiguous')

    assert is_valid_args(f_kwonly, (1,), AmbiguousBoolDict(z=2)) is True
    assert is_valid_args(f_posonly, (1,), AmbiguousBoolDict()) is True
    assert is_valid_args(f_posonly, (), AmbiguousBoolDict(x=1)) is False


def test_curry_signature_preserves_positional_only_with_varkw():
    def f(x, /, **kw):
        return x, kw

    def f_opt(x=0, /, **kw):
        return x, kw

    def f_two(x, y, /, **kw):
        return x, y, kw

    g = curry(f)(x=1)
    sig = inspect.signature(g)
    assert list(sig.parameters) == ['x', 'kw']
    assert sig.parameters['x'].kind == inspect.Parameter.POSITIONAL_ONLY
    assert sig.parameters['x'].default == no_default
    assert sig.parameters['kw'].kind == inspect.Parameter.VAR_KEYWORD

    # Underlying function requires positional x; curried g accepts 0 or 1 pos
    assert is_valid_args(f, (), {}) is False
    assert is_valid_args(f, (), {'x': 2}) is False
    assert is_valid_args(g, (42,), {}) is True
    assert is_valid_args(g, (), {}) is True
    assert is_valid_args(g, (), {'x': 2}) is True
    assert is_valid_args(g, (42, 99), {}) is False
    assert is_partial_args(g, (42,), {}) is True
    assert is_partial_args(g, (), {'y': 2}) is True
    assert is_partial_args(g, (42, 99), {}) is False

    assert g(42) == (42, {'x': 1})
    assert g(42, x=2) == (42, {'x': 2})
    assert g(x=2)(42) == (42, {'x': 2})
    assert curry(g)(42) == (42, {'x': 1})

    g_opt = curry(f_opt, x=1)
    sig_opt = inspect.signature(g_opt)
    assert sig_opt.parameters['x'].kind == inspect.Parameter.POSITIONAL_ONLY
    assert sig_opt.parameters['x'].default == 0
    assert g_opt() == (0, {'x': 1})
    assert g_opt(5) == (5, {'x': 1})

    g_two = curry(f_two)(42, x=1)
    sig_two = inspect.signature(g_two)
    assert list(sig_two.parameters) == ['y', 'kw']
    assert sig_two.parameters['y'].kind == inspect.Parameter.POSITIONAL_ONLY
    assert is_valid_args(g_two, (99,), {}) is True
    assert g_two(99) == (42, 99, {'x': 1})

    def f_varargs(x, /, *args, **kw):
        return x, args, kw

    g_var = curry(f_varargs)(x=1)
    sig_var = inspect.signature(g_var)
    assert list(sig_var.parameters) == ['x', 'args', 'kw']
    assert sig_var.parameters['x'].kind == inspect.Parameter.POSITIONAL_ONLY
    assert sig_var.parameters['args'].kind == inspect.Parameter.VAR_POSITIONAL
    assert sig_var.parameters['kw'].kind == inspect.Parameter.VAR_KEYWORD
    assert g_var(10, 20) == (10, (20,), {'x': 1})

    def f_mixed(x, /, y, *, z=1, **kw):
        return x, y, z, kw

    g_mix = curry(f_mixed)(x=1, y=2)
    sig_mix = inspect.signature(g_mix)
    assert list(sig_mix.parameters) == ['x', 'y', 'z', 'kw']
    assert sig_mix.parameters['x'].kind == inspect.Parameter.POSITIONAL_ONLY
    assert sig_mix.parameters['x'].default == no_default
    assert sig_mix.parameters['y'].kind == inspect.Parameter.KEYWORD_ONLY
    assert sig_mix.parameters['y'].default == 2
    assert sig_mix.parameters['z'].kind == inspect.Parameter.KEYWORD_ONLY
    assert is_valid_args(g_mix, (10,), {}) is True
    assert is_valid_args(g_mix, (10, 20), {}) is False
    assert g_mix(10) == (10, 2, 1, {'x': 1})

    def f_no_varkw(x, /):
        return x

    assert raises(TypeError, lambda: inspect.signature(curry(f_no_varkw, x=1)))
