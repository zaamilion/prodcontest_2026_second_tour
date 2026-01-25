import httpx
import os
from datetime import datetime

BASE_URL = "http://localhost:8080/api/v1"
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@mail.ru")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "123123123aA!")


def make_email():
    return f"test_{int(datetime.now().timestamp() * 1000)}@example.com"


client = httpx.Client(base_url=BASE_URL, timeout=10.0)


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


def create_user(admin_token, email, password="SecurePass123"):
    user_data = {
        "email": email,
        "password": password,
        "fullName": "Test User",
        "age": 25,
        "region": "RU-MOW",
        "gender": "MALE",
        "maritalStatus": "SINGLE",
        "role": "USER",
    }
    res = client.post(
        "/users", json=user_data, headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert res.status_code == 201, f"Create user failed: {res.text}"
    return res.json()["id"]


def test_case(name, url, method, data, headers, expected_status):
    print(f"🧪 {name}...")
    if method == "put":
        res = client.put(url, json=data, headers=headers)
    else:
        raise ValueError("Only PUT supported")

    assert (
        res.status_code == expected_status
    ), f"Expected {expected_status}, got {res.status_code}: {res.text}"
    print("   ✅ OK")


def run_tests():
    admin_token = get_admin_token()

    # Создаём двух пользователей
    user1_email = make_email()
    user1_id = create_user(admin_token, user1_email)
    user1_token = get_user_token(user1_email, "SecurePass123")

    user2_email = make_email()
    user2_id = create_user(admin_token, user2_email)
    user2_token = get_user_token(user2_email, "SecurePass123")

    # --- Тесты для USER ---

    # 1. USER обновляет свой профиль — все поля
    test_case(
        "USER: полное обновление своего профиля",
        f"/users/{user1_id}",
        "put",
        {
            "fullName": "Updated Name",
            "age": 30,
            "region": "RU-SPB",
            "gender": "FEMALE",
            "maritalStatus": "MARRIED",
        },
        {"Authorization": f"Bearer {user1_token}"},
        200,
    )

    # 2. USER очищает опциональные поля через null
    test_case(
        "USER: очистка опциональных полей через null",
        f"/users/{user1_id}",
        "put",
        {
            "fullName": "Cleaned User",
            "age": None,
            "region": None,
            "gender": None,
            "maritalStatus": None,
        },
        {"Authorization": f"Bearer {user1_token}"},
        200,
    )

    # 3. USER пытается изменить role → 403
    test_case(
        "USER: попытка изменить role → 403",
        f"/users/{user1_id}",
        "put",
        {
            "fullName": "Hacker",
            "age": 25,
            "region": "RU-MOW",
            "gender": "MALE",
            "maritalStatus": "SINGLE",
            "role": "ADMIN",
        },
        {"Authorization": f"Bearer {user1_token}"},
        403,
    )

    # 4. USER пытается изменить isActive → 403
    test_case(
        "USER: попытка изменить isActive → 403",
        f"/users/{user1_id}",
        "put",
        {
            "fullName": "Hacker",
            "age": 25,
            "region": "RU-MOW",
            "gender": "MALE",
            "maritalStatus": "SINGLE",
            "isActive": False,
        },
        {"Authorization": f"Bearer {user1_token}"},
        403,
    )

    # 5. USER пытается обновить чужой профиль → 403
    test_case(
        "USER: обновление чужого профиля → 403",
        f"/users/{user2_id}",
        "put",
        {
            "fullName": "Impersonator",
            "age": 99,
            "region": "FAKE",
            "gender": "MALE",
            "maritalStatus": "SINGLE",
        },
        {"Authorization": f"Bearer {user1_token}"},
        403,
    )

    # 6. Отсутствует fullName → 422
    test_case(
        "USER: отсутствует fullName → 422",
        f"/users/{user1_id}",
        "put",
        {"age": 30, "region": "RU-SPB", "gender": "FEMALE", "maritalStatus": "MARRIED"},
        {"Authorization": f"Bearer {user1_token}"},
        422,
    )

    # 7. fullName слишком короткий → 422
    test_case(
        "USER: fullName < 2 символов → 422",
        f"/users/{user1_id}",
        "put",
        {
            "fullName": "A",
            "age": 30,
            "region": "RU-SPB",
            "gender": "FEMALE",
            "maritalStatus": "MARRIED",
        },
        {"Authorization": f"Bearer {user1_token}"},
        422,
    )

    # 8. Лишнее поле → 422
    test_case(
        "USER: лишнее поле → 422",
        f"/users/{user1_id}",
        "put",
        {
            "fullName": "Valid",
            "age": 30,
            "region": "RU-SPB",
            "gender": "FEMALE",
            "maritalStatus": "MARRIED",
            "extra": "value",
        },
        {"Authorization": f"Bearer {user1_token}"},
        422,
    )

    # --- Тесты для ADMIN ---

    # 9. ADMIN обновляет любой профиль
    test_case(
        "ADMIN: обновление любого профиля",
        f"/users/{user1_id}",
        "put",
        {
            "fullName": "Admin Updated",
            "age": 50,
            "region": "ADMIN-REGION",
            "gender": "MALE",
            "maritalStatus": "WIDOWED",
        },
        {"Authorization": f"Bearer {admin_token}"},
        200,
    )

    # 10. ADMIN меняет роль и активность
    test_case(
        "ADMIN: смена роли и активности",
        f"/users/{user1_id}",
        "put",
        {
            "fullName": "Promoted User",
            "age": 35,
            "region": "PROMOTED",
            "gender": "FEMALE",
            "maritalStatus": "DIVORCED",
            "role": "ADMIN",
            "isActive": False,
        },
        {"Authorization": f"Bearer {admin_token}"},
        200,
    )

    # 11. ADMIN передаёт null для role/isActive
    test_case(
        "ADMIN: null для role и isActive",
        f"/users/{user1_id}",
        "put",
        {
            "fullName": "Null Fields",
            "age": None,
            "region": None,
            "gender": None,
            "maritalStatus": None,
            "role": None,
            "isActive": None,
        },
        {"Authorization": f"Bearer {admin_token}"},
        200,  # или 422, если БД не позволяет NULL в этих колонках
    )

    # 12. ADMIN: age < 18 → 422
    test_case(
        "ADMIN: age < 18 → 422",
        f"/users/{user1_id}",
        "put",
        {
            "fullName": "Child",
            "age": 17,
            "region": "RU-MOW",
            "gender": "MALE",
            "maritalStatus": "SINGLE",
        },
        {"Authorization": f"Bearer {admin_token}"},
        422,
    )

    # 13. ADMIN: region > 32 символа → 422
    test_case(
        "ADMIN: region > 32 символов → 422",
        f"/users/{user1_id}",
        "put",
        {
            "fullName": "Long Region",
            "age": 30,
            "region": "R" * 33,
            "gender": "FEMALE",
            "maritalStatus": "MARRIED",
        },
        {"Authorization": f"Bearer {admin_token}"},
        422,
    )

    # 14. ADMIN: невалидный gender → 422
    test_case(
        "ADMIN: невалидный gender → 422",
        f"/users/{user1_id}",
        "put",
        {
            "fullName": "Invalid Gender",
            "age": 30,
            "region": "RU-MOW",
            "gender": "OTHER",
            "maritalStatus": "SINGLE",
        },
        {"Authorization": f"Bearer {admin_token}"},
        422,
    )

    print("\n🎉 Все тесты пройдены успешно!")


if __name__ == "__main__":
    run_tests()
