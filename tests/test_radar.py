import json
from datetime import datetime, timedelta, timezone

import pytest

from monitor import config, main, rules, schedule, sources, telegram, vault

NOW = datetime(2026, 12, 29, 18, 7, tzinfo=timezone.utc)


def it(title, url=None, hours=1, source="Reuters", dom="reuters.com", **kw):
    return rules.make_item(title, url or f"https://{dom}/{abs(hash(title))}", NOW - timedelta(hours=hours), source, dom=dom, **kw)


def one(title, **kw):
    out = rules.merge([], [it(title, **kw)], NOW)
    return out[0] if out else None


@pytest.mark.parametrize("title,tags,level", [
    ("Lockheed Martin wins $4.7 billion contract for PAC-3 missiles", ["LMT", "WAR"], "high"),
    ("Boeing 737 MAX makes emergency landing in Denver", ["BA"], "high"),
    ("Salesforce to acquire data startup for $8 billion", ["CRM"], "high"),
    ("NRC accepts Oklo license application for Idaho plant", ["OKLO", "NUC"], "high"),
    ("Salesforce names new CEO as founder steps back", ["CRM"], "high"),
    ("Boeing raises full-year cash flow guidance", ["BA"], "high"),
    ("Analyst lifts price target on Oklo", ["OKLO"], "medium"),
    ("3 reasons to buy Lockheed Martin stock now", ["LMT"], "low"),
    ("Is It Too Late To Buy Boeing After Contract Win?", ["BA"], "low"),
    ("Boeing opens museum exhibit", ["BA"], "low"),
])
def test_companies(title, tags, level):
    i = one(title)
    assert (i["tags"], i["level"]) == (tags, level)


@pytest.mark.parametrize("title", [
    "Streaming wars heat up as prices rise", "Local bakery wins award", "Price war hits supermarkets", "World War II memorial reopens",
])
def test_noise_is_dropped(title):
    assert one(title) is None


def test_topics_need_a_known_outlet_or_three_sites():
    t = "Missiles hit port city, killing dozens"
    assert one(t, dom="blog.example", source="blog") is None
    assert one(t)["level"] == "medium"
    three = rules.merge([], [it(t, dom=d, source=d) for d in ("a.example", "b.example", "c.example")], NOW)
    assert len(three) == 1 and three[0]["level"] == "high" and len(three[0]["domains"]) == 3


def test_same_story_merges_and_different_quarters_do_not():
    a = it("Boeing wins $2 billion Air Force tanker contract", dom="x.example", source="x")
    b = it("Boeing wins $2 billion tanker contract from Air Force")
    out = rules.merge([], [a, b], NOW)
    assert len(out) == 1 and out[0]["source"] == "Reuters"
    assert len(rules.merge([], [it("Salesforce reports Q2 revenue growth"), it("Salesforce reports Q3 revenue growth")], NOW)) == 2


def test_old_and_future_items():
    assert rules.merge([it("Boeing jet order", hours=24 * 8)], [], NOW) == []
    assert rules.merge([], [it("Boeing jet order", hours=-5)], NOW)[0]["published"] == "2026-12-29T18:07:00Z"


def test_bad_links_are_dropped():
    assert rules.merge([], [it("Boeing jet order", url="javascript:alert(1)")], NOW) == []


def test_sec():
    data = {"filings": {"recent": {
        "form": ["4", "8-K", "8-K", "CORRESP", "10-Q", "8-K"],
        "acceptanceDateTime": ["2026-12-29T17:00:00.000Z"] * 5 + ["2026-12-01T00:00:00.000Z"],
        "items": ["", "2.02,9.01", "5.07", "", "", "1.01"],
        "accessionNumber": ["0001849056-26-000001"] * 6, "primaryDocument": ["a.xml", "b.htm", "", "", "c.htm", "d.htm"]}}}
    got = sources.sec_rows("OKLO", data, NOW - timedelta(days=1))
    assert [i["level"] for i in got] == ["low", "high", "medium", "high"]
    assert got[1]["title"] == "Oklo, documento 8-K: risultati finanziari"
    assert got[1]["url"] == "https://www.sec.gov/Archives/edgar/data/1849056/000184905626000001/b.htm"
    assert got[2]["url"].endswith("/0001849056-26-000001-index.htm")
    kept = rules.merge([], got, NOW)
    assert len(kept) == 4 and all(i["tags"] == ["OKLO"] for i in kept)


def test_nrc_and_empty_feed():
    empty = b'<rss version="2.0"><channel><title>x</title></channel></rss>'
    assert sources.nrc_rows(empty, NOW - timedelta(days=1), NOW) == []
    feed = b"""<rss version="2.0"><channel>
    <item><title>NRC Completes Review of Oklo Topical Report</title><link>/news/1</link><pubDate>Tue, 29 Dec 2026 15:00:00 GMT</pubDate></item>
    <item><title>NRC Sets Public Meeting</title><link>https://www.nrc.gov/news/2</link></item></channel></rss>"""
    a, b = sources.nrc_rows(feed, NOW - timedelta(days=1), NOW)
    assert (a["tags"], a["level"], a["url"]) == (["OKLO", "NUC"], "high", "https://www.nrc.gov/news/1")
    assert (b["tags"], b["level"]) == (["NUC"], "medium")
    with pytest.raises(sources.SourceError):
        sources.rss(b"<html>Access denied")


def test_contracts_only_for_the_winner():
    page = """<p><strong>AIR FORCE</strong></p>
    <p>The Boeing Co., St. Louis, Missouri, has been awarded a $2,805,961,005 contract for F-15 upgrades.</p>
    <p>Lockheed Martin Corp., Fort Worth, Texas, was awarded a $61,000,000 modification.</p>
    <p>Acme Inc., Dayton, Ohio, """ + "x" * 220 + """ parts for Boeing aircraft, $900,000,000.</p>"""
    got = sources.contract_rows(page, "https://www.war.gov/c/1", NOW)
    assert [(i["title"], i["level"]) for i in got] == [
        ("Boeing: contratto del Pentagono da 2,8 miliardi di dollari", "high"),
        ("Lockheed Martin: contratto del Pentagono da 61 milioni di dollari", "medium")]


def test_hours_in_winter_and_summer():
    for utc, ok in [((2026, 12, 29, 7, 7), True), ((2026, 12, 29, 6, 7), False), ((2026, 12, 29, 2, 7), True), ((2026, 12, 29, 3, 7), False),
                    ((2026, 7, 1, 6, 7), True), ((2026, 7, 1, 5, 7), False), ((2026, 7, 1, 1, 7), True), ((2026, 7, 1, 2, 7), False)]:
        assert schedule.in_hours(datetime(*utc, tzinfo=timezone.utc)) is ok


def test_vault():
    box = vault.seal({"a": "è"}, "una password lunga")
    assert "è" not in box and vault.unseal(box, "una password lunga") == {"a": "è"}
    with pytest.raises(vault.WrongPassword):
        vault.unseal(box, "un'altra password")


def test_message_is_safe_and_short():
    items = rules.merge([], [it(f"Boeing <b>wins</b> & signs ${n} billion contract number{n} " + "x" * 200, summary="") for n in range(1, 13)], NOW)
    text = telegram.compose(items, "https://a.github.io/r/")
    assert len(text) < 4096 and "&lt;b&gt;wins" in text and "Altre 4 nell'app." in text


class Fake:
    def __init__(self, monkeypatch):
        self.items, self.fail, self.sent, self.reply, self.since = [], set(), [], "", None
        self.chat = ("77", "")
        def world(since, now):
            self.since = since
            if "world" in self.fail:
                raise sources.SourceError("HTTP 429")
            return [dict(i) for i in self.items], ""
        monkeypatch.setattr(sources, "world", world)
        monkeypatch.setattr(sources, "finnhub", lambda *a: [])
        monkeypatch.setattr(sources, "sec", lambda *a: [])
        monkeypatch.setattr(sources, "nrc", lambda *a: 1 / 0)
        monkeypatch.setattr(sources, "pentagon", lambda *a: ([], ""))
        self.env = {"TELEGRAM_TOKEN": "t", "TELEGRAM_CHAT_ID": "1"}

    def go(self, state, now):
        return json.loads(json.dumps(main.run(self.env, state, now, lambda t, c, m: self.sent.append(m) or self.reply, lambda t: self.chat)))


def test_a_day_of_checks(monkeypatch):
    f = Fake(monkeypatch)
    f.items = [it("Boeing wins $2 billion tanker contract")]
    s = f.go({}, NOW)
    assert len(f.sent) == 1 and "è attivo" in f.sent[0]                      # primo avvio: solo benvenuto
    assert [x["ok"] for x in s["sources"]] == [True, True, True, False, True]  # NRC rotta, le altre no
    s = f.go(s, NOW + timedelta(hours=1))
    assert len(f.sent) == 1                                                   # niente di nuovo, niente messaggi
    f.items = [it("Oklo wins NRC construction permit", hours=0)]
    f.reply = "HTTP 500"
    s = f.go(s, NOW + timedelta(hours=2))
    assert s["telegram"] == "HTTP 500" and not [i for i in s["items"] if "OKLO" in i["tags"]][0]["notified"]
    f.reply = ""
    s = f.go(s, NOW + timedelta(hours=3))                                     # invio fallito: riprova
    assert len(f.sent) == 3 and "Oklo" in f.sent[-1]
    s = f.go(s, NOW + timedelta(hours=4))
    assert len(f.sent) == 3


def test_morning_check_covers_the_night_and_outages(monkeypatch):
    f = Fake(monkeypatch)
    s = f.go({}, NOW)
    f.go(s, NOW + timedelta(hours=5))
    assert f.since <= NOW
    f.fail = {"world"}
    a = f.go(s, NOW + timedelta(hours=1))
    b = f.go(a, NOW + timedelta(hours=9))
    f.fail = set()
    f.go(b, NOW + timedelta(hours=10))
    assert f.since <= NOW


def test_main_end_to_end(monkeypatch, tmp_path, capsys):
    f = Fake(monkeypatch)
    f.items = [rules.make_item("Boeing wins $2 billion tanker contract", "https://reuters.com/1", datetime.now(timezone.utc), "Reuters")]
    monkeypatch.setattr(telegram, "send", lambda *a: "")
    path = tmp_path / "out" / "news.json"
    monkeypatch.setenv("APP_PASSWORD", "corta")
    assert main.main(["x", str(path)]) == 1 and not path.exists()
    monkeypatch.setenv("APP_PASSWORD", "una password lunga")
    assert main.main(["x", str(path)]) == 0
    assert "Boeing" not in path.read_text() and "Boeing" not in capsys.readouterr().out
    key = vault.link_key("una password lunga")
    assert vault.unseal(path.read_text(), key)["items"] and "password" not in key
    # archivio della versione precedente, cifrato con la password: non si perde
    old = vault.unseal(path.read_text(), key)
    path.write_text(vault.seal({**old, "chat": "77"}, "una password lunga"))
    assert main.main(["x", str(path)]) == 0
    assert vault.unseal(path.read_text(), key)["chat"] == "77"


def test_link_opens_the_app_without_the_password(monkeypatch, tmp_path, capsys):
    f, sent = Fake(monkeypatch), []
    monkeypatch.setattr(telegram, "send", lambda t, c, m: sent.append(m) or "")
    monkeypatch.setattr(main.run, "__defaults__", (telegram.send, telegram.find_chat))
    for k, v in {**f.env, "APP_PASSWORD": "una password lunga", "APP_URL": "https://a.github.io/r/"}.items():
        monkeypatch.setenv(k, v)
    assert main.main(["x", str(tmp_path / "news.json")]) == 0
    key = vault.link_key("una password lunga")
    assert f'href="https://a.github.io/r/#k={key}"' in sent[0] and "una password lunga" not in sent[0]
    assert key not in capsys.readouterr().out


GOOGLE = b"""<rss version="2.0"><channel><item><title>Boeing wins big order - Reuters</title><link>https://news.google.com/rss/articles/x</link>
<pubDate>Tue, 29 Dec 2026 17:00:00 GMT</pubDate><source url="https://www.reuters.com">Reuters</source></item></channel></rss>"""


@pytest.fixture
def web(monkeypatch):
    calls, answers = [], {}
    def get(url, headers=None, **kw):
        calls.append((url, headers))
        for part, a in answers.items():
            if part in url:
                if isinstance(a, Exception):
                    raise a
                return a
        raise AssertionError(url)
    monkeypatch.setattr(sources, "get", get)
    monkeypatch.setattr(sources.time, "sleep", lambda s: None)
    return calls, answers


def test_finnhub(web):
    calls, answers = web
    row = {"datetime": int(NOW.timestamp()) - 60, "headline": "Boeing &amp; Air India", "url": "https://finnhub.io/api/news?id=1", "source": "Yahoo", "summary": ""}
    answers["finnhub"] = json.dumps([row, {**row, "datetime": 0}]).encode()
    got = sources.finnhub("SEGRETO", NOW - timedelta(hours=2), NOW)
    assert len(got) == 5 and got[0]["title"] == "Boeing & Air India" and got[0]["domains"] == ["finance.yahoo.com"]
    assert not any("SEGRETO" in u for u, _ in calls)
    with pytest.raises(sources.SourceError):
        sources.finnhub("", NOW, NOW)


def test_world_uses_gdelt_then_google(web):
    calls, answers = web
    answers["gdelt"] = json.dumps({"articles": [{"url": "https://apnews.com/1", "title": "Boeing , FAA agree", "seendate": "20261229T170000Z", "domain": "apnews.com"}]}).encode()
    got, note = sources.world(NOW - timedelta(hours=3), NOW)
    assert len(got) == 7 and got[0]["title"] == "Boeing, FAA agree" and note == ""
    answers["gdelt"], answers["news.google"] = sources.SourceError("HTTP 429"), GOOGLE
    calls.clear()
    got, note = sources.world(NOW - timedelta(hours=3), NOW)
    assert len(got) == 7 and got[0]["title"] == "Boeing wins big order" and got[0]["domains"] == ["reuters.com"]
    assert "429" in note and sum("gdelt" in u for u, _ in calls) == 2
    answers["news.google"] = sources.SourceError("HTTP 503")
    with pytest.raises(sources.SourceError):
        sources.world(NOW - timedelta(hours=3), NOW)


def test_pentagon(web):
    _, answers = web
    answers["RSS.ashx"] = b"""<rss><channel><item><title>Contracts For Dec. 29, 2026</title><link>https://www.war.gov/News/Contracts/Contract/Article/1/</link>
    <pubDate>Tue, 29 Dec 2026 17:00:00 GMT</pubDate><description>Riassunto</description></item></channel></rss>"""
    answers["Article/1"] = b"<p>The Boeing Co., St. Louis, was awarded a $700,000,000 contract.</p>"
    got, note = sources.pentagon(NOW - timedelta(hours=3), NOW)
    assert len(got) == 1 and got[0]["level"] == "high" and note == ""
    answers["RSS.ashx"], answers["news.google"] = sources.SourceError("HTTP 403"), GOOGLE
    got, note = sources.pentagon(NOW - timedelta(hours=3), NOW)
    assert len(got) == 1 and "403" in note


def test_chat_is_found_and_welcome_retried(monkeypatch):
    f = Fake(monkeypatch)
    del f.env["TELEGRAM_CHAT_ID"]
    f.items, f.chat = [it("Boeing wins $2 billion tanker contract")], ("", "scrivi un messaggio al tuo bot")
    s = f.go({}, NOW)
    assert not f.sent and "scrivi" in s["telegram"] and not s["welcomed"]
    f.chat = ("77", "")
    s = f.go(s, NOW + timedelta(hours=1))
    assert len(f.sent) == 1 and "è attivo" in f.sent[0] and s["chat"] == "77" and s["telegram"] == ""
    f.chat = ("", "non va richiamata")
    s = f.go(s, NOW + timedelta(hours=2))
    assert len(f.sent) == 1 and s["chat"] == "77" and s["telegram"] == ""


@pytest.mark.parametrize("senders,want", [([], ""), ([5], "5"), ([5, 5], "5"), ([5, 6], "")])
def test_find_chat(monkeypatch, senders, want):
    import io
    body = json.dumps({"ok": True, "result": [{"message": {"chat": {"id": n, "type": "private"}}} for n in senders]
                       + [{"my_chat_member": {}}, {"message": {"chat": {"id": -9, "type": "group"}}}]}).encode()
    monkeypatch.setattr(telegram.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(body))
    chat, problem = telegram.find_chat("t")
    assert chat == want and bool(problem) == (want == "")


def test_nrc_falls_back_to_google(web):
    _, answers = web
    answers["nrc.gov"], answers["news.google"] = sources.SourceError("HTTP 403"), GOOGLE
    got, note = sources.nrc(NOW - timedelta(hours=3), NOW)
    assert len(got) == 1 and "403" in note and not got[0]["official"]
    answers["nrc.gov"] = b"<rss><channel></channel></rss>"
    assert sources.nrc(NOW - timedelta(hours=3), NOW) == ([], "")


def test_only_the_first_start_of_each_hour_works():
    at = lambda h, m: datetime(2026, 12, 30, h, m, tzinfo=timezone.utc)
    assert schedule.due(at(9, 7), "2026-12-30T08:52:10Z")
    assert not schedule.due(at(9, 22), "2026-12-30T09:11:00Z")
    assert schedule.due(at(9, 22), "") and schedule.due(at(9, 22), "{errore}")
    assert not schedule.due(at(4, 7), "")       # 5:07 di mattina in Italia
