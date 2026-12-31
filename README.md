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

### US coverage

The [agency directory](agencies.csv) includes **60 cities and 12 counties across all 50 states and DC**. It lists 87 distinct X (Twitter) accounts. Coverage is local and service-specific. One city in a state does not provide statewide coverage.

| Service | Places covered | Categories |
| --- | ---: | --- |
| Fire | 51 | Fire, explosion |
| Medical | 16 | Medical, using local EMS or a fire department providing EMS |
| Emergency management | 33 | Flood, hurricane, tornado, cyclone, typhoon, earthquake, volcano |

The bot uses [GeoNames](https://www.geonames.org/) via geonamescache to interpret US city names. Include the state, especially for names like Charleston. For counties, include both the word `County` and the state. The bot never chooses a nearby city or infers a county from a city. It ignores names in URLs and account handles. A place mention cannot establish the incident location or exact service boundary.

| Text with a matching classification | Local result |
| --- | --- |
| `Fire in Charleston, SC` | Draft for @charleston_fire |
| `Fire in Charleston, WV` | Draft for @charlestonfdwv |
| `Fire in Charleston` | No tag, ambiguous city |
| `Flood in Maui County, HI` | Draft for @CoMaui_MEMA |
| `Fire in Maui County, HI` | No tag, no fire account listed |
| `Fire near Portland, OR` | No tag, uncertain location |

Pollution, mixed incidents, ambiguous locations and unsupported services stay with the reviewer. The directory has no statewide fallback.

<details>
<summary>View every city, county and official source by service</summary>

Select a handle to open the government or department source. A blank cell means the bot cannot suggest a handle for that service.

| State | City or county | Fire | Medical | Emergency management |
| --- | --- | --- | --- | --- |
| AK | Anchorage | [@afdinfo](https://www.muni.org/Departments/OEM/Documents/Anchorage%20Emergency%20Management%20Frequently%20Asked%20Questions%20letter%20size%20for%20website.pdf#page=3) |  | [@Anchorage_OEM](https://www.muni.org/Documents/Departments/Emergency%20Management/Response%20Plans/MOA%20CEOP%20Signed%20-%20June%202026.pdf?t=202609101645160#page=182) |
| AL | Huntsville |  |  | [@HMCEMA](https://cityblog.huntsvilleal.gov/10-tips-for-severe-weather-preparation/) |
| AR | Little Rock | [@littlerockfire](https://littlerock.gov/lrfd-urges-residents-to-keep-the-wreath-green/) |  |  |
| AZ | Phoenix | [@PHXFire](https://www.phoenix.gov/content/dam/phoenix/cityclerksite/city-council-meeting-files/2023/230510001.pdf#page=42) | [@PHXFire](https://www.phoenix.gov/content/dam/phoenix/cityclerksite/city-council-meeting-files/2023/230510001.pdf#page=42) |  |
| CA | Los Angeles | [@LAFD](https://lafd.org/about/about-lafd/contact) | [@LAFD](https://lafd.org/about/about-lafd/contact) | [@ReadyLA](https://emergency.lacity.gov/social-media) |
| CA | Oakland | [@OaklandFireCA](https://www.oaklandca.gov/files/assets/city/v/1/fire/documents/volunteer/core-program-policies-amp-procedures/ofd-emsd-pub_core-program-quick-facts_7_28_21.pdf#page=2) |  |  |
| CA | San Diego | [@SDFD](https://sdfdpub.sandiego.gov/) | [@SDFD](https://sdfdpub.sandiego.gov/) |  |
| CA | San Francisco | [@SFFDPIO](https://media.api.sf.gov/documents/Fireworks_Report.pdf#page=42) | [@SFFDPIO](https://media.api.sf.gov/documents/Fireworks_Report.pdf#page=42) | [@SF_emergency](https://www.sf.gov/sites/default/files/2023-06/AirQualityResourceSheet_05.01.2019.cleaned%20%281%29.pdf#page=3) |
| CA | San Jose | [@SJFD](https://www.sanjoseca.gov/Home/Components/News/News/6054/4699?backlist=%2F) |  |  |
| CO | Denver | [@Denver_Fire](https://www.denvergov.org/files/assets/public/v/1/city-council/documents/d5/new-folder/rno-leadership-lunch-presentation-on-emergency-preparedness.pdf#page=10) |  | [@DenverOEM](https://www.denvergov.org/files/assets/public/v/1/city-council/documents/d5/new-folder/rno-leadership-lunch-presentation-on-emergency-preparedness.pdf#page=10) |
| CT | Bridgeport | [@BRIDGEPORTFIRE](https://www.bridgeportct.gov/sites/default/files/2025-08/Final%20School%20Year%20Activities%20Guide%2025-26.pdf#page=23) |  |  |
| DC | Washington | [@DCFireEMS](https://fems.dc.gov/sites/default/files/dc/sites/fems/release_content/attachments/Press%20Release%20Whole%20Blood%20041124.pdf#page=1) | [@DCFireEMS](https://fems.dc.gov/sites/default/files/dc/sites/fems/release_content/attachments/Press%20Release%20Whole%20Blood%20041124.pdf#page=1) | [@DC_HSEMA](https://hsema.dc.gov/page/stay-informed) |
| DE | Dover | [@doverfire46](https://doverfire.org/contact-us/) |  |  |
| FL | Jacksonville |  |  | [@JaxReady](https://www.jacksonville.gov/mayor/public-affairs/social-media) |
| FL | Miami-Dade County | [@MiamiDadeFire](https://www.miamidade.gov/govaction/legistarfiles/Matters/Y2024/242205.pdf#page=120) |  |  |
| FL | Tampa |  |  | [@AlertTampa](https://www.tampa.gov/emergency-management) |
| GA | Atlanta | [@ATLfirerescue](https://www.atlantaga.gov/Home/Components/News/News/3382/1338?arch=1&npage=6&seldept=7) |  |  |
| HI | Honolulu |  |  | [@Oahu_DEM](https://dod.hawaii.gov/hiema/contact-us/) |
| HI | Maui County |  |  | [@CoMaui_MEMA](https://dod.hawaii.gov/hiema/contact-us/) |
| IA | Polk County |  |  | [@PCEmrgManAgency](https://www.polkcountyiowa.gov/emergency-management/) |
| ID | Boise | [@BoiseFire](https://www.cityofboise.org/media/16878/fire-communityreport-2022-web.pdf#page=6) |  |  |
| IL | Chicago | [@CFDMedia](https://chicago.gov/content/city/en/about/social-media-accounts.html) | [@CFDMedia](https://chicago.gov/content/city/en/about/social-media-accounts.html) | [@ChicagoOEMC](https://chicago.gov/content/city/en/depts/oem/provdrs/emerg_mang/news/2026/April/911EducationMonth2026.html) |
| IN | Indianapolis | [@IFD_NEWS](https://secure.in.gov/dhs/files/HR_Sept14.pdf#page=11) | [@indianapolisems](https://indianapolisems.org/contact) |  |
| KS | Olathe | [@OlatheFire](https://www.olatheks.gov/residents/city-news/social-media) |  |  |
| KY | Lexington |  |  | [@lexkyem](https://www.bereadylexington.com/contact/) |
| LA | New Orleans |  |  | [@nolaready](https://ready.nola.gov/) |
| MA | Boston | [@BostonFire](https://www.boston.gov/ht/departments/fire-operations/how-become-firefighter) | [@BOSTON_EMS](https://www.boston.gov/sites/default/files/file/2025/04/Multi-Media%20Marketing%20Services%20RFP%20Questions%20and%20Responses.pdf#page=4) |  |
| MD | Baltimore | [@BaltimoreFire](https://fire.baltimorecity.gov/sites/default/files/BCFD%202020%20Annual%20Report%20B.A.%20April%201.pdf#page=39) |  |  |
| ME | York County |  |  | [@yorkcountyema](https://www.yorkcountymaine.gov/post/york-county-cert-is-heartbeat-of-resilient-community) |
| MI | Detroit | [@DetroitFire](https://detroitmi.gov/sites/detroitmi.localhost/files/2025-10/DFD%20Newsletter%20-%20Fall%202025.pdf#page=4) |  |  |
| MN | Saint Paul | [@stpaulfiredept](https://www.stpaul.gov/sites/default/files/2023-06/Preparing%20for%20the%20SPFD%20Physical%20Performance%20-%20Training%20Manual.pdf#page=17) |  |  |
| MO | St. Louis |  |  | [@CityEMA](https://www.stlouis-mo.gov/government/departments/mayor/news/important-information-regarding-cema-emergency-notifications.cfm) |
| MS | Hinds County |  |  | [@HindsEOC](https://www.hindscountyms.com/departments/emergency-management) |
| MT | Gallatin County |  |  | [@readygallatin](https://www.readygallatin.com/contact-us/) |
| NC | Charlotte | [@CharlotteFD](https://www.charlottenc.gov/Public-Safety/Fire-Department) |  |  |
| ND | Fargo | [@FargoFireDept](https://download.fargond.gov/0/2014_report_draft_copy_1.pdf#page=41) |  |  |
| NE | Lincoln | [@LNKFireRescue](https://www.lincoln.ne.gov/files/sharedassets/public/v/2/fire/documents/annual-report-2023.pdf#page=3) |  |  |
| NH | Nashua |  |  | [@NashuaOEM](https://nashuanh.gov/AgendaCenter/ViewFile/Agenda/_10072024-7343#page=24) |
| NH | Portsmouth | [@portsmouthnhfd](https://files.portsmouthnh.gov/finance/bids/50-16.pdf#page=9) |  |  |
| NJ | Hoboken |  |  | [@HobokenOEM](https://www.hobokennj.gov/departments/office-of-emergency-management) |
| NM | Albuquerque | [@abqfire](https://www.cabq.gov/fire/documents/mir-june-2024.pdf#page=14) |  |  |
| NV | Las Vegas | [@lasvegasfd](https://www.lasvegasnevada.gov/News/Blog/Detail/las-vegas-bomb-squad) |  |  |
| NY | New York City | [@FDNY](https://www.nyc.gov/site/fdny/news/p00716/fdny-launches-fdnyalerts-twitter-provide-real-time-24-hours-day-active-fdny) | [@FDNY](https://www.nyc.gov/site/fdny/news/p00716/fdny-launches-fdnyalerts-twitter-provide-real-time-24-hours-day-active-fdny) | [@nycemergencymgt](https://www.nyc.gov/site/weatherupdates/index.page) |
| OH | Cleveland | [@clevelandfire](https://www.clevelandohio.gov/news/mayor-bibb-swears-anthony-p-luke-new-cleveland-fire-chief) |  |  |
| OK | Oklahoma City | [@okcfd](https://www.okc.gov/Government/About-OKC/News/Social-Media) |  |  |
| OR | Portland | [@pdxfire](https://www.portland.gov/fire/join/get-notified-when-pfrs-application-period-opens) |  |  |
| PA | Philadelphia | [@PhillyFireDept](https://www.phila.gov/media/20230706165653/OEM-Hazard-Mitigation-Plan-2022.pdf#page=108) | [@PhillyFireDept](https://www.phila.gov/media/20230706165653/OEM-Hazard-Mitigation-Plan-2022.pdf#page=108) | [@PhilaOEM](https://hip.phila.gov/document/4304/UtilityInterruptions_TextMessageTemplates_eIqLz3s.pdf/#page=1) |
| PA | Pittsburgh |  |  | [@PghPublicSafety](https://www.pittsburghpa.gov/City-Government/City-Information/City-Press-Release-Archive/Public-Safety) |
| RI | Providence |  |  | [@PEMA591](https://www.providenceri.gov/providence-residents-advised-prepare-hurricane-henri/) |
| SC | Charleston | [@charleston_fire](https://www.charleston-sc.gov/212/Fire-Department) |  |  |
| SC | Columbia | [@ColaFire](https://colafire.net/contact-us/) |  |  |
| SD | Sioux Falls | [@SiouxFallsFire](https://www.siouxfalls.gov/health-safety/fire/about/operations) |  |  |
| TN | Nashville | [@NashvilleFD](https://www.nashville.gov/departments/government/social-media-center) |  | [@NashvilleEOC](https://www.nashville.gov/departments/government/social-media-center) |
| TX | Austin | [@austinfiredept](https://www.austintexas.gov/communications/news/spring-festival-season-2026-kicks-week) | [@ATCEMS](https://www.austintexas.gov/communications/news/spring-festival-season-2026-kicks-week) | [@AustinHSEM](https://www.austintexas.gov/emergency-management/active-emergency-information-hub) |
| TX | Dallas | [@DallasFireRes_q](https://dallascityhall.com/government/citymanager/Documents/FY%2020-21%20Memos/Taking-Care-of-Business_02052021.pdf#page=20) | [@DallasFireRes_q](https://dallascityhall.com/government/citymanager/Documents/FY%2020-21%20Memos/Taking-Care-of-Business_02052021.pdf#page=20) |  |
| TX | Fort Worth | [@fortworthfire](https://www.fortworthtexas.gov/departments/emc/emo/sirens) |  | [@fwoem](https://www.fortworthtexas.gov/departments/emc/emo/sirens) |
| TX | Houston | [@HoustonFire](https://www.houstontx.gov/twitter) | [@HoustonFire](https://www.houstontx.gov/twitter) | [@HoustonOEM](https://www.houstontx.gov/ldc/pdfs/Emergency_Management_Awareness.pdf#page=11) |
| UT | Salt Lake City |  |  | [@BeReadySLC](https://cloud.email.slc.gov/fd-05-24) |
| VA | Alexandria | [@AlexandriaVAFD](https://alexandriava.gov/sites/default/files/2022-12/2018%20AFD%20Annual%20Report.pdf#page=29) |  |  |
| VA | Arlington County | [@ArlingtonVaFD](https://www.arlingtonva.us/files/sharedassets/public/v/1/fire/documents/fireworks-safety-acfd-canva-2025.pdf#page=1) |  |  |
| VA | Fairfax County | [@ffxfirerescue](https://www.fairfaxcounty.gov/mountvernon/sites/mountvernon/files/Assets/Documents/PDF/Resource%20Packet%20Complete.pdf#page=51) |  |  |
| VT | Burlington | [@Btvfire](https://www.burlingtonvt.gov/QuickLinks.aspx) |  |  |
| VT | South Burlington | [@sburlingtonfire](https://www.southburlingtonvt.gov/491/Contact-Information) |  |  |
| WA | Seattle | [@SeattleFire](https://www.seattle.gov/documents/departments/fire/about/2024%20annual%20report_final_web.pdf#page=44) | [@SeattleFire](https://www.seattle.gov/documents/departments/fire/about/2024%20annual%20report_final_web.pdf#page=44) |  |
| WI | Milwaukee | [@milfiredept](https://www.milwaukee.gov/ImageLibrary/User/jspitzer/LaurylsWebsiteDocuments/March_2010_Newsletter.pdf#page=3) |  |  |
| WV | Cabell County |  | [@cabellcountyems](https://www.ccems.org/) |  |
| WV | Charleston | [@charlestonfdwv](https://charlestonfire.org/) |  |  |
| WV | Kanawha County |  |  | [@kanawhacoalerts](https://www.metro911.org/) |
| WV | Ohio County |  |  | [@OhioCountyWVEMA](https://www.ohiocountyemergency.com/) |
| WV | Putnam County |  |  | [@putnam911oem](https://putnamcountywv.gov/emergency-management/) |
| WV | Wheeling | [@WheelingFD](https://www.wheelingwv.gov/directory/Fire/fire-department-directory) |  | [@OhioCountyWVEMA](https://www.ohiocountyemergency.com/) |
| WY | Jackson | [@jhfireems](https://www.tetoncountywy.gov/DocumentCenter/View/36009/CWPPTeton_2024-fully-endorsed#page=89) | [@jhfireems](https://www.tetoncountywy.gov/DocumentCenter/View/36009/CWPPTeton_2024-fully-endorsed#page=89) |  |

</details>

### Reviewing a suggestion

Inspect `notification.location`, `agency`, `handle`, `source`, `source_checked`, `service` and `reason`. Only `notification.tagged_draft` contains the proposed public message. It omits names, addresses and original text. If it is null, no mention was prepared. The separate local `report` field preserves the source text for human review. Keep the full JSON private.

The source check records when a government or agency page, report or social directory was reviewed. Some publications are historical. A listed handle can change ownership or go inactive. The bot never queries X to confirm current ownership, activity or monitoring. Verify the location, hazard, jurisdiction and current account before any external use.

To maintain the directory, confirm each service and handle with an official source, record its HTTPS URL and review date in `agencies.csv`, then run `python routing.py` to regenerate the table for this README. Run `python -m unittest -v` to check every route offline.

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
