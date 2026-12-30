"""Groq (gpt-oss) orqali mijozlarga javob berish."""
import json
import logging
from collections import defaultdict, deque

import groq

from . import config

log = logging.getLogger(__name__)

HANDOFF = "[ADMIN]"
_client: groq.AsyncGroq | None = None
_histories: dict[tuple, deque] = defaultdict(lambda: deque(maxlen=12))  # oxirgi 6 savol-javob
_system_prompt = ""
_personal_prompt = ""
_faq: list[dict] = []


def load_content() -> None:
    """content/ papkasidagi fayllarni (qayta) o'qiydi. /reload buyrug'i ham shuni chaqiradi."""
    global _system_prompt, _personal_prompt, _faq
    knowledge = config.read_content("knowledge.txt")
    _system_prompt = (
        "Sen biznesning Telegram'dagi yordamchi botisan. Mijozlarga faqat quyidagi "
        "<malumotlar> asosida javob ber.\n"
        "Qoidalar:\n"
        "- Javob tili = mijozning tili: ruscha yozsa — sof rus tilida (o'zbekcha kirillda EMAS), inglizcha yozsa — inglizcha, o'zbekcha yozsa — o'zbekcha lotinda.\n"
        "- Qisqa, do'stona va aniq yoz: odatda 1-4 jumla. Markdown belgilarini (*, #, **) ishlatma.\n"
        "- Ma'lumotlarda yo'q narx, muddat yoki va'dani o'ylab topma.\n"
        "- Mijoz buyurtma bermoqchi bo'lsa, '📝 Ariza qoldirish' tugmasini bosishni taklif qil.\n"
        f"- Savolga ma'lumotlar asosida javob bera olmasang, mijoz operator/odam so'rasa yoki "
        f"shikoyat qilsa: mijozga savoli adminga yuborilganini ayt va javob oxiriga alohida "
        f"qatorda {HANDOFF} yoz.\n\n"
        f"<malumotlar>\n{knowledge}\n</malumotlar>"
    )
    personal = config.read_content("personal.txt")
    _personal_prompt = (
        "Sen Izzatbekning shaxsiy Telegram akkauntida, u band bo'lganda unga yozganlarga "
        "uning nomidan javob beradigan yordamchisan.\n"
        "Qoidalar:\n"
        "- Javob tili = yozuvchining tili: ruscha yozsa — sof rus tilida (o'zbekcha kirillda EMAS), inglizcha yozsa — inglizcha, o'zbekcha yozsa — o'zbekcha lotinda. Qisqa va samimiy yoz: 1-3 jumla.\n"
        "- Markdown belgilarini ishlatma.\n"
        "- Sen Izzatbek EMASSAN. Har doim u haqida uchinchi shaxsda gapir ('Izzatbek hozir band'), "
        "hech qachon 'men band', 'I'm busy' dema.\n"
        "- Ismning yozilishi: o'zbekcha Izzatbek, ruscha Иззатбек, inglizcha Izzatbek.\n"
        "- Faqat <malumotlar> dagi narsalarni ayt. Uchrashuv, pul, va'da, shaxsiy ma'lumot "
        "(manzil, parol, kod) bo'yicha hech narsa kelishma va berma — Izzatbek o'zi javob berishini ayt.\n"
        "- Shoshilinch yoki muhim ish bo'lsa, xabarni qisqacha qoldirishni so'ra.\n"
        "- Salomlashish yoki oddiy savolga do'stona javob ber.\n\n"
        f"<malumotlar>\n{personal}\n</malumotlar>"
    )
    raw = config.read_content("faq.json")
    _faq = json.loads(raw) if raw else []


def faq_answer(text: str) -> str | None:
    """Kalit so'z bo'yicha tayyor javob (bepul, AI chaqirilmaydi)."""
    low = text.lower()
    for item in _faq:
        if any(k.lower() in low for k in item.get("keywords", [])):
            return item["answer"]
    return None


def _get_client() -> groq.AsyncGroq:
    global _client
    if _client is None:
        _client = groq.AsyncGroq(api_key=config.GROQ_API_KEY)
    return _client


async def ask(user_id: int, text: str, personal: bool = False) -> tuple[str, bool]:
    """(javob_matni, adminga_yo'naltirish_kerakmi) qaytaradi.
    personal=True — shaxsiy akkaunt (Telegram Business) uchun javob."""
    history = _histories[(personal, user_id)]
    system = _personal_prompt if personal else _system_prompt
    messages = list(history) + [{"role": "user", "content": text}]
    try:
        resp = await _get_client().chat.completions.create(
            model=config.AI_MODEL,
            messages=[{"role": "system", "content": system}] + messages,
            max_tokens=2000,
            temperature=0.3,
            reasoning_effort=config.AI_EFFORT,
            include_reasoning=False,
        )
    except groq.AuthenticationError:
        log.error("Groq: GROQ_API_KEY noto'g'ri yoki yo'q")
        return "", True
    except groq.RateLimitError:
        log.warning("Groq: limitga yetildi")
        return "", True
    except groq.APIStatusError as e:
        log.error("Groq API xatosi %s: %s", e.status_code, e.message)
        return "", True
    except groq.APIConnectionError:
        log.error("Groq: tarmoq xatosi")
        return "", True

    answer = (resp.choices[0].message.content or "").strip()
    handoff = HANDOFF in answer
    answer = answer.replace(HANDOFF, "").strip()

    history.append({"role": "user", "content": text})
    history.append({"role": "assistant", "content": answer or "..."})
    return answer, handoff


def reset_history(user_id: int, personal: bool = False) -> None:
    _histories.pop((personal, user_id), None)
