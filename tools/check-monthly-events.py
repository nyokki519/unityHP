"""Exercise calendar states in Chromium with the public endpoint intercepted."""

from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
FEED_URL = "https://unity-analytics.vercel.app/api/public/events"
REGISTRATION_URL = "https://nyokki519.github.io/Unity_S/"
LINE_URL = "https://lin.ee/vRZi9Rf"
CORS_HEADERS = {"Access-Control-Allow-Origin": "*"}


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def feed_events(month):
    return [
        {
            "id": "one",
            "title": "カフェ会 <script>private</script>",
            "startsAt": f"{month}-05T01:00:00Z",
            "endsAt": f"{month}-05T02:30:00Z",
            "category": "カフェ会",
            "location": "品川",
            "url": "https://tunagate.com/event/123",
        },
        {
            "id": "two",
            "title": "交流会",
            "startsAt": f"{month}-20T05:00:00Z",
            "category": "交流会",
            "url": None,
        },
    ]


def notify_visible(page, when):
    page.clock.set_system_time(when)
    page.evaluate('document.dispatchEvent(new Event("visibilitychange"))')


def check_calendar(page, url, state, response):
    cards = page.locator(".monthly-event")
    notice = page.locator("#event-feed-status")
    retry = page.locator("#event-feed-retry")
    actions = page.locator("#event-feed-actions")
    first_link = cards.first.get_by_role("link")
    page.clock.install(time=datetime(2026, 10, 15, tzinfo=timezone.utc))

    for width in (1440, 768, 390, 375):
        page.set_viewport_size({"width": width, "height": 844})
        page.goto(url)
        expect(cards).to_have_count(2)
        page.wait_for_function('!document.documentElement.classList.contains("intro-pending")')
        expect(cards.locator(".event-category span:last-child")).to_have_text(["日程終了", "開催案内"])

        shortcut = page.get_by_role("link", name="今月の予定を見る", exact=True)
        shortcut.press("Enter")
        assert page.evaluate("location.hash") == "#monthly-events"
        expect(page.locator("#monthly-events")).to_be_focused()
        assert page.locator("#monthly-events").evaluate("""section =>
            section.getBoundingClientRect().top >= document.querySelector(".site-header").getBoundingClientRect().bottom
        """)
        expect(page.locator("#first-time .guide-calendar-link")).to_have_attribute("href", "#monthly-events")

        intro_links = page.locator("#event-list .text-link")
        expect(intro_links).to_have_count(3)
        for link in intro_links.all():
            expect(link).to_have_attribute("href", "#monthly-events")
            assert link.inner_text().startswith("今月のイベント一覧")
            link.locator("span").click()
            assert page.evaluate("location.hash") == "#monthly-events"

        expect(cards.first).to_contain_text("10:00〜11:30")
        expect(cards.first).to_contain_text("品川")
        expect(cards.locator("a")).to_have_count(2)
        expect(first_link).to_have_attribute("href", "https://tunagate.com/event/123")
        expect(first_link).to_have_accessible_name("詳細・参加申込：カフェ会 <script>private</script>")
        expect(cards.last.get_by_role("link", name="参加申込フォームへ：交流会", exact=True)).to_have_attribute(
            "href", REGISTRATION_URL + "?event_id=two"
        )
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        expect(cards.locator("script")).to_have_count(0)

    state["month"] = "2026-11"
    notify_visible(page, datetime(2026, 10, 31, 15, tzinfo=timezone.utc))
    expect(page.locator("#monthly-label")).to_contain_text("2026年11月")
    expect(cards.first.locator("time")).to_have_attribute("datetime", "2026-11-05T01:00:00.000Z")

    state["failure"] = True
    notify_visible(page, datetime(2026, 10, 31, 15, 10, tzinfo=timezone.utc))
    expect(notice).to_have_attribute("data-state", "error")
    expect(notice).to_contain_text("前回取得")
    expect(cards).to_have_count(2)
    expect(retry).to_be_visible()
    assert notice.evaluate("""notice =>
        notice.getBoundingClientRect().bottom <= document.querySelector(".monthly-event").getBoundingClientRect().top
    """), "Stale notice must be readable before the retained schedule"
    expect(actions.get_by_role("link")).to_have_attribute("href", LINE_URL)

    state["failure"] = False
    retry.click()
    expect(notice).to_have_attribute("data-state", "ready")
    expect(retry).to_be_hidden()
    expect(notice).to_be_focused()

    def respond_while_using_calendar(route):
        first_link.focus()
        page.evaluate("window.scrollTo(0, 0)")
        response(route)

    page.route(FEED_URL, respond_while_using_calendar)
    with page.expect_response(FEED_URL):
        notify_visible(page, datetime(2026, 10, 31, 15, 20, tzinfo=timezone.utc))
    expect(retry).not_to_have_attribute("aria-disabled", "true")
    expect(first_link).to_be_focused()
    assert page.evaluate("window.scrollY") <= 1, "Automatic refresh scrolled back to the focused link"
    page.unroute(FEED_URL, respond_while_using_calendar)

    def respond_with_fewer_events(route):
        route.fulfill(
            json={"version": 1, "month": state["month"], "events": feed_events(state["month"])[1:]},
            headers=CORS_HEADERS,
        )

    second_link = page.locator('[data-event-id="two"]')
    second_link.focus()
    second_link.evaluate('link => link.scrollIntoView({ block: "start" })')
    page.route(FEED_URL, respond_with_fewer_events)
    notify_visible(page, datetime(2026, 10, 31, 15, 25, tzinfo=timezone.utc))
    expect(cards).to_have_count(1)
    expect(second_link).to_be_focused()
    assert second_link.evaluate("""link => {
        const bounds = link.getBoundingClientRect();
        const header = document.querySelector(".site-header").getBoundingClientRect();
        return bounds.top >= header.bottom && bounds.bottom <= innerHeight;
    }"""), "A visible focused event moved behind the header during refresh"
    page.unroute(FEED_URL, respond_with_fewer_events)

    state["failure"] = True
    notify_visible(page, datetime(2026, 10, 31, 15, 35, tzinfo=timezone.utc))
    expect(notice).to_have_attribute("data-state", "error")
    expect(second_link).to_be_focused()

    state["month"] = "2026-12"
    notify_visible(page, datetime(2026, 11, 30, 15, tzinfo=timezone.utc))
    expect(retry).to_be_visible()
    expect(cards).to_have_count(0)
    page.reload()
    expect(retry).to_be_visible()
    expect(cards).to_have_count(0)
    state["failure"] = False
    retry.click()
    expect(cards).to_have_count(2)
    expect(retry).to_be_hidden()
    expect(page.locator("#event-list .event-card")).to_have_count(3)

    def empty_feed(route):
        route.fulfill(json={"version": 1, "month": state["month"], "events": []}, headers=CORS_HEADERS)

    page.route(FEED_URL, empty_feed)
    page.reload()
    expect(notice).to_have_attribute("data-state", "empty")
    expect(cards).to_have_count(0)
    expect(actions.get_by_role("link")).to_be_visible()
    expect(retry).to_be_hidden()


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=ROOT))
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    state = {"month": "2026-10", "failure": False}

    def response(route):
        if state["failure"]:
            route.fulfill(status=503, json={"error": "unavailable"}, headers=CORS_HEADERS)
        else:
            month = state["month"]
            route.fulfill(
                json={"version": 1, "month": month, "events": feed_events(month)},
                headers=CORS_HEADERS,
            )

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            page = browser.new_page(reduced_motion="reduce")
            page.route(FEED_URL, response)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            check_calendar(page, url, state, response)
            assert not errors, errors

            offline_script = browser.new_page(reduced_motion="reduce")
            offline_script.route("**/event-feed.js", lambda route: route.abort())
            offline_script.goto(url + "#monthly-events")
            fallback = offline_script.locator("#event-feed-status").get_by_role("link", name="公式LINE")
            expect(fallback).to_be_visible()
            expect(fallback).to_have_attribute("href", LINE_URL)
            expect(offline_script.get_by_role("button", name="再読み込み")).to_be_hidden()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()

    print("PASS monthly browser: four widths, keyboard anchors, JST, links, safe rendering, "
          "rollover, stale data, focus, scroll, empty feed and recovery")


if __name__ == "__main__":
    main()
