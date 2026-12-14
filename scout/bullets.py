"""Present ranked findings without changing the source report or its evidence."""
import re


def points(finding):
    label, _, body = finding.partition(": ")
    if finding.startswith("Annual ") and "; middle 50%" in finding:
        return "", finding.split("; ")
    if "relevant unique sampled ads in a" in finding:
        return "", re.split(r"; |(?<=\.) (?=This is not)", finding)
    if label in ("Top named employers", "Most requested supported skills"):
        items = re.split(r"(?<=\)), ", body.rstrip("."))
    elif label in ("Explicitly required skills", "Explicitly preferred skills",
                   "Recurring qualification excerpts", "Recurring responsibility excerpts",
                   "Skill frequency across all relevant ads"):
        items = re.split(r"(?<=\)); ", body)
    elif finding.startswith("remote: "):
        return "", re.split(r"; (?=hybrid: |on-site: |unknown: )", finding)
    else:
        return "", [finding]
    if len(items) < 2:
        return "", [finding]
    return label, items


def bullets(items):
    return "\n".join("• " + item for item in items)
