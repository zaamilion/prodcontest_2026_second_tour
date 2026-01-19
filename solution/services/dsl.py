from lark import Lark, UnexpectedInput, Transformer, v_args
from typing import Any, Dict, List, Optional

# --- Грамматика DSL ---
_DSL_GRAMMAR = r"""
    ?start: expression

    ?expression: term ("or"i term)*

    ?term: factor ("and"i factor)*

    ?factor: "not"i factor -> not_expr
           | comparison
           | "(" expression ")"

    ?comparison: FIELD OPERATOR value

    FIELD: "amount"
         | "currency"
         | "merchantId"
         | "ipAddress"
         | "deviceId"
         | "user.age"
         | "user.region"

    OPERATOR: ">" | ">=" | "<" | "<=" | "=" | "!="

    value: NUMBER -> number
         | "'" /[^']+/ "'" -> string

    %import common.NUMBER
    %import common.WS
    %ignore WS
"""

_parser = Lark(_DSL_GRAMMAR, parser="lalr")


# --- AST-трансформер ---
class _DslToAst(Transformer):
    def FIELD(self, token):
        return str(token)

    def OPERATOR(self, token):
        return str(token)

    def string(self, items):
        s = str(items[0])
        return s[1:-1]  # убираем одинарные кавычки

    def number(self, items):
        n = float(items[0])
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


# --- Валидация уровня поддержки ---
def _get_max_tier(ast: dict) -> int:
    tier = 0

    def walk(node):
        nonlocal tier
        if isinstance(node, dict):
            if node.get("type") == "comparison":
                field = node["field"]
                if field == "amount":
                    tier = max(tier, 1)
                elif field in ("currency", "merchantId", "ipAddress", "deviceId"):
                    tier = max(tier, 2)
                    op = node["op"]
                    if op not in ("=", "!="):
                        raise ValueError("DSL_INVALID_OPERATOR")
                elif field in ("user.age", "user.region"):
                    tier = max(tier, 5)
            elif node.get("type") in ("and", "or"):
                tier = max(tier, 3)
            elif node.get("type") == "not":
                tier = max(tier, 4)

            for value in node.values():
                if isinstance(value, (dict, list)):
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(ast)
    return tier


# --- Основной сервис ---
class DslService:
    SUPPORTED_TIER = 5  # измените на 0 для Tier 0

    @classmethod
    def validate(cls, dsl_expression: str) -> dict:
        """
        Валидация DSL-выражения.
        Возвращает: {
            "isValid": bool,
            "normalizedExpression": str | None,
            "errors": List[{
                "code": str,
                "message": str,
                "position": int?,  # только для DSL_PARSE_ERROR
                "near": str?       # только для DSL_PARSE_ERROR
            }]
        }
        """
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
            return {
                "isValid": True,
                "normalizedExpression": dsl_expression,
                "errors": [],
            }
        except UnexpectedInput as e:
            # Извлекаем позицию и контекст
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
        except ValueError as e:
            if str(e) == "DSL_INVALID_OPERATOR":
                return {
                    "isValid": False,
                    "normalizedExpression": None,
                    "errors": [
                        {
                            "code": "DSL_INVALID_OPERATOR",
                            "message": "Operator not allowed for string field",
                        }
                    ],
                }
            elif str(e) == "DSL_INVALID_FIELD":
                return {
                    "isValid": False,
                    "normalizedExpression": None,
                    "errors": [
                        {
                            "code": "DSL_INVALID_FIELD",
                            "message": "Unknown field in DSL expression",
                        }
                    ],
                }
            else:
                return {
                    "isValid": False,
                    "normalizedExpression": None,
                    "errors": [{"code": "DSL_PARSE_ERROR", "message": str(e)}],
                }
        except Exception as e:
            return {
                "isValid": False,
                "normalizedExpression": None,
                "errors": [{"code": "DSL_PARSE_ERROR", "message": str(e)}],
            }

    @classmethod
    def evaluate(cls, dsl_expression: str, context: Dict[str, Any]) -> bool:
        """
        Безопасное выполнение DSL. Никогда не падает.
        """
        if cls.SUPPORTED_TIER == 0:
            return False

        try:
            tree = _parser.parse(dsl_expression)
            ast = _DslToAst().transform(tree)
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

        # Получаем значение из контекста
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
            return False  # неизвестное поле → false

        # Семантика null: если user.age/user.region == null → false
        if left is None and field.startswith("user."):
            return False

        # Выполняем сравнение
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
