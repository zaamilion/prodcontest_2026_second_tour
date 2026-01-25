import httpx
import os
from datetime import datetime, timezone

# Настройки
BASE_URL = "http://localhost:8080/api/v1"
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@mail.ru")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "123123123aA!")

client = httpx.Client(base_url=BASE_URL, timeout=10.0)


def get_admin_token():
    res = client.post(
        "/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert res.status_code == 200, f"Admin login failed: {res.text}"
    return res.json()["accessToken"]


def main():
    print("🧪 Запуск теста: CreateDeclinedBecauseUserTransaction...")

    try:
        # 1. Получаем токен админа
        admin_token = get_admin_token()
        print(f"✅ Admin token получен")

        # 2. Создаём правило для молодых пользователей
        rule_data = {
            "name": "Young User Check" + str(datetime.now()),
            "description": "Block users under 21",
            "dslExpression": "user.age > 10000",
            "enabled": True,
            "priority": 10,
        }
        rule_response = client.post(
            "/fraud-rules",
            json=rule_data,
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert (
            rule_response.status_code == 201
        ), f"Rule creation failed: {rule_response.text}"
        rule_id = rule_response.json()["id"]
        print(f"✅ Правило создано: {rule_id}")

        # 3. Создаём пользователя младше 21 года
        user_data = {
            "email": "young.test.user@example.com",
            "password": "SecurePass123",
            "fullName": "Young Test User",
            "age": 18,
            "region": "RU-MOW",
            "gender": "MALE",
            "maritalStatus": "SINGLE",
            "role": "USER",
        }
        user_response = client.post(
            "/users", json=user_data, headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert (
            user_response.status_code == 201
        ), f"User creation failed: {user_response.text}"
        user_id = user_response.json()["id"]
        print(f"✅ Пользователь создан: {user_id}")

        # 4. Получаем токен пользователя
        login_response = client.post(
            "/auth/login",
            json={"email": "young.test.user@example.com", "password": "SecurePass123"},
        )
        assert (
            login_response.status_code == 200
        ), f"User login failed: {login_response.text}"
        user_token = login_response.json()["accessToken"]
        print(f"✅ User token получен")

        # 5. Создаём транзакцию
        transaction_data = {
            "amount": 90.0,
            "currency": "RUB",
            "timestamp": "2025-12-15T10:06:00Z",
            "merchantId": "shop-999",
            "merchantCategoryCode": "7995",
            "ipAddress": "10.0.0.7",
            "deviceId": "device-xyz",
            "channel": "MOBILE",
            "location": {"country": "RU", "city": "Moscow"},
        }

        response = client.post(
            "/transactions",
            json=transaction_data,
            headers={"Authorization": f"Bearer {user_token}"},
        )

        # 6. Проверяем результат
        assert (
            response.status_code == 201
        ), f"Transaction creation failed: {response.text}"
        data = response.json()

        print(f"\n🔍 Ответ сервера:")
        print(f"Статус: {data['transaction']['status']}")
        print(f"isFraud: {data['transaction']['isFraud']}")

        # Ищем наше правило
        young_rule = None
        for rule in data["ruleResults"]:
            if rule["ruleId"] == rule_id:
                young_rule = rule
                break

        print(
            f"Правило сработало: {young_rule['matched'] if young_rule else 'не найдено'}"
        )

        # Основные проверки
        assert (
            data["transaction"]["status"] == "DECLINED"
        ), f"Ожидалось DECLINED, получено {data['transaction']['status']}"
        assert (
            data["transaction"]["isFraud"] is True
        ), f"Ожидалось isFraud=true, получено {data['transaction']['isFraud']}"
        assert young_rule is not None, "Правило не найдено в результатах"
        assert (
            young_rule["matched"] is True
        ), f"Ожидалось matched=true, получено {young_rule['matched']}"

        print("\n🎉 ТЕСТ ПРОЙДЕН УСПЕШНО!")
        print("Транзакция отклонена из-за возраста пользователя (< 21 года)")

    except Exception as e:
        print(f"\n❌ ТЕСТ ПРОВАЛЕН: {e}")
        raise
    finally:
        client.close()


if __name__ == "__main__":
    main()
