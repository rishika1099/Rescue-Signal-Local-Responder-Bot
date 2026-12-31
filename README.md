# Rescue Signal

Rescue Signal can [check a public tweet URL for free](#check-a-tweet-url-for-free), replay saved events offline or watch for **#RescueSignalSOS** through X's filtered stream. Heat rules and an English BERT classifier identify the incident type, and a local directory suggests a US responder for human review.

**Shadow mode by default.** URL previews, replay and watch keep results local. The optional [live self-test](#live-self-test) can publish a fixed reply to your own test post. Rescue Signal cannot dispatch help. For an immediate US emergency, [call 911](https://www.911.gov/calling-911/).

[See 14 real post previews and screenshots](#real-us-emergency-posts)

## Code architecture

```mermaid
flowchart TB
    X["X API filtered stream"] -->|watch| M["monitor.py<br/>Filter events and deduplicate IDs"]
    U["Public X or Twitter link"] --> E["tweet_url.py<br/>Read public embed"]
    E -->|Local preview| D
    F["Saved JSON lines"] -->|replay| M
    A["Archive JSON"] --> B["bot.py<br/>get_recent_tweet"]
    M -->|Eligible posts| D["bot.py<br/>draft"]
    B -->|Newest match| D
    T["train_disaster.py"] --> W[("Local BERT checkpoint")]
    W --> C["disaster.py<br/>Heat rules and BERT"]
    D --> C
    C -->|Category| R["routing.py<br/>route"]
    G[("GeoNames")] --> R
    CSV[("agencies.csv")] --> R
    R --> O["Local review result"]
    M -->|Review only| O
    X -->|live-test| L["Check owner and test format"]
    L --> D
    O -->|Eligible live self-test only| P["Fixed self-reply via X API"]
```

## Check a tweet URL for free

After [setup](#set-up), run this command and paste a public post link at the prompt.

```sh
python3 monitor.py url
```

You can also supply the link directly. Replace the placeholder with the actual URL and keep the quotes around links with query parameters.

```sh
python3 monitor.py url 'https://x.com/USERNAME/status/POST_ID'
```

This command reads one public post through [X's unauthenticated oEmbed endpoint](https://docs.x.com/x-for-websites/oembed-api). It needs internet access and the local model. It uses no developer credentials or paid API endpoints. It never opens a stream or publishes a reply. The hashtag is optional. X and Twitter links are accepted, and tracking parameters are removed before lookup.

For example, an offline test with the simulated text `TEST ONLY. No emergency. Simulated fire in Austin, TX. #RescueSignalSOS` gave these results.

| Field | Result |
| --- | --- |
| Classification | fire |
| Location | Austin, TX |
| Suggested team | fire and rescue |
| Agency | Austin Fire Department |
| Would tag | @austinfiredept |
| Sent | false |

The terminal also shows the agency source and routing reason. A missing, ambiguous or unsupported location, an uncertain incident or stale account evidence leaves `would_tag` empty. A short `TEST ONLY` message without the full simulation prefix checks location alone.

The bot uses the embedded text for classification and location. It checks the author's handle from X's embed metadata and suppresses suggestions for the author or an account already mentioned in the post. X may omit parts of long posts. The command cannot read protected or deleted posts, infer a location from images or use GPS. It relies on the embedded language label and US place names. Treat the category as a topic prediction and check the location before relying on the suggestion.

## Real US emergency posts

On December 31, 2026, we checked the original six URLs and eight more public posts with `monitor.py url`. **Nothing was sent.** Five previews suggested an account. Nine withheld a suggestion because the agency wrote the post (3), the post already mentioned it (2), the jurisdiction was unclear (3), or the directory lacked a verified route (1).

The NYC heat warning previously classified as a hurricane now shows **extreme heat**. The Seattle fire report already mentioned Seattle Fire. The NYC earthquake advisory described possible shaking in the city from a quake near New Jersey. NYC is the affected area here. The preview cannot locate the epicenter.

| Public post | Classification | Location in text | Suggested account or reason withheld | Capture |
| --- | --- | --- | --- | --- |
| [Flooding in SoHo](https://x.com/MarkLevineNYC/status/1707774161433612316) | Flood | New York City, NY | NYC Emergency Management (`@nycemergencymgt`) | [View](docs/screenshots/url-1.png) |
| [Seattle building fire](https://x.com/RanjiKIRO7/status/1276142328353185792) | Fire | Seattle, WA | Agency already mentioned | [View](docs/screenshots/url-2.png) |
| [Earthquake advisory for NYC](https://x.com/nycemergencymgt/status/1951837559778054351) | Earthquake | New York City, NY | Agency wrote the post | [View](docs/screenshots/url-3.png) |
| [Flash flooding in Nanuet](https://x.com/AnthonyRizzWx/status/1944852004901155213) | Flood | Nanuet, NY | No verified local route | [View](docs/screenshots/url-4.png) |
| [Tropical Depression Ida flood forecast](https://x.com/NWSEastern/status/1432814740242190338) | Flood | Unresolved | Uncertain jurisdiction | [View](docs/screenshots/url-5.png) |
| [Extreme heat warning in NYC](https://x.com/nycemergencymgt/status/1936588506618335615) | Extreme heat | New York City, NY | Agency wrote the post | [View](docs/screenshots/url-6.png) |
| [Heat advisory for NYC](https://x.com/NotifyNYC/status/1549838374453878784) | Extreme heat | New York City, NY | NYC Emergency Management (`@nycemergencymgt`) | [View](docs/screenshots/url-7.png) |
| [NYC heat coverage](https://x.com/NY1/status/1549750307109888000) | Extreme heat | New York City, NY | Agency already mentioned | [View](docs/screenshots/url-8.png) |
| [Regional heat advisory](https://x.com/NWSNewYorkNY/status/1828504086569984334) | Extreme heat | Unresolved | No city or county identified | [View](docs/screenshots/url-9.png) |
| [Fire in San Francisco](https://x.com/MattKellerABC7/status/569298891683659776) | Fire | San Francisco, CA | San Francisco Fire Department (`@SFFDPIO`) | [View](docs/screenshots/url-10.png) |
| [San Francisco fire update](https://x.com/SFFDPIO/status/2136953199043260819) | Fire | San Francisco, CA | Agency wrote the post | [View](docs/screenshots/url-11.png) |
| [Earthquake near Los Angeles](https://x.com/PMBreakingNews/status/1693379845491654686) | Earthquake | Unresolved | Uncertain jurisdiction | [View](docs/screenshots/url-12.png) |
| [NYC cooling centers](https://x.com/NotifyNYC/status/1828544291423006771) | Extreme heat | New York City, NY | NYC Emergency Management (`@nycemergencymgt`) | [View](docs/screenshots/url-13.png) |
| [Subway flooding in NYC](https://x.com/foxweather/status/1945091147077960121) | Flood | New York City, NY | NYC Emergency Management (`@nycemergencymgt`) | [View](docs/screenshots/url-14.png) |

### Result screenshots

Each screenshot shows a local report rendered from the command's JSON output. Titles summarize the linked posts. These selected examples illustrate routing decisions and cannot establish accuracy or detection speed.

![Extreme heat warning in NYC. Extreme heat. New York City, NY. Agency wrote the post. Nothing sent.](docs/screenshots/url-6.png)

![Fire in San Francisco. Fire. San Francisco, CA. San Francisco Fire Department. Nothing sent.](docs/screenshots/url-10.png)

<details>
<summary>View the other 12 previews</summary>

![Flooding in SoHo. Flood. New York City, NY. NYC Emergency Management. Nothing sent.](docs/screenshots/url-1.png)

![Seattle building fire. Fire. Seattle, WA. Agency already mentioned. Nothing sent.](docs/screenshots/url-2.png)

![Earthquake advisory for NYC. Earthquake. New York City, NY. Agency wrote the post. Nothing sent.](docs/screenshots/url-3.png)

![Flash flooding in Nanuet. Flood. Nanuet, NY. No verified local route. Nothing sent.](docs/screenshots/url-4.png)

![Tropical Depression Ida flood forecast. Flood. Unresolved. Uncertain jurisdiction. Nothing sent.](docs/screenshots/url-5.png)

![Heat advisory for NYC. Extreme heat. New York City, NY. NYC Emergency Management. Nothing sent.](docs/screenshots/url-7.png)

![NYC heat coverage. Extreme heat. New York City, NY. Agency already mentioned. Nothing sent.](docs/screenshots/url-8.png)

![Regional heat advisory. Extreme heat. Unresolved. No city or county identified. Nothing sent.](docs/screenshots/url-9.png)

![San Francisco fire update. Fire. San Francisco, CA. Agency wrote the post. Nothing sent.](docs/screenshots/url-11.png)

![Earthquake near Los Angeles. Earthquake. Unresolved. Uncertain jurisdiction. Nothing sent.](docs/screenshots/url-12.png)

![NYC cooling centers. Extreme heat. New York City, NY. NYC Emergency Management. Nothing sent.](docs/screenshots/url-13.png)

![Subway flooding in NYC. Flood. New York City, NY. NYC Emergency Management. Nothing sent.](docs/screenshots/url-14.png)

</details>

## Shadow monitoring

The default hashtag is `#RescueSignalSOS`. Use `--hashtag` to override it for a single run. A hashtag can be used by anyone. Treat every match as unverified.

### Offline replay

After [setup](#set-up), pipe one X API event per line to the monitor. This works without credentials. These examples stay on your computer.

```sh
python monitor.py replay <<'JSONL'
{"data":{"id":"1","lang":"en","username":"tester","text":"Fire in Seattle, WA #RescueSignalSOS"}}
{"data":{"id":"2","lang":"en","username":"tester","text":"Flood in Austin, TX #rescuesignalsos"}}
JSONL
```

### Checking location offline

The location matcher recognizes compact city hashtags such as `#SanFrancisco`, possessives and place cues such as `across` or 📍. It holds conflicting cities, ambiguous names and phrases such as `near Los Angeles` for review. Include the incident city and state or an explicit county and state in the text. Try `TEST ONLY. No emergency in Austin, TX. #RescueSignalSOS` in replay. The monitor recognizes `TEST ONLY` and returns `location_test` with `Austin, TX`, skipping classification and agency drafts. With only `Austin`, the location is ambiguous.

X place metadata only screens for a known non-US country. The monitor does not use GPS coordinates, the author's profile or an IP address to locate an incident. A mentioned place can differ from the incident site.

### Connecting later

Use an app with [X Filtered Stream access](https://docs.x.com/x-api/posts/filtered-stream/introduction). Review usage charges and limits first. Supply the app bearer token through the environment variable `X_BEARER_TOKEN`. Keep it out of source files and command arguments.

The following commands contact X. Run them only when ready to connect.

```sh
python monitor.py install-rule
python monitor.py watch
```

- `install-rule` reuses an exact hashtag rule or adds one [persistent app rule](https://docs.x.com/x-api/posts/filtered-stream/quickstart). It never deletes or replaces rules.
- `watch` reads the rule ID and [opens the stream](https://docs.x.com/x-api/stream/stream-filtered-posts). It ignores other rules on the same app. Stop with Ctrl+C. Stopping leaves the rule installed.
- To switch tags, pass the same `--hashtag` to both commands. Review obsolete rules separately because they can still generate traffic. Each monitor run follows one tag.
- Output omits the author's name and original text. Keep the JSON private because post IDs, locations and suggested agencies can identify an incident.

### How one event moves through the monitor

```mermaid
flowchart TD
    E["Stream event"] --> H{"Exact hashtag and matching rule?"}
    H -->|No| Skip["Skip"]
    H -->|Yes| Seen{"ID already seen?"}
    Seen -->|Yes| Skip
    Seen -->|No| Check{"English original or reply<br/>without a known foreign place?"}
    Check -->|No| Review["Review without a tag"]
    Check -->|Yes| Test{"Marked TEST ONLY?"}
    Test -->|Yes| Sim{"Simulation prefix?"}
    Sim -->|Yes| Model
    Sim -->|No| Place["Check location only"]
    Place --> Local
    Test -->|No| Model["Classify the message"]
    Model --> Route{"Clear incident and supported US location?"}
    Route -->|No| Review
    Route -->|Yes| Author{"Known author and agency distinct<br/>from author and existing mentions?"}
    Author -->|No| Review
    Author -->|Yes| Recent{"Agency evidence still current?"}
    Recent -->|No| Review
    Recent -->|Yes| Draft["Prepare an unsent mention"]
    Review --> Local["Local JSON output"]
    Draft --> Local
```

The monitor processes each delivered match, regardless of author. It uses long-form text when present and ignores hashtags found only in links. Reposts, unknown or non-English languages, and known non-US places receive review records without agency suggestions. Without country metadata, US place matching is heuristic. A hashtag alone produces an empty-message record.

The last 10,000 matching IDs stay in memory across reconnects. Restarting clears them. Temporary failures trigger backoff. Slow processing, disconnects and X delivery limits can cause gaps. There is no automatic backfill.

## Live self-test

Only `python monitor.py live-test` can publish. It waits for one public original post by the authenticated user. The post must include the exact test prefix below, the selected hashtag and a single mention of that same account. The monitor prints the proposed agency locally. When a route qualifies, it **automatically publishes one public self-reply** and exits. It never sends the proposed agency tag.

### Preview without an API token

```sh
python monitor.py replay <<'JSONL'
{"data":{"id":"45","lang":"en","username":"tester","text":"TEST ONLY. No emergency. Simulated fire in Austin, TX. @tester #RescueSignalSOS"}}
JSONL
```

Look for `agency`, `would_tag` and `source` in the local JSON. This example selects Austin Fire Department and `@austinfiredept` while its directory evidence remains current. An ambiguous location or expired account produces no tag. The shorter `TEST ONLY` format without the simulation prefix still checks only location.

### Authorize and run later

1. In the [X Developer Console](https://developer.x.com/), enable OAuth 2.0 and register `http://127.0.0.1:8080/callback` exactly. Set `X_CLIENT_ID` or put the Client ID alone in the ignored file `data/x-client-id`.
2. For a Web App, Automated App or Bot, run `python monitor.py auth-check --confidential` and enter the client secret at the hidden terminal prompt. For a Native App, run `python monitor.py auth-check`. Approve the browser login on the same computer within three minutes. This requests read access, shows the authenticated handle and exits without opening a stream or posting.
3. Before a live test, check pricing and access for filtered streaming and post creation. Set `X_BEARER_TOKEN` to the separate app bearer token. Stop other watch sessions for the app and run `python monitor.py install-rule` once per hashtag.
4. When ready to publish a self-reply, run `python monitor.py live-test --confidential` for a confidential app or `python monitor.py live-test` for a Native App. Browser login uses [OAuth 2.0 with PKCE](https://docs.x.com/fundamentals/authentication/oauth-2-0/authorization-code) and requests [scopes](https://docs.x.com/fundamentals/authentication/guides/v2-authentication-mapping) `tweet.read`, `users.read` and `tweet.write`. Tokens stay in memory. To supply an existing user token instead, set `X_USER_ACCESS_TOKEN` and omit `--confidential`.
5. Check the handle returned by [X account lookup](https://docs.x.com/x-api/users/get-my-user). After the stream connects, use the sample shown in your terminal with your actual handle. Keep the test disclaimer. Use a fictional scenario and a city, without a private address or any other mentions. Press Ctrl+C to cancel before posting.

Keep secrets out of command arguments, screenshots and source files. Rotate exposed secrets in the developer console.

Example public reply with a placeholder handle

> @tester Rescue Signal self-test complete. No emergency. No responders contacted.

The reply contains no incident details, responder handles or monitoring hashtag. The original post and reply can both be public. X may restrict [API replies](https://docs.x.com/x-api/posts/manage-tweets/introduction). A preview with `sent: false` means no success has been confirmed. Look for `status: posted`, `sent: true` and a reply ID. If delivery is uncertain, check the account before restarting. Writes are never retried automatically.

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

Pass an array, a single post, or a response with a `statuses` or `data` array. Each post needs a decimal Twitter ID (`id_str`, `tweet_id` or `id`) and `full_text` or `text`. Include `lang` and `user.screen_name` or `username` when available. For X API events the bot matches `author_id` to `includes.users`. Missing or invalid handles block agency drafts. Missing language is assumed to be English. Use a US-scoped archive. The bot does not infer the writer's country.

Matching is case-insensitive and respects hashtag boundaries. The largest matching Twitter ID wins. A match returns JSON containing the category, class ID, reply linked to the original ID, and a suggested response team. The status is `pending_review` and `sent` is false. A missing match or an empty tagged message produces no drafts. The reply draft references the post ID without adding an author mention. Output can include the original message. Keep archives and output private.

## Local responder tags

A tweet that says `Need an ambulance in Austin, TX #RescueSignalSOS` produces this **unsent** agency draft.

> @ATCEMS Unverified medical report in Austin, TX. For situational awareness only.

Austin lists separate [EMS and fire accounts](https://www.austintexas.gov/communications/news/spring-festival-season-2026-kicks-week). As of December 31, 2026, **99 accounts in 58 cities and 22 counties across 40 states and DC** qualify for unsent drafts. The [full directory](agencies.csv) retains 119 accounts across all 50 states and DC, including 20 on hold. A listed city or county does not provide statewide coverage.

| Service | Places eligible for drafts | Categories |
| --- | ---: | --- |
| Fire | 62 | Fire, explosion |
| Medical | 14 | Medical, using local EMS or a fire department providing EMS |
| Emergency management | 33 | Flood, hurricane, tornado, cyclone, typhoon, earthquake, volcano, extreme heat |

### Account audit

| Evidence on December 31, 2026 | Original accounts | Added accounts |
| --- | ---: | ---: |
| Recent post and direct link from a government or agency webpage | 37 | 27 |
| Recent post and handle published in an official source | 30 | 5 |
| Only older posts confirmed | 18 | 0 |
| No attributable post located | 2 | 0 |

The audit used a public profile index to find candidate posts. Each recorded post was checked through X's public oEmbed service at `publish.twitter.com/oembed` for a matching author handle and post ID. The UTC date comes from the ID. The date records a confirmed example. There may be newer posts.

The `evidence` column distinguishes an observed profile link (`agency_link`) from a handle in an official publication (`agency_publication`). Some sources are historical. These checks support public affiliation and activity. They cannot identify the current account administrators or confirm anyone monitors mentions for emergencies.

A draft requires a post no more than 90 days old and a clear review field. Routing checks the current UTC date offline, so eligibility expires as evidence ages. Accounts with stale, missing or disputed evidence return `review_account` with no handle or tag. The two without attributable posts were @PEMA591 and @charlestonfdwv. The Polk County profile displayed a personal name and the South Burlington profile's department affiliation was unclear. Both also had only older posts.

The bot uses [GeoNames](https://www.geonames.org/) via geonamescache to interpret US city names. Include the state, especially for names like Charleston. For counties, include both the word `County` and the state. The bot never chooses a nearby city or infers a county from a city. It ignores names in URLs and account handles. A place mention cannot establish the incident location or exact service boundary.

| Text with a matching classification | Local result |
| --- | --- |
| `Fire in Charleston, SC` | Draft for @charleston_fire |
| `Fire in Charleston, WV` | No tag, account on hold |
| `Fire in Charleston` | No tag, ambiguous city |
| `Flood in Harris County, TX` | Draft for @ReadyHarris |
| `Fire in Maui County, HI` | No tag, no fire account listed |
| `Fire near Portland, OR` | No tag, uncertain location |

Pollution, mixed incidents, ambiguous locations and unsupported services stay with the reviewer. The directory has no statewide fallback.

<details>
<summary>View every city, county and official source by service</summary>

Select a handle to open the official source or select **post** to inspect an example on X. A blank cell means no account is listed. **Held** means the account did not qualify during the audit.

| State | City or county | Fire | Medical | Emergency management |
| --- | --- | --- | --- | --- |
| AK | Anchorage | [@afdinfo](https://www.muni.org/Departments/OEM/Documents/Anchorage%20Emergency%20Management%20Frequently%20Asked%20Questions%20letter%20size%20for%20website.pdf#page=3) (held) |  | [@Anchorage_OEM](https://www.muni.org/Documents/Departments/Emergency%20Management/Response%20Plans/MOA%20CEOP%20Signed%20-%20June%202026.pdf?t=202609101645160#page=182) [post](https://x.com/Anchorage_OEM/status/2138034434536354017) |
| AL | Huntsville |  |  | [@HMCEMA](https://cityblog.huntsvilleal.gov/10-tips-for-severe-weather-preparation/) [post](https://x.com/HMCEMA/status/2138316302259277861) |
| AR | Little Rock | [@littlerockfire](https://littlerock.gov/lrfd-urges-residents-to-keep-the-wreath-green/) (held) |  |  |
| AZ | Phoenix | [@PHXFire](https://www.phoenix.gov/content/dam/phoenix/cityclerksite/city-council-meeting-files/2023/230510001.pdf#page=42) [post](https://x.com/PHXFire/status/2138032507455160572) | [@PHXFire](https://www.phoenix.gov/content/dam/phoenix/cityclerksite/city-council-meeting-files/2023/230510001.pdf#page=42) [post](https://x.com/PHXFire/status/2138032507455160572) |  |
| AZ | Tucson | [@TucsonFireDept](https://www.tucsonaz.gov/Departments/Fire/TFD-Contact-Us) [post](https://x.com/TucsonFireDept/status/2136599168185704727) |  |  |
| CA | Los Angeles | [@LAFD](https://lafd.org/about/about-lafd/contact) [post](https://x.com/LAFD/status/2138429886708548042) | [@LAFD](https://lafd.org/about/about-lafd/contact) [post](https://x.com/LAFD/status/2138429886708548042) | [@ReadyLA](https://emergency.lacity.gov/social-media) [post](https://x.com/ReadyLA/status/2138435436016222267) |
| CA | Oakland | [@OaklandFireCA](https://www.oaklandca.gov/Public-Safety-Streets/Fire/EMSD/Ready-Oakland/Stay-Informed) [post](https://x.com/OaklandFireCA/status/2137381670735274131) |  |  |
| CA | Orange County | [@OCFireAuthority](https://ocfa.org/) [post](https://x.com/OCFireAuthority/status/2138307100224921826) |  |  |
| CA | Riverside County | [@CALFIRERRU](https://rvcfire.org/about-us/pio) [post](https://x.com/CALFIRERRU/status/2138470202731896942) |  |  |
| CA | Sacramento | [@SacFirePIO](https://www.cityofsacramento.gov/fire/Public-Information-Office) [post](https://x.com/SacFirePIO/status/2135783244419482101) |  |  |
| CA | San Bernardino County | [@SBCountyFire](https://sbcfire.org/) [post](https://x.com/SBCountyFire/status/2138425682594078724) |  |  |
| CA | San Diego | [@SDFD](https://sdfdpub.sandiego.gov/) [post](https://x.com/SDFD/status/2138014849447899467) | [@SDFD](https://sdfdpub.sandiego.gov/) [post](https://x.com/SDFD/status/2138014849447899467) |  |
| CA | San Francisco | [@SFFDPIO](https://media.api.sf.gov/documents/Fireworks_Report.pdf#page=42) [post](https://x.com/SFFDPIO/status/2138056600044921292) | [@SFFDPIO](https://media.api.sf.gov/documents/Fireworks_Report.pdf#page=42) [post](https://x.com/SFFDPIO/status/2138056600044921292) | [@SF_emergency](https://www.sf.gov/sites/default/files/2023-06/AirQualityResourceSheet_05.01.2019.cleaned%20%281%29.pdf#page=3) [post](https://x.com/SF_emergency/status/2138412314575700424) |
| CA | San Jose | [@SJFD](https://www.sanjoseca.gov/Home/Components/News/News/6054/4699?backlist=%2F) [post](https://x.com/SJFD/status/2136955773335028174) |  |  |
| CA | Ventura County | [@VCFD](https://vcfd.org/wp-content/uploads/2023/07/2023.06.27-Rescue_Ambulance_In_Service.pdf#page=1) [post](https://x.com/VCFD/status/2123154634714091941) |  |  |
| CO | Aurora | [@AuroraFireDpt](https://www.auroragov.org/blog/One.aspx?portalId=15378595&portletAction=browseGroupBlogs) [post](https://x.com/AuroraFireDpt/status/2137723650623287735) |  |  |
| CO | Colorado Springs | [@CSFDPIO](https://coloradosprings.gov/fire-department) [post](https://x.com/CSFDPIO/status/2137614917142466734) |  |  |
| CO | Denver | [@Denver_Fire](https://www.denvergov.org/files/assets/public/v/1/city-council/documents/d5/new-folder/rno-leadership-lunch-presentation-on-emergency-preparedness.pdf#page=10) [post](https://x.com/Denver_Fire/status/2132635996911190467) |  | [@DenverOEM](https://www.denvergov.org/Government/Agencies-Departments-Offices/Agencies-Departments-Offices-Directory/Office-of-Emergency-Management/Alert-and-Warning?lang_update=639307723953322987) [post](https://x.com/DenverOEM/status/2118444509407121670) |
| CT | Bridgeport | [@BRIDGEPORTFIRE](https://www.bridgeportct.gov/sites/default/files/2025-08/Final%20School%20Year%20Activities%20Guide%2025-26.pdf#page=23) (held) |  |  |
| DC | Washington | [@DCFireEMS](https://fems.dc.gov/release/mayor-bowser-update-public-two-alarm-fire-6500-chillum-place-nw) [post](https://x.com/DCFireEMS/status/2138289419312378312) | [@DCFireEMS](https://fems.dc.gov/release/mayor-bowser-update-public-two-alarm-fire-6500-chillum-place-nw) [post](https://x.com/DCFireEMS/status/2138289419312378312) | [@DC_HSEMA](https://hsema.dc.gov/page/stay-informed) [post](https://x.com/DC_HSEMA/status/2138321738752512453) |
| DE | Dover | [@doverfire46](https://doverfire.org/contact-us/) (held) |  |  |
| DE | Sussex County |  |  | [@SussexCtyDE_EM](https://publicsafety.sussexcountyde.gov/sussex-county-reminds-public-to-prepare-for-winter-weather/) [post](https://x.com/SussexCtyDE_EM/status/2136941104406966638) |
| FL | Broward County |  |  | [@ReadyBroward](https://www.broward.org/emergency/AllHazards) [post](https://x.com/ReadyBroward/status/2138394815247143133) |
| FL | Jacksonville | [@THEJFRD](https://www.jacksonville.gov/mayor/public-affairs/social-media) [post](https://x.com/THEJFRD/status/2106886598335807806) |  | [@JaxReady](https://www.jacksonville.gov/mayor/public-affairs/social-media) [post](https://x.com/JaxReady/status/2123114226059252161) |
| FL | Miami-Dade County | [@MiamiDadeFire](https://www.miamidade.gov/govaction/legistarfiles/Matters/Y2024/242205.pdf#page=120) [post](https://x.com/MiamiDadeFire/status/2138379857385931194) |  |  |
| FL | Orange County | [@OCFireRescue](https://www.orangecountyfl.net/Portals/0/Library/Emergency-Safety/docs/FY%2016-17%20Annual%20Report.pdf#page=20) [post](https://x.com/OCFireRescue/status/2123530721234944135) |  |  |
| FL | Pinellas County |  |  | [@PinellasEM](https://pinellas.gov/stay-informed) [post](https://x.com/PinellasEM/status/2138383170622119997) |
| FL | Tampa | [@TampaFireRescue](https://www.tampa.gov/info/social-media) [post](https://x.com/TampaFireRescue/status/2137950794775142766) |  | [@AlertTampa](https://www.tampa.gov/emergency-management) [post](https://x.com/AlertTampa/status/2137932612559888668) |
| GA | Atlanta | [@ATLfirerescue](https://www.atlantaga.gov/Home/Components/News/News/3382/1338?arch=1&npage=6&seldept=7) [post](https://x.com/ATLfirerescue/status/2136330367497875844) |  |  |
| GA | Cobb County | [@CobbCountyFire](https://www.cobbcounty.gov/fire/contact-fire-department) [post](https://x.com/CobbCountyFire/status/2120131022318887303) |  |  |
| HI | Honolulu |  |  | [@Oahu_DEM](https://dod.hawaii.gov/hiema/contact-us/) [post](https://x.com/Oahu_DEM/status/2137717921300238624) |
| HI | Maui County |  |  | [@CoMaui_MEMA](https://dod.hawaii.gov/hiema/contact-us/) (held) |
| IA | Polk County |  |  | [@PCEmrgManAgency](https://www.polkcountyiowa.gov/emergency-management/) (held) |
| ID | Boise | [@BoiseFire](https://www.cityofboise.org/media/16878/fire-communityreport-2022-web.pdf#page=6) (held) |  |  |
| IL | Chicago | [@CFDMedia](https://chicago.gov/content/city/en/about/social-media-accounts.html) [post](https://x.com/CFDMedia/status/2137985998151680320) | [@CFDMedia](https://chicago.gov/content/city/en/about/social-media-accounts.html) [post](https://x.com/CFDMedia/status/2137985998151680320) | [@ChicagoOEMC](https://chicago.gov/content/city/en/depts/oem/provdrs/emerg_mang/news/2026/April/911EducationMonth2026.html) [post](https://x.com/ChicagoOEMC/status/2138409799456833808) |
| IL | Cook County |  |  | [@CookCountyEMRS](https://www.cookcountyil.gov/news/cook-county-kicks-national-preparedness-month) [post](https://x.com/CookCountyEMRS/status/2137549139189580055) |
| IN | Indianapolis | [@IFD_NEWS](https://secure.in.gov/dhs/files/HR_Sept14.pdf#page=11) [post](https://x.com/IFD_NEWS/status/2138521138145935871) | [@indianapolisems](https://indianapolisems.org/contact) [post](https://x.com/indianapolisems/status/2137972095619383542) |  |
| KS | Olathe | [@OlatheFire](https://www.olatheks.gov/residents/city-news/social-media) [post](https://x.com/OlatheFire/status/2136471525876539467) |  |  |
| KY | Lexington |  |  | [@lexkyem](https://www.bereadylexington.com/contact/) [post](https://x.com/lexkyem/status/2117972894168801426) |
| LA | New Orleans |  |  | [@nolaready](https://ready.nola.gov/) [post](https://x.com/nolaready/status/2138446424312574185) |
| MA | Boston | [@BostonFire](https://www.boston.gov/ht/departments/fire-operations/how-become-firefighter) [post](https://x.com/BostonFire/status/2138309701813281139) | [@BOSTON_EMS](https://www.boston.gov/departments/emergency-medical-services) [post](https://x.com/BOSTON_EMS/status/2136080524485529954) |  |
| MD | Baltimore | [@BaltimoreFire](https://fire.baltimorecity.gov/sites/default/files/BCFD%202020%20Annual%20Report%20B.A.%20April%201.pdf#page=39) [post](https://x.com/BaltimoreFire/status/2138271716862210183) |  |  |
| MD | Howard County | [@HCDFRS](https://www.howardcountymd.gov/fire-rescue/resource/hcdfrs-adopt-hydrant#page=2) [post](https://x.com/HCDFRS/status/2136983200534601784) |  | [@HoCoOEM](https://www.howardcountymd.gov/police/technology-preparedness-bureau) [post](https://x.com/HoCoOEM/status/2138289017380917271) |
| ME | York County |  |  | [@yorkcountyema](https://www.yorkcountymaine.gov/post/york-county-cert-is-heartbeat-of-resilient-community) [post](https://x.com/yorkcountyema/status/2138390375773708470) |
| MI | Detroit | [@DetroitFire](https://detroitmi.gov/departments/detroit-fire-department/dfd-leadership) [post](https://x.com/DetroitFire/status/2127827874476417240) |  |  |
| MN | Saint Paul | [@stpaulfiredept](https://www.stpaul.gov/connect) [post](https://x.com/stpaulfiredept/status/2120929188685222320) |  |  |
| MO | St. Louis | [@STLFireDept](https://www.stlouis-mo.gov/fire/) [post](https://x.com/STLFireDept/status/2136493418951884875) |  | [@CityEMA](https://www.stlouis-mo.gov/government/departments/mayor/news/important-information-regarding-cema-emergency-notifications.cfm) [post](https://x.com/CityEMA/status/2131824134275449104) |
| MS | Hinds County |  |  | [@HindsEOC](https://www.hindscountyms.com/departments/emergency-management) [post](https://x.com/HindsEOC/status/2138292357669728426) |
| MT | Gallatin County |  |  | [@readygallatin](https://www.readygallatin.com/contact-us/) (held) |
| NC | Charlotte | [@CharlotteFD](https://www.charlottenc.gov/Public-Safety/Fire-Department) [post](https://x.com/CharlotteFD/status/2138442101247397972) |  |  |
| ND | Fargo | [@FargoFireDept](https://download.fargond.gov/0/2014_report_draft_copy_1.pdf#page=41) [post](https://x.com/FargoFireDept/status/2131518599168753704) |  |  |
| NE | Lincoln | [@LNKFireRescue](https://www.lincoln.ne.gov/City/Departments/Fire) [post](https://x.com/LNKFireRescue/status/2122381427320717543) |  |  |
| NH | Nashua |  |  | [@NashuaOEM](https://nashuanh.gov/AgendaCenter/ViewFile/Agenda/_10072024-7343#page=24) (held) |
| NH | Portsmouth | [@portsmouthnhfd](https://files.portsmouthnh.gov/finance/bids/50-16.pdf#page=9) [post](https://x.com/portsmouthnhfd/status/2135183802175726018) |  |  |
| NJ | Hoboken |  |  | [@HobokenOEM](https://www.hobokennj.gov/departments/office-of-emergency-management) [post](https://x.com/HobokenOEM/status/2137944518678945954) |
| NM | Albuquerque | [@abqfire](https://www.cabq.gov/fire/onlineservices) (held) |  |  |
| NV | Las Vegas | [@lasvegasfd](https://www.lasvegasnevada.gov/News/Blog/Detail/las-vegas-bomb-squad) [post](https://x.com/lasvegasfd/status/2109813880276779139) |  |  |
| NV | Reno | [@RenoFireDept](https://reno.gov/community/media-center/social-media.php) [post](https://x.com/RenoFireDept/status/2112628084168159608) |  |  |
| NY | New York City | [@FDNY](https://www.nyc.gov/site/fdny/news/p00716/fdny-launches-fdnyalerts-twitter-provide-real-time-24-hours-day-active-fdny) [post](https://x.com/FDNY/status/2138379602779164880) | [@FDNY](https://www.nyc.gov/site/fdny/news/p00716/fdny-launches-fdnyalerts-twitter-provide-real-time-24-hours-day-active-fdny) [post](https://x.com/FDNY/status/2138379602779164880) | [@nycemergencymgt](https://www.nyc.gov/site/weatherupdates/index.page) [post](https://x.com/nycemergencymgt/status/2138411634594898310) |
| NY | Syracuse | [@syracusefire](https://www.syr.gov/Departments/Communications/Social-Media) [post](https://x.com/syracusefire/status/2138510137778229461) |  |  |
| OH | Cleveland | [@clevelandfire](https://www.clevelandohio.gov/news/mayor-bibb-swears-anthony-p-luke-new-cleveland-fire-chief) [post](https://x.com/clevelandfire/status/2135113661463306245) |  |  |
| OK | Oklahoma City | [@okcfd](https://www.okc.gov/Government/About-OKC/News/Social-Media) [post](https://x.com/okcfd/status/2128843884671520834) |  |  |
| OK | Tulsa | [@TulsaFire](https://www.cityoftulsa.org/connect/social-media/) [post](https://x.com/TulsaFire/status/2120241610856247434) |  |  |
| OR | Portland | [@pdxfire](https://www.portland.gov/fire/join/get-notified-when-pfrs-application-period-opens) [post](https://x.com/pdxfire/status/2138285021052227638) |  |  |
| PA | Philadelphia | [@PhillyFireDept](https://www.phila.gov/media/20230706165653/OEM-Hazard-Mitigation-Plan-2022.pdf#page=108) [post](https://x.com/PhillyFireDept/status/2137049896985165960) | [@PhillyFireDept](https://www.phila.gov/media/20230706165653/OEM-Hazard-Mitigation-Plan-2022.pdf#page=108) [post](https://x.com/PhillyFireDept/status/2137049896985165960) | [@PhilaOEM](https://hip.phila.gov/newsletters/crpn-newsletter/community-response-partner-network-air-quality-recommendations-52026/) [post](https://x.com/PhilaOEM/status/2138345220831932520) |
| PA | Pittsburgh |  |  | [@PghPublicSafety](https://www.pittsburghpa.gov/City-Government/City-Information/City-Press-Release-Archive/Public-Safety) [post](https://x.com/PghPublicSafety/status/2138345757367554534) |
| RI | Providence |  |  | [@PEMA591](https://www.providenceri.gov/providence-residents-advised-prepare-hurricane-henri/) (held) |
| SC | Charleston | [@charleston_fire](https://www.charleston-sc.gov/212/Fire-Department) [post](https://x.com/charleston_fire/status/2138372137874239932) |  |  |
| SC | Columbia | [@ColaFire](https://colafire.net/contact-us/) [post](https://x.com/ColaFire/status/2138367549033374081) |  |  |
| SD | Sioux Falls | [@SiouxFallsFire](https://www.siouxfalls.gov/health-safety/fire/about/operations) [post](https://x.com/SiouxFallsFire/status/2131530731293647036) |  |  |
| TN | Nashville | [@NashvilleFD](https://www.nashville.gov/departments/government/social-media-center) [post](https://x.com/NashvilleFD/status/2135487471261499868) |  | [@NashvilleEOC](https://www.nashville.gov/departments/government/social-media-center) [post](https://x.com/NashvilleEOC/status/2135487472553353611) |
| TX | Arlington | [@ArlingtonTxFire](https://www.arlingtontx.gov/Government/Contact-Us/Social-Media) [post](https://x.com/ArlingtonTxFire/status/2135570055643734402) |  |  |
| TX | Austin | [@austinfiredept](https://www.austintexas.gov/communications/news/spring-festival-season-2026-kicks-week) [post](https://x.com/austinfiredept/status/2138130383904407829) | [@ATCEMS](https://www.austintexas.gov/communications/news/spring-festival-season-2026-kicks-week) [post](https://x.com/ATCEMS/status/2137151529308377135) | [@AustinHSEM](https://www.austintexas.gov/emergency-management/active-emergency-information-hub) [post](https://x.com/AustinHSEM/status/2138326757984161958) |
| TX | Dallas | [@DallasFireRes_q](https://dallascityhall.com/government/citymanager/Documents/FY%2020-21%20Memos/Taking-Care-of-Business_02052021.pdf#page=20) (held) | [@DallasFireRes_q](https://dallascityhall.com/government/citymanager/Documents/FY%2020-21%20Memos/Taking-Care-of-Business_02052021.pdf#page=20) (held) |  |
| TX | Fort Worth | [@fortworthfire](https://www.fortworthtexas.gov/departments/communications/social) [post](https://x.com/fortworthfire/status/2138272109671469438) |  | [@fwoem](https://www.fortworthtexas.gov/departments/communications/social) (held) |
| TX | Harris County |  |  | [@ReadyHarris](https://www.readyharris.org/Newsroom/News-Releases/Ready-Harris-All-News-Releases/fourth-annual-em-impact-program) [post](https://x.com/ReadyHarris/status/2138331937219744049) |
| TX | Houston | [@HoustonFire](https://www.houstontx.gov/twitter) [post](https://x.com/HoustonFire/status/2137991644339224614) | [@HoustonFire](https://www.houstontx.gov/twitter) [post](https://x.com/HoustonFire/status/2137991644339224614) | [@HoustonOEM](https://www.houstontx.gov/ldc/pdfs/Emergency_Management_Awareness.pdf#page=11) [post](https://x.com/HoustonOEM/status/2138434554205729279) |
| TX | Plano |  |  | [@PlanoEM](https://www.plano.gov/social-media) [post](https://x.com/PlanoEM/status/2136552580255711422) |
| TX | Travis County |  |  | [@TravisCountyES](https://www.traviscountytx.gov/wam2025) [post](https://x.com/TravisCountyES/status/2138311310672568335) |
| UT | Salt Lake City |  |  | [@BeReadySLC](https://cloud.email.slc.gov/fd-05-24) (held) |
| VA | Alexandria | [@AlexandriaVAFD](https://alexandriava.gov/sites/default/files/2022-12/2018%20AFD%20Annual%20Report.pdf#page=29) [post](https://x.com/AlexandriaVAFD/status/2136476318799667439) |  |  |
| VA | Arlington County | [@ArlingtonVaFD](https://www.arlingtonva.us/About-Arlington/Newsroom/Articles/2026/Winter-Storm-January-2026?lang_update=639327037606075918) [post](https://x.com/ArlingtonVaFD/status/2136424392683135422) |  |  |
| VA | Fairfax County | [@ffxfirerescue](https://www.fairfaxcounty.gov/fire-ems/fire-and-rescue-news) [post](https://x.com/ffxfirerescue/status/2138048999365988675) |  |  |
| VA | Loudoun County | [@LoudounFire](https://www.loudoun.gov/4842/Social-Media-Central) [post](https://x.com/LoudounFire/status/2138370521578324477) |  |  |
| VA | Prince William County | [@PWCFireRescue](https://www.pwcva.gov/engage-pwc/social-media) [post](https://x.com/PWCFireRescue/status/2113631533433032775) |  | [@readyPWC](https://www.pwcva.gov/engage-pwc/social-media) [post](https://x.com/readyPWC/status/2137972440483385774) |
| VA | Virginia Beach | [@VirginiaBeachFD](https://virginiabeach.gov/connect/social-media) [post](https://x.com/VirginiaBeachFD/status/2137944160049013192) | [@VBRescueEMS](https://virginiabeach.gov/connect/social-media) [post](https://x.com/VBRescueEMS/status/2136442856009015769) |  |
| VT | Burlington | [@Btvfire](https://www.burlingtonvt.gov/QuickLinks.aspx) (held) |  |  |
| VT | South Burlington | [@sburlingtonfire](https://www.southburlingtonvt.gov/491/Contact-Information) (held) |  |  |
| WA | Seattle | [@SeattleFire](https://www.seattle.gov/departments) [post](https://x.com/SeattleFire/status/2138558721978716603) | [@SeattleFire](https://www.seattle.gov/departments) [post](https://x.com/SeattleFire/status/2138558721978716603) |  |
| WA | Tacoma | [@TacomaFire](https://tacoma.gov/tacoma-newsroom/) [post](https://x.com/TacomaFire/status/2138404677113008594) |  |  |
| WI | Milwaukee | [@milfiredept](https://www.milwaukee.gov/ImageLibrary/User/jspitzer/LaurylsWebsiteDocuments/March_2010_Newsletter.pdf#page=3) [post](https://x.com/milfiredept/status/2125356550797861369) |  |  |
| WV | Cabell County |  | [@cabellcountyems](https://www.ccems.org/) (held) |  |
| WV | Charleston | [@charlestonfdwv](https://charlestonfire.org/) (held) |  |  |
| WV | Kanawha County |  |  | [@kanawhacoalerts](https://www.metro911.org/) [post](https://x.com/kanawhacoalerts/status/2138405177040248935) |
| WV | Ohio County |  |  | [@OhioCountyWVEMA](https://www.ohiocountyemergency.com/) (held) |
| WV | Putnam County |  |  | [@putnam911oem](https://putnamcountywv.gov/emergency-management/) [post](https://x.com/putnam911oem/status/2115791576626520183) |
| WV | Wheeling | [@WheelingFD](https://www.wheelingwv.gov/directory/Fire/fire-department-directory) [post](https://x.com/WheelingFD/status/2137568434124689736) |  | [@OhioCountyWVEMA](https://www.ohiocountyemergency.com/) (held) |
| WY | Jackson | [@jhfireems](https://www.tetoncountywy.gov/DocumentCenter/View/36009/CWPPTeton_2024-fully-endorsed#page=89) (held) | [@jhfireems](https://www.tetoncountywy.gov/DocumentCenter/View/36009/CWPPTeton_2024-fully-endorsed#page=89) (held) |  |

</details>

### Reviewing a suggestion

Inspect `notification.location`, `agency`, `handle`, `source`, `source_checked`, `evidence`, `post_date`, `post_url`, `service` and `reason`. Only `notification.tagged_draft` contains the proposed public message. It omits names, addresses and original text. If it is null, no mention was prepared. The separate local `report` field preserves the source text for human review. Keep the full JSON private.

The bot never queries X during routing. Verify the location, hazard, jurisdiction and current account before any external use.

To refresh an account, check the agency's service area and source, confirm a post's author and ID through X's public embed service, then record the official HTTPS source, check date, evidence type, post date and post URL in `agencies.csv`. Flag any unresolved affiliation in `review`. Run `python routing.py` to print the service table, update the audit date and totals, and run `python -m unittest -v` offline.

## Classification

IDs 0 through 10 follow the original course project's BERT configuration and appendix.

| ID | Category | ID | Category |
| --- | --- | --- | --- |
| 0 | Cyclone | 6 | Medical |
| 1 | Earthquake | 7 | Pollution |
| 2 | Explosion | 8 | Tornado |
| 3 | Fire | 9 | Typhoon |
| 4 | Flood | 10 | Volcano |
| 5 | Hurricane | 11 | Extreme heat (rule) |

This reconstruction uses [BERT base uncased](https://huggingface.co/google-bert/bert-base-uncased) with a 256-token limit. Training updates the last transformer block, pooler and classification head. A domain vocabulary normalizes messages with one clear type to that type's name. An explicit heat advisory, heat wave, extreme heat warning or cooling center opening can trigger ID 11 before BERT runs. Medical cues such as heat stroke take priority over weather cues. Mixed hazards require manual review. The BERT checkpoint still has eleven labels. A label cannot establish that a post reports a real emergency or that assistance is needed.

## Results and limits

The original weights were unavailable. The replacement uses US event collections from [HumAID](https://huggingface.co/datasets/QCRI/HumAID-events), [CrisisBench](https://huggingface.co/datasets/timhigins/crisisbench) and [TREC-IS](https://www.dcs.gla.ac.uk/~richardm/TREC_IS/2020/data.html). Training used 896 posts plus 68 seed phrases. Archived event types provide approximate labels, including COVID-19 collections for the medical category. Normalized duplicate texts were removed before the seeded split. Training and test posts may describe the same events.

The following historical results predate the heat rule and do not evaluate it. On 224 held-out posts across seven categories, BERT alone classified 192 correctly (85.7%). With seed normalization the bot classified 189 correctly (84.4%). The latter reproduced the original earthquake and flood examples. Cyclone, pollution, typhoon and volcano have vocabulary supervision only. They were excluded from the accuracy calculation. See [saved results](results.json). These figures measure topic classification. They do not measure the reliability of emergency notifications.
