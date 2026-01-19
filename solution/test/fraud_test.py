import httpx
import os
from datetime import datetime

# === Настройки ===
BASE_URL = "http://localhost:8080/api/v1"
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@mail.ru")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "123123123aA!")

client = httpx.Client(base_url=BASE_URL, timeout=10.0)


def make_email():
    return f"test_{int(datetime.now().timestamp() * 1000)}@example.com"


def get_admin_token():
    res = client.post(
        "/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert res.status_code == 200, f"Admin login failed: {res.text}"
    return res.json()["accessToken"]


def get_user_token(email, password):
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, f"User login failed: {res.text}"
    return res.json()["accessToken"]


def assert_status(path, expected_status, method="get", **kwargs):
    methods = {
        "get": client.get,
        "post": client.post,
        "put": client.put,
        "delete": client.delete,
    }
    res = methods[method](path, **kwargs)
    assert (
        res.status_code == expected_status
    ), f"Expected {expected_status}, got {res.status_code}: {res.text}"
    return res


# === Тесты ===
def run_tests():
    print("🚀 Запуск тестов Anti-Fraud Rules...")

    # 1. Получаем токен админа
    admin_token = get_admin_token()

    # 2. Создаём обычного пользователя
    user_email = make_email()
    user_pass = "UserPass123!"
    user_data = {
        "email": user_email,
        "password": user_pass,
        "fullName": "Regular User",
        "age": 25,
        "region": "RU-MOW",
        "gender": "MALE",
        "maritalStatus": "SINGLE",
    }
    client.post("/auth/register", json=user_data)
    user_token = get_user_token(user_email, user_pass)

    # --- Тесты валидации DSL ---
    print("🧪 Тест: валидация DSL — Tier 1")
    res = client.post(
        "/fraud-rules/validate",
        json={"dslExpression": "amount > 10000"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200 and res.json()["isValid"]

    print("🧪 Тест: валидация DSL — Tier 2 (строка)")
    res = client.post(
        "/fraud-rules/validate",
        json={"dslExpression": "currency = 'RUB'"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200 and res.json()["isValid"]

    print("🧪 Тест: валидация DSL — неверный оператор для строки")
    res = client.post(
        "/fraud-rules/validate",
        json={"dslExpression": "currency > 'RUB'"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    print(res.json())
    assert (
        res.status_code == 200
        and not res.json()["isValid"]
        and res.json()["errors"][0]["code"] == "DSL_INVALID_OPERATOR"
    )

    print("🧪 Тест: валидация DSL — Tier 5")
    res = client.post(
        "/fraud-rules/validate",
        json={"dslExpression": "user.age < 21"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200 and res.json()["isValid"]

    # --- Тесты создания правил ---
    rule_name = f"Rule_{int(datetime.now().timestamp())}"
    rule_data = {
        "name": rule_name,
        "description": "Test rule for fraud detection",
        "dslExpression": "amount > 50000 AND user.age < 21",
        "enabled": True,
        "priority": 10,
    }

    print("🧪 Тест: создание правила (POST) → 201")
    res = client.post(
        "/fraud-rules",
        json=rule_data,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 201
    rule_id = res.json()["id"]

    print("🧪 Тест: дубликат имени → 409")
    res = client.post(
        "/fraud-rules",
        json=rule_data,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 409

    print("🧪 Тест: создание с невалидным DSL → 422")
    bad_rule = rule_data.copy()
    bad_rule["dslExpression"] = "amount >"
    res = client.post(
        "/fraud-rules",
        json=bad_rule,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 422

    # --- Тесты получения правил ---
    print("🧪 Тест: получение списка правил → 200")
    res = client.get("/fraud-rules", headers={"Authorization": f"Bearer {admin_token}"})
    assert res.status_code == 200
    rules = res.json()
    assert isinstance(rules, list) and len(rules) >= 1

    print("🧪 Тест: получение правила по ID → 200")
    res = client.get(
        f"/fraud-rules/{rule_id}", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert res.status_code == 200 and res.json()["id"] == rule_id

    print("🧪 Тест: получение несуществующего правила → 404")
    res = client.get(
        "/fraud-rules/00000000-0000-0000-0000-000000000000",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 404

    # --- Тесты обновления ---
    update_data = {
        "name": f"{rule_name}_updated",
        "description": "Updated description",
        "dslExpression": "amount > 100000",
        "enabled": False,
        "priority": 5,
    }

    print("🧪 Тест: полное обновление правила → 200")
    res = client.put(
        f"/fraud-rules/{rule_id}",
        json=update_data,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200
    updated = res.json()
    assert updated["name"] == update_data["name"]
    assert updated["enabled"] is False

    print("🧪 Тест: частичное обновление (PUT) → 422")
    partial_data = {"name": "Partial Update"}
    res = client.put(
        f"/fraud-rules/{rule_id}",
        json=partial_data,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 422

    # --- Тесты удаления (soft-delete) ---
    print("🧪 Тест: удаление правила → 204")
    res = client.delete(
        f"/fraud-rules/{rule_id}", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert res.status_code == 204

    print("🧪 Тест: правило после удаления существует, но disabled")
    res = client.get(
        f"/fraud-rules/{rule_id}", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert res.status_code == 200
    assert res.json()["enabled"] is False

    # --- Тесты прав доступа ---
    print("🧪 Тест: USER не может создавать правила → 403")
    res = client.post(
        "/fraud-rules",
        json=rule_data,
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert res.status_code == 403

    print("🧪 Тест: USER не может валидировать DSL → 403")
    res = client.post(
        "/fraud-rules/validate",
        json={"dslExpression": "amount > 1000"},
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert res.status_code == 403

    print("🎉 Все тесты пройдены успешно!")


if __name__ == "__main__":
    try:
        run_tests()
    finally:
        client.close()
