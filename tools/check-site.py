#!/usr/bin/env python3
"""Browser checks for profiles, links, navigation, photos and responsive layout.
Requires Python Playwright and Chromium; no dependencies are needed to serve the site.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json
import os
import shutil
from tempfile import TemporaryDirectory
import playwright
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
artifacts = Path('/workspace/scratch/unity-preview')
artifacts.mkdir(parents=True, exist_ok=True)
# Use the installed system FFmpeg for browser recordings, in an isolated cache.
# No browser downloads or writes to the user's home directory are required.
video_tools = TemporaryDirectory(prefix='unity-video-tools-')
os.environ['PLAYWRIGHT_BROWSERS_PATH'] = video_tools.name
metadata = json.loads((Path(playwright.__file__).parent / 'driver/package/browsers.json').read_text())
revision = next(item['revision'] for item in metadata['browsers'] if item['name'] == 'ffmpeg')
encoder = Path(video_tools.name) / f'ffmpeg-{revision}' / 'ffmpeg-linux'
encoder.parent.mkdir(parents=True)
encoder.symlink_to(shutil.which('ffmpeg') or '/usr/bin/ffmpeg')
class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass
server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=str(root)))
Thread(target=server.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{server.server_port}/'
try:
 with sync_playwright() as p:
  browser = p.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
  context = browser.new_context(reduced_motion='reduce')
  page = context.new_page()
  errors = []
  page.on('pageerror', lambda e: errors.append(str(e)))
  # The live Analytics API is not deployed/verified; test the real fallback UI.
  page.route('https://unity-analytics.vercel.app/api/public/events', lambda r: r.fulfill(status=503, json={'error': 'unavailable'}, headers={'Access-Control-Allow-Origin': '*'}))
  page.add_init_script('window.__cls=0; new PerformanceObserver(l=>l.getEntries().forEach(e=>{if(!e.hadRecentInput) window.__cls+=e.value})).observe({type:"layout-shift",buffered:true})')
  for width in (1440, 1280, 1024, 768, 430, 414, 393, 390, 375):
   page.set_viewport_size({'width': width, 'height': 950})
   page.goto(url, wait_until='networkidle')
   page.wait_for_function('!document.documentElement.classList.contains("intro-pending")', timeout=7500)
   assert page.locator('.intro-screen').count() == 0, 'Reduced-motion static opening finishes'
   assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), f'overflow at {width}'
   assert page.locator('#representative-name').inner_text() == 'やぶ（矢吹）'
   assert page.locator('#representative-role').inner_text() == 'Unity代表'
   assert '年間300店舗以上' in page.locator('#representative-message').inner_text()
   visual = page.locator('.representative-visual').bounding_box()
   copy = page.locator('.representative-copy').bounding_box()
   if width <= 600:
    assert copy['y'] >= visual['y'] + visual['height'] - 1, 'Mobile profile must stack photo and text'
   else:
    assert copy['x'] >= visual['x'] + visual['width'] - 1, 'Desktop profile must place photo beside text'
   assert page.locator('.host').count() == 4
   assert page.locator('.host-role').count() == 4
   assert page.locator('.host-name').all_text_contents() == ['さやか', 'にょっき', 'みちか', 'いけちゃん']
   assert page.locator('.host-photo.placeholder').count() == 0
   assert page.locator('.host-photo img[src*="hobby-"]').count() == 2
   assert page.locator('.host-photo-note').count() == 0
   assert '初めてでも、' in page.locator('#first-title').inner_text()
   assert '仮' not in page.locator('body').inner_text()
   assert '趣味のイメージ' not in page.locator('body').inner_text()
   for portrait in page.locator('.host-photo, .representative-photo').all():
    assert portrait.evaluate('(e)=>getComputedStyle(e).borderRadius') == '50%'
    box = portrait.bounding_box()
    assert abs(box['width'] - box['height']) < 1
   for host in page.locator('.host').all():
    summary = host.locator('summary')
    assert summary.bounding_box()['height'] >= 44
    summary.click()
    assert host.locator('details').get_attribute('open') is not None
    assert host.locator('.host-hobby').is_visible()
    summary.click()
   if width <= 900:
    page.evaluate('window.scrollTo(0,0)')
    page.locator('.menu-toggle').click()
    assert page.locator('#navigation').is_visible()
    page.keyboard.press('Escape')
    assert page.locator('#navigation').is_hidden()
    page.locator('.menu-toggle').click()
    page.locator('#navigation a[href="#organizer"]').click()
    assert page.evaluate('location.hash') == '#organizer'
    assert page.locator('#navigation').is_hidden()
   page.locator('.faq-list summary').first.click()
   assert page.locator('.faq-list details').first.get_attribute('open') is not None
   links = {'line': 'https://lin.ee/vRZi9Rf', 'registration': 'https://nyokki519.github.io/Unity_S/'}
   for key, value in links.items():
    for link in page.locator(f'[data-link="{key}"]').all():
     assert link.get_attribute('href') == value
   assert page.locator('[data-link="instagram"]').first.get_attribute('href').startswith('https://www.instagram.com/unity_up9')
   for href in page.locator('a[href^="#"]').evaluate_all('(es)=>es.map(e=>e.getAttribute("href"))'):
    assert page.locator(href).count() == 1, href
   assert page.locator('.event-card').count() == 3
   for card in page.locator('.event-card').all():
    image = card.locator('.event-photo')
    if image.count() == 0:
     assert 'event-card-text' in card.get_attribute('class')
     description = card.locator('p').bounding_box()
     action = card.locator('a').bounding_box()
     assert action['y'] >= description['y'] + description['height']
     continue
    photo = image.bounding_box()
    assert photo is not None
    heading = card.locator('h3').bounding_box()
    if width <= 600:
     assert photo['y'] + photo['height'] <= heading['y']
     assert abs(photo['width'] - card.bounding_box()['width']) < 1
     assert abs(heading['width'] - photo['width']) < 1
    else:
     assert photo['x'] + photo['width'] <= heading['x']
   assert page.locator('.event-card time').count() == 0
   assert all('参加申込フォームへ' in label for label in page.locator('[data-link="registration"]').all_text_contents())
   assert '最新の募集を見る' not in page.locator('body').inner_text()
   assert page.locator('.gallery-item').count() == 3
   assert page.locator('img[src*="latte-workshop"]').count() == 1
   assert page.locator('img[src*="latte-art"]').count() == 1
   assert page.locator('img[src*="community-gathering"]').count() == 1
   assert page.locator('img[src*="futsal"]').count() == 1
   activity_photos = page.locator('main .photo-frame img').evaluate_all('(es)=>es.filter(e=>!e.closest(".host,.message-grid")).map(e=>e.getAttribute("src"))')
   assert len(activity_photos) == len(set(activity_photos)), 'Activity photos must not repeat across sections'
   trigger = page.locator('.gallery-open').first
   trigger.click()
   assert page.locator('.gallery-dialog').is_visible()
   assert page.locator('.lightbox-caption').inner_text() == '遊びの合間に、話が弾む。'
   if width <= 600:
    enlarged = page.locator('.lightbox-image')
    enlarged.evaluate('(image) => image.decode()')
    painted_width = enlarged.evaluate("""image => {
     const { width, height } = image.getBoundingClientRect();
     return Math.min(width, height * image.naturalWidth / image.naturalHeight);
    }""")
    assert painted_width >= trigger.locator('img').bounding_box()['width']
   page.keyboard.press('ArrowRight')
   assert page.locator('.lightbox-caption').inner_text() == '初めましても、一緒に楽しむうちに。'
   page.keyboard.press('ArrowLeft')
   page.locator('[aria-label="前の写真"]').click()
   assert page.locator('.lightbox-caption').inner_text() == 'ボールを追いかけて、距離が縮まる。'
   page.keyboard.press('Escape')
   assert page.locator('.gallery-dialog').is_hidden()
   assert trigger.evaluate('(e)=>document.activeElement===e')
   page.wait_for_function('!document.body.classList.contains("lightbox-open")')
   assert page.locator('img[fetchpriority="high"]').count() == 1
   assert page.locator('img[loading="lazy"]').count() >= 10
   page.evaluate('Promise.all(Array.from(document.images).map(async i=>{i.loading="eager";await i.decode()}))')
   # Chromium may discard decoded off-screen images. Visit each section before
   # the full-page capture so the artifact also shows all lazy-loaded photos.
   for section in page.locator('main>section').all():
    section.scroll_into_view_if_needed()
   assert page.locator('img').evaluate_all('(es)=>es.every(i=>i.naturalWidth>0)')
   page.evaluate('window.scrollTo(0,0)')
   page.wait_for_timeout(150)
   page.screenshot(path=str(artifacts / f'layout-{width}.png'), full_page=True)
   if width in (1440,390):
    page.screenshot(path=str(artifacts / f'top-{width}.png'))
    page.locator('#organizer').screenshot(path=str(artifacts / f'people-{width}.png'), style='.site-header, .skip-link {visibility:hidden!important}')
   assert page.evaluate('window.__cls') < 0.1, 'Opening must not cause visible layout shifts'
   print(f'PASS {width}px: profiles, photos, links, menu, FAQ, no overflow; CLS {page.evaluate("window.__cls"):.4f}', flush=True)
  zoom = context.new_page()
  zoom.route('**/api/public/events', lambda r: r.fulfill(status=503, json={}))
  for width in (320, 390, 601, 768, 1024, 1440):
   zoom.set_viewport_size({'width': width, 'height': 844})
   zoom.goto(url)
   zoom.locator('.hero :is(h1, span, p, a, .hero-masthead)').evaluate_all("""nodes => {
     const sizes = nodes.map(node => parseFloat(getComputedStyle(node).fontSize));
     nodes.forEach((node, index) => node.style.fontSize = sizes[index] * 2 + 'px');
   }""")
   zoom.locator('#community-title').evaluate("""title => {
    title.style.fontSize = parseFloat(getComputedStyle(title).fontSize) * 2 + 'px';
   }""")
   assert zoom.evaluate("""() => {
     const rect = selector => document.querySelector(selector).getBoundingClientRect();
     const communityTitle = rect('#community-title');
     const communityPhoto = rect('.community-visual');
     return rect('#hero-title').top >= rect('.site-header').bottom &&
       rect('.hero-copy').bottom <= rect('.hero-scroll').top &&
       rect('.hero-scroll').bottom <= rect('.hero').bottom &&
       communityTitle.top >= communityPhoto.top &&
       communityTitle.bottom <= communityPhoto.bottom &&
       document.documentElement.scrollWidth <= innerWidth;
   }""")
  for width, height in ((320, 568), (375, 667), (568, 320), (844, 390)):
   zoom.set_viewport_size({'width': width, 'height': height})
   zoom.goto(url)
   for action in zoom.locator('.hero-actions a').all():
    box = action.bounding_box()
    assert box['y'] + box['height'] <= height, f'Hero action outside the first {width}×{height} view'
  zoom.set_viewport_size({'width': 844, 'height': 280})
  zoom.goto(url)
  for selector in ('#hero-title', '.hero-actions .button'):
   box = zoom.locator(selector).bounding_box()
   assert box['y'] + box['height'] <= 280
  zoom.set_viewport_size({'width': 844, 'height': 390})
  compact_toggle = zoom.locator('.menu-toggle')
  compact_toggle.click()
  nav_link = zoom.get_by_role('link', name='イベント', exact=True)
  nav_link.focus()
  zoom.set_viewport_size({'width': 901, 'height': 390})
  zoom.wait_for_function('document.activeElement.getAttribute("href") === "#events"')
  zoom.set_viewport_size({'width': 900, 'height': 390})
  zoom.wait_for_function('document.activeElement.matches(".menu-toggle")', timeout=3000)
  zoom.set_viewport_size({'width': 901, 'height': 390})
  zoom.wait_for_function('document.activeElement.matches("#navigation a")', timeout=3000)
  zoom.set_viewport_size({'width': 844, 'height': 390})
  compact_toggle.click()
  social_link = zoom.locator('#navigation [data-link="instagram"]')
  social_link.evaluate('(link) => link.addEventListener("click", event => event.preventDefault(), { once: true })')
  social_link.press('Enter')
  assert compact_toggle.get_attribute('aria-expanded') == 'false'
  assert compact_toggle.evaluate('(button) => button === document.activeElement')
  zoom.close()
  high_contrast = browser.new_page(viewport={'width': 390, 'height': 844}, forced_colors='active')
  high_contrast.route('**/api/public/events', lambda r: r.fulfill(status=503, json={}))
  high_contrast.goto(url)
  assert high_contrast.locator('.menu-toggle span').first.evaluate("""line => {
   const style = getComputedStyle(line);
   return style.borderTopWidth === '1px' &&
     style.borderTopColor !== getComputedStyle(line.closest('.site-header')).backgroundColor;
  }"""), 'The menu icon must remain visible in forced colors'
  high_contrast.close()
  assert not errors, errors
  # Check the real timed transition separately from reduced-motion layout checks.
  for width in (1440, 390):
   opening_context = browser.new_context(viewport={'width': width, 'height': 950}, reduced_motion='no-preference', record_video_dir=str(artifacts / 'recordings'), record_video_size={'width': width, 'height': 950})
   opening = opening_context.new_page()
   # Record transient states: a screenshot can finish after a short transition.
   opening.add_init_script('window.__introStates=[];new MutationObserver(ms=>{for(const m of ms){if(m.target===document.documentElement)window.__introStates.push(document.documentElement.className)}}).observe(document,{subtree:true,attributes:true,attributeFilter:["class"]})')
   opening.on('pageerror', lambda e: errors.append(str(e)))
   opening.route('https://unity-analytics.vercel.app/api/public/events', lambda r: r.fulfill(status=503, json={'error': 'unavailable'}, headers={'Access-Control-Allow-Origin': '*'}))
   opening.goto(url, wait_until='domcontentloaded')
   opening.wait_for_function('window.__introStates.some(s=>s.includes("intro-pending"))')
   screen = opening.locator('.intro-screen.is-ready')
   screen.wait_for()
   rect = screen.bounding_box()
   assert rect['width'] == width and rect['height'] == 950
   assert opening.locator('main').evaluate('(e)=>e.inert')
   opening.wait_for_selector('.intro-screen.is-leaving')
   opening.wait_for_function('!document.documentElement.classList.contains("intro-pending")')
   opening.locator('.hero-actions a[href="#events"]').click()
   assert opening.evaluate('location.hash') == '#events'
   opening.wait_for_function('!document.documentElement.classList.contains("intro-pending")')
   assert opening.locator('.intro-screen').count() == 0
   assert opening.evaluate('document.documentElement.scrollWidth<=innerWidth')
   video = opening.video
   opening_context.close()
   video.save_as(str(artifacts / f'opening-{width}.webm'))
   assert page.evaluate('window.__cls') < 0.1, 'Opening must not cause visible layout shifts'
   print(f'PASS {width}px: full-screen logo, crossfade, no anchor replay; video saved', flush=True)
  normal = browser.new_context(reduced_motion='no-preference')
  guard = normal.new_page()
  guard.route('https://unity-analytics.vercel.app/api/public/events', lambda r: r.fulfill(status=503, json={}))
  guard.goto(url + '#organizer', wait_until='domcontentloaded')
  guard.wait_for_function('document.querySelector(".intro-screen")?.classList.contains("is-ready")')
  assert guard.locator('main').evaluate('(e)=>e.inert'), 'Direct section links replay the opening'
  guard.wait_for_function('!document.documentElement.classList.contains("intro-pending")', timeout=7500)
  guard.goto(url, wait_until='domcontentloaded')
  guard.keyboard.press('Escape')
  assert guard.locator('.intro-screen').count() == 0
  assert not guard.locator('main').evaluate('(e)=>e.inert')
  guard.goto(url, wait_until='domcontentloaded')
  guard.keyboard.press('Tab')
  assert guard.locator('.intro-screen').count() == 0
  assert guard.locator('.skip-link').evaluate('(e)=>document.activeElement===e')
  guard.goto(url, wait_until='domcontentloaded')
  guard.emulate_media(reduced_motion='reduce')
  guard.wait_for_function('!document.documentElement.classList.contains("intro-pending")', timeout=7500)
  assert not guard.locator('main').evaluate('(e)=>e.inert')
  guard.emulate_media(reduced_motion='no-preference')
  guard.route('**/intro.js*', lambda r: r.abort())
  guard.goto(url, wait_until='domcontentloaded')
  guard.wait_for_function('document.querySelector(".intro-screen")?.classList.contains("is-ready")')
  guard.wait_for_function('!document.documentElement.classList.contains("intro-pending")', timeout=7500)
  assert guard.locator('main').evaluate('(e)=>getComputedStyle(e).opacity') == '1'
  normal.close()
  nojs = browser.new_context(java_script_enabled=False, viewport={'width': 390, 'height': 844})
  plain = nojs.new_page()
  plain.goto(url, wait_until='load')
  assert plain.locator('.intro-screen').is_hidden()
  assert plain.locator('#hero-title').is_visible()
  assert plain.locator('#navigation').is_visible()
  assert plain.locator('.menu-toggle').is_hidden()
  assert plain.locator('#event-feed-status').is_hidden()
  calendar_line = plain.locator('#monthly-events noscript [data-link="line"]')
  assert calendar_line.is_visible()
  assert calendar_line.get_attribute('href') == 'https://lin.ee/vRZi9Rf'
  assert plain.locator('#first-time [data-link="registration"]').get_attribute('href') == 'https://nyokki519.github.io/Unity_S/'
  assert plain.locator('a[data-link]:not([href])').count() == 0
  assert plain.locator('.social-links [data-link="line"]').is_visible()
  plain.get_by_text('参加費用はいくらですか？', exact=True).click()
  pricing_line = plain.locator('#faq details[open] [data-link="line"]')
  assert pricing_line.is_visible()
  assert pricing_line.get_attribute('href') == 'https://lin.ee/vRZi9Rf'
  assert plain.evaluate('document.documentElement.scrollWidth <= innerWidth')
  nojs.close()
  legacy = browser.new_context(reduced_motion="reduce")
  legacy.add_init_script("HTMLDialogElement.prototype.showModal = undefined")
  legacy_page = legacy.new_page()
  legacy_page.route('**/api/public/events', lambda r: r.fulfill(status=503, json={}))
  legacy_page.goto(url)
  gallery_link = legacy_page.locator('a.gallery-open').first
  assert gallery_link.get_attribute('href').endswith('gallery-3-1400.webp')
  gallery_link.click()
  legacy_page.wait_for_url('**/gallery-3-1400.webp')
  assert legacy_page.locator('img').evaluate('(image) => image.naturalWidth === 1400')
  legacy.close()
  assert not errors, errors
  print('PASS intro: deep links replay, Escape, keyboard focus, reduced motion, no external intro fetch and JavaScript disabled', flush=True)
  # Deleting / adding member data changes profiles without editing HTML.
  page.evaluate('UNITY_CONTENT.hosts.push({name:"追加メンバー",role:"主催",photo:"nyokki",initial:"A",hobby:"読書",message:"追加プロフィール"})')
  page.evaluate('document.querySelectorAll("[data-photo],[data-featured]").forEach(e=>e.replaceChildren());["event-list","gallery-list","host-list","voice-list","representative-photo"].forEach(id=>document.getElementById(id).replaceChildren()); const s=document.createElement("script");s.src="script.js?profile-update-check";document.body.append(s)')
  page.wait_for_function('document.querySelectorAll(".host").length===5')
  assert '追加メンバー' in page.locator('.host-name').last.inner_text()
  print('PASS data-only member addition and no JavaScript errors', flush=True)
  # Single-file download contains all runtime files and its photos.
  preview = artifacts / 'Unity.html'
  html = preview.read_text()
  preview_url = url + 'standalone/Unity.html'
  preview_page = browser.new_page(reduced_motion='reduce')
  unexpected_assets = []

  def preview_response(route):
   if route.request.url == preview_url:
    route.fulfill(path=preview, content_type='text/html; charset=utf-8')
   elif route.request.url == 'https://unity-analytics.vercel.app/api/public/events':
    route.fulfill(status=503, json={}, headers={'Access-Control-Allow-Origin': '*'})
   else:
    unexpected_assets.append(route.request.url)
    route.abort()

  preview_page.route('**/*', preview_response)
  preview_page.goto(preview_url, wait_until='load')
  preview_page.wait_for_function('document.querySelector(".hero-photo img").naturalWidth>0')
  assert preview_page.locator('.host').count() == 4
  assert preview_page.locator('script[src]').count() == 0
  assert preview_page.locator('link[rel="stylesheet"]').count() == 0
  assert preview_page.evaluate('getComputedStyle(document.body).backgroundColor') == 'rgb(248, 245, 237)'
  assert 'data:font/woff2;base64,' in html
  assert preview_page.locator('.brand-logo').first.get_attribute('src').startswith('data:image/webp;base64,')
  assert preview_page.get_by_role('link', name='カフェ会の参加ガイド').get_attribute('href') == 'https://nyokki519.github.io/unityHP/cafe-community/'
  assert not unexpected_assets, unexpected_assets
  preview_page.close()
  print('PASS downloadable HTML with embedded photos, CSS, profiles and LINE', flush=True)
  browser.close()
finally:
 server.shutdown()
 server.server_close()
 video_tools.cleanup()
