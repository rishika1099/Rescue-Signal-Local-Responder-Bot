"""Course report appendix, pages 18 to 20. Local BERT inference only."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent / "data"
MODEL = ROOT / "twitter-sentiment"
MODEL_LABELS = (
    "cyclone",
    "earthquake",
    "explosion",
    "fire",
    "flood",
    "hurricane",
    "medical",
    "pollution",
    "tornado",
    "typhoon",
    "volcano",
)
LABELS = MODEL_LABELS + ("extreme heat",)
# A domain vocabulary supplies category anchors, including classes absent from
# the US event archives. These are phrases, never counted as observed tweets.
SEEDS = {
    "cyclone": "cyclone|tropical cyclone|cyclonic storm|cyclone warning|cyclonic winds",
    "earthquake": "earthquake|aftershock|seismic shaking|tremor|ground shaking|cracked buildings|quake|walls shaking",
    "explosion": "explosion|blast|bombing|detonation|exploded|gas explosion",
    "fire": "fire|wildfire|burning house|building in flames|forest fire|smoke and flames",
    "flood": "flood|flooding|rising water|underwater|submerged|overflowing river|surrounded by water|water everywhere",
    "hurricane": "hurricane|storm surge|hurricane warning|hurricane winds|hurricane landfall",
    "medical": "medical emergency|ambulance|hospital|heart attack|unconscious|not breathing|paramedics|covid|injured",
    "pollution": "pollution|toxic spill|air pollution|smog|contaminated water|toxic air",
    "tornado": "tornado|twister|funnel cloud|tornado warning|tornado touchdown",
    "typhoon": "typhoon|super typhoon|typhoon warning|typhoon winds|typhoon landfall",
    "volcano": "volcano|lava flow|volcanic eruption|volcanic ash|erupting volcano",
}


def clean(text):
    return " ".join(re.sub(r"https?://\S+|@\w+", " ", text).split())


def load_model(path=MODEL):
    import torch
    from transformers import BertForSequenceClassification, BertTokenizer

    torch.set_num_threads(4)
    tokenizer = BertTokenizer.from_pretrained(path, local_files_only=True)
    model = BertForSequenceClassification.from_pretrained(
        path, local_files_only=True, use_safetensors=True
    ).eval()
    if (
        tuple(model.config.id2label.get(i) for i in range(model.config.num_labels))
        != MODEL_LABELS
    ):
        raise ValueError("Expected the report's eleven labels in appendix order")
    return tokenizer, model


# Normalize a single clear disaster signal to its domain term. Mixed or
# implicit signals retain the entire message for contextual classification.
CUES = {
    "extreme heat": r"(?:extreme|excessive|dangerous|intense|record) ?heat|heat ?(?:wave|advisory|advisories|warning|emergency|alert)|cooling centers? (?:will be |are )?open",
    "cyclone": r"cyclon(?:e|ic)",
    "earthquake": r"earthquake|quake|aftershock|tremor|seismic activity|ground (?:is )?(?:shaking|moving|shook)",
    "explosion": r"explosion|exploded|bomb(?:ing)?|detonation|blast",
    "fire": r"fire|wildfire|forest fire|flames|(?:house|building|home) (?:is )?burning",
    "flood": r"flood(?:ing|ed|water)?|submerged|inundated|underwater|(?:river|water) (?:is )?(?:rising|overflowing|everywhere|all around|surrounding|pouring in)|surrounded by water",
    "hurricane": r"hurricane|storm surge",
    "medical": r"medical|ambulance|paramedic|unconscious|heart attack|not breathing|cardiac arrest|overdose|heat ?stroke|heat exhaustion",
    "pollution": r"pollution|smog|toxic (?:air|spill)|contaminated water",
    "tornado": r"tornado(?:es)?|twister|funnel cloud",
    "typhoon": r"typhoon",
    "volcano": r"volcano(?:es)?|volcanic|lava flow|eruption",
}


def incident_cues(text):
    text = clean(text)
    words = " ".join(re.findall("[a-z]+", text.lower()))
    return {
        name
        for name, cue in CUES.items()
        if re.search(r"\b(?:" + cue + r")s?\b", words)
    }


def standardize(text):
    hits = incident_cues(text)
    return next(iter(hits)) if len(hits) == 1 else clean(text)


def classify_tweet(text, assets):
    import torch

    cues = incident_cues(text)
    if "extreme heat" in cues:
        return "medical" if "medical" in cues else "extreme heat"
    tokenizer, model = assets
    inputs = tokenizer(
        standardize(text), return_tensors="pt", max_length=256, truncation=True
    )
    with torch.inference_mode():
        index = int(model(**inputs).logits[0].argmax())
    return LABELS[index]
