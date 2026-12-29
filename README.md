# landsight

An open-source AI job search tool: search Google Jobs, Indeed, Glassdoor and LinkedIn at once, and grade every posting against your CV and the things you want from a job. It runs on your machine with your own [SerpApi](https://serpapi.com) key, and is built on SerpApi's [Google Jobs](https://serpapi.com/google-jobs-api), [Indeed Jobs](https://serpapi.com/indeed-jobs-api), [Glassdoor Jobs](https://serpapi.com/glassdoor-jobs-api) and [LinkedIn Jobs](https://serpapi.com/linkedin-jobs-api) APIs.

The [introduction on the SerpApi blog](https://serpapi.com/blog/introducing-landsight-open-source-ai-job-search-tool/) shows a search end to end and how accurate the grading is. [Landsight now searches LinkedIn](https://serpapi.com/blog/landsight-linkedin-jobs-api/) shows how it uses the LinkedIn Jobs API and the Jobs Listing API.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/screen-dark.webp">
  <img src="docs/img/screen-light.webp" alt="One search across four job boards, every job graded against your CV. A made-up search for backend engineers in Austin: 190 postings from Google Jobs, Indeed, Glassdoor and LinkedIn, 96 jobs once merged, 43 worth a look. The app shows every match on a score line above cards with skills met, pay against the market and the company's rating, and the best match open beside them: a score of 89, 7 of 8 asks met, each one quoted from the posting and from the CV.">
</picture>

## Quick start

With [uv](https://docs.astral.sh/uv/getting-started/installation/) installed:

```sh
uv tool install git+https://github.com/serpapi/landsight
landsight
```

It opens in your browser. You need a [SerpApi](https://serpapi.com) key (the free plan has 250 searches a month, and a first search in a big city uses about 80) and a model: Ollama on your machine, or a Claude API key. Data is kept in `~/.landsight/`. Your CV only leaves your machine if you choose Claude, or point Ollama at another machine.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/banner-dark.webp">
  <img src="docs/img/banner-light.webp" alt="Your best fits, without drowning in 190 postings across 4 job boards. One search for backend engineers in Austin, in a made-up job market, read from Google Jobs, Indeed, Glassdoor and LinkedIn and graded against one CV. Go or Python on the backend, a green flag: 60 postings say yes, on 'Build and run the Go services behind card and ACH payments.' Fintech or developer tools, a bonus: 19 score higher, on 'Pawsaq is Los Sanctos's stock exchange.' Tobacco or weapons, a dealbreaker: 2 hidden, at Ammu-Notion and Red Apricot, on 'Ammu-Notion sells firearms, ammunition and accessories online in forty states.' No contract work: 2 hidden, on 'This is a 1099 independent contractor position'. At most 3 days in an office: 2 hidden, on 'In the office five days a week; our regional manager believes in face time.' A $170K target: 23 of 77 jobs with pay meet it; Overture Science's test orchestration job, a match at 89, pays $180K to $220K.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/panel-sight-dark.webp">
  <img src="docs/img/panel-sight-light.webp" alt="Every match on one line. Each dot is a job, placed by its score. Drag the line to say what is worth a look; the cards above it fill the page, the rest wait below.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/process-dark.webp">
  <img src="docs/img/process-light.webp" alt="How it gets there Each step on the same made-up Austin search. A real first search in a big city takes about 30 SerpApi searches for the boards and up to 55 for full postings and ratings; a refresh reads the boards again and looks up only the new jobs. Google Jobs, Indeed, Glassdoor and LinkedIn, in every place and region you pick, page by page, with each board&#x27;s count or error shown. Same company, same title once &quot;Sr.&quot; means &quot;senior&quot;, same level and city. Each board&#x27;s pay and rating are kept side by side. Most Indeed and Glassdoor results are a snippet, and LinkedIn&#x27;s have no text. It looks each one up, best matches first. The employer&#x27;s own Greenhouse, Lever or Ashby board, and the company&#x27;s Glassdoor rating. One model call per posting, the best 60 as soon as the search ends: its requirements against your CV, your flags, and what it demands of where and how you work. A claim must quote the posting or your CV word for word, and be about what it claims. Required or a plus comes from the posting&#x27;s own headings, years from the jobs on your CV. A dealbreaker only hides a job if a second, narrower question agrees or your profile settles it, and the job keeps the line that ruled it out. Eight weights you move live. Changing them costs no searches and no grading.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/panel-tune-dark.webp">
  <img src="docs/img/panel-tune-light.webp" alt="You set what counts Eight weights, from skills to how fresh the posting is. Moving one reorders the list without a new search. Make one a must and it says how many jobs that hides.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/panel-quotes-dark.webp">
  <img src="docs/img/panel-quotes-light.webp" alt="Each verdict points at a line in the posting Green lines are covered by your CV, red ones aren&#x27;t. Every quote is checked against the posting and your CV, and a claim that matches neither is dropped.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/panel-pay-dark.webp">
  <img src="docs/img/panel-pay-light.webp" alt="Pay is compared with similar jobs in the same search The big dot is this job&#x27;s midpoint, the dashed line is the median for senior roles. Each figure says whether the employer posted it or Glassdoor estimated it.">
</picture>

## Features

- Search several places at once, or a whole region (Europe, EMEA, DACH, Nordics, ...), on site or remote only. Each board is asked in the country's own language, and skipped where it has no listings.
- Grading starts on its own with the best 60 matches when a search ends; grade more from the matches page, with the time and searches it may take shown before you start.
- A progress page that shows every board in every place as it is read, with pages, counts and time left.
- A refresh marks new jobs and the ones no board lists any more. `landsight refresh --grade` runs it from a daily cron.
- Flags in your own words: green flags, bonuses, red flags, dealbreakers, and things to find out, which turn into questions for the first call.
- A funnel that counts interviews reached and shows which way in (posting, direct note, referral) gets you more of them.
- Full postings are fetched for snippet-only listings, and each employer's own Greenhouse, Lever or Ashby board is checked.
- Glassdoor ratings and the newest reviews from people in your role, on demand.
- A card at a company you've already applied to says so.
- After an upgrade, `landsight recheck` applies new checks to the grades you already have, without the model.

## How you can check the grading

Every verdict quotes its source: the line of the posting it rests on, and the line of your CV that meets it. Code checks each quote word for word and drops a claim that doesn't hold, so what a card says is backed by text you can read. Code, not the model, settles whatever the posting or your profile decides: required or a plus from the posting's own headings and the boards' skill tags, years from the jobs on your CV, jobs limited to countries you can't work in. A job is hidden only after a second, narrower question agrees, and it keeps the line that ruled it out.

A stronger model checked every claim on 112 postings graded by a local Qwen3 30B: after these checks, all 15 jobs it hid were right. Answers to your flags are the least certain part, so each one shows the sentence it was read from. The numbers are in [how it works](docs/how-it-works.md#grading-quality).

## Limits

- Google Jobs has no listings in some countries (Poland, Sweden, Turkey among them); there only Glassdoor and LinkedIn are read.
- Indeed means indeed.com, so US jobs only.
- LinkedIn has no remote filter, so a remote-only search skips it, and its listings carry no text until their posting is looked up (one search each).
- "Not on the employer's board" can be wrong. Aggregators rename jobs.
- landsight never applies, sends or posts anything.

[How it works](docs/how-it-works.md) has what each step costs, how the score is made, and every check.

## Built on the Google Jobs, Indeed Jobs, Glassdoor Jobs and LinkedIn Jobs APIs

| Engine | What landsight uses it for |
|---|---|
| [Google Jobs API](https://serpapi.com/google-jobs-api) | Listings with full descriptions and apply links, and the full posting for a snippet from another board |
| [Indeed Jobs API](https://serpapi.com/indeed-jobs-api) | Listings with pay ranges and Indeed's company rating |
| [Glassdoor Jobs API](https://serpapi.com/glassdoor-jobs-api) | Listings with pay estimates, skill tags and company ratings |
| [LinkedIn Jobs API](https://serpapi.com/linkedin-jobs-api) and [Listing API](https://serpapi.com/linkedin-jobs-listing-api) | Listings, then the full posting, pay and employment type for each one graded |
| [Glassdoor Companies API](https://serpapi.com/glassdoor-companies-api) | Rating and industry for companies the boards didn't rate |
| [Glassdoor Reviews API](https://serpapi.com/glassdoor-reviews-api) | The newest reviews from people in your role, on demand |

SerpApi gets only what you type as the search, and the titles and company names of the jobs it found; nothing from your CV.

## Develop

```sh
uv sync
uv run pytest
uv run landsight serve --port 8812
uv run --with pillow python tools/demo/build.py ~/landsight-demo --grade          # the demo search, no SerpApi key needed
LANDSIGHT_HOME=~/landsight-demo uv run landsight serve --port 8812
uv run --with playwright --with pillow python tools/screenshots.py http://127.0.0.1:8812   # README images, from the demo search
```

The demo is a made-up job market (`tools/demo/cast.py`): altered names from games and films, plus invented companies, read by the real pipeline twice and graded by your model. The README images are `tools/readme/layout.html` laid over real captures of the app. Edit the layout and run the last command without a URL to re-render them from the last captures.

## License

MIT © 2026 SerpApi, LLC. See [LICENSE](LICENSE).
