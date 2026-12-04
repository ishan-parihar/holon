# Is $100k justifiable with zero employment history?

## Short answer

Yes — but not for the reason the question assumes. A $100,000 **base** floor is not an aggressive ask; it sits at roughly the 20th percentile of the entire US software-developer wage distribution (BLS OEWS May 2025: p10 $82,460, p25 $105,210, median $135,980) and **below the legally mandatory H-1B Level I prevailing wage in every major tech metro** (San Francisco $137,093; San Jose $152,797; Seattle $111,613; New York $109,845; Boston $114,275). An employer filing an H-1B for a software engineer in those cities *cannot* lawfully pay $100k. So the number is not what blocks an offer.

What blocks the offer is two other things: (1) zero employment history means the candidate is screened out before comp is discussed at most US employers, and (2) under the wage-weighted H-1B lottery that took effect for FY2027, a Level I registration has a **15.3%** chance of selection versus **61.2%** at Level IV — so an entry-priced sponsorship is the single worst-priced lottery ticket in the US labor market. The realistic failure mode is not "they offered $90k", it is "nobody sponsors a no-experience candidate at Level I."

Keep $100k as the reservation floor, do not announce it, and anchor the ask at $140k base + equity.

## What the market actually pays

### The whole occupation (BLS OEWS, May 2025 estimates, SOC 15-1252 Software Developers, national)

| Statistic | Annual |
|---|---|
| 10th percentile | $82,460 |
| 25th percentile | $105,210 |
| Median | $135,980 |
| 75th percentile | $171,980 |
| 90th percentile | $214,670 |
| Mean | $148,100 |

Employment in the occupation: 1,687,890. Source: BLS Public Data API, series `OEUN0000000000000151252{11..15}`, retrieved 2026-11-17. `$100k` ≈ 20th percentile of the whole occupation.

### Same occupation, by metro (OEWS May 2025, annual)

| Metro | p25 | Median | p75 |
|---|---|---|---|
| San Jose-Sunnyvale-Santa Clara, CA | $173,650 | $213,110 | $226,080 |
| San Francisco-Oakland-Fremont, CA | $163,500 | $186,640 | $219,670 |
| Seattle-Tacoma-Bellevue, WA | $132,800 | $167,280 | $211,860 |
| New York-Newark-Jersey City, NY-NJ | $130,650 | $166,830 | $205,970 |
| Boston-Cambridge-Newton, MA | $131,880 | $166,090 | $183,740 |
| San Diego-Chula Vista, CA | $128,590 | $163,270 | $193,980 |
| Washington-Arlington-Alexandria, DC | $123,720 | $154,930 | $176,230 |
| Denver-Aurora, CO | $123,640 | $137,610 | $171,350 |
| Chicago-Naperville-Elgin, IL | $104,530 | $134,380 | $167,650 |
| Austin-Round Rock, TX | $104,000 | $134,120 | $168,730 |
| Atlanta-Sandy Springs, GA | $104,640 | $132,960 | $164,200 |
| Dallas-Fort Worth, TX | $105,660 | $133,290 | $164,100 |
| Phoenix-Mesa-Chandler, AZ | $104,230 | $131,750 | $163,370 |
| Tampa-St. Petersburg, FL | $100,450 | $130,450 | $165,430 |

Source: BLS API, OEWS May 2025, series `OEUM{area}000000151252{11..15}`, retrieved 2026-11-17.

### Entry-level bands (levels.fyi)

| Source | Figure |
|---|---|
| Median total comp, Entry Level Engineer (SWE), US, 2025 | **$155,000** (2024: $152,500) |
| Median total comp, all SWE levels, US | $192,500 |
| Median **base**, all SWE levels, US | $163,000 |
| Lowest-paid 10% of US SWEs, total comp | **under $100,000** |

Company entry-level medians, total comp (levels.fyi company pages, data updated 2026-11-16):

| Company | Entry level | Median TC |
|---|---|---|
| Microsoft | 59 | $167,285 |
| Apple | ICT2 | $183,656 |
| Amazon | L4 | $185,582 |
| NVIDIA | IC1 | $185,453 |
| Meta | E3 | $193,043 |
| Notion | L1 | $200,790 |
| Google | L3 | $213,244 |
| Stripe | L1 | $223,153 |
| OpenAI | L2 (0–1 yrs) | $249,423 |
| Databricks | L3 | $287,023 |

Highest-paying entry-level employers in the 2025 report: Hudson River Trading $400,000; Jane Street $350,000; OpenAI $300,000; Two Sigma $263,000; Ramp $260,990; Databricks $246,875.

Sources: levels.fyi 2025 End of Year Pay Report (`levels.fyi/2025/report.md`), levels.fyi job-family page (`levels.fyi/t/software-engineer`, updated 2026-11-16), and per-company `levels.fyi/companies/<co>/salaries/software-engineer.md`.

### Live postings, current base salary (Nov 2026)

| Company | Role | Location | Base salary |
|---|---|---|---|
| Anthropic | Applied AI Architect, Commercial | SF / NYC | **$240,000 – $315,000** |
| Anthropic | Applied AI Architect, Public Sector | DC | $240,000 |
| Together AI | Forward Deployed Engineer, Post-Training | SF | $270,000 – $300,000 |
| Together AI | Research Engineer, Large-Scale Training | SF | $200,000 – $290,000 |
| Together AI | Systems Research Engineer, GPU Programming | SF | $200,000 – $300,000 |
| Databricks | AI Engineer – Forward Deployed Engineering | US | **$182,000 – $250,208** |
| Databricks | Forward Deployed Engineer (Public Sector) | US | $152,900 – … |

Pulled live from Greenhouse job-board APIs (`boards-api.greenhouse.io/v1/boards/{anthropic,databricks,togetherai}/jobs?content=true`) on 2026-11-17.

The Anthropic posting also states the education rule that matters for this candidate: *"Minimum education: Bachelor's degree or an equivalent combination of education, training, and/or experience."*

## The prevailing-wage floor

This is the hard legal floor, and it is the most useful number in this entire analysis.

An H-1B employer must pay the **higher of** the actual wage offered **or** the prevailing wage for the occupation, level and area of intended employment. DOL publishes four levels (I ≈ 17th percentile of the OEWS distribution, II ≈ 34th, III ≈ 50th, IV ≈ 67th). The current data file is **Wage Year 2026-27**, effective **July 1, 2026 – June 30, 2027**, built on the BLS **May 2025** OEWS estimates (DOL OFLC, *Technical Release Notes for the OEWS Update, Wage Year 2026-27*).

**SOC 15-1252, Software Developers — annual prevailing wage (hourly × 2080), WY2026-27:**

| Area | Level I | Level II | Level III | Level IV |
|---|---|---|---|---|
| San Jose-Sunnyvale-Santa Clara, CA | **$152,797** | $187,075 | $221,374 | $255,653 |
| San Francisco-Oakland-Fremont, CA | **$137,093** | $165,131 | $193,149 | $221,187 |
| Boston-Cambridge-Newton, MA | **$114,275** | $138,237 | $162,198 | $186,160 |
| Seattle-Tacoma-Bellevue, WA | **$111,613** | $143,104 | $174,595 | $206,086 |
| New York-Newark-Jersey City, NY-NJ | **$109,845** | $137,717 | $165,589 | $193,461 |
| Los Angeles-Long Beach-Anaheim, CA | $106,787 | $134,202 | $161,637 | $189,051 |
| San Diego-Chula Vista, CA | $105,664 | $134,347 | $163,010 | $191,693 |
| Denver-Aurora, CO | $104,624 | $126,901 | $149,178 | $171,454 |
| Washington-Arlington-Alexandria, DC | $102,086 | $127,462 | $152,838 | $178,214 |
| Austin-Round Rock, TX | $95,888 | $119,642 | $143,395 | $167,149 |
| Dallas-Fort Worth, TX | $95,202 | $116,896 | $138,590 | $160,285 |
| Chicago-Naperville-Elgin, IL | $92,789 | $117,083 | $141,398 | $165,693 |
| Phoenix-Mesa-Chandler, AZ | $92,123 | $113,714 | $135,304 | $156,894 |
| Atlanta-Sandy Springs, GA | $91,915 | $113,776 | $135,658 | $157,518 |
| Philadelphia-Camden-Wilmington, PA | $91,874 | $113,859 | $135,824 | $157,810 |
| Raleigh-Cary, NC | $89,398 | $112,902 | $136,406 | $159,910 |
| Miami-Fort Lauderdale, FL | $88,774 | $116,605 | $144,456 | $172,286 |
| Salt Lake City, UT | $87,173 | $109,179 | $131,186 | $153,192 |
| Houston-The Woodlands, TX | $87,776 | $110,344 | $132,891 | $155,459 |
| Tampa-St. Petersburg, FL | $84,448 | $108,909 | $133,390 | $157,851 |
| Baton Rouge, LA | $82,181 | $101,670 | $121,181 | $140,670 |
| **National** | **$93,101** | $120,453 | $147,826 | $175,178 |

Adjacent codes an AI role is often filed under (national): 15-1221 Computer and Information Research Scientists — L1 $89,752 / L2 $121,680 / L3 $153,608 / L4 $185,536. 15-2051 Data Scientists — L1 $75,130 / L2 $100,838 / L3 $126,547 / L4 $152,256. (San Jose 15-1221 L1 is $141,336; San Francisco $100,422.)

Source: DOL OFLC, `OFLC_Wages_2026-27.zip` → `ALC_Export.csv` (hourly Level1–Level4), downloaded from `flag.dol.gov/sites/default/files/wages/OFLC_Wages_2026-27.zip`, 2026-11-17. Annualised at 2,080 hours, which is the divisor DOL itself uses (the "High Wage" cap in the release notes is $115.00/hr = $239,200/yr).

**What this means for a $100k floor:**

- In **San Jose, San Francisco, Boston, Seattle, New York, Los Angeles, San Diego, Denver and DC**, the Level I prevailing wage is $102k–$153k. A $100k offer is **illegal** for an H-1B software engineer there. The floor is not just justifiable — it is below the mandatory minimum.
- In **Austin, Dallas, Chicago, Phoenix, Atlanta, Philadelphia, Raleigh, Miami, Salt Lake, Houston, Tampa**, Level I is $84k–$96k. A $100k ask is 4–19% above the legal floor. Defensible, and consistent with the bottom of the new-grad band (Databricks' own US new-grad postings start at $128k–$133k).
- In **low-cost metros** (Baton Rouge L1 $82,181), $100k is a 22% premium over the floor — a stretch for someone with no employment history, but not absurd.

## Does sponsorship change the offer?

Yes, and in 2026 it changed more than it has in twenty years. Three mechanisms:

**1. The wage-level-weighted lottery (final rule, published 2025-12-29, effective for the FY2027 cap season).** Registrations are no longer randomly ordered. DHS enters a beneficiary into the pool **four times for wage level IV, three times for III, two times for II, once for I**. DHS's own published estimates of the effect, against a 29.59% baseline under random selection:

| Wage level | Selection probability | Change vs random |
|---|---|---|
| Level I | **15.29%** | −48% |
| Level II | 30.58% | +3% |
| Level III | 45.87% | +55% |
| Level IV | 61.16% | +107% |

Average offered wages for cap-subject H-1B workers, per DHS: Level I **$85,006**; Level II $103,071; Level III $131,454; Level IV $162,528 (FY2024 dollars, all occupations). 44% of cap-subject petitions filed by small entities are Level I; only 3% are Level IV.

Consequence for this candidate: an employer that prices the role at Level I is buying a **15.3%** lottery ticket. That is the real "sponsorship discount" — not a lower salary, but a fourfold worse chance of ever getting a visa. It gives employers a strong incentive to either (a) not sponsor entry-level roles at all, or (b) price the role above a higher threshold to buy a better ticket. In San Francisco, crossing from Level I ($137,093) to Level II ($165,131) doubles the odds; to Level III ($193,149) triples them. Those are the numbers that actually decide whether the candidate gets an offer, and they are all far above $100k.

**2. The $100,000 payment requirement is real, extended, and currently blocked in court.** Presidential Proclamation 10973 (2025-09-19) imposed a $100,000 payment on certain new H-1B petitions, principally affecting beneficiaries abroad needing consular processing — i.e. exactly an India-based candidate. Proclamation 11069 (2026-09-18) extended it through 2027-09-21. On **2026-09-30**, a federal district court in California (*Global Nurse Force v. Trump*) blocked USCIS, CBP and State from enforcing it unless and until they comply with APA rulemaking; a Massachusetts decision also blocks it and is on appeal to the First Circuit. A separate DHS rulemaking (NPRM 2026-08-25) proposes a **$103,265** per-petition fee and is not in effect. Bottom line as of today: **not currently enforceable, but a live and expensive risk** that any employer sponsoring from abroad is pricing in.

**3. The wage floor itself.** The LCA prevailing-wage obligation (table above) means the employer's cost of sponsoring is not the salary alone but salary *plus* filing/legal costs plus lottery risk. For an entry-level role, the expected cost per successful hire is high, and the wage floor in expensive metros is $100k–$150k before you start.

There is no clean academic estimate of "the H-1B discount" I could verify in this session; what is verifiable is the mechanism above and the two hard numbers: the Level I floor by metro, and the 15.3% selection probability. Any claim of a specific percentage discount would be invented, so I am not making one.

## Does portfolio work substitute for experience in comp?

Honest answer: **it substitutes for getting screened in, not for the level — and the level is what sets comp.**

What the evidence actually shows:

- **It opens doors, and there are named cases.** In an Ask HN thread on exactly this question (2025-03-19 to 2025-03-25, 22 comments), an AWS Professional Services engineer reported "insta offers" from consultancies after identifying himself as a top contributor to an AWS open-source project they used; a KDE contributor was hired by a Qt consultancy off the back of sustained upstream contributions; a Debian contributor turned community work into a paid OSS role; a Google recruiter approached a contributor because of specific upstream patches. The consistent pattern in that thread: contributions produce *contact* and *interviews*, and only rarely a comp premium on their own.
- **The counter-evidence is equally clear.** The same thread contains: "employment history … is really the only part of the resume people seem to read"; "there is a huge difference between contributing to open source and delivering business value where you have to deal with stakeholders, work with a known set of requirements and deal with organizational and time constraints"; and a warning about survivorship bias. Nobody in the thread reported a salary outcome attributable to OSS.
- **Companies have dropped credentials, not the performance bar.** Anthropic's live postings state "Bachelor's degree or an equivalent combination of education, training, and/or experience" — that is the relevant door-opening. But the level (and therefore the band) is set by interview performance, and the interview is where a candidate with no employment history is weakest, because "shipped this to production for two years" is exactly what the loop is testing for.
- **No dataset quantifies a portfolio-vs-credential comp effect.** I looked for one and did not find a verifiable source. Anyone quoting a number here is guessing.

Where portfolio demonstrably *does* convert into money is the **founding-engineer / forward-deployed / research-engineer** segment — precisely the roles named in the brief. Those postings are live at $200k–$315k base (Together AI, Anthropic, Databricks, above), and they are the segment that hires on demonstrated artifacts because the artifact *is* the work sample. But those are also the roles where the candidate will be compared against people with shipping track records, and the "founding engineer" label usually carries meaningful equity in place of some cash.

## What I would set the floor at, and why

**Keep the floor at $100,000 base. Do not state it. Anchor the ask at $140,000 base plus equity.**

Reasoning:

1. **$100k costs nothing in the metros that matter.** In SF, San Jose, Seattle, NYC, Boston, LA, San Diego, Denver and DC the H-1B Level I prevailing wage is $102k–$153k. A candidate who names $100k there is not negotiating down; the employer cannot lawfully go that low. The floor is only *visible* as a constraint in mid-cost metros, where it is a 4–19% premium over the legal minimum.
2. **$100k is at the ~20th percentile of the national occupation** (p10 $82,460, p25 $105,210) and below the lowest decile of *total* comp at top-paying employers. It is a modest number, not an ambitious one. Framing it as a floor is therefore safe.
3. **Announcing a floor is the actual cost.** A stated floor caps the anchor and signals inexperience. The candidate's leverage is that the relevant postings are $180k–$315k and the legal floor in the expensive metros is above $100k. Naming $100k first can only lose money.
4. **What maximises the chance of an offer is not the number, it is removing the two filters that kill the application before comp:** (a) the "no employment history" screen — answer it with a work-sample-first application (repo + a short technical note + a live demo) rather than a resume; and (b) the Level I lottery problem — target employers who will file at Level II+ or who are cap-exempt, or pursue **O-1B**, which has **no DOL prevailing-wage determination and no lottery** (USCIS O-1 requirements are extraordinary ability, national/international recognition, a peer consultation, and terms of employment — `uscis.gov` O-1 page, accessed 2026-11-17). A portfolio of 48 public repos and 1,379 MCP tools is exactly the kind of "original contributions of major significance" evidence an O-1B petition is built from, and it sidesteps both the prevailing wage and the 15.3% Level I odds.

If the candidate genuinely needs a single number to hold: **$100,000 base, and treat anything above $135,000 as the real target.** Below $100k in a mid-cost metro, the H-1B floor and the entry band both argue against it; above $135k the candidate is at the Level I/II boundary in most markets and inside the entry-level market rate everywhere.

## Sources

Accessed 2026-11-17 unless noted.

- BLS Public Data API v1, OEWS series for SOC 15-1252 / 15-1221 / 15-2051 / 15-1211 / 15-1299 / 15-2041 / 15-1254 / 15-1232, national and 20 MSAs, May 2025 estimates: `https://api.bls.gov/publicAPI/v1/timeseries/data/`
- BLS OEWS occupation page (methodology, release timing): `https://www.bls.gov/oes/current/oes151252.htm`
- DOL OFLC, Wage Year 2026-27 prevailing wage data download: `https://flag.dol.gov/wage-data/wage-data-downloads` → `https://flag.dol.gov/sites/default/files/wages/OFLC_Wages_2026-27.zip` (files: `ALC_Export.csv`, `EDC_Export.csv`, `Geography.csv`, `oes_soc_occs.csv`)
- DOL OFLC, *Technical Release Notes for the Occupational Employment and Wage Statistics Update, Wage Year 2026-27* (effective July 1, 2026), in the same zip: `FINAL-OEWS-Technical-Release-Notes-for-July-2026-Wage-Year.pdf`
- DOL OFLC Wage Search (for verifying a single lookup): `https://flag.dol.gov/wage-data/wage-search`
- levels.fyi, *End of Year Pay Report 2025* (500K+ data points, 5,000+ companies): `https://www.levels.fyi/2025/report.md`
- levels.fyi, Software Engineer job family (median TC $200,000; median base $163,000; lowest decile TC <$100,000; updated 2026-11-16): `https://www.levels.fyi/t/software-engineer`
- levels.fyi, Software Engineer, San Francisco Bay Area (median TC $282,500): `https://www.levels.fyi/t/software-engineer/locations/san-francisco-bay-area`
- levels.fyi company pages, entry-level medians (data updated 2026-11-16): `https://www.levels.fyi/companies/{openai,google,microsoft,amazon,meta,apple,nvidia,databricks,stripe,notion}/salaries/software-engineer.md`
- DHS/USCIS, *Weighted Selection Process for Registrants and Petitioners Seeking To File Cap-Subject H-1B Petitions*, final rule, 90 FR (published 2025-12-29): `https://www.federalregister.gov/documents/2025/12/29/2025-23853/weighted-selection-process-for-registrants-and-petitioners-seeking-to-file-cap-subject-h-1b` (full text via `https://www.govinfo.gov/content/pkg/FR-2025-12-29/html/2025-23853.htm`)
- Presidential Proclamation, *Restriction on Entry of Certain Nonimmigrant Workers*, 2025-09-24 (Proc. 10973): `https://www.federalregister.gov/documents/2025/09/24/2025-18601/restriction-on-entry-of-certain-nonimmigrant-workers`
- Presidential Proclamation, *Restriction on Entry of Certain Nonimmigrant Workers*, 2026-09-23 (Proc. 11069, extension through 2027-09-21): `https://www.federalregister.gov/documents/2026/09/23/2026-19554/restriction-on-entry-of-certain-nonimmigrant-workers`
- DHS NPRM, *Fee for Certain H-1B Petitions* (proposed $103,265 fee), 2026-08-25: `https://www.federalregister.gov/documents/2026/08/25/2026-17324/fee-for-certain-h-1b-petitions`
- Ogletree, "Federal Court Issues New Order Blocking Agency Implementation of $100,000 H-1B Fee" (2026-10-02): `https://ogletree.com/insights-resources/blog-posts/federal-court-issues-new-order-blocking-agency-implementation-of-100000-h-1b-fe`
- USCIS, O-1 visa (extraordinary ability; peer consultation; no DOL prevailing-wage/LCA requirement): `https://www.uscis.gov/working-in-the-united-states/temporary-workers/o-1-visa-individuals-with-extraordinary-ability-or-achievement`
- Live job postings, Greenhouse job-board API, 2026-11-17: `https://boards-api.greenhouse.io/v1/boards/{anthropic,databricks,togetherai,stripe,ramp,perplexity}/jobs?content=true`
- Hacker News, "Ask HN: Have you ever been hired because of open-source contributions?" (2025-03-19 → 2025-03-25, 22 comments): `https://news.ycombinator.com/item?id=43414821`, comments via `https://hn.algolia.com/api/v1/search?tags=comment,story_43414821`

### What I could not verify

- No verifiable quantitative estimate of a "sponsorship pay discount" or premium; only the mechanisms and the two hard numbers (prevailing wage by level/area, selection probability by level).
- No dataset isolating portfolio strength from employment history in comp decisions.
- Glassdoor and Blind were unreachable from this environment (HTTP 403); levels.fyi was used instead, which is a stronger source for verified offers.
- The `$100,000` fee's final status is unresolved: blocked by two district courts, one on appeal, and a replacement fee is in rulemaking. Treat it as "not currently enforceable, likely to return in some amount."