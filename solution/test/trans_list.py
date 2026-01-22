import httpx
import os
from datetime import datetime, timezone, timedelta
import json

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


def create_transaction(token, transaction_data):
    res = client.post(
        "/transactions",
        json=transaction_data,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 201, f"Create transaction failed: {res.text}"
    return res.json()


# === ТЕСТЫ СОЗДАНИЯ ТРАНЗАКЦИЙ ===


def test_create_transaction_approved():
    """Тест: создание APPROVED транзакции"""
    print("🧪 Тест: создание APPROVED транзакции...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email, is_active=True)
    user_token = get_user_token(user_email, "SecurePass123")

    tx_data = {
        "amount": 5000,
        "currency": "RUB",
        "timestamp": utc_now_iso(),
        "merchantId": "shop-123",
        "metadata": {"cartSize": 3, "source": "mobile"},
    }

    res = client.post(
        "/transactions", json=tx_data, headers={"Authorization": f"Bearer {user_token}"}
    )
    print(res.text)
    assert res.status_code == 201
    data = res.json()

    # Проверяем структуру транзакции
    tx = data["transaction"]
    assert tx["status"] == "APPROVED"
    assert tx["isFraud"] is False
    assert tx["userId"] == user_id
    assert tx["amount"] == 5000
    assert tx["currency"] == "RUB"
    assert tx["timestamp"] == tx_data["timestamp"]
    assert tx["metadata"] == tx_data["metadata"]
    assert tx["merchantId"] == "shop-123"

    # Проверяем ruleResults
    assert len(data["ruleResults"]) >= 0  # может быть пусто если нет правил

    print("   ✅ OK")


def test_create_transaction_declined():
    """Тест: создание DECLINED транзакции"""
    print("🧪 Тест: создание DECLINED транзакции...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email, is_active=True)
    user_token = get_user_token(user_email, "SecurePass123")

    # Создаём правило для отклонения
    rule_id = create_test_rule(
        admin_token, "High Amount", "amount > 10000", enabled=True, priority=10
    )

    tx_data = {
        "amount": 15000,
        "currency": "RUB",
        "timestamp": utc_now_iso(),
        "merchantId": "shop-456",
        "metadata": {"highValue": True},
    }

    res = client.post(
        "/transactions", json=tx_data, headers={"Authorization": f"Bearer {user_token}"}
    )

    assert res.status_code == 201
    data = res.json()

    tx = data["transaction"]
    assert tx["status"] == "DECLINED"
    assert tx["isFraud"] is True
    assert tx["amount"] == 15000
    assert tx["timestamp"] == tx_data["timestamp"]
    assert tx["metadata"] == tx_data["metadata"]

    # Проверяем ruleResults
    assert len(data["ruleResults"]) >= 1
    matched_rules = [r for r in data["ruleResults"] if r["matched"]]
    assert len(matched_rules) >= 1
    assert any(r["ruleId"] == rule_id for r in matched_rules)

    print("   ✅ OK")


def test_user_cannot_create_for_other():
    """Тест: USER не может создать транзакцию для другого"""
    print("🧪 Тест: USER не может создать для другого...")

    admin_token = get_admin_token()
    user1_email = make_email()
    user1_id = create_test_user(admin_token, user1_email, is_active=True)
    user1_token = get_user_token(user1_email, "SecurePass123")

    user2_email = make_email()
    user2_id = create_test_user(admin_token, user2_email, is_active=True)

    tx_data = {
        "userId": user2_id,
        "amount": 1000,
        "currency": "RUB",
        "timestamp": utc_now_iso(),
    }

    res = client.post(
        "/transactions",
        json=tx_data,
        headers={"Authorization": f"Bearer {user1_token}"},
    )

    assert res.status_code == 403

    print("   ✅ OK")


def test_admin_can_create_for_any_user():
    """Тест: ADMIN может создать транзакцию для любого пользователя"""
    print("🧪 Тест: ADMIN создаёт для любого пользователя...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email, is_active=True)

    tx_data = {
        "userId": user_id,
        "amount": 2000,
        "currency": "USD",
        "timestamp": utc_now_iso(),
        "metadata": {"adminCreated": True},
    }

    res = client.post(
        "/transactions",
        json=tx_data,
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert res.status_code == 201
    data = res.json()

    assert data["transaction"]["userId"] == user_id
    assert data["transaction"]["metadata"] == tx_data["metadata"]

    print("   ✅ OK")


# === ТЕСТЫ ПОЛУЧЕНИЯ ТРАНЗАКЦИЙ ===


def test_get_transaction_by_id():
    """Тест: получение транзакции по ID"""
    print("🧪 Тест: получение транзакции по ID...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email, is_active=True)
    user_token = get_user_token(user_email, "SecurePass123")

    tx_data = {
        "amount": 3000,
        "currency": "EUR",
        "timestamp": utc_now_iso(),
        "merchantId": "shop-789",
        "metadata": {"test": "value"},
    }

    created_tx = create_transaction(user_token, tx_data)
    tx_id = created_tx["transaction"]["id"]

    # Получаем транзакцию
    res = client.get(
        f"/transactions/{tx_id}", headers={"Authorization": f"Bearer {user_token}"}
    )
    print(res.text)
    assert res.status_code == 200
    data = res.json()

    tx = data["transaction"]
    assert tx["id"] == tx_id
    assert tx["amount"] == 3000
    assert tx["currency"] == "EUR"
    assert tx["timestamp"] == tx_data["timestamp"]
    assert tx["metadata"] == tx_data["metadata"]
    assert len(data["ruleResults"]) >= 0

    print("   ✅ OK")


def test_user_cannot_get_other_transaction():
    """Тест: USER не может получить чужую транзакцию"""
    print("🧪 Тест: USER не может получить чужую транзакцию...")

    admin_token = get_admin_token()
    user1_email = make_email()
    user1_id = create_test_user(admin_token, user1_email, is_active=True)
    user1_token = get_user_token(user1_email, "SecurePass123")

    user2_email = make_email()
    user2_id = create_test_user(admin_token, user2_email, is_active=True)
    user2_token = get_user_token(user2_email, "SecurePass123")

    tx_data = {"amount": 1000, "currency": "RUB", "timestamp": utc_now_iso()}

    created_tx = create_transaction(user1_token, tx_data)
    tx_id = created_tx["transaction"]["id"]

    # USER2 пытается получить транзакцию USER1
    res = client.get(
        f"/transactions/{tx_id}", headers={"Authorization": f"Bearer {user2_token}"}
    )

    assert res.status_code == 403

    print("   ✅ OK")


# === ТЕСТЫ СПИСКА ТРАНЗАКЦИЙ ===


def test_get_transactions_list():
    """Тест: получение списка транзакций"""
    print("🧪 Тест: получение списка транзакций...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email, is_active=True)
    user_token = get_user_token(user_email, "SecurePass123")

    # Создаём правило для отклонения
    create_test_rule(
        admin_token, "High Amount", "amount > 10000", enabled=True, priority=10
    )

    # Создаём транзакции
    tx1_data = {
        "amount": 15000,
        "currency": "RUB",
        "timestamp": utc_now_iso(),
        "merchantId": "shop-1",
        "metadata": {"type": "declined"},
    }

    tx2_data = {
        "amount": 5000,
        "currency": "USD",
        "timestamp": utc_now_iso(),
        "merchantId": "shop-2",
        "metadata": {"type": "approved"},
    }

    tx1 = create_transaction(user_token, tx1_data)
    tx2 = create_transaction(user_token, tx2_data)

    # Получаем список
    res = client.get("/transactions", headers={"Authorization": f"Bearer {user_token}"})

    assert res.status_code == 200
    data = res.json()

    assert "items" in data
    assert "page" in data
    assert "size" in data
    assert "total" in data

    items = data["items"]
    assert len(items) >= 2

    # Проверяем наличие timestamp и metadata
    for item in items:
        assert "timestamp" in item
        assert "metadata" in item
        assert isinstance(item["timestamp"], str)

    # Проверяем сортировку по timestamp DESC
    timestamps = [item["timestamp"] for item in items[:2]]
    # Должно быть в порядке убывания (новые первыми)
    assert timestamps[0] >= timestamps[1]

    print("   ✅ OK")


def test_filter_by_timestamp_period():
    """Тест: фильтрация по периоду времени"""
    print("🧪 Тест: фильтрация по периоду времени...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email, is_active=True)
    user_token = get_user_token(user_email, "SecurePass123")

    # Создаём транзакции в разное время
    past_time = (
        (datetime.now(timezone.utc) - timedelta(hours=2))
        .isoformat()
        .replace("+00:00", "Z")
    )
    future_time = (
        (datetime.now(timezone.utc) + timedelta(minutes=1))
        .isoformat()
        .replace("+00:00", "Z")
    )

    tx_past = create_transaction(
        user_token,
        {
            "amount": 1000,
            "currency": "RUB",
            "timestamp": past_time,
            "merchantId": "past-shop",
        },
    )

    tx_future = create_transaction(
        user_token,
        {
            "amount": 2000,
            "currency": "USD",
            "timestamp": future_time,
            "merchantId": "future-shop",
        },
    )

    # Фильтр по периоду
    from_time = (
        (datetime.now(timezone.utc) - timedelta(hours=1))
        .isoformat()
        .replace("+00:00", "Z")
    )
    to_time = (
        (datetime.now(timezone.utc) + timedelta(hours=1))
        .isoformat()
        .replace("+00:00", "Z")
    )

    res = client.get(
        f"/transactions?from={from_time}&to={to_time}",
        headers={"Authorization": f"Bearer {user_token}"},
    )

    assert res.status_code == 200
    data = res.json()

    # Должна быть только будущая транзакция (прошлая вне периода)
    filtered_ids = {tx["id"] for tx in data["items"]}
    assert tx_future["transaction"]["id"] in filtered_ids
    assert tx_past["transaction"]["id"] not in filtered_ids

    print("   ✅ OK")


def test_pagination_with_timestamp_sorting():
    """Тест: пагинация с сортировкой по timestamp"""
    print("🧪 Тест: пагинация с сортировкой по timestamp...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email, is_active=True)
    user_token = get_user_token(user_email, "SecurePass123")

    # Создаём 3 транзакции с разным временем
    times = []
    for i in range(3):
        time_val = (
            (datetime.now(timezone.utc) - timedelta(seconds=i * 10))
            .isoformat()
            .replace("+00:00", "Z")
        )
        times.append(time_val)
        create_transaction(
            user_token,
            {
                "amount": 1000 + i * 100,
                "currency": "RUB",
                "timestamp": time_val,
                "merchantId": f"shop-{i}",
            },
        )

    # Получаем первую страницу
    res = client.get(
        "/transactions?page=0&size=2", headers={"Authorization": f"Bearer {user_token}"}
    )

    assert res.status_code == 200
    data = res.json()

    items = data["items"]
    assert len(items) == 2

    # Проверяем сортировку: самые новые первыми
    item_times = [item["timestamp"] for item in items]
    assert item_times[0] >= item_times[1]  # новее или равно

    print("   ✅ OK")


# === ТЕСТЫ ВАЛИДАЦИИ ===


def test_validation_missing_timestamp():
    """Тест: отсутствует обязательное поле timestamp"""
    print("🧪 Тест: отсутствует timestamp...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email, is_active=True)
    user_token = get_user_token(user_email, "SecurePass123")

    tx_data = {
        "amount": 1000,
        "currency": "RUB",
        # timestamp отсутствует!
    }

    res = client.post(
        "/transactions", json=tx_data, headers={"Authorization": f"Bearer {user_token}"}
    )

    assert res.status_code == 422
    data = res.json()
    assert data["code"] == "VALIDATION_FAILED"

    # Ищем ошибку для timestamp
    timestamp_error = next(
        (e for e in data["fieldErrors"] if e["field"] == "timestamp"), None
    )
    assert timestamp_error is not None

    print("   ✅ OK")


def test_validation_invalid_timestamp_future():
    """Тест: timestamp слишком далеко в будущем"""
    print("🧪 Тест: timestamp в далёком будущем...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email, is_active=True)
    user_token = get_user_token(user_email, "SecurePass123")

    # Timestamp на 10 минут в будущее
    future_time = (
        (datetime.now(timezone.utc) + timedelta(minutes=10))
        .isoformat()
        .replace("+00:00", "Z")
    )

    tx_data = {"amount": 1000, "currency": "RUB", "timestamp": future_time}

    res = client.post(
        "/transactions", json=tx_data, headers={"Authorization": f"Bearer {user_token}"}
    )

    assert res.status_code == 422
    data = res.json()
    assert data["code"] == "VALIDATION_FAILED"

    print("   ✅ OK")


def test_validation_metadata_as_object():
    """Тест: metadata как объект"""
    print("🧪 Тест: metadata как объект...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email, is_active=True)
    user_token = get_user_token(user_email, "SecurePass123")

    tx_data = {
        "amount": 1000,
        "currency": "RUB",
        "timestamp": utc_now_iso(),
        "metadata": {
            "nested": {"value": "test"},
            "array": [1, 2, 3],
            "number": 42,
            "boolean": True,
        },
    }

    res = client.post(
        "/transactions", json=tx_data, headers={"Authorization": f"Bearer {user_token}"}
    )

    assert res.status_code == 201
    data = res.json()

    assert data["transaction"]["metadata"] == tx_data["metadata"]

    print("   ✅ OK")


if __name__ == "__main__":
    try:
        # Тесты создания
        test_create_transaction_approved()
        test_create_transaction_declined()
        test_user_cannot_create_for_other()
        test_admin_can_create_for_any_user()

        # Тесты получения по ID
        test_get_transaction_by_id()
        test_user_cannot_get_other_transaction()

        # Тесты списка
        test_get_transactions_list()
        test_filter_by_timestamp_period()
        test_pagination_with_timestamp_sorting()

        # Тесты валидации
        test_validation_missing_timestamp()
        test_validation_invalid_timestamp_future()
        test_validation_metadata_as_object()

        print("\n🎉 Все тесты транзакций пройдены успешно!")
    finally:
        client.close()
