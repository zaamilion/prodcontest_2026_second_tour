from test.dsl.dsl import DslService
import sys

sys.stdout = open("out.txt", "w", encoding="utf-8")


def test_tier_0():
    """Tier 0: всегда возвращает ошибку"""
    original_tier = DslService.SUPPORTED_TIER
    DslService.SUPPORTED_TIER = 0
    try:
        result = DslService.validate("amount > 10000")
        assert result["isValid"] is False
        assert result["errors"][0]["code"] == "DSL_UNSUPPORTED_TIER"
    finally:
        DslService.SUPPORTED_TIER = original_tier


# --- Tier 1: amount + числовые операторы ---
def test_tier_1_valid():
    expr = "amount > 10000"
    result = DslService.validate(expr)
    assert result["isValid"] is True
    assert result["normalizedExpression"] == "amount > 10000"


def test_tier_1_invalid_syntax():
    result = DslService.validate("amount >")
    assert result["isValid"] is False
    assert result["errors"][0]["code"] == "DSL_PARSE_ERROR"
    assert "position" in result["errors"][0]
    assert "near" in result["errors"][0]


# --- Tier 2: строки и операторы ---
def test_tier_2_valid():
    expr = "currency = 'RUB'"
    result = DslService.validate(expr)
    assert result["isValid"] is True
    assert result["normalizedExpression"] == "currency = 'RUB'"


def test_tier_2_invalid_operator():
    result = DslService.validate("currency > 'RUB'")
    assert result["isValid"] is False
    assert result["errors"][0]["code"] == "DSL_INVALID_OPERATOR"


# --- Tier 3: AND/OR с приоритетом ---
def test_tier_3_and_or():
    expr = "amount > 10000 AND currency = 'RUB' OR merchantId = 'shop-123'"
    result = DslService.validate(expr)
    assert result["isValid"] is True
    # Нормализация: AND имеет приоритет, но скобки не нужны
    assert (
        result["normalizedExpression"]
        == "amount > 10000 AND currency = 'RUB' OR merchantId = 'shop-123'"
    )


def test_tier_3_case_insensitive():
    expr = "amount > 10000 and currency = 'RUB' or merchantId = 'shop-123'"
    result = DslService.validate(expr)
    assert result["isValid"] is True
    # Нормализация: регистр приведён к верхнему
    assert (
        result["normalizedExpression"]
        == "amount > 10000 AND currency = 'RUB' OR merchantId = 'shop-123'"
    )


# --- Tier 4: NOT и скобки ---
def test_tier_4_not():
    expr = "NOT amount > 10000"
    result = DslService.validate(expr)
    assert result["isValid"] is True
    assert result["normalizedExpression"] == "NOT amount > 10000"


def test_tier_4_parentheses():
    expr = "(amount > 10000 AND currency = 'RUB') OR merchantId = 'shop-123'"
    result = DslService.validate(expr)
    assert result["isValid"] is True
    # Нормализация: лишние скобки убираются, если не нужны
    assert (
        result["normalizedExpression"]
        == "amount > 10000 AND currency = 'RUB' OR merchantId = 'shop-123'"
    )


def test_tier_4_necessary_parentheses():
    expr = "amount > 10000 AND (currency = 'RUB' OR merchantId = 'shop-123')"
    result = DslService.validate(expr)
    assert result["isValid"] is True
    # Скобки сохраняются, потому что OR ниже приоритета AND
    assert (
        result["normalizedExpression"]
        == "amount > 10000 AND (currency = 'RUB' OR merchantId = 'shop-123')"
    )


# --- Tier 5: user.age, user.region ---
def test_tier_5_user_fields():
    expr = "user.age < 21 AND user.region = 'RU-MOW'"
    result = DslService.validate(expr)
    assert result["isValid"] is True
    assert result["normalizedExpression"] == "user.age < 21 AND user.region = 'RU-MOW'"


# --- Нормализация: пробелы и формат ---
def test_normalization_whitespace():
    expr = "  amount   >   10000   AND   currency   =   'RUB'  "
    result = DslService.validate(expr)
    assert result["isValid"] is True
    assert result["normalizedExpression"] == "amount > 10000 AND currency = 'RUB'"


def test_normalization_mixed_case():
    expr = "Amount > 10000 aNd Currency = 'RUB'"
    result = DslService.validate(expr)
    assert result["isValid"] is True
    assert result["normalizedExpression"] == "amount > 10000 AND currency = 'RUB'"


# --- Ошибки: неизвестное поле ---
def test_unknown_field():
    result = DslService.validate("balance > 10000")
    assert result["isValid"] is False
    assert result["errors"][0]["code"] == "DSL_INVALID_FIELD"


# --- Безопасность: бессмысленные выражения ---
def test_nonsensical_but_valid():
    expr = "amount > 10000 AND amount < 5000"
    result = DslService.validate(expr)
    assert result["isValid"] is True
    assert result["normalizedExpression"] == "amount > 10000 AND amount < 5000"


# --- Уровни поддержки ---
def test_tier_enforcement():
    original_tier = DslService.SUPPORTED_TIER

    try:
        # Tier 1: должно работать
        DslService.SUPPORTED_TIER = 1
        assert DslService.validate("amount > 10000")["isValid"]
        assert not DslService.validate("currency = 'RUB'")["isValid"]

        # Tier 2: должно работать
        DslService.SUPPORTED_TIER = 2
        assert DslService.validate("currency = 'RUB'")["isValid"]
        assert not DslService.validate("amount > 10000 AND currency = 'RUB'")["isValid"]

        # Tier 3: должно работать
        DslService.SUPPORTED_TIER = 3
        assert DslService.validate("amount > 10000 AND currency = 'RUB'")["isValid"]
        assert not DslService.validate("NOT amount > 10000")["isValid"]

        # Tier 4: должно работать
        DslService.SUPPORTED_TIER = 4
        assert DslService.validate("NOT amount > 10000")["isValid"]
        assert not DslService.validate("user.age > 21")["isValid"]

        # Tier 5: всё работает
        DslService.SUPPORTED_TIER = 5
        assert DslService.validate("user.age > 21")["isValid"]
    finally:
        DslService.SUPPORTED_TIER = original_tier


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v"])
