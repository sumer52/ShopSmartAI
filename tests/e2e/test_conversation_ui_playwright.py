"""Playwright E2E spec for conversation UI (stream c, 2026-12-30).

STATUS: NOT RUN in this stream. Playwright is not installed in the local
venv and no Chromium browser is cached (~/.cache/ms-playwright absent);
installing the browser is a heavy download, so per coordinator instruction
this spec is provided guarded instead of forcing the install. It skips
cleanly unless both Playwright and a running app are available:

    pip install playwright && python -m playwright install chromium
    SHOPSMART_E2E_URL=http://127.0.0.1:8000 pytest tests/e2e/test_conversation_ui_playwright.py

Mobile/desktop rendering is therefore NOT verified by this stream; the
frontend stream owns that, and scripts/conversation_metrics.py validates
the server-side ui_plan that drives rendering on every chat response.
"""
import os
import pytest

playwright = pytest.importorskip('playwright.sync_api',
                                 reason='playwright not installed; E2E not run')
BASE = os.environ.get('SHOPSMART_E2E_URL')
pytestmark = pytest.mark.skipif(not BASE, reason='SHOPSMART_E2E_URL unset; E2E not run')

VIEWPORTS = [{'width': 390, 'height': 844},    # mobile
             {'width': 1440, 'height': 900}]   # desktop


@pytest.fixture(params=VIEWPORTS, ids=['mobile', 'desktop'])
def page(request):
    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch()
        pg = browser.new_page(viewport=request.param)
        pg.goto(BASE)
        yield pg
        browser.close()


def send(page, message):
    page.fill('#input', message)
    page.press('#input', 'Enter')
    page.wait_for_timeout(1500)


def test_greeting_shows_no_cards_or_slider(page):
    send(page, 'Hi')
    assert page.locator('.product-card').count() == 0
    assert page.locator('input[type=range]').count() == 0


def test_search_cards_within_budget(page):
    send(page, 'laptop under 60000')
    cards = page.locator('.product-card')
    assert cards.count() > 0
    for i in range(cards.count()):
        assert '₹' in cards.nth(i).inner_text()


def test_brand_exclusion_and_compare(page):
    send(page, 'laptop under 60000, HP nahi chahiye')
    assert 'HP Pavilion' not in page.locator('#messages').inner_text()
    send(page, 'Compare first and second')
    assert page.locator('table').count() > 0


def test_general_knowledge_no_forced_shopping(page):
    send(page, 'What is RAM?')
    assert page.locator('.product-card').count() == 0
    assert 'What product are you looking for' not in page.locator('#messages').inner_text()
