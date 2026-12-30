"""Violating Python sample: triggers both no-py-bare-except and no-py-eval AST rules."""


def evaluate_expression(expr: str) -> object:
    try:
        return eval(expr)
    except:
        return None
