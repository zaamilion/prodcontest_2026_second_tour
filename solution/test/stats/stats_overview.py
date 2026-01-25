import httpx
import os
from datetime import datetime, timezone, timedelta
import uuid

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


def test_stats_overview_comprehensive():
    """Мощный интеграционный тест: создание данных → проверка статистики"""
    print("🧪 Мощный тест статистики: создание данных и проверка расчётов...")

    admin_token = get_admin_token()

    # 1. Создаём пользователей
    user1_email = make_email()
    user1_id = create_test_user(admin_token, user1_email, age=30)
    user1_token = get_user_token(user1_email, "SecurePass123")

    user2_email = make_email()
    user2_id = create_test_user(admin_token, user2_email, age=95)  # Для правила > 90
    user2_token = get_user_token(user2_email, "SecurePass123")

    # 2. Создаём фрод-правила
    high_amount_rule = create_test_rule(
        admin_token, "High Amount", "amount > 10000", enabled=True, priority=10
    )

    old_user_rule = create_test_rule(
        admin_token, "Old User Risk", "user.age > 90", enabled=True, priority=5
    )

    # 3. Определяем период для теста
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(days=7)  # Последние 7 дней

    start_iso = start_time.isoformat().replace("+00:00", "Z")
    end_iso = end_time.isoformat().replace("+00:00", "Z")

    # 4. Создаём транзакции в заданном периоде
    transactions_data = []

    # APPROVED транзакции (user1)
    for i in range(8):  # 8 APPROVED
        tx = {
            "amount": 5000 + i * 100,
            "currency": "RUB",
            "timestamp": start_iso,
            "merchantId": "shop-approved",
            "merchantCategoryCode": "5411",
        }
        result = create_transaction(user1_token, tx)
        transactions_data.append(("APPROVED", "shop-approved", 5411, 5000 + i * 100))

    # DECLINED транзакции из-за high amount (user1)
    for i in range(3):  # 3 DECLINED (high amount)
        tx = {
            "amount": 15000 + i * 1000,
            "currency": "RUB",
            "timestamp": start_iso,
            "merchantId": "shop-high-risk",
            "merchantCategoryCode": "7995",
        }
        result = create_transaction(user1_token, tx)
        transactions_data.append(("DECLINED", "shop-high-risk", 7995, 15000 + i * 1000))

    # DECLINED транзакции из-за возраста (user2)
    for i in range(4):  # 4 DECLINED (old user)
        tx = {
            "amount": 2000 + i * 500,
            "currency": "USD",
            "timestamp": start_iso,
            "merchantId": "shop-old-risk",
            "merchantCategoryCode": "4814",
        }
        result = create_transaction(user2_token, tx)
        transactions_data.append(("DECLINED", "shop-old-risk", 4814, 2000 + i * 500))

    # Транзакции вне периода (должны игнорироваться)
    # Транзакции ДО периода (должны игнорироваться)
    before_period_time = (
        (start_time - timedelta(days=1)).isoformat().replace("+00:00", "Z")
    )
    before_tx = {
        "amount": 1000,
        "currency": "RUB",
        "timestamp": before_period_time,
        "merchantId": "shop-before-period",
    }
    create_transaction(user1_token, before_tx)

    # Транзакции ПОСЛЕ периода (должны игнорироваться)
    after_period_time = (
        (end_time + timedelta(minutes=1)).isoformat().replace("+00:00", "Z")
    )
    after_tx = {
        "amount": 2000,
        "currency": "USD",
        "timestamp": after_period_time,
        "merchantId": "shop-after-period",
    }
    create_transaction(user1_token, after_tx)

    # 5. Получаем статистику
    print(f"📊 Запрашиваем статистику за период: {start_iso} → {end_iso}")

    res = client.get(
        f"/stats/overview?from={start_iso}&to={end_iso}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert res.status_code == 200, f"Stats request failed: {res.text}"
    stats = res.json()

    # 6. Проверяем расчёты
    print(f"🔍 Анализируем результаты...")

    # Общее количество транзакций в периоде
    expected_volume = 8 + 3 + 4  # 15 транзакций
    assert (
        stats["volume"] == expected_volume
    ), f"Expected volume {expected_volume}, got {stats['volume']}"

    # GMV (Gross Merchandise Value)
    expected_gmv = sum(tx[3] for tx in transactions_data)
    assert (
        abs(stats["gmv"] - expected_gmv) < 0.01
    ), f"Expected GMV {expected_gmv}, got {stats['gmv']}"

    # Approval/Decline rates
    approved_count = 8
    declined_count = 7
    expected_approval_rate = round(approved_count / expected_volume, 2)
    expected_decline_rate = round(declined_count / expected_volume, 2)

    assert (
        abs(stats["approvalRate"] - expected_approval_rate) < 0.01
    ), f"Expected approval rate {expected_approval_rate}, got {stats['approvalRate']}"
    assert (
        abs(stats["declineRate"] - expected_decline_rate) < 0.01
    ), f"Expected decline rate {expected_decline_rate}, got {stats['declineRate']}"

    # Проверяем, что сумма равна 1.0
    assert (
        abs(stats["approvalRate"] + stats["declineRate"] - 1.0) < 0.01
    ), "Approval + Decline rates should sum to 1.0"

    # 7. Проверяем topRiskMerchants
    print(f"🏪 Проверяем топ рисковых мерчантов...")

    merchants = stats["topRiskMerchants"]
    merchant_map = {m["merchantId"]: m for m in merchants}

    # shop-high-risk: 3 транзакции, все DECLINED → declineRate = 1.0
    assert "shop-high-risk" in merchant_map
    high_risk = merchant_map["shop-high-risk"]
    assert high_risk["txCount"] == 3
    assert high_risk["declineRate"] == 1.0

    # shop-old-risk: 4 транзакции, все DECLINED → declineRate = 1.0
    assert "shop-old-risk" in merchant_map
    old_risk = merchant_map["shop-old-risk"]
    assert old_risk["txCount"] == 4
    assert old_risk["declineRate"] == 1.0

    # shop-approved: 8 транзакций, все APPROVED → declineRate = 0.0
    # (должен быть в топе, если учитываем всех с >=10 транзакций, но у нас минимум 10)
    # В нашем случае ни один мерчант не имеет >=10 транзакций, поэтому могут отсутствовать
    # Но по логике, если нет ограничения на минимум, должны быть все

    print(f"✅ Объём: {stats['volume']}")
    print(f"✅ GMV: {stats['gmv']:.2f}")
    print(f"✅ Approval Rate: {stats['approvalRate']:.2f}")
    print(f"✅ Decline Rate: {stats['declineRate']:.2f}")
    print(f"✅ Топ мерчантов: {len(stats['topRiskMerchants'])}")

    print("\n🎉 Мощный тест статистики пройден успешно!")
    print(f"   Создано {expected_volume} транзакций")
    print(f"   Проверено {len(stats['topRiskMerchants'])} рисковых мерчантов")


def test_stats_permissions_and_validation():
    """Тест: права доступа и валидация параметров"""
    print("🧪 Тест: права доступа и валидация...")

    admin_token = get_admin_token()

    # Создаём обычного пользователя
    user_email = make_email()
    user_id = create_test_user(admin_token, user_email)
    user_token = get_user_token(user_email, "SecurePass123")

    # USER пытается получить статистику → 403
    res1 = client.get(
        "/stats/overview", headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res1.status_code == 403

    # ADMIN: невалидный период (from >= to)
    now = datetime.now(timezone.utc)
    past = (now - timedelta(days=1)).isoformat().replace("+00:00", "Z")
    future = now.isoformat().replace("+00:00", "Z")

    res2 = client.get(
        f"/stats/overview?from={future}&to={past}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res2.status_code == 422

    # ADMIN: период > 90 дней
    long_past = (now - timedelta(days=91)).isoformat().replace("+00:00", "Z")
    res3 = client.get(
        f"/stats/overview?from={long_past}&to={future}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res3.status_code == 422

    print("   ✅ OK")


if __name__ == "__main__":
    try:
        test_stats_overview_comprehensive()
        test_stats_permissions_and_validation()
    finally:
        client.close()
