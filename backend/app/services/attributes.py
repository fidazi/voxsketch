"""Conservative phrase extraction; unsupported or uncertain descriptions need review."""
import re
import logging
from dataclasses import dataclass

from app.core.config import get_settings
from app.ml.attribute_analysis import AttributeAnalysisError, failure_reason, get_attribute_analyzer
from app.schemas.workflow import FacialAttributes

logger = logging.getLogger(__name__)


@dataclass
class ExtractionResult:
    attributes: FacialAttributes
    conflicts: list[str]
    warnings: list[str]


def has_attributes(attributes: FacialAttributes) -> bool:
    def populated(value: object) -> bool:
        if isinstance(value, dict):
            return any(populated(item) for item in value.values())
        return value is not None and value != []
    return populated(attributes.model_dump())


def attribute_conflicts(attributes: FacialAttributes) -> list[str]:
    conflicts = []
    if attributes.hair.length == "bald" and any((attributes.hair.style, attributes.hair.color, attributes.hair.texture)):
        conflicts.append("Bald conflicts with scalp hair details. Clear those details or correct hair length.")
    if attributes.facial_hair.type == "none" and attributes.facial_hair.color:
        conflicts.append("No facial hair conflicts with facial hair color.")
    return conflicts


class RuleAttributeExtractionService:
    def extract(self, text: str, *, confirmed: bool) -> ExtractionResult:
        if not confirmed:
            raise ValueError("Confirm the transcript before extracting attributes")
        normalized = re.sub(r"\s+", " ", text.lower().replace("-", " "))
        attributes = FacialAttributes().model_dump()
        conflicts: list[str] = []
        warnings: list[str] = []

        def assign(path: str, choices: dict[str, str]) -> None:
            found = set()
            for value, pattern in choices.items():
                for match in re.finditer(r"\b(?:" + pattern + r")\b", normalized):
                    prefix = re.split(r"[,.!?;]|\bbut\b|\band\b", normalized[:match.start()])[-1]
                    suffix = re.split(r"[,.!?;]", normalized[match.end():])[0]
                    if re.search(r"\b(no|not|without|wasn't|was not|isn't|is not|maybe|perhaps|possibly|unsure|either|or)\b", prefix) or re.match(r"\s+or\b", suffix):
                        warnings.append(f"Uncertain or negated {path} was left for witness review.")
                    else:
                        found.add(value)
            parent = attributes
            keys = path.split(".")
            for key in keys[:-1]:
                parent = parent[key]
            if len(found) == 1:
                parent[keys[-1]] = next(iter(found))
            elif len(found) > 1:
                conflicts.append(f"Conflicting {path}: {', '.join(sorted(found))}. Select the intended value.")

        assign("age_group", {"child": r"child|little boy|little girl", "teen": r"teen(?:ager|age)?",
                             "young_adult": r"young (?:man|woman|adult)", "middle_aged": r"middle aged",
                             "older_adult": r"elderly|older (?:man|woman|adult)|old (?:man|woman)"})
        assign("gender", {"male": r"man|male|boy", "female": r"woman|female|girl", "nonbinary": r"nonbinary|non binary"})
        assign("face_shape", {v: v + r" (?:shaped )?face" for v in ["oval", "round", "square", "rectangular", "heart", "diamond"]})
        assign("skin_tone", {v: (r"(?<!very )" if v in {"light", "dark"} else "") + v.replace("_", " ") + r" (?:skin(?: tone)?|complexion)" for v in ["very_light", "light", "medium", "olive", "brown", "dark", "very_dark"]})
        # Limit adjective groups to known hair words so nearby facial hair never becomes scalp hair.
        hair_words = r"(?:(?:very|short|long|medium|black|brown|blond|blonde|gray|grey|white|red|straight|curly|wavy|coarse|fine|thick|thin|and)\s+)*"
        def hair_pattern(value: str) -> str:
            return value + r"\s+" + hair_words + r"hair"
        assign("hair.length", {"bald": "bald", "very_short": hair_pattern("very short"),
                               "short": r"(?<!very )" + hair_pattern("short"), "medium": hair_pattern("medium"), "long": hair_pattern("long")})
        assign("hair.color", {v: hair_pattern(p) for v, p in {"black": "black", "brown": "brown", "blonde": "blonde?", "gray": "gr[ae]y", "white": "white", "red": "red"}.items()})
        assign("hair.style", {v: hair_pattern(v) for v in ["straight", "curly", "wavy"]})
        assign("hair.texture", {v: hair_pattern(v) for v in ["coarse", "fine", "thick", "thin"]})
        assign("eyes.color", {v: v + r" (?:colored )?eyes" for v in ["brown", "black", "blue", "green", "gray", "hazel"]})
        assign("eyes.size", {v: v + r" (?:brown |blue |green |black |hazel |gray )?eyes" for v in ["small", "medium", "large"]})
        assign("eyes.shape", {v: v + r" (?:shaped )?eyes" for v in ["almond", "round", "hooded"]})
        assign("eyebrows.thickness", {v: v + r" eyebrows" for v in ["thin", "medium", "thick"]})
        assign("eyebrows.shape", {v: v + r" eyebrows" for v in ["arched", "straight", "curved"]})
        assign("nose.size", {v: v + r" nose" for v in ["small", "medium", "large"]})
        assign("nose.width", {"narrow": r"narrow nose", "medium": r"medium width nose", "broad": r"(?:broad|wide) nose"})
        assign("nose.shape", {v: v + r" nose" for v in ["straight", "pointed", "hooked", "rounded"]})
        assign("lips.size", {v: v + r" lips" for v in ["thin", "medium", "full"]})
        assign("lips.shape", {"bow_shaped": r"bow shaped lips"})
        assign("facial_hair.type", {"none": r"clean shaven|no beard|no facial hair",
                                    "short_beard": r"(?:short|small) (?:black |brown |gray |white |red )?beard",
                                    "beard": r"(?<!short )(?<!small )(?<!no )(?<!black )(?<!brown )(?<!gray )(?<!white )(?<!red )(?:black |brown |gray |white |red )?beard",
                                    "mustache": r"moustache|mustache", "goatee": r"goatee", "stubble": r"stubble"})
        assign("facial_hair.color", {v: v + r" (?:beard|mustache|moustache|goatee|stubble)" for v in ["black", "brown", "gray", "white", "red"]})
        for feature, pattern in [("accessories", r"(?:wearing |with )?(?:glasses|spectacles|earrings|a hat)"),
                                 ("visible_marks", r"(?:scar|mole|birthmark)(?: on (?:(?:the|his|her|their) )?(?:left |right )?(?:cheek|forehead|chin|nose))?")]:
            for match in re.finditer(r"\b" + pattern + r"\b", normalized):
                prefix = normalized[max(0, match.start() - 25):match.start()]
                if re.search(r"\b(no|not|without|maybe|perhaps)\b[^,.]*$", prefix):
                    warnings.append(f"Negated or uncertain {feature} omitted; review manually.")
                else:
                    attributes[feature].append(match.group().removeprefix("wearing ").removeprefix("with "))
        # Preserve explicit bald-versus-hair contradiction even when the conflicting length becomes null.
        parsed = FacialAttributes.model_validate(attributes)
        conflicts.extend(attribute_conflicts(parsed))
        warnings.append("Rule-based extraction recognizes a limited vocabulary. Compare every field with the confirmed transcript; unspecified details remain unknown.")
        if not has_attributes(parsed):
            warnings.append("No facial attributes found. Add described details manually or revise the transcript.")
        return ExtractionResult(parsed, list(dict.fromkeys(conflicts)), list(dict.fromkeys(warnings)))


class AttributeExtractionService:
    """Select the configured extractor while preserving the reviewed-result contract."""

    def extract(self, text: str, *, confirmed: bool) -> ExtractionResult:
        if not confirmed:
            raise ValueError("Confirm the transcript before extracting attributes")
        settings = get_settings()
        mode = settings.attribute_extractor.lower()
        rules = RuleAttributeExtractionService()
        if mode == "rules" or (mode == "auto" and settings.mock_mode):
            return rules.extract(text, confirmed=True)
        try:
            analyzed = get_attribute_analyzer().analyze(text)
            attributes = FacialAttributes.model_validate(analyzed.model_dump())
            conflicts = attribute_conflicts(attributes)
            warnings = ["AI-extracted suggestions require review against the confirmed transcript. Leave uncertain details unknown."]
            if not has_attributes(attributes):
                warnings.append("No facial attributes found. Add described details manually or revise the transcript.")
            return ExtractionResult(attributes, conflicts, warnings)
        except Exception as error:
            if mode == "ai" or not settings.attribute_ai_fallback_to_rules:
                logger.error("AI attribute analysis failed: %s (%s)", failure_reason(error), type(error.__cause__ or error).__name__)
                if isinstance(error, AttributeAnalysisError):
                    raise
                raise AttributeAnalysisError("Attribute analysis failed") from error
            logger.warning("AI attribute analysis failed; using rule fallback: %s (%s)", failure_reason(error), type(error.__cause__ or error).__name__)
            fallback = rules.extract(text, confirmed=True)
            fallback.warnings.insert(0, failure_reason(error) + " Conservative rule extraction was used. Review every field.")
            return ExtractionResult(fallback.attributes, fallback.conflicts, list(dict.fromkeys(fallback.warnings)))
