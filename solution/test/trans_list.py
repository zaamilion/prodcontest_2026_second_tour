import httpx
import os
from datetime import datetime, timezone, timedelta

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


def create_test_user(admin_token, email, password="SecurePass123", role="USER", age=25):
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


def update_test_user(admin_token, id, role="USER", is_active=True, age=25):
    user_data = {
        "fullName": "Test User",
        "age": age,
        "region": "RU-MOW",
        "gender": "MALE",
        "maritalStatus": "SINGLE",
        "role": role,
        "isActive": is_active,
    }
    res = client.put(
        f"/users/{id}",
        json=user_data,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200, f"Create user failed: {res.text}"
    return res.json()["id"]


def create_test_rule(admin_token, name, dsl_expression, enabled=True, priority=10):
    rule_data = {
        "name": name,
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


def test_get_all_transactions():
    """Тест: получение всех транзакций с правильной структурой ответа"""
    print("🧪 Тест: получение всех транзакций...")

    admin_token = get_admin_token()

    # Создаём двух пользователей
    user1_email = make_email()
    user1_id = create_test_user(admin_token, user1_email)
    user1_token = get_user_token(user1_email, "SecurePass123")

    user2_email = make_email()
    user2_id = create_test_user(admin_token, user2_email)
    user2_token = get_user_token(user2_email, "SecurePass123")

    # Создаём правило для отклонения
    high_amount_rule_id = create_test_rule(
        admin_token,
        "High Amount" + str(datetime.now()),
        "amount > 10000",
        enabled=True,
        priority=10,
    )

    # Создаём транзакции
    tx1 = create_transaction(
        user1_token,
        {
            "amount": 15000,  # Будет DECLINED
            "currency": "RUB",
            "timestamp": utc_now_iso(),
            "merchantId": "shop-123",
        },
    )

    tx2 = create_transaction(
        user2_token,
        {
            "amount": 15000,  # Будет DECLINED
            "currency": "RUB",
            "timestamp": utc_now_iso(),
            "merchantId": "shop-456",
        },
    )

    tx3 = create_transaction(
        user2_token,
        {
            "amount": 5000,  # Будет APPROVED
            "currency": "RUB",
            "timestamp": utc_now_iso(),
            "merchantId": "shop-789",
        },
    )

    # Получаем все транзакции как ADMIN
    res = client.get(
        "/transactions", headers={"Authorization": f"Bearer {admin_token}"}
    )

    assert res.status_code == 200
    data = res.json()

    # Проверяем структуру ответа
    assert "items" in data
    assert "page" in data
    assert "size" in data
    assert "total" in data

    assert isinstance(data["items"], list)
    assert len(data["items"]) >= 3
    assert data["page"] == 0
    assert data["size"] == 20
    assert data["total"] >= 3

    # Проверяем содержимое транзакций (БЕЗ вложенного "transaction")
    transaction_ids = {tx["id"] for tx in data["items"]}
    expected_ids = {
        tx1["transaction"]["id"],
        tx2["transaction"]["id"],
        tx3["transaction"]["id"],
    }
    assert expected_ids.issubset(transaction_ids)

    # Проверяем статусы
    statuses = [tx["status"] for tx in data["items"]]
    assert "DECLINED" in statuses
    assert "APPROVED" in statuses

    print("   ✅ OK")


def test_user_sees_only_own_transactions():
    """Тест: USER видит только свои транзакции"""
    print("🧪 Тест: USER видит только свои транзакции...")

    admin_token = get_admin_token()

    # Создаём двух пользователей
    user1_email = make_email()
    user1_id = create_test_user(admin_token, user1_email)
    user1_token = get_user_token(user1_email, "SecurePass123")

    user2_email = make_email()
    user2_id = create_test_user(admin_token, user2_email)
    user2_token = get_user_token(user2_email, "SecurePass123")

    # Создаём транзакции
    create_transaction(
        user1_token,
        {
            "amount": 5000,
            "currency": "RUB",
            "timestamp": utc_now_iso(),
            "merchantId": "shop-123",
        },
    )

    create_transaction(
        user2_token,
        {
            "amount": 5000,
            "currency": "RUB",
            "timestamp": utc_now_iso(),
            "merchantId": "shop-456",
        },
    )

    # USER1 получает свои транзакции
    res1 = client.get(
        "/transactions", headers={"Authorization": f"Bearer {user1_token}"}
    )
    assert res1.status_code == 200
    data1 = res1.json()

    # Проверяем, что все транзакции принадлежат user1
    for tx in data1["items"]:
        assert tx["userId"] == user1_id

    # USER2 получает свои тransactions
    res2 = client.get(
        "/transactions", headers={"Authorization": f"Bearer {user2_token}"}
    )
    assert res2.status_code == 200
    data2 = res2.json()

    # Проверяем, что все транзакции принадлежат user2
    for tx in data2["items"]:
        assert tx["userId"] == user2_id

    print("   ✅ OK")


def test_filter_by_status():
    """Тест: фильтрация по статусу"""
    print("🧪 Тест: фильтрация по статусу...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email)
    user_token = get_user_token(user_email, "SecurePass123")

    # Создаём правило для отклонения
    create_test_rule(
        admin_token,
        "High Amount" + str(datetime.now()),
        "amount > 10000",
        enabled=True,
        priority=10,
    )

    # Создаём транзакции
    create_transaction(
        user_token,
        {
            "amount": 15000,  # DECLINED
            "currency": "RUB",
            "timestamp": utc_now_iso(),
            "merchantId": "shop-123",
        },
    )

    create_transaction(
        user_token,
        {
            "amount": 5000,  # APPROVED
            "currency": "RUB",
            "timestamp": utc_now_iso(),
            "merchantId": "shop-456",
        },
    )

    # Фильтр по DECLINED
    res_declined = client.get(
        "/transactions?status=DECLINED",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert res_declined.status_code == 200
    data_declined = res_declined.json()

    assert len(data_declined["items"]) >= 1
    for tx in data_declined["items"]:
        assert tx["status"] == "DECLINED"

    # Фильтр по APPROVED
    res_approved = client.get(
        "/transactions?status=APPROVED",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert res_approved.status_code == 200
    data_approved = res_approved.json()

    assert len(data_approved["items"]) >= 1
    for tx in data_approved["items"]:
        assert tx["status"] == "APPROVED"

    print("   ✅ OK")


def test_filter_by_is_fraud():
    """Тест: фильтрация по isFraud"""
    print("🧪 Тест: фильтрация по isFraud...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email)
    user_token = get_user_token(user_email, "SecurePass123")

    # Создаём правило для отклонения
    create_test_rule(
        admin_token,
        "High Amount" + str(datetime.now()),
        "amount > 10000",
        enabled=True,
        priority=10,
    )

    # Создаём транзакции
    create_transaction(
        user_token,
        {
            "amount": 15000,  # isFraud=true
            "currency": "RUB",
            "timestamp": utc_now_iso(),
            "merchantId": "shop-123",
        },
    )

    create_transaction(
        user_token,
        {
            "amount": 5000,  # isFraud=false
            "currency": "RUB",
            "timestamp": utc_now_iso(),
            "merchantId": "shop-456",
        },
    )

    # Фильтр по isFraud=true
    res_fraud = client.get(
        "/transactions?isFraud=true", headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res_fraud.status_code == 200
    data_fraud = res_fraud.json()

    assert len(data_fraud["items"]) >= 1
    for tx in data_fraud["items"]:
        assert tx["isFraud"] is True

    # Фильтр по isFraud=false
    res_not_fraud = client.get(
        "/transactions?isFraud=false", headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res_not_fraud.status_code == 200
    data_not_fraud = res_not_fraud.json()

    assert len(data_not_fraud["items"]) >= 1
    for tx in data_not_fraud["items"]:
        assert tx["isFraud"] is False

    print("   ✅ OK")


def test_pagination():
    """Тест: пагинация"""
    print("🧪 Тест: пагинация...")

    admin_token = get_admin_token()
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email)
    user_token = get_user_token(user_email, "SecurePass123")

    # Создаём 5 транзакций
    for i in range(5):
        create_transaction(
            user_token,
            {
                "amount": 1000 + i * 100,
                "currency": "RUB",
                "timestamp": utc_now_iso(),
                "merchantId": f"shop-{i}",
            },
        )

    # Первая страница (size=2)
    res1 = client.get(
        "/transactions?page=0&size=2", headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res1.status_code == 200
    data1 = res1.json()

    assert len(data1["items"]) == 2
    assert data1["page"] == 0
    assert data1["size"] == 2
    assert data1["total"] == 5

    # Вторая страница (size=2)
    res2 = client.get(
        "/transactions?page=1&size=2", headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res2.status_code == 200
    data2 = res2.json()

    assert len(data2["items"]) == 2
    assert data2["page"] == 1
    assert data2["size"] == 2
    assert data2["total"] == 5

    # Третья страница (size=2) - последняя запись
    res3 = client.get(
        "/transactions?page=2&size=2", headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res3.status_code == 200
    data3 = res3.json()

    assert len(data3["items"]) == 1
    assert data3["page"] == 2
    assert data3["size"] == 2
    assert data3["total"] == 5

    print("   ✅ OK")


if __name__ == "__main__":
    try:
        test_get_all_transactions()
        test_user_sees_only_own_transactions()
        test_filter_by_status()
        test_filter_by_is_fraud()
        test_pagination()
        print("\n🎉 Все тесты получения транзакций пройдены успешно!")
    finally:
        client.close()
