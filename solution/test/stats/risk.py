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


def create_test_data(admin_token):
    """Создаём тестовые данные"""
    # Создаём пользователя
    username = "riskuser@test.com" + str(datetime.now())
    user_res = client.post(
        "/users",
        json={
            "email": username,
            "password": "SecurePass123",
            "fullName": "Risk User",
            "age": 30,
            "region": "RU-MOW",
            "gender": "MALE",
            "maritalStatus": "SINGLE",
            "role": "USER",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    user_id = user_res.json()["id"]

    # Получаем токен пользователя
    login_res = client.post(
        "/auth/login", json={"email": username, "password": "SecurePass123"}
    )
    user_token = login_res.json()["accessToken"]

    # Создаём транзакции
    now = datetime.now(timezone.utc)
    for i in range(5):
        tx_time = (now - timedelta(hours=i)).isoformat().replace("+00:00", "Z")
        client.post(
            "/transactions",
            json={
                "amount": 1000 + i * 100,
                "currency": "RUB",
                "timestamp": tx_time,
                "merchantId": "shop-risk-test",
                "merchantCategoryCode": "7995",
                "ipAddress": f"192.168.0.{i+1}",
                "deviceId": f"device-{i+1}",
                "location": {"country": "RU", "city": "Moscow"},
            },
            headers={"Authorization": f"Bearer {user_token}"},
        )

    # Создаём DECLINED транзакцию
    high_amount_time = now.isoformat().replace("+00:00", "Z")
    client.post(
        "/transactions",
        json={
            "amount": 15000,
            "currency": "RUB",
            "timestamp": high_amount_time,
            "merchantId": "shop-risk-test",
            "merchantCategoryCode": "7995",
        },
        headers={"Authorization": f"Bearer {user_token}"},
    )

    return user_id, user_token


def test_merchants_risk_stats():
    """Тест: риск-метрики по мерчантам"""
    admin_token = get_admin_token()
    user_id, user_token = create_test_data(admin_token)

    now = datetime.now(timezone.utc)
    from_time = (now - timedelta(days=1)).isoformat().replace("+00:00", "Z")
    to_time = (now + timedelta(minutes=1)).isoformat().replace("+00:00", "Z")

    # Без фильтра MCC
    res1 = client.get(
        f"/stats/merchants/risk?from={from_time}&to={to_time}&top=10",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res1.status_code == 200
    data1 = res1.json()
    assert len(data1["items"]) >= 1

    merchant = data1["items"][0]
    print(merchant)
    assert merchant["merchantId"] == "shop-risk-test"
    assert merchant["txCount"] >= 6
    assert merchant["declineRate"] > 0.0

    # С фильтром MCC
    res2 = client.get(
        f"/stats/merchants/risk?from={from_time}&to={to_time}&merchantCategoryCode=7995",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res2.status_code == 200
    data2 = res2.json()
    assert data2["items"][0]["merchantCategoryCode"] == "7995"


def test_user_risk_profile():
    """Тест: риск-профиль пользователя"""
    admin_token = get_admin_token()
    user_id, user_token = create_test_data(admin_token)

    # USER смотрит свой профиль
    res1 = client.get(
        f"/stats/users/{user_id}/risk-profile",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert res1.status_code == 200
    profile1 = res1.json()
    assert profile1["userId"] == user_id
    assert profile1["txCount_24h"] >= 6
    assert profile1["declineRate_30d"] > 0.0

    # ADMIN смотрит чужой профиль
    res2 = client.get(
        f"/stats/users/{user_id}/risk-profile",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res2.status_code == 200
    profile2 = res2.json()
    assert profile2["userId"] == user_id

    # USER пытается смотреть чужой профиль → 403
    other_user_res = client.post(
        "/users",
        json={
            "email": "other@test.com",
            "password": "SecurePass123",
            "fullName": "Other User",
            "age": 25,
            "region": "RU-SPB",
            "gender": "FEMALE",
            "maritalStatus": "SINGLE",
            "role": "USER",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    other_user_id = other_user_res.json()["id"]

    res3 = client.get(
        f"/stats/users/{other_user_id}/risk-profile",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert res3.status_code == 403


if __name__ == "__main__":
    try:
        test_merchants_risk_stats()
        test_user_risk_profile()
        print("✅ Все тесты риск-эндпоинтов пройдены!")
    finally:
        client.close()
