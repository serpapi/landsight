# How landsight works

## What a search does

| Step | How | Cost |
|---|---|---|
| Read the boards | Every place you typed, each region group (Europe, EMEA, DACH, Nordics, ...) as its countries. Google Jobs is asked in the country's own language, which is where its listings are, and skipped in countries where it has none (the list is in `places.py`). "Remote only" adds each board's own filter: `ltype=1` on Google Jobs, `remote` on Glassdoor, `l=remote` on Indeed. `google_jobs` and `glassdoor_jobs` page by page until the board has no more, or two pages each with Depth set to First pages (Austin: 14 and 8 pages, 124 and 234 jobs), `indeed_jobs` (US only, one page: SerpApi's Indeed engine has no pagination), `linkedin_jobs` (up to five pages, 60 jobs on the first and 10 on each after it, so 100 jobs for 5 searches; skipped in a remote-only search, since it has no remote filter). Each board's count, or its error, shows above the results every time, so a failed source is never mistaken for an empty market. | about 30 searches |
| Merge | Same company, a title that matches once "Sr." is "senior", the same level (II is not III), same city or remote. Each board's pay and rating are kept side by side. | free |
| Check the employer's board | Greenhouse, Lever and Ashby publish their boards as JSON. Found means the employer lists it; "not found by title" shows the two closest titles, because aggregators rename jobs. | free |
| Full postings | Glassdoor and most Indeed results are snippets, and LinkedIn results have no text or pay at all. A LinkedIn listing is looked up on `linkedin_jobs_listing`, which gives its full text, pay when shown, and employment type; for any other, or one LinkedIn no longer has, a Google Jobs search for title and company finds the full text and its apply links, best matches first. A hit is cached for a month and a miss is remembered; grading looks up the rest. In the Austin test it found 33 of 64; LinkedIn's own lookup found all 7 it tried. A job with no text at all waits for its lookup before it is graded. | up to 25 paid, then 1 per snippet or LinkedIn listing graded |
| Company ratings | `glassdoor_companies` for companies without a Glassdoor rating, best matches first, cached for a month. | up to 30 paid |
| Role reviews, on demand | `glassdoor_reviews`, newest first, filtered to your job title. | 2 per company |

Paid lookups go only to jobs you could take. With no places set in your profile every job counts as one you could take, so the lookups cover more of them.

**Refresh** reads the boards again, past their day-long cache (the button on a search, or `landsight refresh [--grade]` from a daily cron). Jobs it already knew keep their grades and lookups; new ones are marked new, and jobs no board lists any more show when they were last seen and wait under the line. A day later the Austin search had 17 new jobs and 21 gone, for 38 searches including the new jobs' lookups.

Everything lives in `~/.landsight/` (`LANDSIGHT_HOME` moves it): a SQLite file, a cache of every SerpApi response (a day for board pages, a month for full postings, companies and reviews), and `config.json` with your keys, readable only by you.

## The score

**First, dealbreakers.** You say where you can work: where you live, where you're authorised to work, whether you need sponsorship, clearance, hours, most days in an office, languages, contract. The model pulls each demand the posting makes about those, with its quote, and judges it against you. Code turns those into one verdict: blocked, unclear, clears, or nothing stated. Silence is never a pass, and unclear demands go on the card's list of questions for the first call. Blocked jobs are hidden; the rule can be switched off.

Then three dimensions come from one model call per listing and five from data, weighted the way you set them:

- **Skills**: the posting's checkable asks (technologies, years, domains), each matched to a line of your CV or marked missing. Required asks count double. With few asks the score is pulled toward the middle.
- **Your flags**: plain sentences ("Go or Python on the backend", "no heavy on-call") read from the posting as yes, no or not stated. Each is a *green flag*, *bonus*, *red flag*, *dealbreaker* or *find out*. A dealbreaker that hits hides the listing; *find out* never filters and lists what the posting leaves unsaid as a question for the first call.
- **Level**: the seniority asked against yours.
- **Pay** (range midpoint against your target; a separate floor hides anything whose whole range is under it), **place** (your cities, or remote), **company** (Glassdoor, else Indeed's own rating), **freshness**, **way in** (the employer's board, a direct link, easy apply, a job board).

**Pay against the market** is the job's range midpoint against the median midpoint of jobs at the same level (junior, mid, senior or staff, read from the title) and currency in the same search; with fewer than three peers it compares with the whole search. It compares within what this search found and is base pay as the boards state it. Each figure says where it was posted or whether it's a Glassdoor estimate, and a figure that looks like the wrong period, or that the boards disagree on, is flagged.

## What code checks, so the model can't

The model reads; code decides wherever the posting or your profile can.

- **Every quote is checked.** A claim about the posting must quote it, a claim about you must quote your CV, and the quote must be about the claim. A claim that fails is dropped and counted on the listing. Quotes from the Title, Company or Location lines, from your own profile, or from a pay line are refused.
- **Required or a plus** follows the posting's own signals: "Preferred", "Bonus points" or "Required" headings, "a plus" or "preferred" in the line, the Skills tag line. The model's call counts only where the posting signals nothing. Benefits are never asks.
- **Level** is two labels, the level asked and the level your CV shows, scored by distance. The job's field can't leak in, the level asked must come from a line that states one (a level word or years), and an unstated level is unknown.
- **Years** asked are compared with the dated jobs in your CV, month names read; education and side projects don't count. "4+ years of Java" counts only the jobs whose lines name Java, so a short stint makes it partly met at most.
- **Near quotes**: a quote the model reworded a little (a dropped word, changed punctuation, items picked from the Skills line) is put back in the posting's own words before it is checked.
- **Evidence the model missed**: when its CV quote fails, code looks for a CV line naming the ask's technology (Go for Golang). An ask marked missed whose words a CV line names in full (PostgreSQL in a skills line) counts as partly met; code can't judge depth.
- **Your flags**: an answer the posting doesn't support is "not stated", and so is a "no" quoted from a sentence that has nothing to do with the flag. Every yes, and every no on a green flag or bonus, gets a narrow second question on its one sentence, with the job title as context: any one option of "Go or Python" is enough, and a qualifier like "heavy" must be said, never inferred. These questions see the whole sentence a quote was cut from, so "certain cryptocurrencies" in a list of ways to pay doesn't make a payments company a crypto company. A company whose Glassdoor industry is what a flag names ("Gambling" for "crypto or gambling") is settled by that line alone.
- **Demands the model missed**: sentences with contract, residence, authorisation, sponsorship, on-site or travel wording that no demand covers get a narrow question of their own.
- **Before anything is hidden**, a blocking demand, or a dealbreaker or red flag answered yes gets a second, narrow question: does this one sentence show it, for this exact profile?
- **What your profile settles outright**: a line limiting the job to countries you neither live nor may work in ("Remote, US" for someone in Germany) rules you out; a Secret or TS/SCI clearance rules out someone with none; needing no sponsorship clears a sentence only about sponsorship, not one about work authorisation. A preference ("preferred", "invited") never rules anyone out unless it also says must, and benefits, pay notes and E-Verify notices are not demands.
- **Jobs that may be on site**: in a remote-only search, a job the board places in a city whose posting never says remote gets that as a question for the first call. It never hides the job.
- **The summary line** ("Meets 5 of 7 asks; misses Kafka") is written from the checked claims, not by the model.
- **Postings are untrusted text.** Before a model reads one, markup and invisible characters are stripped and lines that address the model ("ignore previous instructions…") are dropped.

Each grade keeps the model's raw answer, so a new code rule can be re-checked on old grades without another model run: `landsight recheck`.

## Grading quality

Measured on the Austin search with a local Qwen3 30B (Ollama), by a stronger model that judged every claim against the posting and the CV.

Before the code checks above, the model alone was right on 52% of asks, 78% of flag answers, 46% of levels and 52% of eligibility demands. On the same 28 postings with the same rubric, the checks took levels right from 16 to 21 and demands right from 18 to 30, with demands missed from 12 to 5. For a model this size, a code check helps more than a stricter prompt.

The second question cleared every wrong block in the test, among them a background check read as a security clearance and "occasional in-person attendance" read as three days a week, and roles at a payments company hidden as "crypto" because crypto was one of its payment options. Requiring a demand to be about its quote removed 33 of 165 demands that echoed the profile instead of the posting. After that, all 15 blocks on the 112 postings were right.

A second test, a remote-only search of about 1,000 jobs graded against a different CV, had the same review of every claim on 60 postings. 100 of 381 asks had required and a plus mixed up, 87 of them from the boards' Skills tag line; reading that line as a plus took it to 26. 60 asks were met or missed wrongly, two thirds of them skills the CV names, which the CV-line check now partly catches. Most missed demands were jobs placed in an office city or limited to one country, which the last two checks above now settle.

Answers to your flags are the least reliable part, mostly a green flag answered yes from a sentence that only describes the role, so each answer shows the sentence it was read from. A flag moves a score; only a dealbreaker hides a job, and only after the second question agrees. Soft traits ("eager to learn") can show up as asks, and most on-call mentions read as "heavy on-call".

The numbers above are from local Qwen3 30B; the same checks run on Claude's answers.

Claude Sonnet 5.5 graded the same 112 Austin postings as a reference: it grades them in about 5 minutes instead of 30 and loses far fewer claims to the quote check (about 1 a posting against 5, most of the local model's being lines of your own profile quoted as demands). With the checks above, the local model agrees with it on 92% of flag answers, 92% of levels, 98% of hidden jobs and 74% of asks' met or missed; before the second flag question and the level and years rules it was 86%, 83%, 98% and 65%. Most of the remaining gap is the two reading "partly" differently.
