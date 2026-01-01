import asyncio
import re
import socket
from asyncio import Semaphore
from datetime import datetime

# --------------------
# تنظیمات
# --------------------
INPUT_FILE = "proxies.txt"
TIMEOUT = 4
CONCURRENCY = 150   # گوشی ضعیف بود 50-100

OPEN_OUT = "open.txt"
CLOSED_OUT = "closed.txt"
BADFORMAT_OUT = "bad_format.txt"

# --------------------
# Regex
# --------------------
PROXY_LINK_RE = re.compile(
    r"(?:tg:\/\/proxy\?|https?:\/\/(?:t\.me|telegram\.me)\/proxy\?)"
    r"[^ \t\r\n]*server=([^&\s]+)[^ \t\r\n]*?port=(\d+)",
    re.IGNORECASE
)

HOSTPORT_RE = re.compile(r"^\s*([^\s:#]+)\s*:\s*(\d{1,5})\s*$")

def clean_line(s: str) -> str:
    return s.strip().rstrip(").,؛،!؟]}>\"'")

def parse_target(line: str):
    raw = clean_line(line)
    if not raw or raw.startswith("#"):
        return None

    m = PROXY_LINK_RE.search(raw)
    if m:
        return m.group(1), int(m.group(2)), raw

    m2 = HOSTPORT_RE.match(raw)
    if m2:
        return m2.group(1), int(m2.group(2)), raw

    return None

async def check_tcp(host: str, port: int, sem: Semaphore):
    async with sem:
        try:
            try:
                socket.getaddrinfo(host, port)
            except Exception:
                return False, "DNS_FAIL"

            fut = asyncio.open_connection(host, port)
            r, w = await asyncio.wait_for(fut, timeout=TIMEOUT)
            w.close()
            try:
                await w.wait_closed()
            except Exception:
                pass
            return True, "OPEN"

        except asyncio.TimeoutError:
            return False, "TIMEOUT"
        except Exception:
            return False, "CLOSED"

async def main():
    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        lines = [x.rstrip("\n") for x in f]

    targets, bad = [], []
    for line in lines:
        p = parse_target(line)
        if p:
            targets.append(p)
        else:
            raw = clean_line(line)
            if raw and not raw.startswith("#"):
                bad.append(raw)

    # حذف تکراری‌ها
    seen = set()
    uniq = []
    for h, p, raw in targets:
        if (h, p) not in seen:
            seen.add((h, p))
            uniq.append((h, p, raw))
    targets = uniq

    total = len(targets)
    print("=" * 50)
    print(f"Targets: {total}")
    print(f"Timeout: {TIMEOUT}s | Concurrency: {CONCURRENCY}")
    print("=" * 50)

    sem = Semaphore(CONCURRENCY)

    open_list = []
    closed_list = []

    async def runner(idx, host, port, raw):
        ok, status = await check_tcp(host, port, sem)
        tag = f"[{idx}/{total}] {host}:{port}"

        if ok:
            print(f"{tag}  ->  \033[92mOPEN\033[0m")
            open_list.append(raw)
        else:
            print(f"{tag}  ->  \033[91m{status}\033[0m")
            closed_list.append(f"{raw}  ->  {status}")

    tasks = [
        runner(i + 1, h, p, raw)
        for i, (h, p, raw) in enumerate(targets)
    ]

    await asyncio.gather(*tasks)

    # ذخیره خروجی
    with open(OPEN_OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(open_list) + ("\n" if open_list else ""))

    with open(CLOSED_OUT, "w", encoding="utf-8") as f:
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        f.write(f"Run: {stamp}\n")
        f.write("\n".join(closed_list) + ("\n" if closed_list else ""))

    if bad:
        with open(BADFORMAT_OUT, "w", encoding="utf-8") as f:
            f.write("\n".join(bad) + ("\n" if bad else ""))

    print("=" * 50)
    print(f"FINISHED")
    print(f"OPEN   : {len(open_list)} -> {OPEN_OUT}")
    print(f"CLOSED : {len(closed_list)} -> {CLOSED_OUT}")
    if bad:
        print(f"BADFMT : {len(bad)} -> {BADFORMAT_OUT}")
    print("=" * 50)

if __name__ == "__main__":
    asyncio.run(main())