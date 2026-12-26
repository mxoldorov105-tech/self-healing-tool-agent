import json
import re
import time
import urllib.error
import urllib.request

API_KEY = ""  # <-- kalitni shu qo'shtirnoq ichiga yozing. GitHub'ga kalit bilan yuklamang!
MODEL = "openai/gpt-oss-20b"
URL = "https://api.groq.com/openai/v1/chat/completions"

# Demo ma'lumotlar bazasi
ORDERS = {
    "8821": {"amount": 120.0, "status": "shipped", "days_ago": 5},
    "7310": {"amount": 120.0, "status": "delivered", "days_ago": 3},
    "9045": {"amount": 450.0, "status": "delivered", "days_ago": 42},
}

PROMPT = """You are a refund agent. Reply with ONE JSON object only:
{"tool": "process_refund", "args": {"order_id": "<digits>", "amount": <number>}}
Copy order_id and amount exactly as the customer stated them. Never adjust them.
If either is missing, or this is not a refund request, reply:
{"tool": "escalate", "args": {}}"""


class FormatError(Exception):
    """Agent tuzata oladigan xato: JSON yoki tur noto'g'ri."""


def call_llm(messages):
    body = json.dumps({
        "model": MODEL, "messages": messages, "temperature": 0,
        "reasoning_effort": "low",
        "response_format": {"type": "json_object"},
    }).encode()
    headers = {"Authorization": f"Bearer {API_KEY}",
               "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
    for attempt in range(4):
        try:
            req = urllib.request.Request(URL, data=body, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            text = e.read().decode()
            if e.code == 429 and attempt < 3:
                time.sleep(20)
            elif e.code == 400 and "json_validate_failed" in text:
                return ""  # buzuq JSON: tuzatish sikliga o'tadi
            else:
                raise SystemExit(f"API xatosi {e.code}: {text}")
        except OSError as e:
            raise SystemExit(f"Internet xatosi: {e}. Qayta ishga tushiring.")


def parse(raw):
    """Faqat format tekshiruvi."""
    try:
        data = json.loads(raw)
        tool, args = data["tool"], data["args"]
    except (ValueError, KeyError, TypeError):
        raise FormatError('Expected JSON with "tool" and "args".')
    if tool == "escalate":
        return tool, {}
    if tool != "process_refund" or not isinstance(args, dict) \
            or set(args) != {"order_id", "amount"}:
        raise FormatError("Use process_refund with order_id and amount only.")
    oid, amount = args["order_id"], args["amount"]
    if not isinstance(oid, str) or not re.fullmatch("[0-9]+", oid):
        raise FormatError("order_id must be a string of digits.")
    if type(amount) not in (int, float) or not 0 < amount < 1e9:
        raise FormatError("amount must be a positive number, not a string.")
    return tool, args


def execute(request, oid, amount):
    """Biznes qoidalari. Buzilsa, agentga 'tuzatish' imkoni berilmaydi."""
    numbers = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", request)]
    if float(oid) not in numbers or float(amount) not in numbers:
        return "REJECTED: values not found in customer request"
    order = ORDERS.get(oid)
    if order is None:
        return "REJECTED: order not found"
    if order["status"] == "refunded":
        return "REJECTED: already refunded"
    if order["days_ago"] > 30:
        return "REJECTED: older than 30 days"
    if amount > order["amount"]:
        return "REJECTED: amount exceeds order total"
    print(f"\nODAM TASDIG'I KERAK: #{oid} buyurtmaga {amount}$ qaytarilsinmi?")
    if input("ha yoki yoq deb yozing: ").strip().lower() != "ha":
        return "REJECTED: human did not approve"
    if not log({"time": time.time(), "human_approved": [oid, amount]}):
        return "REJECTED: cannot record the action"
    order["status"] = "refunded"
    return "SUCCESS"


def log(record):
    try:
        with open("audit.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
        return True
    except OSError as e:
        print(f"Log yozilmadi: {e}")
        return False


def run(request, first_reply=None, llm=None):
    """first_reply: tuzatishni namoyish qilish uchun ataylab buzilgan javob."""
    llm = llm or call_llm
    messages = [{"role": "system", "content": PROMPT},
                {"role": "user", "content": request}]
    print(f"\nCUSTOMER: {request}")
    result = "ESCALATED: could not get a valid tool call"
    for attempt in range(1, 4):
        injected = attempt == 1 and first_reply is not None
        raw = first_reply if injected else llm(messages)
        print(f"Attempt {attempt}{' (injected fault)' if injected else ''}: {raw}")
        log({"time": time.time(), "attempt": attempt, "model_said": raw,
             "injected": injected})
        try:
            tool, args = parse(raw)
        except FormatError as e:
            print(f"SELF-HEALING: {e}")
            print("XABAR: robot xato qildi va o'zi tuzatishga urinyapti.")
            messages += [{"role": "assistant", "content": raw},
                         {"role": "user", "content": f"Error: {e} Return fixed JSON."}]
            continue
        if tool == "escalate":
            result = "ESCALATED: sent to human operator"
        else:
            result = execute(request, args["order_id"], args["amount"])
        break
    print(f"RESULT: {result}")
    log({"time": time.time(), "request": request, "result": result})
    return result


if __name__ == "__main__":
    API_KEY = API_KEY.strip()
    if not API_KEY.startswith("gsk_"):
        raise SystemExit("API_KEY qatoriga kalitingizni yozing.")
    print("QOIDALAR: faqat pul qaytarish yoki operatorga yuborish. "
          "Pul faqat odam ruxsati bilan. Har qadam audit.jsonl ga yoziladi. "
          "Agent o'z kodini o'zgartira olmaydi.")
    # 1: ataylab buzilgan birinchi javob -> agent uni tuzatadi
    run("Refund 120 dollars for order #8821.",
        first_reply='{"tool": "process_refund", "args": '
                    '{"order_id": "8821", "amount": "120$"}}')
    # 2: summa buyurtmadan katta -> rad etiladi
    run("Refund 500 dollars for order #7310.")
    # 3: 30 kundan oshgan -> rad etiladi
    run("Cancel order #9045 and refund my 450 dollars.")
    # 4: ma'lumot yetarli emas -> operatorga
    run("I want my money back.")
