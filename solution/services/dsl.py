from lark import Lark, UnexpectedInput, Transformer
from typing import Any, Dict, List, Optional

_DSL_GRAMMAR = r"""
    ?start: expression

    ?expression: term ("or"i term)*

    ?term: factor ("and"i factor)*

    ?factor: "not"i factor -> not_expr
           | comparison
           | "(" expression ")"

    ?comparison: FIELD OPERATOR value

    FIELD: /[a-zA-Z][a-zA-Z0-9_.]*/

    OPERATOR: ">" | ">=" | "<" | "<=" | "=" | "!="

    value: NUMBER -> number
         | "'" /[^']+/ "'" -> string

    %import common.NUMBER
    %import common.WS
    %ignore WS
"""

_ALLOWED_FIELDS = [
    "amount",
    "currency",
    "merchantId",
    "ipAddress",
    "deviceId",
    "user.age",
    "user.region",
]
_FIELD_CASE_MAP = {f.lower(): f for f in _ALLOWED_FIELDS}

_parser = Lark(_DSL_GRAMMAR, parser="lalr")


class _DslToAst(Transformer):
    def FIELD(self, token):
        raw = token.value
        return _FIELD_CASE_MAP.get(raw.lower(), raw)

    def OPERATOR(self, token):
        return token.value

    def string(self, items):
        # items[0] — это объект Token, содержащий строку в кавычках
        return items[0].value

    def number(self, items):
        n = float(items[0].value)  # ← Также используем .value
        return int(n) if n.is_integer() else n

    def comparison(self, items):
        return {
            "type": "comparison",
            "field": items[0],
            "op": items[1],
            "value": items[2],
        }

    def not_expr(self, items):
        return {"type": "not", "expr": items[0]}

    def factor(self, items):
        return items[0]

    def term(self, items):
        if len(items) == 1:
            return items[0]
        return {"type": "and", "expressions": items}

    def expression(self, items):
        if len(items) == 1:
            return items[0]
        return {"type": "or", "expressions": items}


# --- Остальной код без изменений ---
# (семантическая проверка, нормализация, уровень поддержки, сервис)


# --- Семантическая проверка ---
def _semantic_check(ast: dict) -> List[dict]:
    errors = []
    allowed_fields = set(_ALLOWED_FIELDS)

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "comparison":
                field = node["field"]
                if field not in allowed_fields:
                    errors.append(
                        {
                            "code": "DSL_INVALID_FIELD",
                            "message": f"Unknown field: {field}",
                        }
                    )
                op = node["op"]
                if field in ("currency", "merchantId", "ipAddress", "deviceId"):
                    if op not in ("=", "!="):
                        errors.append(
                            {
                                "code": "DSL_INVALID_OPERATOR",
                                "message": f"Operator '{op}' not allowed for string field '{field}'",
                            }
                        )
            for v in node.values():
                if isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(ast)
    return errors


# --- Нормализация ---
def _ast_to_dsl(ast: dict, parent_prec=0) -> str:
    PREC = {"or": 1, "and": 2, "not": 3, "comparison": 4}
    node_type = ast.get("type")

    if node_type == "comparison":
        field = ast["field"]
        op = ast["op"]
        value = ast["value"]
        if isinstance(value, str):
            value = f"'{value}'"
        result = f"{field} {op} {value}"
        current_prec = PREC["comparison"]

    elif node_type == "not":
        expr = _ast_to_dsl(ast["expr"], PREC["not"])
        result = f"NOT {expr}"
        current_prec = PREC["not"]

    elif node_type == "and":
        parts = [_ast_to_dsl(e, PREC["and"]) for e in ast["expressions"]]
        result = " AND ".join(parts)
        current_prec = PREC["and"]

    elif node_type == "or":
        parts = [_ast_to_dsl(e, PREC["or"]) for e in ast["expressions"]]
        result = " OR ".join(parts)
        current_prec = PREC["or"]

    else:
        raise ValueError(f"Unknown node type: {node_type}")

    if parent_prec > current_prec:
        return f"({result})"
    return result


# --- Уровень поддержки ---
def _get_max_tier(ast: dict) -> int:
    tier = 0
    allowed_fields = {
        "amount": 1,
        "currency": 2,
        "merchantId": 2,
        "ipAddress": 2,
        "deviceId": 2,
        "user.age": 5,
        "user.region": 5,
    }

    def walk(node):
        nonlocal tier
        if isinstance(node, dict):
            if node.get("type") == "comparison":
                field = node["field"]
                field_tier = allowed_fields.get(field, 0)
                if field_tier == 0:
                    return
                tier = max(tier, field_tier)
            elif node.get("type") in ("and", "or"):
                tier = max(tier, 3)
            elif node.get("type") == "not":
                tier = max(tier, 4)
            for v in node.values():
                if isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(ast)
    return tier


# --- Основной сервис ---
class DslService:
    SUPPORTED_TIER = 5

    @classmethod
    def validate(cls, dsl_expression: str) -> dict:
        if cls.SUPPORTED_TIER == 0:
            return {
                "isValid": False,
                "normalizedExpression": None,
                "errors": [
                    {
                        "code": "DSL_UNSUPPORTED_TIER",
                        "message": "DSL parsing is disabled at Tier 0",
                    }
                ],
            }

        try:
            tree = _parser.parse(dsl_expression)
            ast = _DslToAst().transform(tree)

            semantic_errors = _semantic_check(ast)
            if semantic_errors:
                return {
                    "isValid": False,
                    "normalizedExpression": None,
                    "errors": semantic_errors,
                }

            max_tier = _get_max_tier(ast)
            if max_tier > cls.SUPPORTED_TIER:
                return {
                    "isValid": False,
                    "normalizedExpression": None,
                    "errors": [
                        {
                            "code": "DSL_UNSUPPORTED_TIER",
                            "message": f"Expression requires Tier {max_tier}, but only Tier {cls.SUPPORTED_TIER} is supported",
                        }
                    ],
                }

            normalized = _ast_to_dsl(ast)
            return {"isValid": True, "normalizedExpression": normalized, "errors": []}
        except UnexpectedInput as e:
            pos = e.pos_in_stream
            near = e.get_context(dsl_expression, span=20).strip()
            return {
                "isValid": False,
                "normalizedExpression": None,
                "errors": [
                    {
                        "code": "DSL_PARSE_ERROR",
                        "message": str(e),
                        "position": pos,
                        "near": near,
                    }
                ],
            }
        except Exception as e:
            return {
                "isValid": False,
                "normalizedExpression": None,
                "errors": [{"code": "DSL_PARSE_ERROR", "message": str(e)}],
            }

    @classmethod
    def evaluate(cls, dsl_expression: str, context: Dict[str, Any]) -> bool:
        if cls.SUPPORTED_TIER == 0:
            return False

        try:
            tree = _parser.parse(dsl_expression)
            ast = _DslToAst().transform(tree)
            semantic_errors = _semantic_check(ast)
            if semantic_errors:
                return False
            max_tier = _get_max_tier(ast)
            if max_tier > cls.SUPPORTED_TIER:
                return False
            return _evaluate_ast(ast, context)
        except Exception:
            return False


# --- Интерпретатор ---
def _evaluate_ast(ast: dict, context: Dict[str, Any]) -> bool:
    node_type = ast.get("type")

    if node_type == "comparison":
        field = ast["field"]
        op = ast["op"]
        right = ast["value"]

        if field == "amount":
            left = context["transaction"]["amount"]
        elif field == "currency":
            left = context["transaction"]["currency"]
        elif field == "merchantId":
            left = context["transaction"]["merchantId"]
        elif field == "ipAddress":
            left = context["transaction"]["ipAddress"]
        elif field == "deviceId":
            left = context["transaction"]["deviceId"]
        elif field == "user.age":
            left = context["user"].get("age")
        elif field == "user.region":
            left = context["user"].get("region")
        else:
            return False

        if left is None and field.startswith("user."):
            return False

        if op == "=":
            return left == right
        if op == "!=":
            return left != right
        if op == ">":
            return left > right
        if op == ">=":
            return left >= right
        if op == "<":
            return left < right
        if op == "<=":
            return left <= right
        return False

    elif node_type == "and":
        return all(_evaluate_ast(expr, context) for expr in ast["expressions"])

    elif node_type == "or":
        return any(_evaluate_ast(expr, context) for expr in ast["expressions"])

    elif node_type == "not":
        return not _evaluate_ast(ast["expr"], context)

    else:
        return False
