import httpx
import os
from datetime import datetime

print("🚀 Запуск расширенного тестового набора (35+ тестов)...")

BASE_URL = "http://localhost:8080/api/v1"

ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@mail.ru")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "123123123aA!")
ADMIN_FULLNAME = os.getenv("ADMIN_FULLNAME", "Admin User")


def make_email(prefix="test"):
    return f"{prefix}_{int(datetime.now().timestamp() * 1000)}@example.com"


TEST_USER_1 = {
    "email": make_email("user1"),
    "password": "SecurePass123",
    "fullName": "Test User 1",
    "age": 25,
    "region": "RU-MOW",
    "gender": "MALE",
    "maritalStatus": "SINGLE",
    "role": "USER",
}

TEST_USER_2 = {
    "email": make_email("user2"),
    "password": "SecurePass123",
    "fullName": "Test User 2",
    "age": 30,
    "region": "RU-SPB",
    "gender": "FEMALE",
    "maritalStatus": "MARRIED",
    "role": "USER",
}

TEST_USER_3 = {
    "email": make_email("user3"),
    "password": "SecurePass123",
    "fullName": "Test User 3",
    "age": 35,
    "region": "RU-KDA",
    "gender": "MALE",
    "maritalStatus": "DIVORCED",
    "role": "USER",
}

client = httpx.Client(base_url=BASE_URL, timeout=10.0)


def get_admin_token():
    res = client.post(
        "/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert res.status_code == 200, f"❌ admin login failed: {res.text}"
    return res.json()["accessToken"]


def get_user_token(email, password="SecurePass123"):
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, f"❌ user login failed: {res.text}"
    return res.json()["accessToken"]


def assert_status(path, expected_status, method="get", **kwargs):
    methods = {
        "get": client.get,
        "post": client.post,
        "put": client.put,
        "delete": client.delete,
    }
    res = methods[method](path, **kwargs)
    assert (
        res.status_code == expected_status
    ), f"Expected {expected_status}, got {res.status_code}: {res.text}"
    return res


# --- Тесты ---
test_count = 0


def run_test(name, fn):
    global test_count
    test_count += 1
    print(f"{test_count:2}. {name}...")
    try:
        fn()
        print("   ✅ OK")
    except Exception as e:
        print(f"   ❌ FAILED: {e}")
        raise


# 1. Ping
run_test("Проверка /ping", lambda: assert_status("/ping", 200))

# 2. Регистрация пользователя
res = assert_status("/auth/register", 201, method="post", json=TEST_USER_1)
USER1_ID = res.json()["user"]["id"]
TOKEN1 = res.json()["accessToken"]

# 3. Повторная регистрация → 409
run_test(
    "Повторная регистрация → 409",
    lambda: assert_status("/auth/register", 409, method="post", json=TEST_USER_1),
)

# 4. Логин
TOKEN1 = get_user_token(TEST_USER_1["email"])

# 5. /users/me
run_test(
    "Получение своего профиля (/users/me)",
    lambda: assert_status(
        "/users/me", 200, headers={"Authorization": f"Bearer {TOKEN1}"}
    ),
)

# 6. Обновление профиля
update_data = {
    "fullName": "Updated Name",
    "age": 30,
    "region": None,
    "gender": "FEMALE",
    "maritalStatus": None,
}
run_test(
    "Обновление профиля (/users/me)",
    lambda: assert_status(
        "/users/me",
        200,
        method="put",
        json=update_data,
        headers={"Authorization": f"Bearer {TOKEN1}"},
    ),
)

# 7. USER пытается изменить role → 403
bad_update = update_data.copy()
bad_update["role"] = "ADMIN"
run_test(
    "USER пытается изменить role → 403",
    lambda: assert_status(
        "/users/me",
        403,
        method="put",
        json=bad_update,
        headers={"Authorization": f"Bearer {TOKEN1}"},
    ),
)

# 8. USER пытается изменить isActive → 403
bad_update2 = update_data.copy()
bad_update2["isActive"] = False
run_test(
    "USER пытается изменить isActive → 403",
    lambda: assert_status(
        "/users/me",
        403,
        method="put",
        json=bad_update2,
        headers={"Authorization": f"Bearer {TOKEN1}"},
    ),
)

# 9. Неполный JSON → 422
run_test(
    "Неполный JSON (без fullName) → 422",
    lambda: assert_status(
        "/users/me",
        422,
        method="put",
        json={"age": 20},
        headers={"Authorization": f"Bearer {TOKEN1}"},
    ),
)

# 10. Логин админа
admin_token = get_admin_token()

# 11. ADMIN создаёт пользователя
res = assert_status(
    "/users",
    201,
    method="post",
    json=TEST_USER_2,
    headers={"Authorization": f"Bearer {admin_token}"},
)
USER2_ID = res.json()["id"]

# 11b. Создаём обычного пользователя (роль USER) для тестов прав доступа
regular_user = {
    "email": make_email("regular"),
    "password": "RegularPass123!",
    "fullName": "Regular User",
    "age": 28,
    "region": "RU-MSK",
    "gender": "FEMALE",
    "maritalStatus": "SINGLE",
    "role": "USER",
    # role по умолчанию = "USER"
}
res = assert_status(
    "/users",
    201,
    method="post",
    json=regular_user,
    headers={"Authorization": f"Bearer {admin_token}"},
)
REGULAR_USER_ID = res.json()["id"]
REGULAR_USER_TOKEN = get_user_token(regular_user["email"], regular_user["password"])

# 12. USER пытается создать пользователя → 403
run_test(
    "USER пытается создать пользователя → 403",
    lambda: assert_status(
        "/users",
        403,
        method="post",
        json=TEST_USER_3,
        headers={"Authorization": f"Bearer {TOKEN1}"},
    ),
)

# 13. ADMIN обновляет USER по ID
admin_update = {
    "fullName": "Hacked by Admin",
    "age": 99,
    "region": "ADMIN",
    "gender": "MALE",
    "maritalStatus": "WIDOWED",
    "role": "ADMIN",
    "isActive": True,
}
run_test(
    "ADMIN обновляет USER по ID",
    lambda: assert_status(
        f"/users/{USER1_ID}",
        200,
        method="put",
        json=admin_update,
        headers={"Authorization": f"Bearer {admin_token}"},
    ),
)

# 14. ADMIN деактивирует пользователя
run_test(
    "ADMIN деактивирует пользователя",
    lambda: assert_status(
        f"/users/{USER2_ID}",
        204,
        method="delete",
        headers={"Authorization": f"Bearer {admin_token}"},
    ),
)

# 15. Обычный USER пытается деактивировать другого → 403
run_test(
    "USER пытается деактивировать другого → 403",
    lambda: assert_status(
        f"/users/{USER2_ID}",  # пытается удалить USER2
        403,
        method="delete",
        headers={"Authorization": f"Bearer {REGULAR_USER_TOKEN}"},
    ),
)
# 16. Попытка входа деактивированным пользователем → 423
run_test(
    "Попытка входа деактивированным пользователем → 423",
    lambda: assert_status(
        "/auth/login",
        423,
        method="post",
        json={"email": TEST_USER_2["email"], "password": "SecurePass123"},
    ),
)

# 17. ADMIN получает деактивированного пользователя
run_test(
    "ADMIN получает деактивированного пользователя",
    lambda: assert_status(
        f"/users/{USER2_ID}", 200, headers={"Authorization": f"Bearer {admin_token}"}
    ),
)

# --- Пагинация ---

# 18. USER пытается получить список → 403
run_test(
    "USER пытается получить список пользователей → 403",
    lambda: assert_status(
        "/users?page=0&size=20",
        403,
        headers={"Authorization": f"Bearer {REGULAR_USER_TOKEN}"},
    ),
)

# 19. ADMIN получает список (page=0, size=20)
run_test(
    "ADMIN получает список (page=0, size=20)",
    lambda: assert_status(
        "/users?page=0&size=20", 200, headers={"Authorization": f"Bearer {admin_token}"}
    ),
)

# 20. size=1
run_test(
    "Список с size=1",
    lambda: assert_status(
        "/users?page=0&size=1", 200, headers={"Authorization": f"Bearer {admin_token}"}
    ),
)

# 21. size=100
run_test(
    "Список с size=100",
    lambda: assert_status(
        "/users?page=0&size=100",
        200,
        headers={"Authorization": f"Bearer {admin_token}"},
    ),
)


# 22. size=101 → ограничение до 100
def test_size_101():
    res = client.get(
        "/users?page=0&size=101", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert res.status_code == 422


run_test("size=101", test_size_101)


# 23. page=999 (пустая страница)
def test_page_999():
    res = client.get(
        "/users?page=999&size=20", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert res.status_code == 200


run_test("page=999", test_page_999)

# 24. Отрицательный page → 422
run_test(
    "Отрицательный page → 422",
    lambda: assert_status(
        "/users?page=-1&size=20",
        422,
        headers={"Authorization": f"Bearer {admin_token}"},
    ),
)

# 25. size=0 → 422
run_test(
    "size=0 → 422",
    lambda: assert_status(
        "/users?page=0&size=0", 422, headers={"Authorization": f"Bearer {admin_token}"}
    ),
)

# 26. Без параметров
run_test(
    "Без параметров → значения по умолчанию",
    lambda: assert_status(
        "/users", 200, headers={"Authorization": f"Bearer {admin_token}"}
    ),
)

# --- Дополнительные тесты ---

# 27. Создание пользователя 3
res = assert_status(
    "/users",
    201,
    method="post",
    json=TEST_USER_3,
    headers={"Authorization": f"Bearer {admin_token}"},
)
USER3_ID = res.json()["id"]

# 28. Получение по ID (ADMIN)
run_test(
    "Получение пользователя 3 по ID",
    lambda: assert_status(
        f"/users/{USER3_ID}", 200, headers={"Authorization": f"Bearer {admin_token}"}
    ),
)

# 29. Обычный USER не может получить чужой профиль → 403
run_test(
    "USER не может получить чужой профиль → 403",
    lambda: assert_status(
        f"/users/{USER2_ID}",
        403,
        headers={"Authorization": f"Bearer {REGULAR_USER_TOKEN}"},
    ),
)

# 30. Обновление через ADMIN
update_user3 = {
    "fullName": "User Three",
    "age": 40,
    "region": "RU-TY",
    "gender": "FEMALE",
    "maritalStatus": "SINGLE",
    "role": "USER",
    "isActive": True,
}
run_test(
    "Обновление пользователя 3 через ADMIN",
    lambda: assert_status(
        f"/users/{USER3_ID}",
        200,
        method="put",
        json=update_user3,
        headers={"Authorization": f"Bearer {admin_token}"},
    ),
)


# 31. Пароль не возвращается
def test_no_password():
    res = client.get(
        f"/users/{USER3_ID}", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert "password" not in str(res.json())


run_test("Пароль не возвращается в ответе", test_no_password)

# 32. Создание sub-admin
sub_admin_email = make_email("subadmin")
sub_admin = {
    "email": sub_admin_email,
    "password": "AdminPass123!",
    "fullName": "Sub Admin",
    "age": 30,
    "region": "ADMIN",
    "gender": "MALE",
    "maritalStatus": "SINGLE",
    "role": "ADMIN",
}
res = assert_status(
    "/users",
    201,
    method="post",
    json=sub_admin,
    headers={"Authorization": f"Bearer {admin_token}"},
)
SUB_ADMIN_ID = res.json()["id"]

# 33. Sub-admin логин
sub_admin_token = get_user_token(sub_admin_email, "AdminPass123!")

# 34. Sub-admin создаёт пользователя
new_email = make_email("by_sub")
run_test(
    "Sub-admin создаёт пользователя",
    lambda: assert_status(
        "/users",
        201,
        method="post",
        json={**TEST_USER_1, "email": new_email},
        headers={"Authorization": f"Bearer {sub_admin_token}"},
    ),
)

# 35. Sub-admin получает список
run_test(
    "Sub-admin получает список",
    lambda: assert_status(
        "/users?page=0&size=10",
        200,
        headers={"Authorization": f"Bearer {sub_admin_token}"},
    ),
)


# 36. Формат даты ISO 8601 с Z
def test_iso8601():
    res = client.get("/users/me", headers={"Authorization": f"Bearer {TOKEN1}"})
    user = res.json()
    assert user["createdAt"].endswith("Z")
    assert user["updatedAt"].endswith("Z")


run_test("Формат даты ISO 8601 с Z", test_iso8601)


# 37. Формат UUID
def test_uuid():
    res = client.get("/users/me", headers={"Authorization": f"Bearer {TOKEN1}"})
    user_id = res.json()["id"]
    assert len(user_id) == 36
    assert user_id.replace("-", "").isalnum()


run_test("Формат UUID", test_uuid)

print(f"\n🎉 Все {test_count} тестов пройдены успешно!")
client.close()
