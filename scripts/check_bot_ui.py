"""Optional Chromium smoke tests. All network data are replaced inside this test."""
import os
import sys
import threading
from datetime import datetime, timezone, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root / "tests")]
from api.bot import handler
from test_bot import csv_string, rows


class LocalServer(handler):
    def do_GET(self):
        if self.path.startswith('/api/bot'):
            return super().do_GET()
        filename = 'bot.html' if self.path == '/bot' else self.path.lstrip('/')
        if filename not in ('bot.html', 'bot.js', 'bot.css', 'bot-icon.svg'):
            return self.send_error(404)
        data = (root / "web" / filename).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", {"css": "text/css", "js": "text/javascript",
                         "svg": "image/svg+xml", "html": "text/html"}[filename.split('.')[-1]])
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


mode = 'initial'


def source(market, symbol):
    from kursraket.watch import DataError
    import math
    if mode == 'error' or market == 'SE':
        raise DataError("NETWORK" if market == 'US' else 'SE_KEY')
    end = datetime.now(timezone.utc).date() - timedelta(days=2)
    close = {'NVDA': 102 if mode == 'initial' else 99, 'AMD': 115,
             'MSFT': 87, 'AAPL': 99, 'SPY': 96}.get(symbol, 101)
    data = rows(close, 206, end=end)
    if symbol != 'SPY':
        for i, bar in enumerate(data[:-1]):
            price = 95 + 2.4 * math.sin(i / 2.4) + math.sin(i * 2.2) + i * .019
            bar.update(close=price, low=89)
    return data


def main():
    global mode
    with ThreadingHTTPServer(('127.0.0.1', 0), LocalServer) as httpd, \
            patch('kursraket.watch.fetch', side_effect=source), sync_playwright() as pw:
        worker = threading.Thread(target=httpd.serve_forever, daemon=True)
        worker.start()
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        try:
            for width in (1440, 810, 390, 320):
                mode = 'initial'
                errors = []
                page = browser.new_page(viewport={"width": width, "height": 940}, locale='sv-SE')
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.set_default_timeout(4000)
                url = 'http://127.0.0.1:%s/bot' % httpd.server_port
                page.goto(url)
                page.wait_for_selector('#analysis:not([hidden])')
                assert page.locator('#badge').inner_text() == 'Utbrott'
                assert page.locator('#chart svg').count() == 1
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert page.locator('.event').count() == 3
                if folder := os.getenv('CHECK_SCREENSHOTS'):
                    page.screenshot(path=str(Path(folder)/('screen%s.png' % width)),full_page=True)
                page.locator('.stock').nth(1).click()
                assert page.locator('#badge').inner_text() == 'Nära utbrott'
                page.locator('[data-period="10"]').click()
                page.locator('#chart').focus()
                old_text = page.locator('#readout').inner_text()
                page.keyboard.press('ArrowLeft')
                assert old_text != page.locator('#readout').inner_text()
                page.locator('#levels summary').click()
                assert page.locator('#risk').is_visible()
                page.locator('#open-add').click()
                page.fill('#ticker', 'amd')
                page.locator('#add-form button[type=submit]').click()
                assert 'redan' in page.locator('#add-error').inner_text()
                page.fill('#ticker', 'VOLV.B')
                page.select_option('#market', 'SE')
                page.locator('#add-form button[type=submit]').click()
                page.wait_for_selector('#scan:enabled')
                assert 'Svenska' in page.locator('#unavailable').inner_text()
                page.locator('#edit-list').click()
                page.locator('.remove').first.click()
                page.locator('#edit-list').click()
                assert page.locator('.stock').count() == 4
                mode = 'changed'
                page.locator('#scan').click()
                page.wait_for_selector('#scan:enabled')
                assert 'Utbrott →' in page.locator('#events').inner_text()
                page.locator('#import').click()
                page.set_input_files('#upload', {'name': 'import.csv','mimeType': 'text/csv',
                                    'buffer': csv_string(rows(end=datetime.now(timezone.utc).date() -
                                                             timedelta(days=20)), 'CSV.B').encode()})
                page.locator('#read-csv').click()
                page.wait_for_selector('#return')
                assert 'Historisk' in page.locator('h1').inner_text()
                assert not page.locator('#history').is_visible()
                assert 'CSV.B' not in page.evaluate("JSON.stringify(localStorage)")
                page.locator('#return').click()
                page.locator('#guide').click()
                assert page.locator('#help-dialog').is_visible()
                page.keyboard.press('Escape')
                mode = 'error'
                page.locator('#scan').click()
                page.wait_for_selector('#scan:enabled')
                assert not page.is_visible('#analysis')
                assert 'svarade inte' in page.locator('#unavailable').inner_text()
                page.locator('#auto').click()
                page.reload()
                assert not page.locator('#auto').is_checked()
                assert 'Skanna nu' in page.locator('#status').inner_text()
                assert page.locator('#log-count').inner_text() == '5'
                assert not errors, errors
                page.close()
                print('Chromium', width, 'OK')
        finally:
            browser.close()
            httpd.shutdown()
            worker.join()


if __name__ == '__main__':
    main()
