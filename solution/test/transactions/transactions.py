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


def test_case(
    name, url, method, data, headers, expected_status, validate_response=None
):
    print(f"🧪 {name}...")
    if method == "post":
        res = client.post(url, json=data, headers=headers)
    elif method == "get":
        res = client.get(url, headers=headers)
    else:
        raise ValueError(f"Unsupported method: {method}")

    assert (
        res.status_code == expected_status
    ), f"Expected {expected_status}, got {res.status_code}: {res.text}"

    if validate_response:
        validate_response(res.json())

    print("   ✅ OK")
    return res


def run_tests():
    print("🚀 Запуск тестов Transactions...")

    # 1. Получаем токен админа
    admin_token = get_admin_token()

    # 2. Создаём пользователей
    user1_email = make_email()
    user1_id = create_test_user(admin_token, user1_email, is_active=True)
    user1_token = get_user_token(user1_email, "SecurePass123")

    user2_email = make_email()
    user2_id = create_test_user(admin_token, user2_email, is_active=True)
    user2_token = get_user_token(user2_email, "SecurePass123")

    inactive_user_email = make_email()
    inactive_user_id = create_test_user(admin_token, inactive_user_email)
    inactive_user_token = get_user_token(inactive_user_email, "SecurePass123")
    update_test_user(admin_token, inactive_user_id, is_active=False)
    # 3. Создаём правила антифрода
    high_amount_rule_id = create_test_rule(
        admin_token, "High Amount", "amount > 10000", enabled=True, priority=10
    )

    currency_rule_id = create_test_rule(
        admin_token, "Currency Check", "currency = 'USD'", enabled=True, priority=20
    )

    age_rule_id = create_test_rule(
        admin_token, "Young User", "user.age < 21", enabled=True, priority=5
    )

    # --- Тесты создания транзакций ---

    # A1: USER создаёт транзакцию → APPROVED
    tx1 = {
        "amount": 5000,
        "currency": "RUB",
        "timestamp": utc_now_iso(),
        "merchantId": "shop-123",
    }
    res1 = test_case(
        "USER создаёт транзакцию (APPROVED)",
        "/transactions",
        "post",
        tx1,
        {"Authorization": f"Bearer {user1_token}"},
        201,
        lambda r: assert_approved(r, user1_id),
    )
    tx1_id = res1.json()["transaction"]["id"]

    # A2: USER создаёт транзакцию → DECLINED (high amount)
    tx2 = {
        "amount": 15000,
        "currency": "RUB",
        "timestamp": utc_now_iso(),
        "merchantId": "shop-456",
    }
    res2 = test_case(
        "USER создаёт транзакцию (DECLINED - high amount)",
        "/transactions",
        "post",
        tx2,
        {"Authorization": f"Bearer {user1_token}"},
        201,
        lambda r: assert_declined_by_rule(r, user1_id, high_amount_rule_id),
    )
    tx2_id = res2.json()["transaction"]["id"]

    # A3: USER создаёт транзакцию → DECLINED (young user)
    young_user_email = make_email()
    young_user_id = create_test_user(
        admin_token, young_user_email, is_active=True, age=18
    )
    young_user_token = get_user_token(young_user_email, "SecurePass123")

    tx3 = {
        "amount": 5000,
        "currency": "RUB",
        "timestamp": utc_now_iso(),
        "merchantId": "shop-789",
    }
    res3 = test_case(
        "USER создаёт транзакцию (DECLINED - young user)",
        "/transactions",
        "post",
        tx3,
        {"Authorization": f"Bearer {young_user_token}"},
        201,
        lambda r: assert_declined_by_rule(r, young_user_id, age_rule_id),
    )
    tx3_id = res3.json()["transaction"]["id"]

    # B1: USER пытается создать для другого → 403
    tx4 = {
        "userId": user2_id,
        "amount": 1000,
        "currency": "RUB",
        "timestamp": utc_now_iso(),
    }
    test_case(
        "USER пытается создать для другого → 403",
        "/transactions",
        "post",
        tx4,
        {"Authorization": f"Bearer {user1_token}"},
        403,
    )

    # B2: ADMIN создаёт транзакцию для пользователя → APPROVED
    tx5 = {
        "userId": user1_id,
        "amount": 2000,
        "currency": "RUB",
        "timestamp": utc_now_iso(),
    }
    test_case(
        "ADMIN создаёт транзакцию для пользователя",
        "/transactions",
        "post",
        tx5,
        {"Authorization": f"Bearer {admin_token}"},
        201,
        lambda r: assert_approved(r, user1_id),
    )

    # B3: ADMIN без userId → 422
    tx6 = {"amount": 1000, "currency": "RUB", "timestamp": utc_now_iso()}
    test_case(
        "ADMIN без userId → 422",
        "/transactions",
        "post",
        tx6,
        {"Authorization": f"Bearer {admin_token}"},
        422,
    )

    # B4: Транзакция для несуществующего пользователя → 404
    fake_user_id = "00000000-0000-0000-0000-000000000000"
    tx7 = {
        "userId": fake_user_id,
        "amount": 1000,
        "currency": "RUB",
        "timestamp": utc_now_iso(),
    }
    test_case(
        "Транзакция для несуществующего пользователя → 404",
        "/transactions",
        "post",
        tx7,
        {"Authorization": f"Bearer {admin_token}"},
        404,
    )

    # B5: Транзакция для неактивного пользователя → 403
    tx8 = {
        "userId": inactive_user_id,
        "amount": 1000,
        "currency": "RUB",
        "timestamp": utc_now_iso(),
    }
    test_case(
        "Транзакция для неактивного пользователя → 403",
        "/transactions",
        "post",
        tx8,
        {"Authorization": f"Bearer {admin_token}"},
        403,
    )

    # --- Тесты получения транзакций ---

    # C1: Получение своей транзакции → 200
    test_case(
        "Получение своей транзакции",
        f"/transactions/{tx1_id}",
        "get",
        None,
        {"Authorization": f"Bearer {user1_token}"},
        200,
    )

    # C2: USER получает чужую транзакцию → 403
    test_case(
        "USER получает чужую транзакцию → 403",
        f"/transactions/{tx2_id}",
        "get",
        None,
        {"Authorization": f"Bearer {user2_token}"},
        403,
    )

    # C3: ADMIN получает любую транзакцию → 200
    test_case(
        "ADMIN получает транзакцию",
        f"/transactions/{tx1_id}",
        "get",
        None,
        {"Authorization": f"Bearer {admin_token}"},
        200,
    )

    # C4: Несуществующая транзакция → 404
    test_case(
        "Несуществующая транзакция → 404",
        "/transactions/00000000-0000-0000-0000-000000000000",
        "get",
        None,
        {"Authorization": f"Bearer {admin_token}"},
        404,
    )

    # --- Тесты списка транзакций ---

    # D1: USER получает свой список → 200
    res = client.get(
        "/transactions", headers={"Authorization": f"Bearer {user1_token}"}
    )
    assert res.status_code == 200
    transactions = res.json()
    assert len(transactions) >= 2
    for tx in transactions:
        assert tx["transaction"]["userId"] == user1_id

    # D2: ADMIN получает список с фильтрацией по userId → 200
    res = client.get(
        f"/transactions?userId={user1_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200
    transactions = res.json()
    assert len(transactions) >= 2
    for tx in transactions:
        assert tx["transaction"]["userId"] == user1_id

    # D3: Фильтрация по статусу DECLINED
    res = client.get(
        "/transactions?status=DECLINED",
        headers={"Authorization": f"Bearer {user1_token}"},
    )
    assert res.status_code == 200
    transactions = res.json()
    assert len(transactions) >= 1
    for tx in transactions:
        assert tx["transaction"]["status"] == "DECLINED"

    # D4: Фильтрация по isFraud=true
    res = client.get(
        "/transactions?isFraud=true", headers={"Authorization": f"Bearer {user1_token}"}
    )
    assert res.status_code == 200
    transactions = res.json()
    assert len(transactions) >= 1
    for tx in transactions:
        assert tx["transaction"]["isFraud"] is True

    # D5: Фильтрация по периоду
    past_time = (
        (datetime.now(timezone.utc) - timedelta(hours=1))
        .isoformat()
        .replace("+00:00", "Z")
    )
    future_time = (
        (datetime.now(timezone.utc) + timedelta(minutes=1))
        .isoformat()
        .replace("+00:00", "Z")
    )

    res = client.get(
        f"/transactions?from={past_time}&to={future_time}",
        headers={"Authorization": f"Bearer {user1_token}"},
    )
    assert res.status_code == 200
    transactions = res.json()
    assert len(transactions) >= 2

    # D6: Пагинация
    res = client.get(
        "/transactions?page=0&size=1",
        headers={"Authorization": f"Bearer {user1_token}"},
    )
    assert res.status_code == 200
    transactions = res.json()
    assert len(transactions) == 1

    print("\n🎉 Все тесты пройдены успешно!")


def assert_approved(response, expected_user_id):
    tx = response["transaction"]
    assert tx["status"] == "APPROVED"
    assert tx["isFraud"] is False
    assert tx["userId"] == expected_user_id
    assert len(response["ruleResults"]) >= 1

    # Проверяем, что все правила имеют description
    for rule in response["ruleResults"]:
        assert isinstance(rule["description"], str)
        assert len(rule["description"]) > 0
        assert rule["matched"] is False


def assert_declined_by_rule(response, expected_user_id, expected_rule_id):
    tx = response["transaction"]
    print(tx)
    assert tx["status"] == "DECLINED"
    assert tx["isFraud"] is True
    assert tx["userId"] == expected_user_id
    assert len(response["ruleResults"]) >= 1

    # Проверяем, что хотя бы одно правило сработало
    matched_rules = [r for r in response["ruleResults"] if r["matched"]]
    assert len(matched_rules) >= 1
    assert any(r["ruleId"] == expected_rule_id for r in matched_rules)

    # Проверяем description для всех правил
    for rule in response["ruleResults"]:
        assert isinstance(rule["description"], str)
        assert len(rule["description"]) > 0


if __name__ == "__main__":
    try:
        run_tests()
    finally:
        client.close()
