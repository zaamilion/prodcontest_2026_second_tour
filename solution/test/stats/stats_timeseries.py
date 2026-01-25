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
    """Создаём тестовые транзакции для временного ряда"""
    # Создаём пользователя
    user_res = client.post(
        "/users",
        json={
            "email": "timeseries@test.com",
            "password": "SecurePass123",
            "fullName": "Timeseries User",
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
        "/auth/login",
        json={"email": "timeseries@test.com", "password": "SecurePass123"},
    )
    user_token = login_res.json()["accessToken"]

    # Создаём транзакции за последние 3 дня
    now = datetime.now(timezone.utc)
    for i in range(3):
        day_time = now - timedelta(days=i)
        iso_time = day_time.isoformat().replace("+00:00", "Z")

        # APPROVED транзакции
        for j in range(5):
            client.post(
                "/transactions",
                json={
                    "amount": 1000 + j * 100,
                    "currency": "RUB",
                    "timestamp": iso_time,
                    "channel": "WEB",
                },
                headers={"Authorization": f"Bearer {user_token}"},
            )

        # DECLINED транзакции
        for j in range(2):
            client.post(
                "/transactions",
                json={
                    "amount": 15000 + j * 1000,
                    "currency": "RUB",
                    "timestamp": iso_time,
                    "channel": "MOBILE",
                },
                headers={"Authorization": f"Bearer {user_token}"},
            )


def test_timeseries_day_grouping():
    """Тест: группировка по дням"""
    admin_token = get_admin_token()
    create_test_data(admin_token)

    now = datetime.now(timezone.utc)
    from_time = (now - timedelta(days=3)).isoformat().replace("+00:00", "Z")
    to_time = now.isoformat().replace("+00:00", "Z")

    res = client.get(
        f"/stats/transactions/timeseries?from={from_time}&to={to_time}&groupBy=day",
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert res.status_code == 200
    data = res.json()

    assert "points" in data
    assert len(data["points"]) >= 3  # За 3 дня

    # Проверяем структуру первой точки
    point = data["points"][0]
    assert "bucketStart" in point
    assert "txCount" in point
    assert "gmv" in point
    assert "approvalRate" in point
    assert "declineRate" in point
    assert point["approvalRate"] + point["declineRate"] <= 1.0


def test_timeseries_hour_grouping():
    """Тест: группировка по часам (максимум 7 дней)"""
    admin_token = get_admin_token()

    now = datetime.now(timezone.utc)
    from_time = (now - timedelta(hours=24)).isoformat().replace("+00:00", "Z")
    to_time = now.isoformat().replace("+00:00", "Z")

    res = client.get(
        f"/stats/transactions/timeseries?from={from_time}&to={to_time}&groupBy=hour",
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert res.status_code == 200
    data = res.json()
    assert len(data["points"]) >= 24


def test_timeseries_validation():
    """Тест: валидация параметров"""
    admin_token = get_admin_token()

    now = datetime.now(timezone.utc)

    # Период > 7 дней для hour → 422
    long_from = (now - timedelta(days=8)).isoformat().replace("+00:00", "Z")
    long_to = now.isoformat().replace("+00:00", "Z")

    res1 = client.get(
        f"/stats/transactions/timeseries?from={long_from}&to={long_to}&groupBy=hour",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res1.status_code == 422

    # USER пытается получить → 403
    user_res = client.post(
        "/auth/register",
        json={
            "email": "user.timeseries@test.com",
            "password": "SecurePass123",
            "fullName": "Test User",
        },
    )
    login_res = client.post(
        "/auth/login",
        json={"email": "user.timeseries@test.com", "password": "SecurePass123"},
    )
    user_token = login_res.json()["accessToken"]

    res2 = client.get(
        f"/stats/transactions/timeseries?from={long_from}&to={long_to}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert res2.status_code == 403


if __name__ == "__main__":
    try:
        test_timeseries_day_grouping()
        test_timeseries_hour_grouping()
        test_timeseries_validation()
        print("✅ Все тесты временного ряда пройдены!")
    finally:
        client.close()
