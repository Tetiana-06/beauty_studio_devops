"""
Скрипт генерації серії HTTP-запитів та аналізу балансування (ЛР-9).

Використання:
  python lab9/test_load.py
  python lab9/test_load.py --count 30 --workers 5
"""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import time
import urllib.error
import urllib.request


def send_one(index: int, url: str, timeout: float) -> dict:
    start = time.perf_counter()
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            elapsed_ms = (time.perf_counter() - start) * 1000
            body = json.loads(resp.read().decode("utf-8"))
            instance_id = body.get("instance_id") or resp.headers.get("X-Instance-Id", "unknown")
            upstream = resp.headers.get("X-Upstream-Addr", "-")
            return {
                "index": index,
                "status": resp.status,
                "ok": 200 <= resp.status < 300,
                "instance_id": instance_id,
                "upstream": upstream,
                "ms": elapsed_ms,
                "error": None,
            }
    except urllib.error.HTTPError as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000
        return {
            "index": index,
            "status": exc.code,
            "ok": False,
            "instance_id": "ERROR",
            "upstream": exc.headers.get("X-Upstream-Addr", "-") if exc.headers else "-",
            "ms": elapsed_ms,
            "error": f"HTTP {exc.code}",
        }
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000
        return {
            "index": index,
            "status": 0,
            "ok": False,
            "instance_id": "ERROR",
            "upstream": "-",
            "ms": elapsed_ms,
            "error": str(exc),
        }


def main():
    parser = argparse.ArgumentParser(description="Тест розподілу HTTP-запитів через Nginx")
    parser.add_argument("--url", default="http://localhost:8080/health", help="URL точки входу")
    parser.add_argument("--count", type=int, default=15, help="Кількість запитів (за замовчуванням 15)")
    parser.add_argument("--workers", type=int, default=1, help="Кількість паралельних потоків (1 = послідовно)")
    parser.add_argument("--timeout", type=float, default=5.0, help="Таймаут запиту в секундах")
    args = parser.parse_args()

    print("=" * 68)
    print(f"ТЕСТ БАЛАНСУВАННЯ НАВАНТАЖЕННЯ | URL: {args.url}")
    print(f"Запитів: {args.count} | Потоків: {args.workers}")
    print("=" * 68)

    total_start = time.perf_counter()
    results = []

    if args.workers <= 1:
        for i in range(1, args.count + 1):
            res = send_one(i, args.url, args.timeout)
            results.append(res)
            status_text = f"HTTP {res['status']}" if res["status"] else "FAIL"
            print(
                f"[{i:02d}/{args.count:02d}] {status_text:8s} | "
                f"instance={res['instance_id']:8s} | upstream={res['upstream']:15s} | {res['ms']:6.1f} ms"
            )
    else:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(send_one, i, args.url, args.timeout) for i in range(1, args.count + 1)]
            for fut in as_completed(futures):
                results.append(fut.result())
        results.sort(key=lambda r: r["index"])
        for res in results:
            status_text = f"HTTP {res['status']}" if res["status"] else "FAIL"
            print(
                f"[{res['index']:02d}/{args.count:02d}] {status_text:8s} | "
                f"instance={res['instance_id']:8s} | upstream={res['upstream']:15s} | {res['ms']:6.1f} ms"
            )

    total_sec = time.perf_counter() - total_start
    ok_results = [r for r in results if r["ok"]]
    failed_count = len(results) - len(ok_results)
    availability = (len(ok_results) / len(results) * 100.0) if results else 0.0
    avg_ms = (sum(r["ms"] for r in results) / len(results)) if results else 0.0

    counts = Counter(r["instance_id"] for r in ok_results)

    print("\n" + "-" * 68)
    print("ПІДСУМОК:")
    print(f"  Успішних запитів : {len(ok_results)}/{len(results)} ({availability:.1f}% доступності)")
    print(f"  Помилок          : {failed_count}")
    print(f"  Загальний час    : {total_sec:.2f} с")
    print(f"  Середня затримка : {avg_ms:.1f} ms")
    print("\nРозподіл за екземплярами:")
    if counts:
        for instance_id, cnt in sorted(counts.items()):
            pct = cnt / len(ok_results) * 100.0
            bar = "#" * cnt
            print(f"  {instance_id:10s}: {cnt:3d} запитів ({pct:5.1f}%)  {bar}")
    else:
        print("  Жоден екземпляр не відповів успішно.")
    print("=" * 68)


if __name__ == "__main__":
    main()
