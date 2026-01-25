import httpx
from datetime import datetime, timezone, timedelta

BASE_URL = "http://localhost:8080/api/v1"
client = httpx.Client(base_url=BASE_URL)


def get_admin_token():
    res = client.post(
        "/auth/login", json={"email": "admin@mail.ru", "password": "123123123aA!"}
    )
    assert res.status_code == 200
    return res.json()["accessToken"]


def create_test_setup(admin_token):
    """Создаём правила и транзакции для тестирования"""
    # Создаём пользователей
    users = []
    for i in range(5):
        user_res = client.post(
            "/users",
            json={
                "email": f"ruleuser{i}@test.com",
                "password": "SecurePass123",
                "fullName": f"Rule User {i}",
                "age": 25 + i,
                "region": "RU-MOW",
                "gender": "MALE",
                "maritalStatus": "SINGLE",
                "role": "USER",
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )

        users.append(user_res.json()["id"])

    # Создаём правила
    rule1_res = client.post(
        "/fraud-rules",
        json={
            "name": "High Amount Rule",
            "description": "Block high amounts",
            "dslExpression": "amount > 10000",
            "enabled": True,
            "priority": 10,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    rule1_id = rule1_res.json()["id"]

    rule2_res = client.post(
        "/fraud-rules",
        json={
            "name": "Young User Rule",
            "description": "Block young users",
            "dslExpression": "user.age < 21",
            "enabled": True,
            "priority": 5,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    rule2_id = rule2_res.json()["id"]

    # Получаем токены пользователей
    tokens = []
    for i in range(5):
        login_res = client.post(
            "/auth/login",
            json={"email": f"ruleuser{i}@test.com", "password": "SecurePass123"},
        )
        tokens.append(login_res.json()["accessToken"])

    # Создаём транзакции
    now = datetime.now(timezone.utc)
    test_time = now.isoformat().replace("+00:00", "Z")

    # High amount transactions (сработает правило 1)
    for i in range(8):
        client.post(
            "/transactions",
            json={
                "amount": 15000,
                "currency": "RUB",
                "timestamp": test_time,
                "merchantId": f"shop-{i % 3}",
            },
            headers={"Authorization": f"Bearer {tokens[i % 5]}"},
        )

    # Young user transaction (сработает правило 2)
    young_user_res = client.post(
        "/users",
        json={
            "email": "young@test.com",
            "password": "SecurePass123",
            "fullName": "Young User",
            "age": 18,
            "region": "RU-MOW",
            "gender": "MALE",
            "maritalStatus": "SINGLE",
            "role": "USER",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    young_user_id = young_user_res.json()["id"]

    login_res = client.post(
        "/auth/login", json={"email": "young@test.com", "password": "SecurePass123"}
    )
    young_token = login_res.json()["accessToken"]

    client.post(
        "/transactions",
        json={
            "amount": 5000,
            "currency": "RUB",
            "timestamp": test_time,
            "merchantId": "shop-young",
        },
        headers={"Authorization": f"Bearer {young_token}"},
    )

    return rule1_id, rule2_id, users


def test_rules_match_stats_basic():
    """Тест: базовая статистика правил"""
    admin_token = get_admin_token()
    rule1_id, rule2_id, users = create_test_setup(admin_token)

    now = datetime.now(timezone.utc)
    from_time = (now - timedelta(days=1)).isoformat().replace("+00:00", "Z")
    to_time = now.isoformat().replace("+00:00", "Z")

    res = client.get(
        f"/stats/rules/matches?from={from_time}&to={to_time}&top=10",
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert res.status_code == 200
    data = res.json()

    assert "items" in data
    assert len(data["items"]) >= 2

    # Находим правило High Amount
    high_rule = next(
        (item for item in data["items"] if item["ruleId"] == rule1_id), None
    )
    assert high_rule is not None
    assert high_rule["matches"] == 8
    assert high_rule["uniqueUsers"] >= 1
    assert high_rule["uniqueMerchants"] >= 1
    assert high_rule["shareOfDeclines"] > 0.5  # Должно быть ~8/9

    # Находим правило Young User
    young_rule = next(
        (item for item in data["items"] if item["ruleId"] == rule2_id), None
    )
    assert young_rule is not None
    assert young_rule["matches"] == 1
    assert young_rule["uniqueUsers"] == 1
    assert young_rule["shareOfDeclines"] > 0.1  # Должно быть ~1/9


def test_rules_match_stats_permissions():
    """Тест: права доступа"""
    admin_token = get_admin_token()

    # Создаём обычного пользователя
    user_res = client.post(
        "/auth/register",
        json={
            "email": "rulesuser@test.com",
            "password": "SecurePass123",
            "fullName": "Rules User",
        },
    )
    login_res = client.post(
        "/auth/login", json={"email": "rulesuser@test.com", "password": "SecurePass123"}
    )
    user_token = login_res.json()["accessToken"]

    res = client.get(
        "/stats/rules/matches", headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res.status_code == 403


def test_rules_match_stats_validation():
    """Тест: валидация параметров"""
    admin_token = get_admin_token()

    now = datetime.now(timezone.utc)

    # Период > 90 дней
    long_from = (now - timedelta(days=91)).isoformat().replace("+00:00", "Z")
    long_to = now.isoformat().replace("+00:00", "Z")

    res = client.get(
        f"/stats/rules/matches?from={long_from}&to={long_to}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 422

    # from >= to
    res2 = client.get(
        f"/stats/rules/matches?from={long_to}&to={long_from}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res2.status_code == 422


if __name__ == "__main__":
    try:
        test_rules_match_stats_basic()
        test_rules_match_stats_permissions()
        test_rules_match_stats_validation()
        print("✅ Все тесты статистики правил пройдены!")
    finally:
        client.close()
