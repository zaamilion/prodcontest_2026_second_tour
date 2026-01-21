import httpx
import json
from datetime import datetime, timezone, timedelta

BASE_URL = "http://localhost:8080/api/v1"
ADMIN_EMAIL = "admin@mail.ru"
ADMIN_PASSWORD = "123123123aA!"

client = httpx.Client(base_url=BASE_URL, timeout=10.0)


def get_admin_token():
    res = client.post(
        "/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert res.status_code == 200
    return res.json()["accessToken"]


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def test_missing_currency():
    """Тест: отсутствует обязательное поле currency"""
    admin_token = get_admin_token()

    payload = {
        "userId": "389718fa-9710-4130-988a-ce93d31ed862",
        "amount": 100,
        "timestamp": "2025-12-15T10:00:00Z",
    }

    res = client.post(
        "/transactions",
        json=payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert res.status_code == 422
    data = res.json()

    # Проверяем структуру ответа
    assert data["code"] == "VALIDATION_FAILED"
    assert data["path"] == "/api/v1/transactions"
    assert len(data["fieldErrors"]) >= 1

    # Ищем ошибку для currency
    currency_error = next(
        (e for e in data["fieldErrors"] if e["field"] == "currency"), None
    )
    assert currency_error is not None
    assert currency_error["issue"] == "Field required"


def test_invalid_longitude():
    """Тест: невалидная долгота (200)"""
    admin_token = get_admin_token()

    payload = {
        "userId": "389718fa-9710-4130-988a-ce93d31ed862",
        "amount": 100,
        "currency": "RUB",
        "timestamp": "2025-12-15T10:00:00Z",
        "location": {"latitude": 55.7558, "longitude": 200},  # Невалидное значение
    }

    res = client.post(
        "/transactions",
        json=payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert res.status_code == 422
    data = res.json()

    assert data["code"] == "VALIDATION_FAILED"
    assert data["path"] == "/api/v1/transactions"

    # Ищем ошибку для longitude
    lon_error = next(
        (e for e in data["fieldErrors"] if e["field"] == "location.longitude"), None
    )
    assert lon_error is not None
    assert "Longitude must be between -180 and 180" in lon_error["issue"]
    assert lon_error["rejectedValue"] == 200


def test_invalid_country_code():
    """Тест: невалидный код страны (rus вместо RU)"""
    admin_token = get_admin_token()

    payload = {
        "userId": "389718fa-9710-4130-988a-ce93d31ed862",
        "amount": 100,
        "currency": "RUB",
        "timestamp": "2025-12-15T10:00:00Z",
        "location": {"country": "rus", "city": "Moscow"},  # Должно быть "RU"
    }

    res = client.post(
        "/transactions",
        json=payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert res.status_code == 422
    data = res.json()

    assert data["code"] == "VALIDATION_FAILED"
    assert data["path"] == "/api/v1/transactions"

    # Ищем ошибку для country
    country_error = next(
        (e for e in data["fieldErrors"] if e["field"] == "location.country"), None
    )
    assert country_error is not None
    assert country_error["rejectedValue"] == "rus"


def test_zero_amount():
    """Тест: сумма равна 0 (должна быть >= 0.01)"""
    admin_token = get_admin_token()

    payload = {
        "userId": "389718fa-9710-4130-988a-ce93d31ed862",
        "amount": 0,
        "currency": "RUB",
        "timestamp": "2025-12-15T10:00:00Z",
    }

    res = client.post(
        "/transactions",
        json=payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert res.status_code == 422
    data = res.json()

    assert data["code"] == "VALIDATION_FAILED"
    assert data["path"] == "/api/v1/transactions"

    amount_error = next(
        (e for e in data["fieldErrors"] if e["field"] == "amount"), None
    )
    assert amount_error is not None
    assert "greater than or equal to 0.01" in amount_error["issue"]


def test_non_existent_user_id():
    """Тест: несуществующий userId"""
    admin_token = get_admin_token()

    payload = {
        "userId": "00000000-0000-0000-0000-000000000000",
        "amount": 100,
        "currency": "RUB",
        "timestamp": "2025-12-15T10:00:00Z",
    }

    res = client.post(
        "/transactions",
        json=payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert res.status_code == 404
    data = res.json()

    assert data["code"] == "NOT_FOUND"
    assert data["path"] == "/api/v1/transactions"
    assert "details" in data
    assert "userId" in data["details"]


def test_future_timestamp():
    """Тест: timestamp более чем на 5 минут в будущем"""
    admin_token = get_admin_token()

    # Создаем timestamp на 10 минут в будущее
    future_time = (
        (datetime.now(timezone.utc) + timedelta(minutes=10))
        .isoformat()
        .replace("+00:00", "Z")
    )

    payload = {
        "userId": "389718fa-9710-4130-988a-ce93d31ed862",
        "amount": 100,
        "currency": "RUB",
        "timestamp": future_time,
    }

    res = client.post(
        "/transactions",
        json=payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert res.status_code == 422
    data = res.json()

    assert data["code"] == "VALIDATION_FAILED"
    assert data["path"] == "/api/v1/transactions"

    ts_error = next((e for e in data["fieldErrors"] if e["field"] == "timestamp"), None)
    assert ts_error is not None
    assert "future" in ts_error["issue"].lower()


if __name__ == "__main__":
    try:
        test_missing_currency()
        print("✅ Тест missing_currency пройден")

        test_invalid_longitude()
        print("✅ Тест invalid_longitude пройден")

        test_invalid_country_code()
        print("✅ Тест invalid_country_code пройден")

        test_zero_amount()
        print("✅ Тест zero_amount пройден")

        test_non_existent_user_id()
        print("✅ Тест non_existent_user_id пройден")

        test_future_timestamp()
        print("✅ Тест future_timestamp пройден")

        print("\n🎉 Все тесты валидации пройдены успешно!")
    finally:
        client.close()
