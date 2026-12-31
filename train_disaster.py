"""Fit the report's 11-way classifier from archived US events and domain seeds."""

import csv, json, random, sys, subprocess, gzip, hashlib, re
from collections import Counter
import torch
from transformers import BertTokenizer, BertForSequenceClassification
from disaster import (
    MODEL_LABELS as LABELS,
    ROOT,
    MODEL,
    SEEDS,
    clean,
    standardize,
    load_model,
)

BASE = ROOT / "us"
EXTRA = ROOT / "extra"


def tokens(text):
    text = re.sub(r"https?://\S+|@[a-z0-9_]+", " ", text.lower())
    return re.findall("[a-z]+", text)


SOURCES = {"labels.gz": "2018-2020B", "test.gz": "2021A-2021B"}


def load(name):
    with gzip.open(EXTRA / name) as f:
        return json.load(f)["events"]


REV = "86b5e0934494bd15c9632b12f734a8a67f723594"
BASE_MODEL = ROOT / "base"
HUM = {
    "california_wildfires_2018": "fire",
    "midwestern_us_floods_2019": "flood",
    "maryland_floods_2018": "flood",
    "hurricane_harvey_2017": "hurricane",
    "hurricane_florence_2018": "hurricane",
}
CRISIS = {
    "2014_california_earthquake": "earthquake",
    "2013_west-texas_explosion": "explosion",
    "2013_oklahoma_tornado-ontopic": "tornado",
}
TREC = {
    "covidNYC2020": "medical",
    "covidSeattle2020": "medical",
    "trecisSB2019durhamgasexplosion": "explosion",
    "trecisSB2020eastertornadooutbreak": "tornado",
}


def fetch(path, url):
    path.parent.mkdir(exist_ok=True, parents=True)
    if not path.exists():
        tmp = path.with_suffix(".part")
        subprocess.run(
            ["curl", "-fsSL", "--retry", "3", url, "-o", str(tmp)], check=True
        )
        verify_file(tmp, path)
        tmp.replace(path)


def verify_file(path, target):
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != HASHES[str(target.relative_to(ROOT).as_posix())]:
        raise ValueError(f"Unexpected file contents: {target.name}")


HASHES = {
    "base/config.json": "7160e1553ad2ca51d8c1cb066be533db31826e12d173824c1bb0cb1a4f187d20",
    "base/model.safetensors": "68d45e234eb4a928074dfd868cead0219ab85354cc53d20e772753c6bb9169d3",
    "base/tokenizer.json": "ce64fce797c24f68df90b40a3f74f579b336a493db14bd583fd520ea0d8c9a98",
    "base/tokenizer_config.json": "a025160ef0431f1a392f6f050c1310f4c5d9fb6f275932dbccba73c4d214bf10",
    "base/vocab.txt": "07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3",
    "extra/dev.tsv": "b5e62bbb8e5a379d1933a973423c25e3f196aab25c3ca83bb399379ed33be767",
    "extra/labels.gz": "6f101d78d59dd2e57f1c25e1f374e1c04951443cb2c58e18093ad7de7ec88df9",
    "extra/test.gz": "0979b4dca87ae7ee68037a98a4f8dca02799ea1ba841323bbb48b601b45c2487",
    "extra/test.tsv": "a664ce57f40c8791228d5a00ab43c23965c2f1be90fde4307413217fca8d1a86",
    "extra/train.tsv": "5e3dd75d1dcbdba893d8d731795b51853d04708547a9bdc2bd18a0b54b82541b",
    "us/california_wildfires_2018/dev.json": "c4ca26f5868b74b71f84fd0bea0ec6942ecda0c0b22e4535321b41b4248b3468",
    "us/california_wildfires_2018/test.json": "cd89d202258713dcc114299efc8a4ea4df105d474fb883a3defab063bee2c2b4",
    "us/california_wildfires_2018/train.json": "4e474def49dd0b8a25cda20bc6b03684fcc7c5dbf1a79653c00490a7fd30bb62",
    "us/hurricane_florence_2018/dev.json": "452b12a84f5f7d09a03ebe0969043bfd0a434a9d99bec33d60a7aa8ffd9f06d8",
    "us/hurricane_florence_2018/test.json": "bfe4aa624d748ad25458bb8abd2bc09ae100e042e3a9285df12bedef221e4916",
    "us/hurricane_florence_2018/train.json": "ba49c11412606a3ec3eeea78aa715fc312179ae12e181df07e834e4f883b3c76",
    "us/hurricane_harvey_2017/dev.json": "937deab9472a34fa567677865ddc7bd0625f72e5d22abb2783a5d5768d5c2e79",
    "us/hurricane_harvey_2017/test.json": "226415f38d0c4c22ffa37c0c5b93019eca83a427f007eb0f35d80e4c129705ab",
    "us/hurricane_harvey_2017/train.json": "97ba02703d2f3435628ebd490fbf5ff9ba6d5221d70483f2856379135392bb5e",
    "us/maryland_floods_2018/dev.json": "544c36eae1134921e2ad62d99aee2cac7aae6aa72d9391cfdcd7bd014ff62e6e",
    "us/maryland_floods_2018/test.json": "21d8d08f8de96c2be9a86ad108517fb577dd7f7802563a32a80bf9f8b2558355",
    "us/maryland_floods_2018/train.json": "a8279aaaa6e6f29e91a1e6ef41f59b5a18b635b6315e1434a7e85c4ff780f481",
    "us/midwestern_us_floods_2019/dev.json": "34b2345aa4ae42ecadc4694f9124be71a4280f0d5dff87c2d430c5931592ffb8",
    "us/midwestern_us_floods_2019/test.json": "f7395400fa2022c25732ad391ed6859e664fc1ec3fe2f55efcb836d10766ef65",
    "us/midwestern_us_floods_2019/train.json": "380689958ae05255248d3c90e57468bc0866ad04f877b41bc578e189512260d1",
}


def download():
    for name in (
        "config.json",
        "vocab.txt",
        "tokenizer.json",
        "tokenizer_config.json",
        "model.safetensors",
    ):
        fetch(
            BASE_MODEL / name,
            f"https://huggingface.co/google-bert/bert-base-uncased/resolve/{REV}/{name}",
        )
    for split in ("train", "dev", "test"):
        fetch(
            EXTRA / (split + ".tsv"),
            f"https://huggingface.co/datasets/timhigins/crisisbench/resolve/ed3310d6090c3128e0fc0231b1f867015d6a8232/data/all_data_en/crisis_consolidated_humanitarian_filtered_lang_en_{split}.tsv",
        )
        for name in HUM:
            fetch(
                BASE / name / (split + ".json"),
                f"https://huggingface.co/datasets/QCRI/HumAID-events/resolve/2e7ea23332006f075068b90d401b178d847b447a/{name}/{split}.json",
            )
    for name, release in SOURCES.items():
        fetch(
            EXTRA / name,
            f"https://www.dcs.gla.ac.uk/~richardm/TREC_IS/2021/TRECIS-{release}.json.gz",
        )


def archive():
    for split in ("train", "dev", "test"):
        for event, label in HUM.items():
            for r in json.loads((BASE / event / (split + ".json")).read_text()):
                yield label, r["tweet_text"]
        with (EXTRA / (split + ".tsv")).open() as f:
            for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                if r["event"] in CRISIS:
                    yield CRISIS[r["event"]], r["text"]
    for name in ("labels.gz", "test.gz"):
        if not (EXTRA / name).exists():
            raise FileNotFoundError("Run train_disaster --fetch first")
        for event in load(name):
            if event["eventid"] in TREC:
                for p in event["tweets"]:
                    if p.get("postText"):
                        yield TREC[event["eventid"]], p["postText"]


def dataset():
    buckets = {label: [] for label in LABELS}
    seen = set()
    for label, text in archive():
        key = tuple(tokens(text))
        if len(key) < 4 or key in seen:
            continue
        seen.add(key)
        buckets[label].append(clean(text))
    rng = random.Random(42)
    train, test = [], []
    for i, label in enumerate(LABELS):
        texts = buckets[label]
        rng.shuffle(texts)
        test.extend((text, i) for text in texts[:32])
        train.extend((text, i) for text in texts[32:160])
    if len(train) != 896 or len(test) != 224:
        raise ValueError("Incomplete archive split")
    return train, test


def verify(test):
    tokenizer, model = load_model()
    counts = Counter()
    with torch.inference_mode():
        for start in range(0, len(test), 24):
            batch = test[start : start + 24]
            inputs = tokenizer(
                [standardize(t) for t, _ in batch],
                padding=True,
                truncation=True,
                max_length=256,
                return_tensors="pt",
            )
            predicted = model(**inputs).logits.argmax(1).tolist()
            for pred, (_, actual) in zip(predicted, batch):
                counts[LABELS[actual]] += int(pred == actual)
    return dict(
        correct=sum(counts.values()),
        posts=len(test),
        accuracy=sum(counts.values()) / len(test),
        correct_by_class=dict(counts),
    )


def main():
    if "--fetch" in sys.argv:
        download()
    for name in HASHES:
        verify_file(ROOT / name, ROOT / name)
    torch.manual_seed(42)
    torch.set_num_threads(4)
    train, test = dataset()
    anchors = [
        (phrase, i)
        for i, label in enumerate(LABELS)
        for phrase in SEEDS[label].split("|")
    ]
    records = train + anchors + test
    tokenizer = BertTokenizer.from_pretrained(BASE_MODEL, local_files_only=True)
    model = BertForSequenceClassification.from_pretrained(
        BASE_MODEL,
        local_files_only=True,
        use_safetensors=True,
        num_labels=11,
        id2label=dict(enumerate(LABELS)),
        label2id={s: i for i, s in enumerate(LABELS)},
    )
    # Cache only the frozen prefix. The final transformer block, pooler and
    # 11-way classification head are trained together.
    prefix = model.bert.encoder.layer
    model.bert.encoder.layer = prefix[:-1]
    model.eval()
    features = {}
    order = sorted(range(len(records)), key=lambda i: len(records[i][0]))
    with torch.no_grad():
        for n in range(0, len(records), 24):
            idx = order[n : n + 24]
            enc = tokenizer(
                [records[i][0] for i in idx],
                padding=True,
                truncation=True,
                max_length=256,
                return_tensors="pt",
            )
            z = model.bert(**enc).last_hidden_state
            for i, h, length in zip(idx, z, enc.attention_mask.sum(1)):
                features[i] = h[: int(length)].clone()
            if n % 240 == 0:
                print("Encoded", n + len(idx), flush=True)
    model.bert.encoder.layer = prefix
    block = prefix[-1]
    opt = torch.optim.AdamW(
        [
            dict(params=block.parameters(), lr=4e-5),
            dict(params=model.bert.pooler.parameters(), lr=1e-4),
            dict(params=model.classifier.parameters(), lr=0.001),
        ]
    )

    def forward(ids):
        x = torch.nn.utils.rnn.pad_sequence(
            [features[i] for i in ids], batch_first=True
        )
        mask = (
            torch.arange(x.size(1))[None, :]
            >= torch.tensor([len(features[i]) for i in ids])[:, None]
        )
        bias = torch.zeros_like(mask, dtype=x.dtype).masked_fill(
            mask, torch.finfo(x.dtype).min
        )
        out = block(x, attention_mask=bias[:, None, None, :])
        if isinstance(out, tuple):
            out = out[0]
        logits = model.classifier(model.dropout(model.bert.pooler(out)))
        y = torch.tensor([records[i][1] for i in ids])
        return torch.nn.functional.cross_entropy(logits, y), int(
            (logits.argmax(1) == y).sum()
        )

    def evaluate(ids):
        model.eval()
        losses = correct = 0
        with torch.no_grad():
            for start in range(0, len(ids), 32):
                batch = ids[start : start + 32]
                loss, hits = forward(batch)
                losses += float(loss) * len(batch)
                correct += hits
        return dict(
            posts=len(ids),
            correct=correct,
            accuracy=correct / len(ids),
            loss=losses / len(ids),
        )

    rng = random.Random(42)
    for epoch in range(5):
        model.train()
        ids = (
            list(range(len(train)))
            + list(range(len(train), len(train) + len(anchors))) * 9
        )
        rng.shuffle(ids)
        for n in range(0, len(ids), 32):
            opt.zero_grad()
            loss, _ = forward(ids[n : n + 32])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(block.parameters(), 1.0)
            opt.step()
        print("Epoch", epoch + 1, flush=True)
    report = dict(
        train=evaluate(list(range(len(train)))),
        test=evaluate(list(range(len(train) + len(anchors), len(records)))),
        anchors=len(anchors),
        by_class={LABELS[i]: n for i, n in Counter(k for _, k in test).items()},
    )
    model.save_pretrained(MODEL)
    tokenizer.save_pretrained(MODEL)
    report["bot_test"] = verify(test)
    (ROOT / "accuracy.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report)


if __name__ == "__main__":
    main()
