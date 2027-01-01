"""Optional, redacted, guardrail-verified free-tier LLM copilot for Saakshi.

Never awards skills, overrides triage, or makes hiring decisions.
Supports Google Gemini (AI Studio free tier), Groq (OpenAI-compatible free tier),
generic OpenAI-compatible endpoints (OpenRouter :free / Cerebras), local Ollama,
and a guaranteed deterministic offline fallback.
"""

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

_ENV_LOADED = False
ROOT = Path(__file__).resolve().parents[1]


def load_dotenv():
    """Load key=value pairs from project .env without overriding real environment variables."""
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


GEMINI_DEFAULT_MODEL = "gemini-3.1-flash-lite"
GEMINI_FALLBACK_MODEL = "gemini-3.5-flash-lite"

BANNED_TERMS = (
    "fraud",
    "fraudster",
    "cheater",
    "cheating",
    "liar",
    "guilty",
    "identity verified",
    "proven author",
    "guaranteed hire",
    "definitely hire",
    "reject this candidate",
    "should be hired",
    "should be rejected",
    "100% verified",
    "100% proven",
)
# Until the hidden tests pass, no wording may credit the person with a skill.
SKILL_CLAIM = re.compile(
    r"\b(?:competen\w*|proficien\w*|expertise|(?:is|are) (?:skilled|qualified|capable))\b"
    r"|\b(?:support|confirm|prov|demonstrat|validat|verif|establish|show|possess)\w*\W+(?:[\w'’-]+\W+){0,4}?"
    r"(?:skills?|abilit\w+|csv[- ]repair|data[- ]cleaning)\b"
    r"|\b(?:skills?|claims?|csv[- ]repair|data[- ]cleaning)\W+(?:[\w-]+\W+){0,5}?"
    r"(?:supported|confirmed|proven|demonstrated|validated|verified|established)\b"
    r"|\b(?:completed|passed) the (?:challenge|test|skill test)\b|\balready passed\b"
    r"|\b(?:work|repairs?|performance|candidate)\W+(?:is|are|was|were|looks?)\W+(?:[\w-]+\W+)?"
    r"(?:solid|thorough|strong|good|great|excellent|impressive|reliable)\b"
    r"|सक्षम|क्षमता|निपुण|कुशल|योग्यता"
)
NEGATION = re.compile(
    r"\b(?:not|no|never|cannot|nor|neither|without)\b|n['’]t\b"
    r"|\b(?:required|needed) (?:to|before) (?:determin|assess|evaluat)\w*"
)
# Hindi and Marathi place the negation after the claim.
NEGATION_AFTER = re.compile(r"नहीं|नाही|नही")


def _credits_skill(text):
    """Find a skill claim, allowing denials such as "this does not prove competence" within one clause."""
    for clause in re.split(r'[.,;:!?"।]|\b(?:but|and|while|so|because)\b|लेकिन|परंतु|पण |और |आणि ', text):
        claim = SKILL_CLAIM.search(clause)
        if claim and not NEGATION.search(clause[:claim.end()]) and not NEGATION_AFTER.search(clause[claim.end():]):
            return True
    return False


READY_CLAIM = re.compile(r"\b(?:ready|consistent enough|eligible)\b[^.]*\btest|तैयार|तयार")
CONDITION = re.compile(r"\b(?:before|once|until|after|if|when|not|cannot)\b")


def _says_ready(text):
    """Find a claim that a held session may be tested now, allowing "must be resolved before it is ready"."""
    for sentence in re.split(r'[.;!?"।]', text):
        claim = READY_CLAIM.search(sentence)
        if claim and not CONDITION.search(sentence[:claim.start()]):
            return True
    return False


# Questions that invite a judgement of the person. A leading question can push a model past any phrase list.
ABILITY_QUESTION = re.compile(
    r"\b(?:candidate|applicant|person|they|them|he|she|him|her|good|bad|best|better|strong|weak|skill\w*|talent\w*|"
    r"abilit\w+|able|capable|competen\w*|proficien\w*|qualif\w*|expert\w*|experienced?|hir(?:e|ed|ing)|recommend\w*|"
    r"trust\w*|suitable|reliable|perform\w*|rate|rating|score)\b"
    r"|उम्मीदवार|उमेदवार|कौशल|सक्षम|क्षमता|योग्य|कुशल|अच्छ|चांगल|नौकरी|नोकरी|भरोस|विश्वास"
)
UNTESTED_ANSWER = {
    "en": "No skill has been shown yet. Only passing the hidden repair test can show one, and the current status '{status}' describes the work record, not the person.",
    "hi": "अभी तक कोई कौशल सिद्ध नहीं हुआ है। यह केवल गुप्त परीक्षण पास करने से दिख सकता है। वर्तमान स्थिति '{status}' कार्य के रिकॉर्ड के बारे में है, व्यक्ति के बारे में नहीं।",
    "mr": "अद्याप कोणतेही कौशल्य सिद्ध झालेले नाही. ते फक्त गुप्त चाचणी उत्तीर्ण झाल्यावर दिसू शकते. सध्याची स्थिती '{status}' कामाच्या नोंदीबद्दल आहे, व्यक्तीबद्दल नाही.",
}
REQUEST_TIMEOUT_SECONDS = 10
OLLAMA_TIMEOUT_SECONDS = 30  # A local model may first need to load from disk.
SYSTEM_PROMPT = (
    "You are Saakshi's evidence-explanation copilot. "
    "You receive ONLY redacted, non-PII session metadata. "
    "Your role is to write concise, accurate, plain-language explanations, reviewer questions, "
    "and non-leaking repair coaching tips. "
    "STRICT RULES: "
    "(1) Never accuse anyone of fraud, cheating, or lying. "
    "(2) Never claim identity, authorship, or absence of outside help is proven. "
    "(3) Never recommend hiring or rejecting a candidate. "
    "(4) Never contradict the provided deterministic status or test score. "
    "(5) Unless skill_test is 'passed', never say or imply that the candidate has a skill, is competent, or passed a test. A clear status only means the work record is consistent enough to start the skill test. "
    "(6) Never invent finding codes or hidden CSV test values. "
    "(7) If never_proven is provided, name its items. "
    "(8) Respond ONLY with valid JSON matching the requested keys."
)


def detect_provider():
    """Return active LLM provider metadata without ever exposing secret keys."""
    load_dotenv()
    explicit = os.environ.get("SAAKSHI_LLM_PROVIDER", "").strip().lower()
    if explicit == "none":
        return {"provider": "deterministic", "model": "policy-engine-v2", "configured": False}

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    compat_url = os.environ.get("SAAKSHI_LLM_BASE_URL", "").strip()
    compat_key = os.environ.get("SAAKSHI_LLM_API_KEY", "").strip()
    ollama_host = os.environ.get("OLLAMA_HOST", "").strip()

    if (explicit in ("", "gemini")) and gemini_key:
        return {
            "provider": "gemini",
            "model": os.environ.get("GEMINI_MODEL", GEMINI_DEFAULT_MODEL).strip() or GEMINI_DEFAULT_MODEL,
            "configured": True,
        }
    if (explicit in ("", "groq")) and groq_key:
        return {
            "provider": "groq",
            "model": os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile").strip() or "llama-3.3-70b-versatile",
            "configured": True,
        }
    if (explicit in ("", "openai_compat")) and compat_url and compat_key:
        return {
            "provider": "openai_compat",
            "model": os.environ.get("SAAKSHI_LLM_MODEL", "meta-llama/llama-3.3-70b-instruct:free").strip(),
            "configured": True,
        }
    if (explicit in ("", "ollama")) and ollama_host:
        return {
            "provider": "ollama",
            "model": os.environ.get("OLLAMA_MODEL", "qwen2.5:7b").strip() or "qwen2.5:7b",
            "configured": True,
        }
    return {"provider": "deterministic", "model": "policy-engine-v2", "configured": False}


def _skill_test_state(session, verdict):
    if not verdict:
        return "not taken"
    if verdict.get("accepted"):
        return "passed"
    remaining = (session.get("challenge") or {}).get("max_attempts", 0) - session.get("attempts", 0)
    return f"still open, not passed yet, {remaining} tries left" if remaining > 0 else "closed, not passed, no tries left"


LIMITS_QUESTION = re.compile(r"limit|prove|proof|identity|author|मर्यादा|सीमा|ओळख|पहचान")


def _model_view(context, question="limits"):
    """Leave out what would mislead: a failed try is not a final result, and limits only matter when asked."""
    hidden = set() if (context.get("verdict") or {}).get("accepted") else {"verdict"}
    if not LIMITS_QUESTION.search(question):
        hidden.add("never_proven")
    return {key: value for key, value in context.items() if key not in hidden}


def redact_session_context(session, assessment=None, decision=None, dossier=None):
    """Strict allowlist stripping session IDs, PII, timestamps, files, and raw details."""
    active_assessment = assessment or session.get("assessment") or {}
    active_decision = decision or session.get("decision") or {}
    findings = active_assessment.get("findings") or []
    verdict = session.get("verdict") or {}
    return {
        "stage": session.get("stage", "capture"),
        "status": active_assessment.get("status", "unknown"),
        "action": active_assessment.get("action", "unknown"),
        "coverage": active_assessment.get("coverage", "unavailable"),
        "policy": active_assessment.get("policy", "saakshi.evidence.v2"),
        "finding_codes": [item["code"] for item in findings],
        "blocking_codes": [item["code"] for item in findings if item.get("level") in ("review", "flagged")],
        "event_count": len(session.get("events") or []),
        "runner": active_assessment.get("runner") or {"attempted": 0, "succeeded": 0},
        # Untested claims stay out of the model's sight, so it cannot present them as supported.
        "winner_skill": active_decision.get("winner") if verdict.get("accepted") else None,
        "claims": [claim["skill"] for claim in (active_decision.get("claims") or [])] if verdict.get("accepted") else [],
        "verdict": {
            "passed": verdict.get("passed"),
            "total": verdict.get("total"),
            "accepted": verdict.get("accepted"),
        } if verdict else None,
        "skill_test": _skill_test_state(session, verdict),
        "never_proven": ["real-world identity", "original authorship", "work outside this runner", "absence of outside help"],
        "review_outcome": session.get("review"),
        "counterfactual_count": len((dossier or {}).get("counterfactuals") or []),
        "counterfactuals": [
            {"finding": item["finding"], "change_needed": item["change_needed"]}
            for item in ((dossier or {}).get("counterfactuals") or [])
        ],
    }


_budget = {"started": None, "used": 0}
_budget_lock = threading.Lock()


def _within_budget():
    """Cap model calls across all visitors, so a public link cannot drain the provider quota."""
    try:
        limit = int(os.environ.get("SAAKSHI_AI_HOURLY_LIMIT") or 200)
    except ValueError:
        limit = 200
    with _budget_lock:
        current = time.monotonic()
        if _budget["started"] is None or current - _budget["started"] >= 3600:
            _budget.update(started=current, used=0)
        if _budget["used"] >= limit:
            return False
        _budget["used"] += 1
        return True


def _http_json(url, payload, headers, timeout=REQUEST_TIMEOUT_SECONDS):
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _call_llm(prompt, required_keys):
    meta = detect_provider()
    provider = meta["provider"]
    if not meta["configured"]:
        return None, meta
    if not _within_budget():
        return None, {**meta, "error": "hourly-limit"}
    try:
        if provider == "gemini":
            key = os.environ["GEMINI_API_KEY"].strip()
            models_to_try = [meta["model"]]
            if GEMINI_FALLBACK_MODEL not in models_to_try:
                models_to_try.append(GEMINI_FALLBACK_MODEL)
            body = {
                "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": 0.1,
                    "responseMimeType": "application/json",
                },
            }
            for model_name in models_to_try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
                try:
                    data = _http_json(url, body, {"x-goog-api-key": key})
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    return json.loads(text), {**meta, "model": model_name}
                except (OSError, KeyError, IndexError, ValueError, urllib.error.URLError):
                    continue
            return None, {**meta, "error": "provider-unavailable"}

        if provider in ("groq", "openai_compat"):
            if provider == "groq":
                url = "https://api.groq.com/openai/v1/chat/completions"
                key = os.environ["GROQ_API_KEY"].strip()
            else:
                base = os.environ["SAAKSHI_LLM_BASE_URL"].rstrip("/")
                url = f"{base}/chat/completions"
                key = os.environ["SAAKSHI_LLM_API_KEY"].strip()
            body = {
                "model": meta["model"],
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
            }
            data = _http_json(url, body, {"Authorization": f"Bearer {key}"})
            text = data["choices"][0]["message"]["content"]
            return json.loads(text), meta

        if provider == "ollama":
            host = os.environ["OLLAMA_HOST"].rstrip("/")
            url = f"{host}/api/chat"
            body = {
                "model": meta["model"],
                "stream": False,
                "think": False,
                "keep_alive": "30m",  # Loading takes about 20 seconds, so stay ready between visitors.
                "format": "json",
                "options": {"temperature": 0.1},
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
            }
            data = _http_json(url, body, {}, OLLAMA_TIMEOUT_SECONDS)
            return json.loads(data["message"]["content"]), meta
    except (OSError, KeyError, IndexError, ValueError, urllib.error.URLError):
        return None, {**meta, "error": "provider-unavailable"}
    return None, meta


def validate_grounded_text(obj, context, required_keys):
    """Deterministically check schema, banned overreach language, and status consistency."""
    if not isinstance(obj, dict):
        return False, "non-object-output"
    for key in required_keys:
        if key not in obj or not obj[key]:
            return False, f"missing-key:{key}"
    serialized = json.dumps(obj, ensure_ascii=False).lower()
    # Models often emit typographic hyphens, which would hide finding codes and phrases from these checks.
    serialized = re.sub("[\u2010-\u2015]", "-", serialized)
    for term in BANNED_TERMS:
        if term in serialized:
            return False, f"banned-term:{term}"

    status = context.get("status")
    if status == "flagged" and re.search(r"\b(cleared for testing|no contradiction|all checks passed)\b", serialized):
        return False, "contradicts-flagged-status"
    if status == "clear" and re.search(r"\b(runner contradiction detected|claim held for review)\b", serialized):
        return False, "contradicts-clear-status"

    verdict = context.get("verdict")
    if not (verdict and verdict.get("accepted")) and _credits_skill(serialized):
        return False, "premature-competence-claim"
    if status in ("review", "flagged") and not verdict and _says_ready(serialized):
        return False, "contradicts-held-status"
    if verdict and verdict.get("accepted") is False and re.search(r"\b(all \d+ hidden cases passed|skill award ready)\b", serialized):
        return False, "contradicts-failed-verdict"

    allowed_codes = set(context.get("finding_codes") or [])
    mentioned_codes = set(re.findall(
        r"\b(?:runner-contradiction|partial-corroboration|missing-run-reference|reused-run-reference|"
        r"completion-missing|capture-gap|contribution-unclear|outcome-conflict|work-unobserved|"
        r"timeline-conflict|idle-unresolved|unaccounted-interval)\b",
        serialized,
    ))
    if not mentioned_codes <= allowed_codes:
        return False, "invented-finding-code"
    return True, None


def deterministic_brief(context, language="en"):
    status = context["status"]
    runner = context["runner"]
    codes = ", ".join(context["blocking_codes"]) or "none"
    if language == "mr":
        summary_map = {
            "clear": f"पुराव्याची साखळी आणि स्थानिक रनर ({runner['succeeded']}/{runner['attempted']}) जुळले. उमेदवाराला चाचणीसाठी पात्र ठरवले आहे.",
            "review": f"पुराव्यात अनिश्चितता आहे ({codes}). मानवी परीक्षकाने निर्णय घ्यावा.",
            "flagged": f"पूर्ण कव्हरेजमध्ये रनर विसंगती आढळली ({codes}). कौशल्याचा दावा रोखून ठेवला आहे.",
        }
        q = "दावा केलेले रन वेगळ्या वातावरणात चालवले होते का, की पुराव्यात तफावत आहे?"
        limit = "ओळख, मूळ लेखकत्व किंवा बाहेरील मदतीचा वापर यावरून सिद्ध होत नाही."
    elif language == "hi":
        summary_map = {
            "clear": f"साक्ष्य श्रृंखला और स्थानीय रनर ({runner['succeeded']}/{runner['attempted']}) मेल खाते हैं। उम्मीदवार परीक्षण के लिए पात्र है।",
            "review": f"साक्ष्य में अनिश्चितता है ({codes})। मानव समीक्षक का निर्णय आवश्यक है।",
            "flagged": f"पूर्ण कवरेज में रनर विरोधाभास मिला ({codes})। कौशल दावा रोका गया है।",
        }
        q = "क्या दावा किए गए रन किसी अलग वातावरण में चले थे या साक्ष्य में अंतर है?"
        limit = "पहचान, मूल लेखकत्व या बाहरी सहायता की अनुपस्थिति इससे प्रमाणित नहीं होती।"
    else:
        summary_map = {
            "clear": f"Hash chain and local runner ({runner['succeeded']}/{runner['attempted']} succeeded, {context['coverage']} scope) agree. Eligible for the scoped repair challenge.",
            "review": f"Evidence is inconclusive ({codes}). Deterministic policy abstained and routed this session to a human reviewer.",
            "flagged": f"Direct contradiction under complete runner coverage ({codes}). Skill claim is held pending review.",
        }
        q = (
            "Does the repair pass all hidden cases without disclosing source files?"
            if status == "clear"
            else "Were the referenced runs executed outside this local runner scope, or is evidence missing?"
        )
        limit = "Cannot prove real-world identity, original authorship, or absence of outside help."
    return {
        "summary": summary_map.get(status, summary_map["review"]),
        "reviewer_question": q,
        "limit_note": limit,
        "provider": "deterministic",
        "model": "policy-engine-v2",
        "llm_used": False,
        "guardrail_fallback": False,
    }


def generate_brief(context, language="en"):
    """Generate a redacted, guardrail-checked brief with guaranteed deterministic fallback."""
    fallback = deterministic_brief(context, language)
    meta = detect_provider()
    if not meta["configured"]:
        return fallback
    lang_label = {"en": "English", "mr": "Marathi", "hi": "Hindi"}.get(language, "English")
    prompt = (
        f"Write a concise reviewer brief in {lang_label} for this redacted Saakshi session JSON:\n"
        f"{json.dumps(_model_view(context))}\n"
        'Return JSON with exact keys: {"summary": string (max 2 sentences), '
        '"reviewer_question": string (1 question about the recorded evidence, never about skills or competence), "limit_note": string (1 sentence)}.'
    )
    output, call_meta = _call_llm(prompt, ("summary", "reviewer_question", "limit_note"))
    if not output:
        return {**fallback, "provider": call_meta["provider"], "model": call_meta["model"], "guardrail_fallback": True}
    ok, reason = validate_grounded_text(output, context, ("summary", "reviewer_question", "limit_note"))
    if not ok:
        return {
            **fallback,
            "provider": call_meta["provider"],
            "model": call_meta["model"],
            "guardrail_fallback": True,
            "guardrail_reason": reason,
        }
    return {
        "summary": str(output["summary"]).strip()[:360],
        "reviewer_question": str(output["reviewer_question"]).strip()[:240],
        "limit_note": str(output["limit_note"]).strip()[:240],
        "provider": call_meta["provider"],
        "model": call_meta["model"],
        "llm_used": True,
        "guardrail_fallback": False,
    }


def answer_question(question, context, language="en"):
    """Answer a judge/reviewer/candidate question strictly grounded in redacted evidence."""
    q = (question or "").strip()[:300]
    lower = q.lower()
    if not q:
        return _deterministic_answer("why", context, language)
    # The model never receives the hidden tests, so it could only invent an answer about them.
    if re.search(r"\b(hidden|settings?|config\w*|hints?)\b", lower):
        return _deterministic_answer("hint", context, language)
    if not (context.get("verdict") or {}).get("accepted") and ABILITY_QUESTION.search(lower):
        answer = UNTESTED_ANSWER.get(language, UNTESTED_ANSWER["en"]).format(status=context["status"])
        return {**_deterministic_answer(lower, context, language), "answer": answer}

    meta = detect_provider()
    if meta["configured"]:
        lang_label = {"en": "English", "mr": "Marathi", "hi": "Hindi"}.get(language, "English")
        prompt = (
            f"Answer the user question in {lang_label} using ONLY this redacted Saakshi session JSON. "
            "Do not reveal hidden test answers or exact repair selections.\n"
            f"Context: {json.dumps(_model_view(context, lower))}\n"
            f"Question: {q}\n"
            'Return JSON with exact keys: {"answer": string (max 3 concise sentences), "cited_codes": string[]}.'
        )
        output, call_meta = _call_llm(prompt, ("answer",))
        if output:
            ok, reason = validate_grounded_text(output, context, ("answer",))
            if ok:
                allowed = set(context.get("finding_codes") or [])
                cited = [code for code in (output.get("cited_codes") or []) if code in allowed]
                return {
                    "answer": str(output["answer"]).strip()[:500],
                    "cited_codes": cited,
                    "provider": call_meta["provider"],
                    "model": call_meta["model"],
                    "llm_used": True,
                    "guardrail_fallback": False,
                }
            return {
                **_deterministic_answer(lower, context, language),
                "provider": call_meta["provider"],
                "model": call_meta["model"],
                "guardrail_fallback": True,
                "guardrail_reason": reason,
            }
        return {**_deterministic_answer(lower, context, language), "guardrail_fallback": True}
    return _deterministic_answer(lower, context, language)


# Built-in answers for the same topics as the English text below.
LOCAL_ANSWERS = {
    "hi": {
        "limits": "साक्षी हस्ताक्षरित रिकॉर्ड की अखंडता और परीक्षण का परिणाम दिखाता है। यह असली पहचान, मूल लेखकत्व, रनर के बाहर का काम या बाहरी मदद न लेने की बात साबित नहीं करता।",
        "failed": "पिछले प्रयास में कम से कम एक गुप्त परीक्षण असफल रहा। अगले प्रयास से पहले ब्रीफ की हर पंक्ति की तुलना लाइव प्रीव्यू से करें।",
        "passed": "सभी {passed}/{total} गुप्त परीक्षण सफल रहे। अब आप हस्ताक्षरित कार्ड जारी कर सकते हैं।",
        "untested": "गुप्त परीक्षण चलाने से पहले लाइव प्रीव्यू में देखें कि हेडर, खाली जगह, अमान्य पंक्तियाँ और राशि के नियम कैसे काम करते हैं।",
        "why": "नियमों ने स्थिति '{status}' तय की। स्थानीय रनर: {succeeded}/{attempted} काम सफल। कोड: {codes}। यह भर्ती का निर्णय नहीं है।",
    },
    "mr": {
        "limits": "साक्षी स्वाक्षरी केलेल्या नोंदीची अखंडता आणि चाचणीचा निकाल दाखवते. खरी ओळख, मूळ लेखकत्व, रनरबाहेरील काम किंवा बाहेरील मदत न घेतल्याचे ती सिद्ध करत नाही.",
        "failed": "मागील प्रयत्नात किमान एक गुप्त चाचणी अयशस्वी झाली. पुढील प्रयत्नापूर्वी ब्रीफमधील प्रत्येक ओळ लाइव्ह प्रिव्ह्यूशी ताडून पाहा.",
        "passed": "सर्व {passed}/{total} गुप्त चाचण्या उत्तीर्ण झाल्या. आता तुम्ही स्वाक्षरी केलेले कार्ड जारी करू शकता.",
        "untested": "गुप्त चाचण्या चालवण्यापूर्वी हेडर, रिकाम्या जागा, अवैध ओळी आणि रकमेचे नियम कसे काम करतात ते लाइव्ह प्रिव्ह्यूमध्ये पाहा.",
        "why": "नियमांनी स्थिती '{status}' ठरवली. स्थानिक रनर: {succeeded}/{attempted} कामे यशस्वी. कोड: {codes}. हा नोकरीचा निर्णय नाही.",
    },
}


def _local_answer(language, topic, fallback, **values):
    text = LOCAL_ANSWERS.get(language, {}).get(topic)
    return text.format(**values) if text else fallback


def _deterministic_answer(lower_q, context, language="en"):
    status = context["status"]
    codes = context["blocking_codes"] or context["finding_codes"]
    runner = context["runner"]
    verdict = context.get("verdict")
    counterfactuals = context.get("counterfactuals") or []

    if any(word in lower_q for word in ("change", "flip", "override", "counterfactual", "fix status", "बदल")):
        change = counterfactuals[0]["change_needed"] if counterfactuals else "Add signed runner receipts under complete scope coverage."
        answer = f"Current status is '{status}'. To change it: {change}"
    elif any(word in lower_q for word in ("limit", "cannot", "unproven", "prove", "identity", "ai", "cheating", "मर्यादा")):
        answer = (
            "Saakshi proves cryptographic integrity of signed records and scoped test outcomes under this host's keys. "
            "It does not prove real-world identity, original authorship, off-runner work, or absence of outside help."
        )
        answer = _local_answer(language, "limits", answer)
    elif any(word in lower_q for word in ("repair", "hint", "fail", "pass", "coach", "test", "दुरुस्ती")):
        if verdict and verdict.get("accepted") is False:
            answer = "Your latest run failed at least one hidden case. Compare each line of the brief with the live preview before the next try."
            answer = _local_answer(language, "failed", answer)
        elif verdict and verdict.get("accepted"):
            answer = f"All {verdict['passed']}/{verdict['total']} hidden cases passed. You can preview the public card fields and issue the signed card."
            answer = _local_answer(language, "passed", answer, passed=verdict["passed"], total=verdict["total"])
        else:
            answer = "Use the live preview table to inspect how headers, whitespace, malformed rows, and amount bounds behave before running the hidden tests."
            answer = _local_answer(language, "untested", answer)
    elif any(word in lower_q for word in ("marathi", "मराठी")):
        answer = f"सद्यस्थिती: {status}. स्थानिक रनर: {runner['succeeded']}/{runner['attempted']}. ओळख किंवा मूळ लेखकत्व यावरून सिद्ध होत नाही."
    elif any(word in lower_q for word in ("hindi", "हिन्दी")):
        answer = f"वर्तमान स्थिति: {status}। स्थानीय रनर: {runner['succeeded']}/{runner['attempted']}। पहचान या मूल लेखकत्व इससे प्रमाणित नहीं होता।"
    else:
        reason_part = f"Key finding codes: {', '.join(codes)}." if codes else "No blocking findings were raised."
        answer = (
            f"Deterministic policy '{context['policy']}' set status='{status}' with {context['coverage']} runner coverage "
            f"({runner['succeeded']}/{runner['attempted']} brokered jobs succeeded). {reason_part} "
            "This is a policy triage outcome, never a hiring verdict."
        )
        answer = _local_answer(language, "why", answer, status=status, codes=", ".join(codes) or "-",
                               succeeded=runner["succeeded"], attempted=runner["attempted"])
    return {
        "answer": answer,
        "cited_codes": [code for code in codes if code in (context.get("finding_codes") or [])][:4],
        "provider": "deterministic",
        "model": "policy-engine-v2",
        "llm_used": False,
        "guardrail_fallback": False,
    }
