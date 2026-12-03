import pytest

from app.llm.base import AllProvidersFailed, LLMError, Message, Provider
from app.llm.json_utils import JSONExtractionError, extract_json, parse_model
from app.llm.router import DiskCache, LLMRouter
from pydantic import BaseModel


class FakeProvider(Provider):
    def __init__(self, name, outcomes):
        self.name = name
        self.outcomes = list(outcomes)  # str -> success, Exception -> raise
        self.calls = 0

    def generate_text(self, messages, *, json_mode=False, temperature=0.2):
        self.calls += 1
        out = self.outcomes.pop(0) if self.outcomes else "default"
        if isinstance(out, Exception):
            raise out
        return out


def rate_limited(name):
    return LLMError("HTTP 429", provider=name, retryable=True)


MSG = [Message("user", "hi")]


def make_router(*providers, **kw):
    kw.setdefault("retries_per_provider", 2)
    return LLMRouter(list(providers), backoff_max_s=0, **kw)


def test_first_provider_success():
    a, b = FakeProvider("a", ["hello"]), FakeProvider("b", ["nope"])
    res = make_router(a, b).text(MSG)
    assert (res.text, res.provider) == ("hello", "a")
    assert b.calls == 0


def test_retry_then_success_same_provider(monkeypatch):
    monkeypatch.setattr("tenacity.nap.time.sleep", lambda s: None)
    a = FakeProvider("a", [rate_limited("a"), "ok"])
    res = make_router(a).text(MSG)
    assert res.text == "ok" and a.calls == 2


def test_falls_back_and_cools_down(monkeypatch):
    monkeypatch.setattr("tenacity.nap.time.sleep", lambda s: None)
    a = FakeProvider("a", [rate_limited("a"), rate_limited("a")])
    b = FakeProvider("b", ["from b", "from b again"])
    router = make_router(a, b, cooldown_s=300)
    assert router.text(MSG).provider == "b"
    # a is cooling down, so the next request goes straight to b
    assert router.text([Message("user", "again")]).provider == "b"
    assert a.calls == 2


def test_non_retryable_falls_through_without_retry():
    a = FakeProvider("a", [LLMError("HTTP 401", provider="a", retryable=False)])
    b = FakeProvider("b", ["ok"])
    assert make_router(a, b).text(MSG).provider == "b"
    assert a.calls == 1


def test_all_fail():
    a = FakeProvider("a", [LLMError("bad", provider="a")])
    with pytest.raises(AllProvidersFailed) as ei:
        make_router(a).text(MSG)
    assert "a" in ei.value.errors


def test_vision_skips_non_vision_providers():
    with pytest.raises(AllProvidersFailed):
        make_router(FakeProvider("a", ["x"])).vision("p", [b"img"])


def test_cache(tmp_path):
    a = FakeProvider("a", ["first", "second"])
    router = make_router(a, cache=DiskCache(tmp_path))
    assert router.text(MSG).text == "first"
    again = router.text(MSG)
    assert again.text == "first" and again.cached and a.calls == 1


# ---- json utils -------------------------------------------------------------
class Item(BaseModel):
    name: str
    marks: int


@pytest.mark.parametrize("text", [
    '{"name": "Q1", "marks": 5}',
    '```json\n{"name": "Q1", "marks": 5}\n```',
    'Sure! Here it is:\n{"name": "Q1", "marks": 5}\nHope that helps {really}.',
    'prefix {"name": "Q1 {braces} \\"quoted\\"", "marks": 5} suffix',
])
def test_extract_json(text):
    assert extract_json(text)["marks"] == 5


def test_extract_json_fails():
    with pytest.raises(JSONExtractionError):
        extract_json("no json here")


def test_parse_model_repairs_once():
    calls = []

    def repair(bad, err):
        calls.append(err)
        return '{"name": "Q1", "marks": 3}'

    assert parse_model('{"name": "Q1"}', Item, repair).marks == 3
    assert len(calls) == 1


# ---- gemini model fallback --------------------------------------------------
class _APIError(Exception):
    def __init__(self, code):
        super().__init__(f"status {code}")
        self.code = code


class _Resp:
    def __init__(self, text):
        self.text = text


def _gemini_with(outcomes):
    from app.llm.gemini import GeminiProvider

    calls = []

    class Models:
        def generate_content(self, model, contents, config):
            calls.append(model)
            out = outcomes[model]
            if isinstance(out, Exception):
                raise out
            return _Resp(out)

    p = GeminiProvider("test-key", "gemini-4-hydrogen, gemini-3.8-flash", "gemini-4-hydrogen", 5)
    p._client = type("FakeClient", (), {"models": Models()})()
    return p, calls


def test_gemini_falls_back_to_next_model_on_rate_limit():
    p, calls = _gemini_with({"gemini-4-hydrogen": _APIError(429), "gemini-3.8-flash": "ok"})
    assert p.generate_text(MSG) == "ok"
    assert calls == ["gemini-4-hydrogen", "gemini-3.8-flash"] and p.last_model == "gemini-3.8-flash"


def test_gemini_auth_error_does_not_try_next_model():
    p, calls = _gemini_with({"gemini-4-hydrogen": _APIError(401), "gemini-3.8-flash": "ok"})
    with pytest.raises(LLMError) as ei:
        p.generate_text(MSG)
    assert calls == ["gemini-4-hydrogen"] and not ei.value.retryable


def test_gemini_last_model_failure_is_retryable_for_router():
    p, calls = _gemini_with({"gemini-4-hydrogen": _APIError(429), "gemini-3.8-flash": _APIError(429)})
    with pytest.raises(LLMError) as ei:
        p.generate_text(MSG)
    assert ei.value.retryable and len(calls) == 2


def test_gemini_timeout_moves_to_next_model():
    class ReadTimeout(Exception):
        pass

    p, calls = _gemini_with({"gemini-4-hydrogen": ReadTimeout("timed out"), "gemini-3.8-flash": "ok"})
    assert p.generate_text(MSG) == "ok" and calls == ["gemini-4-hydrogen", "gemini-3.8-flash"]
