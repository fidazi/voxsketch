"""Deterministic AI boundary tests; no model imports or downloads."""
import json
import sys
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.ml.attribute_analysis import AttributeAnalysisError, LocalAttributeAnalyzer, failure_reason, parse_attributes_response
from app.services.attributes import AttributeExtractionService


@pytest.mark.parametrize("response", [
    '{"hair": {"color": "black"}', '{"eyes":{"extra":true}}',
    '{"gender":"male","gender":"female"}', '{} {}',
    '[]', '{"hair":{"color":"purple"}}', 'explanation {}',
])
def test_invalid_output_is_rejected(response):
    with pytest.raises(AttributeAnalysisError):
        parse_attributes_response(response)


@pytest.mark.parametrize("statement,payload", [
    ("He had black hair.", {"hair": {"color": "black"}}),
    ("He wore glasses and had a scar on his left cheek.",
     {"accessories": ["glasses"], "visible_marks": ["scar on left cheek"]}),
    ("His eyes may have been blue or green.",
     {"free_text_notes": ["Eyes may have been blue or green."]}),
    ("He had no beard.", {"facial_hair": {"type": "none"}}),
])
def test_mocked_ai_mapping(monkeypatch, statement, payload):
    import app.services.attributes as service
    monkeypatch.setattr(get_settings(), "attribute_extractor", "ai")
    def analyze(text):
        assert text == statement
        return parse_attributes_response(json.dumps(payload))
    monkeypatch.setattr(service, "get_attribute_analyzer", lambda: SimpleNamespace(analyze=analyze))
    result = AttributeExtractionService().extract(statement, confirmed=True).attributes
    for key, value in payload.items():
        if isinstance(value, dict):
            for field, expected in value.items():
                assert getattr(getattr(result, key), field) == expected
        else:
            assert getattr(result, key) == value
    assert result.eyes.color is None
    assert result.hair.length is None
    assert result.nose.shape is None
    assert result.skin_tone is None


@pytest.mark.parametrize("mode,fallback,raises", [("ai", True, True), ("auto", False, True), ("auto", True, False)])
def test_failure_policy_and_private_logs(monkeypatch, caplog, mode, fallback, raises):
    import app.services.attributes as service
    settings = get_settings()
    monkeypatch.setattr(settings, "attribute_extractor", mode)
    monkeypatch.setattr(settings, "mock_mode", False)
    monkeypatch.setattr(settings, "attribute_ai_fallback_to_rules", fallback)
    def fail(text):
        raise RuntimeError("PRIVATE WITNESS TEXT")
    monkeypatch.setattr(service, "get_attribute_analyzer", lambda: SimpleNamespace(analyze=fail))
    if raises:
        with pytest.raises(AttributeAnalysisError):
            AttributeExtractionService().extract("Black hair", confirmed=True)
    else:
        assert AttributeExtractionService().extract("Black hair", confirmed=True).attributes.hair.color == "black"
    assert "PRIVATE WITNESS TEXT" not in caplog.text


def test_invalid_configuration():
    for config in ({"attribute_extractor": "typo"}, {"attribute_ai_max_new_tokens": 0}, {"attribute_ai_max_input_tokens": -1}):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **config)


def test_failure_reason_is_safe_and_actionable():
    error = AttributeAnalysisError("PRIVATE WITNESS TEXT", code="invalid_output")
    assert "invalid attribute response" in failure_reason(error)
    assert "PRIVATE" not in failure_reason(error)
    assert "PRIVATE" not in failure_reason(RuntimeError("PRIVATE WITNESS TEXT"))


def test_invalid_response_has_specific_failure_code():
    with pytest.raises(AttributeAnalysisError) as caught:
        parse_attributes_response('{"hair":{"color":"purple"}}')
    assert caught.value.code == "invalid_output"


def test_adapter_reuses_model_and_does_not_truncate(monkeypatch):
    calls = []
    class Tensor:
        shape = (1, 20)
        def to(self, device):
            return self
    class Tokenizer:
        eos_token_id = 0
        @classmethod
        def from_pretrained(cls, model):
            calls.append("tokenizer")
            return cls()
        def apply_chat_template(self, messages, **kwargs):
            assert messages[-1]["content"] == "Black hair"
            assert "Never infer" in messages[0]["content"]
            return "prompt"
        def __call__(self, prompt, **kwargs):
            assert kwargs["truncation"] is False
            return {"input_ids": Tensor()}
        def decode(self, tokens, **kwargs):
            return '{"hair":{"color":"black"}}'
    class Model:
        @classmethod
        def from_pretrained(cls, model, **kwargs):
            calls.append("model")
            return cls()
        def to(self, device):
            assert device == "cpu"
        def eval(self):
            pass
        def generate(self, **kwargs):
            assert kwargs["do_sample"] is False
            return [[0] * 21]
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(AutoTokenizer=Tokenizer, AutoModelForCausalLM=Model))
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(inference_mode=nullcontext))
    monkeypatch.setattr(get_settings(), "attribute_ai_device", "cpu")
    analyzer = LocalAttributeAnalyzer()
    for _ in range(2):
        assert analyzer.analyze("Black hair").hair.color == "black"
    assert calls == ["tokenizer", "model"]
    Tensor.shape = (1, 100000)
    with pytest.raises(AttributeAnalysisError):
        analyzer.analyze("Black hair")
