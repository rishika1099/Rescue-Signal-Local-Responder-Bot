# Rescue Signal

**Tweets-based Disaster Detection and Notification**

Rescue Signal finds the latest English post tagged **#RescueSignal** in a Twitter archive, classifies the disaster type with BERT, and prepares a reply and a location-based agency mention for review. Both drafts stay local. The application does not monitor X, send messages or dispatch help.

## Set up

Use Python 3.11 and curl. The first training run downloads the pinned model and research data. Allow several GB for dependencies, archives and checkpoints.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python train_disaster.py --fetch
python -m unittest -v
```

Training writes the classifier to `data/twitter-sentiment/` and metrics to `data/accuracy.json`. Omit `--fetch` to retrain from cached files. With the checkpoint present, inference runs offline.

## Process an archive

```sh
python bot.py posts.json
python bot.py posts.json --hashtag '#LocalResponse'
python bot.py < posts.json
```

Pass an array, a single post, or a response with a `statuses` or `data` array. Each post needs a decimal Twitter ID (`id_str`, `tweet_id` or `id`) and `full_text` or `text`. Include `lang` and `user.screen_name` or `username` when available. Missing language is assumed to be English. Use a US-scoped archive. The bot does not infer the writer's country.

Matching is case-insensitive and respects hashtag boundaries. The largest matching Twitter ID wins. A match returns JSON containing the category, class ID, reply linked to the original ID, and a suggested response team. The status is `pending_review` and `sent` is false. A missing match or an empty tagged message produces no drafts. Output can include the writer's handle and original message. Keep archives and output private.

## Local responder tags

A tweet that says `Need an ambulance in Austin, TX #RescueSignal` produces this **unsent** agency draft.

> @ATCEMS Unverified medical report in Austin, TX. For situational awareness only.

Austin lists separate [EMS and fire accounts](https://www.austintexas.gov/communications/news/spring-festival-season-2026-kicks-week). The [agency directory](agencies.csv) links every handle to its government or department source. Public accounts may be operated by communications staff. An account mention does not summon responders. [Call 911 for an immediate emergency in the US](https://www.911.gov/calling-911/).

The local lookup uses [GeoNames](https://www.geonames.org/) via geonamescache and checks a city against its state. Prefer explicit city and state pairs. A few unambiguous names and aliases such as NYC also work. Names in URLs and account handles are ignored. Ambiguous, conflicting or unsupported locations, uncertain incident types and unmapped services require manual review. This is a city mention heuristic. It cannot establish an exact incident location or jurisdiction.

| Coverage | Cities |
| --- | --- |
| Fire, medical and emergency management | Austin, Chicago, Houston, Los Angeles, New York City, Philadelphia, San Francisco, Washington DC |
| Fire and medical | Boston, Dallas, Phoenix, San Diego, Seattle |
| Fire and emergency management | Denver |

Fire and explosion use fire accounts. Medical uses local EMS or the fire agency providing that service. Floods, storms, earthquakes and volcanic events use emergency management for awareness. Pollution requires manual routing. The directory covers 14 cities. Expand it only after checking the agency's service area and official account page.

Inspect `notification.location`, `agency`, `handle`, `source`, `service` and `reason`. Only `notification.tagged_draft` contains the proposed public message. It omits names, addresses and original text. If it is null, no mention was prepared. The separate local `report` field preserves the source text for human review. Keep the full JSON private. Verify the location, hazard, agency and current handle before any external use.

## Classification

The label order follows the original course project's BERT configuration and appendix.

| ID | Category | ID | Category |
| --- | --- | --- | --- |
| 0 | Cyclone | 6 | Medical |
| 1 | Earthquake | 7 | Pollution |
| 2 | Explosion | 8 | Tornado |
| 3 | Fire | 9 | Typhoon |
| 4 | Flood | 10 | Volcano |
| 5 | Hurricane | | |

This reconstruction uses [BERT base uncased](https://huggingface.co/google-bert/bert-base-uncased) with a 256-token limit. Training updates the last transformer block, pooler and classification head. A domain vocabulary normalizes messages with one clear type to that type's name. Mixed or implicit messages retain their text for BERT. The classifier always selects one of eleven labels. A label cannot establish that a post reports a real emergency or that assistance is needed.

## Results and limits

The original weights were unavailable. The replacement uses US event collections from [HumAID](https://huggingface.co/datasets/QCRI/HumAID-events), [CrisisBench](https://huggingface.co/datasets/timhigins/crisisbench) and [TREC-IS](https://www.dcs.gla.ac.uk/~richardm/TREC_IS/2020/data.html). Training used 896 posts plus 68 seed phrases. Archived event types provide approximate labels, including COVID-19 collections for the medical category. Normalized duplicate texts were removed before the seeded split. Training and test posts may describe the same events.

On 224 held-out posts across seven categories, BERT alone classified 192 correctly (85.7%). With seed normalization the bot classified 189 correctly (84.4%). The latter reproduced the original earthquake and flood examples. Cyclone, pollution, typhoon and volcano have vocabulary supervision only. They were excluded from the accuracy calculation. See [saved results](results.json). These figures measure topic classification. They do not measure the reliability of emergency notifications.
