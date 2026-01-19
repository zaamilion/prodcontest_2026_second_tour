import httpx
import os
from datetime import datetime

BASE_URL = "http://localhost:8080/api/v1"
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@mail.ru")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "123123123aA!")


def make_name():
    return f"Rule_{int(datetime.now().timestamp() * 1000)}"


client = httpx.Client(base_url=BASE_URL, timeout=10.0)


def get_admin_token():
    res = client.post(
        "/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert res.status_code == 200, f"Admin login failed: {res.text}"
    return res.json()["accessToken"]


def get_user_token():
    # Создаём обычного пользователя
    email = f"user_{int(datetime.now().timestamp())}@example.com"
    user_data = {
        "email": email,
        "password": "SecurePass123",
        "fullName": "Test User",
        "age": 25,
        "region": "RU-MOW",
        "gender": "MALE",
        "maritalStatus": "SINGLE",
    }
    client.post("/auth/register", json=user_data)
    res = client.post("/auth/login", json={"email": email, "password": "SecurePass123"})
    assert res.status_code == 200
    return res.json()["accessToken"]


def test_case(name, method, url, data=None, headers=None, expected_status=200):
    print(f"🧪 {name}...")
    if method == "post":
        res = client.post(url, json=data, headers=headers)
    elif method == "get":
        res = client.get(url, headers=headers)
    elif method == "put":
        res = client.put(url, json=data, headers=headers)
    elif method == "delete":
        res = client.delete(url, headers=headers)
    else:
        raise ValueError(f"Unknown method: {method}")

    assert (
        res.status_code == expected_status
    ), f"Expected {expected_status}, got {res.status_code}: {res.text}"
    print("   ✅ OK")
    return res


def run_tests():
    admin_token = get_admin_token()
    user_token = get_user_token()
    headers_admin = {"Authorization": f"Bearer {admin_token}"}
    headers_user = {"Authorization": f"Bearer {user_token}"}

    rule_name = make_name()
    rule_data = {
        "name": rule_name,
        "description": "Test rule for large amounts",
        "dslExpression": "amount > 100000",
        "enabled": True,
        "priority": 10,
    }

    # --- A. CRUD (6 баллов) ---

    # 1. Создание правила (POST)
    res = test_case(
        "Создание правила (POST)", "post", "/fraud-rules", rule_data, headers_admin, 201
    )
    rule_id = res.json()["id"]
    created_rule = res.json()
    assert created_rule["name"] == rule_name
    assert created_rule["enabled"] is True
    assert created_rule["priority"] == 10

    # 2. Получение правила по ID (GET /{id})
    res = test_case(
        "Получение правила по ID",
        "get",
        f"/fraud-rules/{rule_id}",
        None,
        headers_admin,
        200,
    )
    assert res.json()["id"] == rule_id

    # 3. Список всех правил (GET)
    res = test_case(
        "Список всех правил", "get", "/fraud-rules", None, headers_admin, 200
    )
    rules = res.json()
    assert isinstance(rules, list)
    assert len(rules) >= 1
    assert any(r["id"] == rule_id for r in rules)

    # 4. Обновление правила (PUT) — полное обновление
    updated_data = {
        "name": f"{rule_name}_updated",
        "description": "Updated description",
        "dslExpression": "amount > 200000",
        "enabled": False,
        "priority": 5,
    }
    test_case(
        "Обновление правила (PUT)",
        "put",
        f"/fraud-rules/{rule_id}",
        updated_data,
        headers_admin,
        200,
    )

    # Проверяем, что обновилось
    res = client.get(f"/fraud-rules/{rule_id}", headers=headers_admin)
    updated_rule = res.json()
    assert updated_rule["name"] == f"{rule_name}_updated"
    assert updated_rule["enabled"] is False
    assert updated_rule["priority"] == 5

    # --- B. Soft-delete (2 балла) ---

    # 5. Удаление = деактивация (DELETE → enabled=false)
    test_case(
        "Удаление правила (soft-delete)",
        "delete",
        f"/fraud-rules/{rule_id}",
        None,
        headers_admin,
        204,
    )

    # Проверяем, что правило деактивировано
    res = client.get(f"/fraud-rules/{rule_id}", headers=headers_admin)
    assert res.json()["enabled"] is False

    # --- C. Конфликты (2 балла) ---

    # 6. Создание правила с дублирующимся именем → 409
    duplicate_data = {
        "name": f"{rule_name}_updated",  # уже существует
        "description": "Duplicate name",
        "dslExpression": "amount > 50000",
        "enabled": True,
        "priority": 20,
    }
    test_case(
        "Дублирование имени → 409",
        "post",
        "/fraud-rules",
        duplicate_data,
        headers_admin,
        409,
    )

    # --- Дополнительные проверки ---

    # 7. USER не может создавать правила → 403
    test_case(
        "USER не может создавать правила → 403",
        "post",
        "/fraud-rules",
        rule_data,
        headers_user,
        403,
    )

    # 8. USER не может получать список → 403
    test_case(
        "USER не может получать список → 403",
        "get",
        "/fraud-rules",
        None,
        headers_user,
        403,
    )

    # 9. Валидация: name слишком короткий → 422
    invalid_name = {
        "name": "AB",  # < 3 символа
        "description": "Invalid name",
        "dslExpression": "amount > 1000",
        "enabled": True,
        "priority": 100,
    }
    test_case(
        "name < 3 символов → 422",
        "post",
        "/fraud-rules",
        invalid_name,
        headers_admin,
        422,
    )

    # 10. Валидация: priority < 1 → 422
    invalid_priority = {
        "name": make_name(),
        "description": "Invalid priority",
        "dslExpression": "amount > 1000",
        "enabled": True,
        "priority": 0,
    }
    test_case(
        "priority < 1 → 422",
        "post",
        "/fraud-rules",
        invalid_priority,
        headers_admin,
        422,
    )

    # 11. Валидация: dslExpression слишком короткий → 422
    invalid_dsl = {
        "name": make_name(),
        "description": "Invalid DSL",
        "dslExpression": "ab",  # < 3
        "enabled": True,
        "priority": 10,
    }
    test_case(
        "dslExpression < 3 символов → 422",
        "post",
        "/fraud-rules",
        invalid_dsl,
        headers_admin,
        422,
    )

    # 12. PUT без обязательных полей → 422
    partial_update = {
        "name": "Partial update"
        # нет dslExpression, enabled, priority
    }
    test_case(
        "PUT без обязательных полей → 422",
        "put",
        f"/fraud-rules/{rule_id}",
        partial_update,
        headers_admin,
        422,
    )

    print("\n🎉 Все тесты пройдены! (12/12)")
    print("✅ Часть A (CRUD): 6/6")
    print("✅ Часть B (Soft-delete): 2/2")
    print("✅ Часть C (Конфликты): 2/2")
    print("✅ Дополнительно: валидация и права доступа")


if __name__ == "__main__":
    run_tests()
