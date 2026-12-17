from dataclasses import dataclass

from app.schemas.workflow import FacialAttributes
from app.services.attributes import attribute_conflicts, has_attributes


@dataclass
class GenerationPrompt:
    prompt: str
    negative_prompt: str


class PromptBuilder:
    def build(self, attributes: FacialAttributes, *, confirmed: bool) -> GenerationPrompt:
        if not confirmed or not has_attributes(attributes) or attribute_conflicts(attributes):
            raise ValueError("Valid, nonempty, confirmed attributes are required")
        phrases = ["forensic facial composite portrait", "front-facing head and shoulders", "neutral expression"]
        def words(value: str) -> str:
            return value.replace("_", " ")

        # These are the two attributes most likely to be lost in a long natural
        # language prompt. State them as visual constraints both before and after
        # the descriptive details so they retain priority in the text encoder.
        critical_features: list[str] = []
        if attributes.face_shape:
            shape = words(attributes.face_shape)
            critical_features.append(f"{shape}-shaped face with a clearly {shape} facial contour")
        if attributes.eyes.color:
            color = words(attributes.eyes.color)
            critical_features.append(f"{color} eyes with clearly visible {color} irises")
        phrases.extend(critical_features)
        for key, suffix in [("age_group", ""), ("gender", ""), ("face_shape", " face"), ("skin_tone", " skin tone")]:
            value = getattr(attributes, key)
            if value:
                phrases.append(words(value) + suffix)
        for key, noun in [("hair", "hair"), ("eyes", "eyes"), ("eyebrows", "eyebrows"), ("nose", "nose"), ("lips", "lips")]:
            values = [words(v) for v in getattr(attributes, key).model_dump().values() if v is not None]
            if values:
                phrases.append("bald head" if key == "hair" and attributes.hair.length == "bald" else " ".join(values) + " " + noun)
        hair = attributes.facial_hair
        if hair.type == "none":
            phrases.append("clean shaven")
        elif hair.type:
            phrases.append(" ".join(words(v) for v in [hair.color, hair.type] if v))
        elif hair.color:
            phrases.append(words(hair.color) + " facial hair")
        phrases.extend(attributes.accessories + attributes.visible_marks + attributes.free_text_notes)
        phrases.extend(["plain neutral background", "realistic facial proportions", "detailed face"])
        if critical_features:
            phrases.append("critical facial identifiers: " + "; ".join(critical_features))

        negative_features = [
            "deformed face", "distorted face", "asymmetrical eyes", "extra eyes", "extra ears", "duplicate features",
            "malformed nose", "distorted mouth", "blurry", "low quality", "extreme expression", "text", "watermark",
        ]
        if attributes.face_shape:
            negative_features.extend(
                f"{shape} face" for shape in ("oval", "round", "square", "rectangular", "heart", "diamond")
                if shape != attributes.face_shape
            )
        if attributes.eyes.color:
            negative_features.extend(
                f"{color} eyes" for color in ("brown", "black", "blue", "green", "gray", "hazel")
                if color != attributes.eyes.color
            )
        return GenerationPrompt(
            ", ".join(phrases),
            ", ".join(negative_features),
        )
