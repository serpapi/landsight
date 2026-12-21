from landsight.places import expand
from landsight.sources import Skipped, glassdoor, google_jobs, linkedin, search_all


class Board:
    def __init__(self, pages):
        self.pages, self.asked = pages, 0

    def search(self, max_age=None, **params):
        self.asked += 1
        more = self.asked < self.pages
        job = {"job_id": str(self.asked), "title": "Backend Engineer", "company_name": "Acme"}
        return {"jobs_results": [job], "serpapi_pagination": {"next_page_token": "t"} if more else {}}

    board_age, calls, cached = 0, 0, 0


AUSTIN = expand(["Austin, Texas, United States"])[0]


def test_reads_every_page_the_board_has():
    for fetch in (google_jobs, glassdoor):
        board = Board(pages=9)
        assert len(fetch(board, "backend", AUSTIN)) == 9


def test_a_page_cap_stops_early():
    board = Board(pages=9)
    assert len(google_jobs(board, "backend", AUSTIN, pages=2)) == 2 and board.asked == 2


def test_a_group_asks_each_board_only_where_it_has_listings():
    board = Board(pages=1)
    listings, status = search_all(board, "backend", expand(["DACH", "Poland"]))
    by = {s["source"]: s for s in status}
    assert by["Google Jobs"]["count"] == 3 and "Poland" in by["Google Jobs"]["note"]
    assert by["Glassdoor"]["count"] == 4 and by["Indeed"]["ok"] is None


def test_google_jobs_asks_in_the_country_language():
    seen = []
    class Spy(Board):
        def search(self, max_age=None, **params):
            seen.append(params)
            return {"jobs_results": []}
    google_jobs(Spy(1), "backend", expand(["Germany"])[0], remote=True)
    assert seen[0]["hl"] == "de" and seen[0]["gl"] == "de" and seen[0]["ltype"] == "1"


def test_linkedin_pages_by_offset_and_skips_repeats_and_remote_searches():
    asked = []
    class LinkedIn(Board):
        def search(self, max_age=None, **params):
            asked.append(params.get("start", 0))
            jobs = [{"job_id": str(params.get("start", 0) + i), "title": "Backend Engineer", "company_name": "Acme"} for i in range(3)]
            return {"jobs_results": jobs + [{"job_id": "0", "title": "Backend Engineer", "company_name": "Acme"}], "serpapi_pagination": {"next": "u"}}
    assert len(linkedin(LinkedIn(9), "backend", AUSTIN, pages=3)) == 9 and asked == [0, 60, 70]
    try:
        linkedin(LinkedIn(9), "backend", AUSTIN, remote=True)
        assert False
    except Skipped:
        pass
