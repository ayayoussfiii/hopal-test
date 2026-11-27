import pathlib
p = pathlib.Path("src/llm.py")
s = p.read_text(encoding="utf-8")
if "_chat_once" in s:
    raise SystemExit("llm.py est deja corrige : rien a faire")

def rep(old, new):
    global s
    assert old in s, "motif introuvable : " + old[:50]
    s = s.replace(old, new, 1)

rep('class LLMError(RuntimeError):\n    pass\n',
    'class LLMError(RuntimeError):\n    def __init__(self, message, status=None):\n        super().__init__(message)\n        self.status = status\n')
rep('def chat(cfg: LLMConfig, messages: list[dict], temperature: float = 0.0, max_tokens: int = 4000, timeout: int = 120) -> dict:',
    'def _chat_once(cfg: LLMConfig, messages: list[dict], temperature: float = 0.0, max_tokens: int = 6000, timeout: int = 120) -> dict:')
rep('raise LLMError(f"HTTP {e.response.status_code} : {e.response.text[:300]}") from e',
    'raise LLMError(f"HTTP {e.response.status_code} : {e.response.text[:300]}", status=e.response.status_code) from e')
marker = '    return {"text": text, "tokens_in": usage[0], "tokens_out": usage[1], "secondes": round(time.time() - t0, 2)}\n'
rep(marker, marker + '''

RETRY_STATUS = {429, 500, 502, 503, 504}
RETRY_WAITS = (5, 15, 30, 60)


def chat(cfg: LLMConfig, messages: list[dict], temperature: float = 0.0, max_tokens: int = 6000, timeout: int = 120) -> dict:
    """Comme _chat_once, avec reessais automatiques sur les erreurs temporaires (429, 5xx)."""
    for attente in (*RETRY_WAITS, None):
        try:
            return _chat_once(cfg, messages, temperature, max_tokens, timeout)
        except LLMError as e:
            if e.status not in RETRY_STATUS or attente is None:
                raise
            time.sleep(attente)
''')
rep('os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")', 'os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")')
rep('"Llama 3.1 8B (Meta, open-weight, petit)"', '"GPT-OSS 20B (OpenAI, open-weight, petit)"')
rep('os.environ.get("LLAMA_MODEL", "llama-3.1-8b-instant")', 'os.environ.get("LLAMA_MODEL", "openai/gpt-oss-20b")')
rep('family="Meta Llama"', 'family="OpenAI gpt-oss"')
p.write_text(s, encoding="utf-8")
print("llm.py corrige : Gemini 3.8 flash, GPT-OSS 20B via Groq, reessais automatiques")
