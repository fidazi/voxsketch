import pytest
from pydantic import ValidationError

from app.schemas.workflow import FacialAttributes
from app.services.attributes import AttributeExtractionService
from app.services.prompts import PromptBuilder
from app.ml.attribute_analysis import AttributeAnalysisError, parse_attributes_response


def test_expected_phrase_extraction():
    result = AttributeExtractionService().extract(
        "A young man with an oval face, short black hair, brown eyes, thick eyebrows, "
        "a broad nose, thin lips, small beard, wearing glasses and a scar on left cheek.", confirmed=True)
    assert not result.conflicts
    attrs = result.attributes
    assert attrs.age_group == "young_adult" and attrs.gender == "male"
    assert attrs.face_shape == "oval" and attrs.skin_tone is None
    assert attrs.hair.length == "short" and attrs.hair.color == "black"
    assert attrs.eyes.color == "brown" and attrs.eyebrows.thickness == "thick"
    assert attrs.nose.width == "broad" and attrs.lips.size == "thin"
    assert attrs.facial_hair.type == "short_beard" and attrs.facial_hair.color is None
    assert "glasses" in attrs.accessories and "scar on left cheek" in attrs.visible_marks


def test_unknown_and_negated_details():
    result = AttributeExtractionService().extract("Not blue eyes. Maybe brown eyes. No glasses. I cannot remember anything else.", confirmed=True)
    assert result.attributes.eyes.color is None
    assert result.attributes.accessories == []
    assert result.warnings
    with pytest.raises(ValueError):
        AttributeExtractionService().extract("young man", confirmed=False)


def test_duplicate_conflicts():
    result = AttributeExtractionService().extract("Blue eyes and brown eyes. Bald with long hair.", confirmed=True)
    assert len(result.conflicts) == 2
    assert result.attributes.eyes.color is None and result.attributes.hair.length is None


def test_compound_descriptions_and_alternatives():
    extractor = AttributeExtractionService()
    result = extractor.extract("Very dark skin. A short black beard.", confirmed=True)
    assert result.attributes.skin_tone == "very_dark"
    assert result.attributes.facial_hair.type == "short_beard"
    assert result.attributes.hair.color is None
    assert not result.conflicts
    result = extractor.extract("Blue or brown eyes.", confirmed=True)
    assert result.attributes.eyes.color is None


def test_validation():
    with pytest.raises(ValidationError):
        FacialAttributes.model_validate({"age_group": "unrecognized"})
    with pytest.raises(ValidationError):
        FacialAttributes.model_validate({"eyes": {"extra": "invalid"}})


def test_prompt_is_deterministic_and_uses_only_supplied_features():
    attrs = FacialAttributes.model_validate({"age_group": "young_adult", "face_shape": "oval", "hair": {"length": "short", "color": "black"}})
    builder = PromptBuilder()
    first = builder.build(attrs, confirmed=True)
    assert first == builder.build(attrs, confirmed=True)
    assert "young adult" in first.prompt and "short black hair" in first.prompt
    assert "brown eyes" not in first.prompt and "skin tone" not in first.prompt
    assert "extra eyes" in first.negative_prompt and "watermark" in first.negative_prompt
    with pytest.raises(ValueError):
        builder.build(attrs, confirmed=False)
    with pytest.raises(ValueError):
        builder.build(FacialAttributes(), confirmed=True)


def test_prompt_makes_confirmed_face_shape_and_eye_colour_explicit():
    attrs = FacialAttributes.model_validate({"face_shape": "oval", "eyes": {"color": "blue"}})
    prompts = PromptBuilder().build(attrs, confirmed=True)
    assert prompts.prompt.count("oval-shaped face") == 2
    assert prompts.prompt.count("blue eyes with clearly visible blue irises") == 2
    assert "round face" in prompts.negative_prompt
    assert "brown eyes" in prompts.negative_prompt
    assert "oval face" not in prompts.negative_prompt
    assert "blue eyes" not in prompts.negative_prompt


def test_ai_extraction_maps_confirmed_transcript_without_inference(monkeypatch):
    from app.core.config import get_settings
    import app.services.attributes as attributes_service

    settings = get_settings()
    monkeypatch.setattr(settings, "mock_mode", False)
    monkeypatch.setattr(settings, "attribute_extractor", "ai")
    monkeypatch.setattr(attributes_service, "get_attribute_analyzer", lambda: type("Analyzer", (), {
        "analyze": lambda self, transcript: FacialAttributes.model_validate({
            "age_group": "young_adult", "gender": "male", "face_shape": "oval",
            "hair": {"length": "short", "style": "curly", "color": "black"},
            "eyes": {"size": "large", "color": "brown"},
            "eyebrows": {"thickness": "thick"},
        })
    })())
    result = AttributeExtractionService().extract(
        "Young man with an oval face, short curly black hair, large brown eyes and thick eyebrows.",
        confirmed=True,
    )
    assert result.attributes.gender == "male"
    assert result.attributes.hair.style == "curly"
    assert result.attributes.eyes.size == "large"
    assert result.attributes.nose.shape is None


def test_ai_response_rejects_malformed_or_unknown_json():
    with pytest.raises(AttributeAnalysisError):
        parse_attributes_response("not json")
    with pytest.raises(Exception):
        parse_attributes_response('{"invented": "value"}')


def test_ai_response_preserves_marks_and_uncertainty_as_reviewable_data():
    result = parse_attributes_response(
        '{"hair": {}, "eyes": {}, "eyebrows": {}, "nose": {}, "lips": {}, '
        '"facial_hair": {}, "accessories": ["glasses"], '
        '"visible_marks": ["scar on left cheek"], '
        '"free_text_notes": ["Eye color was uncertain: blue or green."]}'
    )
    assert result.accessories == ["glasses"]
    assert result.visible_marks == ["scar on left cheek"]
    assert result.eyes.color is None
    assert result.free_text_notes


def test_ai_failure_falls_back_to_rules(monkeypatch):
    from app.core.config import get_settings
    import app.services.attributes as attributes_service

    settings = get_settings()
    monkeypatch.setattr(settings, "mock_mode", False)
    monkeypatch.setattr(settings, "attribute_extractor", "auto")
    monkeypatch.setattr(settings, "attribute_ai_fallback_to_rules", True)
    monkeypatch.setattr(attributes_service, "get_attribute_analyzer", lambda: type("Analyzer", (), {
        "analyze": lambda self, transcript: (_ for _ in ()).throw(AttributeAnalysisError("model unavailable"))
    })())
    result = AttributeExtractionService().extract("He had black hair.", confirmed=True)
    assert result.attributes.hair.color == "black"
    assert any("fallback" in warning.lower() or "rule" in warning.lower() for warning in result.warnings)
