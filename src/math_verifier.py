"""Safe symbolic verification of mathematical questions using SymPy."""

from __future__ import annotations

import ast
import re
from typing import Any

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

from src.schemas import VALID_LETTERS, Question

_PREDEFINED_SYMBOLS: dict[str, sp.Symbol] = {
    name: sp.Symbol(name)
    for name in ("a", "b", "c", "k", "m", "n", "p", "q", "r", "s", "t", "u", "v", "w", "x", "y", "z")
}

SAFE_SYMPY_NAMESPACE: dict[str, Any] = {
    **_PREDEFINED_SYMBOLS,
    "Matrix": sp.Matrix,
    "det": sp.det,
    "diff": sp.diff,
    "integrate": sp.integrate,
    "solve": sp.solve,
    "simplify": sp.simplify,
    "expand": sp.expand,
    "factor": sp.factor,
    "limit": sp.limit,
    "series": sp.series,
    "symbols": sp.symbols,
    "Symbol": sp.Symbol,
    "Rational": sp.Rational,
    "Integer": sp.Integer,
    "Float": sp.Float,
    "sqrt": sp.sqrt,
    "pi": sp.pi,
    "E": sp.E,
    "I": sp.I,
    "oo": sp.oo,
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "log": sp.log,
    "ln": sp.log,
    "exp": sp.exp,
    "Abs": sp.Abs,
    "abs": sp.Abs,
    "Eq": sp.Eq,
    "FiniteSet": sp.FiniteSet,
    "N": sp.N,
    "S": sp.S,
}

_ALLOWED_AST_NODES: tuple[type[ast.AST], ...] = (
    ast.Expression,
    ast.Call,
    ast.Attribute,
    ast.Subscript,
    ast.Slice,
    ast.Name,
    ast.Load,
    ast.Constant,
    ast.List,
    ast.Tuple,
    ast.Dict,
    ast.Set,
    ast.BinOp,
    ast.UnaryOp,
    ast.Compare,
    ast.BoolOp,
    ast.keyword,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.UAdd,
    ast.USub,
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.And,
    ast.Or,
)

_ALLOWED_ATTRS: frozenset[str] = frozenset({
    "det",
    "rank",
    "inv",
    "transpose",
    "T",
    "rref",
    "trace",
    "eigenvals",
    "eigenvects",
    "subs",
    "evalf",
    "n",
    "simplify",
    "expand",
    "factor",
    "diff",
    "integrate",
    "limit",
    "apart",
    "together",
    "trigsimp",
    "doit",
    "equals",
    "rhs",
    "lhs",
    "norm",
    "dot",
    "cross",
    "coeff",
    "shape",
    "rows",
    "cols",
})

_TRANSFORMATIONS = (
    *standard_transformations,
    implicit_multiplication_application,
    convert_xor,
)


def _validate_ast(expr: str) -> ast.Expression:
    """Parse and strictly whitelist AST nodes, identifiers, and attributes."""
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"Invalid syntax in sympy_expr: {exc}") from exc

    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_AST_NODES):
            raise ValueError(f"Disallowed syntax construct in sympy_expr: {type(node).__name__}")
        if isinstance(node, ast.Name):
            if node.id.startswith("_") or node.id not in SAFE_SYMPY_NAMESPACE:
                raise ValueError(f"Disallowed or unknown identifier in sympy_expr: '{node.id}'")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("_") or node.attr not in _ALLOWED_ATTRS:
                raise ValueError(f"Disallowed attribute access in sympy_expr: '{node.attr}'")
        elif isinstance(node, ast.Constant):
            if not isinstance(node.value, (int, float, complex, str, bool)):
                raise ValueError(f"Disallowed constant type in sympy_expr: {type(node.value).__name__}")

    return tree


def safe_eval_sympy(expr: str) -> Any:
    """Safely evaluate a SymPy expression inside a locked-down AST & namespace sandbox."""
    if not expr or not expr.strip():
        raise ValueError("sympy_expr cannot be empty.")

    cleaned = expr.strip().replace("^", "**").replace("−", "-")
    tree = _validate_ast(cleaned)
    compiled = compile(tree, "<sympy_expr>", "eval")
    return eval(compiled, {"__builtins__": {}}, SAFE_SYMPY_NAMESPACE)


def _extract_correct_option_body(question: Question) -> str:
    """Return the text of the option marked as `correcta`, stripped of its letter prefix."""
    letter = question.correcta.upper()
    prefix_pattern = re.compile(rf"^{letter}\s*[\)\.\:\-]\s*", re.IGNORECASE)

    selected: str | None = None
    for opt in question.opciones:
        if prefix_pattern.match(opt.strip()):
            selected = opt.strip()
            break

    if selected is None:
        idx = VALID_LETTERS.index(letter)
        if idx < len(question.opciones):
            selected = question.opciones[idx].strip()
        else:
            raise ValueError(f"Option '{letter}' not found in question options.")

    return re.sub(r"^[A-Da-d]\s*[\)\.\:\-]\s*", "", selected).strip()


def _normalize_math_text(text: str) -> str:
    """Normalize human-readable math notation into SymPy-parseable syntax."""
    normalized = text.replace("−", "-").replace("·", "*").replace("×", "*").replace("π", "pi")
    normalized = re.sub(r"√\s*\(", "sqrt(", normalized)
    normalized = re.sub(r"√\s*([A-Za-z0-9_]+)", r"sqrt(\1)", normalized)
    return normalized.strip().rstrip(".")


def _parse_option_candidates(option_body: str) -> list[Any]:
    """Parse candidate SymPy values from a human-readable option string."""
    candidates_raw = [option_body]
    if "=" in option_body:
        candidates_raw.insert(0, option_body.split("=")[-1].strip())

    parsed_values: list[Any] = []
    for raw in candidates_raw:
        normalized = _normalize_math_text(raw)
        normalized = re.sub(r"\s+(?:unidades|u\^2|u2|u)$", "", normalized, flags=re.IGNORECASE).strip()

        if re.fullmatch(r"-?\d+,\d+", normalized):
            normalized = normalized.replace(",", ".")

        if normalized.startswith("[[") and normalized.endswith("]]"):
            try:
                matrix_obj = safe_eval_sympy(f"Matrix({normalized})")
                parsed_values.append(matrix_obj)
                continue
            except Exception:
                pass

        if normalized.startswith("{") and normalized.endswith("}"):
            inner = normalized[1:-1].strip()
            normalized = f"[{inner}]"

        if "," in normalized and not normalized.startswith("["):
            parts = [p.strip() for p in normalized.split(",") if p.strip()]
            try:
                parsed_values.append([
                    parse_expr(p, local_dict=SAFE_SYMPY_NAMESPACE, transformations=_TRANSFORMATIONS)
                    for p in parts
                ])
            except Exception:
                pass

        try:
            parsed_values.append(
                parse_expr(normalized, local_dict=SAFE_SYMPY_NAMESPACE, transformations=_TRANSFORMATIONS)
            )
        except Exception:
            try:
                parsed_values.append(safe_eval_sympy(normalized))
            except Exception:
                continue

    return parsed_values


def _values_equal(expected: Any, candidate: Any) -> bool:
    """Compare two SymPy values (scalars, expressions, matrices, or finite solution sets)."""
    if isinstance(expected, (list, tuple, sp.FiniteSet)):
        expected_items = list(expected)
        if len(expected_items) == 1 and not isinstance(candidate, (list, tuple, sp.FiniteSet)):
            return _values_equal(expected_items[0], candidate)
        if isinstance(candidate, (list, tuple, sp.FiniteSet)):
            candidate_items = list(candidate)
            if len(expected_items) != len(candidate_items):
                return False
            remaining = list(candidate_items)
            for exp_item in expected_items:
                match_idx = next(
                    (i for i, cand_item in enumerate(remaining) if _values_equal(exp_item, cand_item)),
                    None,
                )
                if match_idx is None:
                    return False
                remaining.pop(match_idx)
            return True
        return False

    if isinstance(expected, sp.MatrixBase) or isinstance(candidate, sp.MatrixBase):
        try:
            exp_mat = expected if isinstance(expected, sp.MatrixBase) else sp.Matrix(expected)
            cand_mat = candidate if isinstance(candidate, sp.MatrixBase) else sp.Matrix(candidate)
            if exp_mat.shape != cand_mat.shape:
                return False
            return bool(sp.simplify(exp_mat - cand_mat).is_zero_matrix)
        except Exception:
            return False

    try:
        exp_sym = sp.sympify(expected)
        cand_sym = sp.sympify(candidate)
        if sp.simplify(exp_sym - cand_sym) == 0:
            return True
        if exp_sym.equals(cand_sym) is True:
            return True
    except Exception:
        pass

    try:
        exp_num = complex(sp.N(expected))
        cand_num = complex(sp.N(candidate))
        return abs(exp_num - cand_num) < 1e-6
    except Exception:
        return False


def verify_question(question: Question) -> tuple[bool, str | None]:
    """Verify a Question's marked answer against its sympy_expr.

    Updates `question.verified` and `question.verification_method` in place, and
    returns `(is_verified, computed_value_or_error)`.
    For non-computational questions (`sympy_expr is None`), returns `(False, None)`.
    """
    if not question.sympy_expr:
        question.verified = False
        question.verification_method = "unverified"
        return False, None

    try:
        computed = safe_eval_sympy(question.sympy_expr)
    except Exception as exc:
        question.verified = False
        question.verification_method = "unverified"
        return False, f"Error evaluando sympy_expr: {exc}"

    computed_str = str(computed)
    try:
        option_body = _extract_correct_option_body(question)
        candidates = _parse_option_candidates(option_body)
    except Exception as exc:
        question.verified = False
        question.verification_method = "unverified"
        return False, computed_str if not str(exc) else f"{computed_str} ({exc})"

    if any(_values_equal(computed, candidate) for candidate in candidates):
        question.verified = True
        question.verification_method = "sympy"
        return True, computed_str

    question.verified = False
    question.verification_method = "unverified"
    return False, computed_str
