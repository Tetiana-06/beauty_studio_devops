"""
Перевірка роботи Beauty Studio API (CRUD + DynamoDB у LocalStack)
через балансувальник Nginx (http://localhost:8080).
"""

import json
import sys
import urllib.error
import urllib.request

BASE_URL = "http://localhost:8080"


def request_json(method: str, path: str, data: dict | None = None):
    body = json.dumps(data).encode("utf-8") if data is not None else None
    headers = {"Content-Type": "application/json"}
    req = urllib.request.Request(f"{BASE_URL}{path}", data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def main():
    print("=" * 60)
    print("ТЕСТ CRUD-ОПЕРАЦІЙ ЧЕРЕЗ БАЛАНСУВАЛЬНИК NGINX")
    print("=" * 60)

    status, res = request_json("GET", "/health")
    print(f"1. GET /health -> {status} (instance={res.get('instance_id')}, db={res.get('dynamodb')})")
    assert status == 200, f"Очікувався 200, отримано {status}"

    service = {
        "id": "lab9-srv-01",
        "name": "Комплексний догляд за волоссям",
        "price": 950,
        "duration_minutes": 60,
        "master": "Олена Шевченко",
        "description": "Тестова послуга для ЛР-9",
    }
    status, res = request_json("POST", "/services", service)
    print(f"2. POST /services -> {status} (обробив: {res.get('instance_id')})")
    assert status == 201, f"Очікувався 201, отримано {status}"

    status, res = request_json("GET", "/services")
    print(f"3. GET /services -> {status} (обробив: {res.get('instance_id')}, всього послуг: {res.get('count')})")
    assert status == 200 and res.get("count", 0) >= 1

    status, res = request_json("GET", "/services/lab9-srv-01")
    print(f"4. GET /services/lab9-srv-01 -> {status} (обробив: {res.get('instance_id')}, назва: {res.get('name')})")
    assert status == 200 and res.get("id") == "lab9-srv-01"

    status, res = request_json("DELETE", "/services/lab9-srv-01")
    print(f"5. DELETE /services/lab9-srv-01 -> {status} (обробив: {res.get('instance_id')})")
    assert status == 200

    status, _ = request_json("GET", "/services/lab9-srv-01")
    print(f"6. GET /services/lab9-srv-01 після видалення -> {status} (очікувано 404)")
    assert status == 404

    print("\nУсі CRUD-тести через балансувальник пройдено успішно!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
