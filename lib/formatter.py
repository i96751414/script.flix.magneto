import __future__
import ast
import operator
import re
import sys
import unicodedata
from string import Formatter

try:
    from urllib.parse import quote
except ImportError:
    # noinspection PyUnresolvedReferences
    from urllib import quote

from lib.utils import text

# Python >= 3.8 parses every literal as ast.Constant (ast.Str/ast.Num were removed in 3.14)
if sys.version_info >= (3, 8):
    _CONSTANT_NODES = ((ast.Constant, "value"),)
else:
    _CONSTANT_NODES = ((ast.Str, "s"), (ast.Num, "n"))

# Same as ast.parse, but with unicode string literals on Python 2
_AST_FLAGS = ast.PyCF_ONLY_AST | __future__.unicode_literals.compiler_flag


def strip_accents(s):
    return "".join([c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)])


def sizeof_fmt(num, suffix="B", divisor=1000.0):
    for unit in ("", "k", "M", "G", "T", "P", "E", "Z"):
        if abs(num) < divisor:
            return "{:.2f} {}{}".format(num, unit, suffix)
        num /= divisor
    return "{:.2f} {}{}".format(num, "Y", suffix)


def regex_replace(value, pattern, repl):
    return re.sub(pattern, repl, value)


def split(value, *args, **kwargs):
    # Not using str.split as, on Python 2, values are usually unicode
    return value.split(*args, **kwargs)


class ExtendedFormatter(Formatter):
    _safe_calls = dict(replace=regex_replace, split=split, get=operator.getitem)

    def convert_field(self, value, conversion):
        if conversion == "u":
            return value.upper()
        elif conversion == "l":
            return value.lower()
        elif conversion == "A":
            return strip_accents(value)
        elif conversion == "b":
            return sizeof_fmt(int(value))
        return super(ExtendedFormatter, self).convert_field(value, conversion)

    def format_field(self, value, format_spec):
        if format_spec == "q":
            return quote(value.encode("utf-8"), "")
        elif format_spec.startswith("q") and len(format_spec) == 2:
            return quote(value.encode("utf-8"), " ").replace(" ", format_spec[1])
        elif format_spec.endswith(")") and "(" in format_spec:
            # Experimental
            # Poor check for function format on purpose
            value = self.evaluate_calls(value, format_spec)
            if not isinstance(value, (str, text)):
                value = str(value)
            return value
        return super(ExtendedFormatter, self).format_field(value, format_spec)

    def evaluate_calls(self, value, string):
        return self._evaluate_calls(value, compile(string, "<format>", "eval", _AST_FLAGS).body)

    def _evaluate_calls(self, value, node):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                return self._execute_call(node.func.id, value, node)
            if isinstance(node.func, ast.Attribute):
                return self._execute_call(node.func.attr, self._evaluate_calls(value, node.func.value), node)
            raise ValueError("Unexpected function call")
        raise ValueError("Unsupported syntax")

    def _execute_call(self, name, value, node):
        call = self._safe_calls.get(name)
        if call is not None:
            args = tuple(self._get_arg(arg) for arg in node.args)
            kwargs = {kw.arg: self._get_arg(kw.value) for kw in node.keywords}
            return call(value, *args, **kwargs)
        raise ValueError("Unsupported function call: {}".format(name))

    def _get_arg(self, node):
        # type: (ast.AST) -> any
        for node_type, attr in _CONSTANT_NODES:
            if isinstance(node, node_type):
                return getattr(node, attr)

        # Negative numbers are parsed as an operation over a positive one
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            value = self._get_arg(node.operand)
            if isinstance(value, (int, float)):
                return -value

        raise ValueError("Unsupported argument: {}".format(node))
