"""Opt-in real-model check using synthetic descriptions; never reads session data.

Run from backend: python scripts/check_attribute_ai.py
Unlike pytest, this intentionally loads (and may download) the configured model.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ml.attribute_analysis import LocalAttributeAnalyzer, failure_reason


CASES = [
    ("basic", "He was a young man with an oval face, short curly black hair, large brown eyes and thick eyebrows.",
     {"age_group": "young_adult", "gender": "male", "face_shape": "oval", "hair.length": "short",
      "hair.style": "curly", "hair.color": "black", "eyes.size": "large", "eyes.color": "brown", "eyebrows.thickness": "thick"}),
    ("unknown", "He had short black hair.",
     {"hair.length": "short", "hair.color": "black", "eyes.color": None, "skin_tone": None, "face_shape": None, "nose.shape": None, "gender": None}),
    ("negation", "He did not have a beard.", {"facial_hair.type": "none"}),
    ("synonym", "His nose was quite wide.", {"nose.width": "broad"}),
    ("uncertainty", "His eyes might have been blue or green.", {"eyes.color": None}),
    ("marks", "He wore glasses and had a scar near his left eye.", {}),
]


def main() -> int:
    analyzer = LocalAttributeAnalyzer()
    failed = 0
    for name, statement, expected in CASES:
        try:
            result = analyzer.analyze(statement).model_dump()
            mismatches = []
            for path, value in expected.items():
                actual = result
                for key in path.split("."):
                    actual = actual[key]
                if actual != value:
                    mismatches.append(path)
            if name == "uncertainty" and not result["free_text_notes"]:
                mismatches.append("free_text_notes")
            if name == "marks":
                if not any("glasses" in value.lower() for value in result["accessories"]):
                    mismatches.append("accessories")
                if not any(all(word in value.lower() for word in ("scar", "left", "eye")) for value in result["visible_marks"]):
                    mismatches.append("visible_marks")
            if mismatches:
                failed += 1
                print(f"FAIL {name}: review fields {', '.join(mismatches)}", flush=True)
            else:
                print(f"PASS {name}", flush=True)
        except Exception as error:
            failed += 1
            print(f"FAIL {name}: {failure_reason(error)}", flush=True)
    print(f"{len(CASES) - failed}/{len(CASES)} real-model checks passed", flush=True)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
