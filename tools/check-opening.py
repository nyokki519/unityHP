#!/usr/bin/env python3
"""Mobile opening regressions: delayed CSS/app scripts and Safari decode behavior."""
import argparse
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from threading import Thread
from time import sleep
from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--case', action='append', default=[])
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
artifacts = Path('/workspace/scratch/unity-preview')
delays = {}
class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass
    def do_GET(self):
        delay = delays.get(self.path.split('?')[0].lstrip('/'), 0)
        if delay:
            sleep(delay)
        super().do_GET()
server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(root)))
Thread(target=server.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{server.server_port}/'
try:
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
        for name, width, height, delay, init, reduced in [
            ('iphone', 390, 844, {}, '', False),
            ('android', 360, 800, {}, '', False),
            ('slow-app', 390, 844, {'content.js': 5}, '', False),
                    ('slow-css', 390, 844, {'style.css': 5}, '', False),
            ('safari-decode-rejected', 390, 844, {}, 'HTMLImageElement.prototype.decode = function(){return Promise.reject(new DOMException("decode failed", "EncodingError"))}', False),
            ('decode-unavailable', 390, 844, {}, 'HTMLImageElement.prototype.decode = undefined', False),
            ('line-anchor', 390, 844, {}, '', False),
            ('line-hidden-start', 390, 844, {}, 'window.__hidden=true;Object.defineProperty(document,"hidden",{get:function(){return window.__hidden}})', False),
            ('line-visibility-return', 390, 844, {}, 'window.__hidden=false;Object.defineProperty(document,"hidden",{get:function(){return window.__hidden}})', False),
            ('line-restore', 390, 844, {}, '', False),
            ('blocked-external-intro', 390, 844, {}, '', False),
            ('legacy-motion-api', 390, 844, {}, 'window.matchMedia = function(){return {matches:false,addListener:function(){},removeListener:function(){}}}', False),
            ('reduced-motion', 390, 844, {}, '', True),
        ]:
            if args.case and name not in args.case:
                continue
            delays.clear()
            delays.update(delay)
            context = browser.new_context(viewport={'width': width, 'height': height}, is_mobile=True, has_touch=True, user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Line/15.12.0' if name.startswith('line-') else None, reduced_motion='reduce' if reduced else 'no-preference')
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.route('https://unity-analytics.vercel.app/api/public/events', lambda r: r.fulfill(status=503, json={}))
            page.add_init_script('window.__introVisible=false;new MutationObserver(()=>{if(document.querySelector(".intro-screen.is-ready"))window.__introVisible=true}).observe(document,{subtree:true,attributes:true,attributeFilter:["class"]})')
            if init:
                page.add_init_script(init)
            page.route('**/intro.js*', lambda r: r.abort())
            page.goto(url + ('#organizer' if name == 'line-anchor' else ''), wait_until='commit')
            if name == 'line-hidden-start':
                page.wait_for_load_state('domcontentloaded')
                page.wait_for_timeout(1000)
                assert page.locator('.intro-screen.is-ready').count() == 0
                page.evaluate('window.__hidden=false;document.dispatchEvent(new Event("visibilitychange"))')
            if reduced:
                page.wait_for_load_state('domcontentloaded')
                assert page.locator('.intro-screen').count() == 0
            else:
                page.wait_for_function('window.__introVisible', timeout=8000)
                if name == 'slow-app':
                    assert page.evaluate('typeof UNITY_CONTENT') == 'undefined'
                screen = page.evaluate("""() => {
                  const element = document.querySelector('.intro-screen');
                  if (!element) return null;
                  const {width, height} = element.getBoundingClientRect();
                  return {width, height, pointer: getComputedStyle(element).pointerEvents};
                }""")
                if screen:
                    assert screen['width'] <= 58 and screen['height'] <= 76, screen
                    assert screen['pointer'] == 'none', screen
            page.wait_for_selector('main', state='attached')
            assert page.locator('main').is_visible()
            assert not page.locator('main').evaluate('(e)=>e.inert')
            page.wait_for_function('!document.documentElement.classList.contains("intro-pending")', timeout=3500)
            page.wait_for_load_state('domcontentloaded')
            assert not errors, errors
            assert page.locator('.hero-photo img').count() == 1
            if name == 'line-visibility-return':
                page.evaluate('window.__hidden=true;document.dispatchEvent(new Event("visibilitychange"));window.__hidden=false;document.dispatchEvent(new Event("visibilitychange"))')
                page.wait_for_function('document.querySelector(".intro-screen")?.classList.contains("is-ready")')
                page.wait_for_function('!document.documentElement.classList.contains("intro-pending")', timeout=7500)
            if name == 'line-restore':
                page.evaluate('dispatchEvent(new PageTransitionEvent("pageshow",{persisted:true}))')
                page.wait_for_function('document.querySelector(".intro-screen")?.classList.contains("is-ready")')
                assert not page.locator('main').evaluate('(e)=>e.inert')
                page.wait_for_function('!document.documentElement.classList.contains("intro-pending")', timeout=7500)
            print(f'PASS mobile {name}: compact opening, content remains visible and interactive', flush=True)
            context.close()
        browser.close()
finally:
    server.shutdown()
