import httpx
from datetime import datetime, timezone

BASE_URL = "http://localhost:8080/api/v1"
client = httpx.Client(base_url=BASE_URL)


def get_admin_token():
    res = client.post(
        "/auth/login", json={"email": "admin@mail.ru", "password": "123123123aA!"}
    )
    assert res.status_code == 200
    return res.json()["accessToken"]


def get_user_token():
    # Создаём пользователя и получаем токен
    admin_token = get_admin_token()

    user_res = client.post(
        "/users",
        json={
            "email": "location.test@example.com",
            "password": "SecurePass123",
            "fullName": "Location Test User",
            "age": 30,
            "region": "RU-MOW",
            "gender": "MALE",
            "maritalStatus": "SINGLE",
            "role": "USER",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    login_res = client.post(
        "/auth/login",
        json={"email": "location.test@example.com", "password": "SecurePass123"},
    )
    return login_res.json()["accessToken"]


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def test_location_validation_scenarios():
    """Тест всех сценариев валидации location"""
    user_token = get_user_token()
    base_tx = {"amount": 100.0, "currency": "RUB", "timestamp": utc_now_iso()}

    print("🧪 Тест: country должен быть заглавным")
    tx2 = {**base_tx, "location": {"country": "ru"}}
    res2 = client.post(
        "/transactions", json=tx2, headers={"Authorization": f"Bearer {user_token}"}
    )
    print(res2.text)
    assert res2.status_code == 422
    assert "uppercase" in res2.json()["fieldErrors"][0]["issue"].lower()
    print("   ✅ OK")

    print("🧪 Тест: country должен быть ровно 2 символа")
    tx3 = {**base_tx, "location": {"country": "RUS"}}
    res3 = client.post(
        "/transactions", json=tx3, headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res3.status_code == 422
    assert "at most 2 characters" in res3.json()["fieldErrors"][0]["issue"]
    print("   ✅ OK")

    print("🧪 Тест: только latitude без longitude")
    tx4 = {**base_tx, "location": {"country": "RU", "latitude": 55.7558}}
    res4 = client.post(
        "/transactions", json=tx4, headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res4.status_code == 422
    assert "together" in res4.json()["fieldErrors"][0]["issue"]
    print("   ✅ OK")

    print("🧪 Тест: только longitude без latitude")
    tx5 = {**base_tx, "location": {"country": "RU", "longitude": 37.6173}}
    res5 = client.post(
        "/transactions", json=tx5, headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res5.status_code == 422
    assert "together" in res5.json()["fieldErrors"][0]["issue"]
    print("   ✅ OK")

    print("🧪 Тест: невалидная latitude (> 90)")
    tx6 = {
        **base_tx,
        "location": {"country": "RU", "latitude": 100.0, "longitude": 37.6173},
    }
    res6 = client.post(
        "/transactions", json=tx6, headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res6.status_code == 422
    assert "between -90 and 90" in res6.json()["fieldErrors"][0]["issue"]
    print("   ✅ OK")

    print("🧪 Тест: невалидная latitude (< -90)")
    tx7 = {
        **base_tx,
        "location": {"country": "RU", "latitude": -100.0, "longitude": 37.6173},
    }
    res7 = client.post(
        "/transactions", json=tx7, headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res7.status_code == 422
    assert "between -90 and 90" in res7.json()["fieldErrors"][0]["issue"]
    print("   ✅ OK")

    print("🧪 Тест: невалидная longitude (> 180)")
    tx8 = {
        **base_tx,
        "location": {"country": "RU", "latitude": 55.7558, "longitude": 200.0},
    }
    res8 = client.post(
        "/transactions", json=tx8, headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res8.status_code == 422
    assert "between -180 and 180" in res8.json()["fieldErrors"][0]["issue"]
    print("   ✅ OK")

    print("🧪 Тест: невалидная longitude (< -180)")
    tx9 = {
        **base_tx,
        "location": {"country": "RU", "latitude": 55.7558, "longitude": -200.0},
    }
    res9 = client.post(
        "/transactions", json=tx9, headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res9.status_code == 422
    assert "between -180 and 180" in res9.json()["fieldErrors"][0]["issue"]
    print("   ✅ OK")

    print("🧪 Тест: валидная location (только country)")
    tx10 = {**base_tx, "location": {"country": "RU"}}
    res10 = client.post(
        "/transactions", json=tx10, headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res10.status_code == 201
    assert res10.json()["transaction"]["location"]["country"] == "RU"
    print("   ✅ OK")

    print("🧪 Тест: валидная location (country + city)")
    tx11 = {**base_tx, "location": {"country": "US", "city": "New York"}}
    res11 = client.post(
        "/transactions", json=tx11, headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res11.status_code == 201
    assert res11.json()["transaction"]["location"]["city"] == "New York"
    print("   ✅ OK")

    print("🧪 Тест: валидная location (полные координаты)")
    tx12 = {
        **base_tx,
        "location": {"country": "GB", "latitude": 51.5074, "longitude": -0.1278},
    }
    res12 = client.post(
        "/transactions", json=tx12, headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res12.status_code == 201
    assert res12.json()["transaction"]["location"]["latitude"] == 51.5074
    assert res12.json()["transaction"]["location"]["longitude"] == -0.1278
    print("   ✅ OK")

    print("🧪 Тест: location отсутствует (разрешено)")
    tx13 = {**base_tx}  # без location
    res13 = client.post(
        "/transactions", json=tx13, headers={"Authorization": f"Bearer {user_token}"}
    )
    assert res13.status_code == 201
    assert res13.json()["transaction"]["location"] is None
    print("   ✅ OK")


if __name__ == "__main__":
    try:
        test_location_validation_scenarios()
        print("\n🎉 Все тесты валидации location пройдены успешно!")
    finally:
        client.close()
