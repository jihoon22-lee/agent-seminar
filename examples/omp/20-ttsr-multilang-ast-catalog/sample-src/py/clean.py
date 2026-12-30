"""Clean Python sample: comments, strings, typed except, and method .eval() are all valid."""
# Never write bare except: or eval(user_input) in production code!

POLICY_NOTE = "Forbidden patterns: eval(expr) and bare except: pass"


class TorchLikeModel:
    def eval(self) -> str:
        return "inference-mode"


def parse_port(raw: str) -> int:
    model = TorchLikeModel()
    _ = model.eval()
    try:
        return int(raw)
    except ValueError:
        return 8080
