import httpx
import os
import json
from datetime import datetime, timezone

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


def create_test_user(
    admin_token, email, password="SecurePass123", role="USER", is_active=True, age=25
):
    user_data = {
        "email": email,
        "password": password,
        "fullName": "Test User",
        "age": age,
        "region": "RU-MOW",
        "gender": "MALE",
        "maritalStatus": "SINGLE",
        "role": role,
    }
    res = client.post(
        "/users", json=user_data, headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert res.status_code == 201, f"Create user failed: {res.text}"
    return res.json()["id"]


def create_test_rule(admin_token, name, dsl_expression, enabled=True, priority=10):
    rule_data = {
        "name": name + str(datetime.now()),
        "description": f"Rule for {name}",
        "dslExpression": dsl_expression,
        "enabled": enabled,
        "priority": priority,
    }
    res = client.post(
        "/fraud-rules",
        json=rule_data,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 201, f"Create rule failed: {res.text}"
    return res.json()["id"]


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def test_batch_all_success():
    """Тест A: все транзакции успешны (201)"""
    print("🧪 Тест A: все транзакции успешны...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email, age=30)

    batch_data = {
        "items": [
            {
                "userId": user_id,
                "amount": 1000,
                "currency": "RUB",
                "timestamp": utc_now_iso(),
            },
            {
                "userId": user_id,
                "amount": 5000,
                "currency": "USD",
                "timestamp": utc_now_iso(),
            },
        ]
    }

    res = client.post(
        "/transactions/batch",
        json=batch_data,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    data = res.json()
    print(data)
    assert res.status_code == 201

    assert len(data["items"]) == 2
    for item in data["items"]:
        assert "decision" in item
        assert "error" not in item
        assert item["index"] in [0, 1]

    print("   ✅ OK")


def test_batch_partial_success():
    """Тест B: частичный успех (207)"""
    print("🧪 Тест B: частичный успех...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email, age=30)

    batch_data = {
        "items": [
            {
                "userId": user_id,
                "amount": 1000,
                "currency": "RUB",
                "timestamp": utc_now_iso(),
            },
            {
                "userId": user_id,
                "amount": -100,  # Невалидная сумма
                "currency": "RUB",
                "timestamp": utc_now_iso(),
            },
            {
                "userId": user_id,
                "amount": 5000,
                "currency": "EUR",
                "timestamp": utc_now_iso(),
            },
        ]
    }

    res = client.post(
        "/transactions/batch",
        json=batch_data,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    print(res.text)
    data = res.json()
    print(data)
    assert res.status_code == 207

    assert len(data["items"]) == 3

    success_items = [item for item in data["items"] if "decision" in item]
    error_items = [item for item in data["items"] if "error" in item]

    assert len(success_items) == 2
    assert len(error_items) == 1
    assert error_items[0]["index"] == 1
    assert error_items[0]["error"]["code"] == "VALIDATION_FAILED"

    print("   ✅ OK")


def test_batch_isolation():
    """Тест C: изоляция ошибок (успешные не откатываются)"""
    print("🧪 Тест C: изоляция ошибок...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email, age=95)  # Для правила > 90

    # Создаём правило для отклонения
    create_test_rule(
        admin_token, "Old humans risk", "user.age > 90", enabled=True, priority=10
    )

    batch_data = {
        "items": [
            {
                "userId": user_id,
                "amount": 5000,  # APPROVED (но будет DECLINED из-за возраста)
                "currency": "RUB",
                "timestamp": utc_now_iso(),
            },
            {
                "userId": "invalid-uuid-here-123456789",  # Невалидный UUID
                "amount": 1000,
                "currency": "RUB",
                "timestamp": utc_now_iso(),
            },
            {
                "userId": user_id,
                "amount": 15000,  # DECLINED (high amount + возраст)
                "currency": "RUB",
                "timestamp": utc_now_iso(),
            },
        ]
    }

    res = client.post(
        "/transactions/batch",
        json=batch_data,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    print(res.text)
    data = res.json()
    print(json.dumps(data))
    assert res.status_code == 207
    data = res.json()

    # Все три элемента должны быть обработаны
    assert len(data["items"]) == 3

    # Первый: должен быть DECLINED из-за возраста
    assert data["items"][0]["decision"]["transaction"]["status"] == "DECLINED"
    assert data["items"][0]["decision"]["transaction"]["isFraud"] is True

    # Второй: ошибка валидации
    assert "error" in data["items"][1]
    assert data["items"][1]["error"]["code"] in [
        "VALIDATION_FAILED",
        "PROCESSING_ERROR",
    ]

    # Третий: DECLINED из-за high amount и возраста
    assert data["items"][2]["decision"]["transaction"]["status"] == "DECLINED"
    assert data["items"][2]["decision"]["transaction"]["isFraud"] is True

    print("   ✅ OK")


def test_batch_empty_and_max_size():
    """Тест: границы размера массива"""
    print("🧪 Тест: границы размера массива...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email, age=30)

    # Пустой массив (должен быть 422)
    empty_batch = {"items": []}
    res1 = client.post(
        "/transactions/batch",
        json=empty_batch,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    print(res1.text)
    data = res1.json()
    print(data)
    assert res1.status_code == 422

    # Максимальный размер (500)
    large_batch = {
        "items": [
            {
                "userId": user_id,
                "amount": 1000 + i,
                "currency": "RUB",
                "timestamp": utc_now_iso(),
            }
            for i in range(500)
        ]
    }
    res2 = client.post(
        "/transactions/batch",
        json=large_batch,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    print(res2.text)
    data = res2.json()
    print(data)
    assert res2.status_code == 201
    assert len(res2.json()["items"]) == 500

    # Слишком большой массив (501)
    too_large_batch = {
        "items": [
            {
                "userId": user_id,
                "amount": 1000,
                "currency": "RUB",
                "timestamp": utc_now_iso(),
            }
            for _ in range(501)
        ]
    }
    res3 = client.post(
        "/transactions/batch",
        json=too_large_batch,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    print(res3.text)
    data = res3.json()
    print(data)
    assert res3.status_code == 422

    print("   ✅ OK")


if __name__ == "__main__":
    try:
        test_batch_all_success()
        test_batch_partial_success()
        test_batch_isolation()
        test_batch_empty_and_max_size()

        print("\n🎉 Все тесты батч-транзакций пройдены успешно!")
    finally:
        client.close()
