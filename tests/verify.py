#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
증여나침반 — 2027 증여세·상속세 비과세 한도 계산기 (gift-tax-calc) 로컬 Playwright 전수 검증

실행 (프로젝트 루트 기준):
    python3 tests/verify.py
"""
import json
import math
import os
import re
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PREVIEWS = os.path.join(ROOT, "previews")
REPORT_PATH = os.path.join(HERE, "report.json")
TODAY = "2026-12-23"
DEPLOY_URL = "https://koreansumilim.github.io/gift-tax-calc/"
AI_FINDER_URL = "https://koreansumilim.github.io/ai-income-finder/"
OFFICIAL_DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
MOCK_MID_URL = "https://link.coupang.com/a/MOCKGIFT1"
MOCK_BOTTOM_URL = "https://link.coupang.com/a/MOCKGIFT2"
COUPANG_MID_URL = "https://link.coupang.com/a/jHoBMU1UTQ?subid=webtool"
COUPANG_BOTTOM_URL = "https://link.coupang.com/a/jHoDlDTrEW?subid=webtool"

BUNDLED_LIBS = "/workspace/.local/chromium-deps/root/usr/lib/x86_64-linux-gnu"
if os.path.isdir(BUNDLED_LIBS):
    cur = os.environ.get("LD_LIBRARY_PATH", "")
    if BUNDLED_LIBS not in cur:
        os.environ["LD_LIBRARY_PATH"] = BUNDLED_LIBS + (":" + cur if cur else "")

from playwright.sync_api import sync_playwright  # noqa: E402

results = []
metrics = {}


def check(cid, name, cond, detail=""):
    ok = bool(cond)
    results.append({"id": cid, "name": name, "ok": ok, "detail": str(detail)[:500]})
    print(f"[{'PASS' if ok else 'FAIL'}] {cid} — {name}" + (f" :: {detail}" if detail else ""))
    return ok


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port


def start_server():
    port = free_port()
    proc = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + 10
    while time.time() < end:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return proc, f"http://127.0.0.1:{port}"
        time.sleep(0.1)
    raise RuntimeError("server did not start")


class ConsoleTracker:
    def __init__(self, base_origin):
        self.base_origin = base_origin
        self.console_errors = []; self.page_errors = []; self.external_requests = []; self.failed_requests = []

    def attach(self, page, label=""):
        def on_console(msg):
            if msg.type == "error":
                self.console_errors.append(f"{label}: {msg.text}")

        def on_pageerror(err):
            self.page_errors.append(f"{label}: {err}")

        def on_request(req):
            url = req.url
            if url.startswith("data:") or url.startswith("blob:"):
                return
            if not url.startswith(self.base_origin):
                (self.external_requests.append(f"{label}: {url}") if ("goatcounter" not in url and "gc.zgo.at" not in url) else None)

        def on_failed(req):
            if req.url.startswith("data:"):
                return
            self.failed_requests.append(f"{label}: {req.url}")

        page.on("console", on_console); page.on("pageerror", on_pageerror)
        page.on("request", on_request); page.on("requestfailed", on_failed)


def overflow_info(page):
    return page.evaluate("""() => {
        const de = document.documentElement; const win = window.innerWidth; const offenders = [];
        document.querySelectorAll('body *').forEach(el => {
            if (el.closest('.skip-link')) return;
            const cs = getComputedStyle(el);
            if (cs.display === 'none' || cs.visibility === 'hidden') return;
            let anc = el.parentElement, inScroll = false;
            while (anc && anc !== document.body) {
                const acs = getComputedStyle(anc);
                if (/(auto|scroll|hidden)/.test(acs.overflowX)) { inScroll = true; break; }
                anc = anc.parentElement;
            }
            if (inScroll) return;
            const r = el.getBoundingClientRect();
            if (r.width > 0 && (r.right > win + 1 || r.left < -1)) {
                offenders.push({tag: el.tagName, cls: el.className && String(el.className).slice(0, 60), left: Math.round(r.left), right: Math.round(r.right)});
            }
        });
        return {docScrollWidth: de.scrollWidth, innerWidth: win, offenders: offenders.slice(0, 8)};
    }""")


def no_overflow(page, label):
    o = overflow_info(page)
    check("mobile.overflow." + label, f"모바일 390 가로 스크롤 없음 ({label})",
          o["docScrollWidth"] <= o["innerWidth"] + 1 and not o["offenders"], o)


# ---------------- Independent Python reference ----------------
BRACKETS = [(100000000, 0.10, 0), (500000000, 0.20, 10000000), (1000000000, 0.30, 60000000),
            (3000000000, 0.40, 160000000), (float("inf"), 0.50, 460000000)]
GIFT_DED = {"spouse": 600000000, "ascendantAdult": 50000000, "ascendantMinor": 20000000,
            "descendant": 50000000, "other": 10000000, "stranger": 0}
MARRIAGE_CAP = 100000000
MIN_BASE = 500000


def bracket_tax(base):
    if base < MIN_BASE:
        return 0
    for up, rate, ded in BRACKETS:
        if base <= up:
            return math.floor(base * rate - ded)
    return 0


def ref_gift(rel, cur, prev, mb="none", used=0, self_report=True):
    limit = GIFT_DED[rel]
    is_asc = rel in ("ascendantAdult", "ascendantMinor")
    cur *= 10000; prev *= 10000; used = min(used * 10000, MARRIAGE_CAP)
    eligible = is_asc and mb in ("marriage", "birth")
    G = cur + prev
    basic = min(limit, G)
    marr_total = min(MARRIAGE_CAP, used)
    mnew = 0
    if eligible:
        mnew = min(max(0, MARRIAGE_CAP - marr_total), max(0, G - basic - marr_total))
    total_ded = min(G, basic + marr_total + mnew)
    tb = max(0, G - total_ded)
    if tb < MIN_BASE:
        tb = 0
    tax = bracket_tax(tb)
    credit = math.floor(tax * 0.03) if self_report else 0
    net = tax - credit
    prev_basic = min(limit, prev)
    prev_marr = min(marr_total, max(0, prev - prev_basic))
    ptb = max(0, prev - prev_basic - prev_marr)
    if ptb < MIN_BASE:
        ptb = 0
    ptax = bracket_tax(ptb); pcred = math.floor(ptax * 0.03) if self_report else 0
    pnet = ptax - pcred
    return {"taxBase": tb, "tax": tax, "credit": credit, "net": net, "taxNow": max(0, net - pnet)}


def ref_inherit(estate_man, debt_man, spouse, spouse_amt_man, children, fin_man, self_report=True):
    estate = estate_man * 10000; debt = min(estate, debt_man * 10000)
    te = max(0, estate - debt)
    personal = 200000000 + children * 50000000
    lump = max(personal, 500000000)
    sd = 0
    if spouse:
        base = spouse_amt_man * 10000 if spouse_amt_man > 0 else 500000000
        sd = min(3000000000, max(500000000, base)); sd = min(sd, te)
    fin = fin_man * 10000; fd = 0
    if fin > 0:
        if fin <= 20000000:
            fd = fin
        elif fin <= 100000000:
            fd = 20000000
        elif fin <= 1000000000:
            fd = fin * 0.2
        else:
            fd = 200000000
        fd = min(fd, 200000000)
    total_ded = min(te, lump + sd + fd)
    tb = max(0, te - total_ded)
    if tb < MIN_BASE:
        tb = 0
    tax = bracket_tax(tb)
    credit = math.floor(tax * 0.03) if self_report else 0
    return {"totalDed": total_ded, "taxBase": tb, "tax": tax, "credit": credit, "net": tax - credit}


def close(a, b, tol=1.0):
    return abs(a - b) <= tol


def make_og_image(browser, path):
    html = """<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><style>
      *{box-sizing:border-box;margin:0;padding:0}
      body{width:1200px;height:630px;overflow:hidden;font-family:"Noto Sans CJK KR","Liberation Sans",sans-serif;background:#FFF9E8}
      .wrap{width:100%;height:100%;padding:48px 68px;display:flex;flex-direction:column;justify-content:space-between;
        background:radial-gradient(620px 420px at 100% 0%,#E3F0FC,transparent 66%),radial-gradient(600px 400px at 0% 100%,#EFEBFF,transparent 66%),#FFF9E8}
      .topline{display:flex;justify-content:space-between;font-size:15px;font-weight:800;letter-spacing:1px;color:#6B6680;border-top:3px solid #2B2738;border-bottom:1px solid #EEDCA7;padding:10px 0}
      .brand{display:flex;align-items:center;gap:14px;font-weight:900;font-size:29px;color:#2B2738;margin-top:16px}
      .mark{width:54px;height:54px;border-radius:16px;background:#C99A2E;display:flex;align-items:center;justify-content:center}
      .eyebrow{display:inline-block;margin-top:10px;padding:8px 17px;border-radius:999px;background:#FFF;border:1px solid #EEDCA7;color:#7A5A12;font-weight:800;font-size:18px}
      h1{font-weight:900;font-size:66px;line-height:1.12;letter-spacing:-3px;color:#2B2738;margin-top:12px}
      h1 em{font-style:normal;color:#C9613F}
      p.sub{margin-top:10px;font-size:22px;color:#46415A;font-weight:600}
      .chips{display:flex;gap:11px;margin-top:14px;flex-wrap:wrap}
      .chips span{font-size:17px;font-weight:800;padding:8px 15px;border-radius:999px;border:1px solid #ECE4CF;background:#fff;color:#46415A}
      .chips span:nth-child(1){background:#FFF4D2;border-color:#EEDCA7;color:#7A5A12}
      .chips span:nth-child(2){background:#EAF4FD;border-color:#C6DDF3;color:#2B5E8C}
      .chips span:nth-child(3){background:#F0ECFF;border-color:#D6CDF5;color:#56418E}
      .card{position:absolute;right:64px;top:146px;width:326px;background:#fff;border:1.5px solid #ECE4CF;border-radius:18px;padding:18px 20px;box-shadow:0 22px 40px -26px rgba(80,60,20,.4)}
      .card small{display:block;font-size:12px;font-weight:800;color:#6B6680;letter-spacing:1px}
      .card b{display:block;font-size:21px;font-weight:900;color:#2B2738;margin:2px 0 8px}
      .row{display:flex;justify-content:space-between;font-size:13.5px;font-weight:700;color:#46415A;padding:6px 0;border-bottom:1px dotted #ECE4CF}
      .row b{font-size:14px;margin:0}
      .tot{display:flex;justify-content:space-between;padding-top:10px;font-size:14px;font-weight:900}
      .tot b{font-size:25px;color:#56418E;margin:0}
    </style></head><body><div class="wrap">
      <div>
        <div class="topline"><span>2027 증여세·상속세 계산기</span><span>증여재산공제 · 혼인출산 1억 · 10년 합산</span><span>FREE TOOL</span></div>
        <div class="brand"><span class="mark"><svg width="32" height="32" viewBox="0 0 40 40" fill="none"><circle cx="20" cy="20" r="13" stroke="#FFF7DC" stroke-width="2.8"/><path d="M20 12v8l5 4" stroke="#FFE4B8" stroke-width="2.8" stroke-linecap="round"/></svg></span>증여나침반</div>
        <div class="eyebrow">배우자 6억 · 성인 자녀 5천만 · 혼인·출산 1억</div>
        <h1 style="max-width:690px">증여세 <em>비과세 한도</em>,<br>얼마까지 될까요?</h1>
        <p class="sub">10년 합산 증여세 · 상속세 공제 한도 모의계산</p>
      </div>
      <div class="chips"><span>증여재산공제 10년 합산</span><span>혼인·출산 1억 추가</span><span>상속세 일괄공제 5억</span><span>무료 · 회원가입 없음</span></div>
      <div class="card"><small>성인 자녀 2억원 · 혼인 공제</small><b>이번 증여 증여세 485만원</b>
        <div class="row"><span>기본공제</span><b>−5,000만원</b></div>
        <div class="row"><span>혼인·출산 공제</span><b>−1억원</b></div>
        <div class="row"><span>과세표준</span><b>5,000만원</b></div>
        <div class="tot"><span>추가 납부액</span><b>4,850,000원</b></div>
      </div>
    </div></body></html>"""
    page = browser.new_page(viewport={"width": 1200, "height": 630}, device_scale_factor=1)
    page.set_content(html, wait_until="load")
    page.wait_for_timeout(200)
    page.screenshot(path=path)
    page.close()


def main():
    os.makedirs(PREVIEWS, exist_ok=True)
    proc, base = start_server()
    origin = base
    try:
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        cfg_src = open(os.path.join(ROOT, "config.js"), encoding="utf-8").read()
        robots = open(os.path.join(ROOT, "robots.txt"), encoding="utf-8").read()
        sitemap = open(os.path.join(ROOT, "sitemap.xml"), encoding="utf-8").read()

        check("static.files", "핵심 파일 존재", all(os.path.exists(os.path.join(ROOT, f)) for f in
              ["index.html", "styles.css", "app.js", "config.js", "robots.txt", "sitemap.xml", ".nojekyll"]))
        check("seo.title", "title에 주제·브랜드 포함", "증여세" in html and "2027" in html and "증여나침반" in html)
        check("seo.description", "meta description 포함", 'name="description"' in html and "혼인·출산" in html and "10년 합산" in html)
        check("seo.keywords", "meta keywords 포함", 'name="keywords"' in html)
        check("seo.canonical", "canonical = 배포 URL", f'rel="canonical" href="{DEPLOY_URL}"' in html)
        check("seo.og", "OG title/description/url/image/type/locale ko_KR", all(x in html for x in [
            'property="og:title"', 'property="og:description"', f'property="og:url" content="{DEPLOY_URL}"',
            f'property="og:image" content="{DEPLOY_URL}previews/og.png"', 'property="og:type" content="website"', 'property="og:locale" content="ko_KR"']))
        check("seo.twitter", "twitter summary_large_image", 'name="twitter:card" content="summary_large_image"' in html and f'name="twitter:image" content="{DEPLOY_URL}previews/og.png"' in html)
        check("seo.verify_meta", "google-site-verification meta tag", '<meta name="google-site-verification" content="mgAqCzNkf-Hafx-MFRhesnmiX5JUXHTx2pTtI01GIb0" />' in html)
        check("seo.robots_txt", "robots.txt Allow + Sitemap", "Allow: /" in robots and "gift-tax-calc/sitemap.xml" in robots)
        check("seo.sitemap", "sitemap.xml loc + lastmod 2026-12-23", f"<loc>{DEPLOY_URL}</loc>" in sitemap and f"<lastmod>{TODAY}</lastmod>" in sitemap)
        check("content.sources", "공식 출처 링크(국세청·국가법령정보센터·홈택스) 포함", "nts.go.kr" in html and "law.go.kr" in html and "hometax.go.kr" in html)
        check("content.disclaimer", "면책·참고용 모의계산 문구 포함", "참고용 모의계산" in html and "disclaimer" in html)
        check("content.2027law", "2027년 개정(법률 제22150호) 반영 문구", "22150" in html and "2027년 1월 1일" in html and "장애인신탁" in html)

        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        ld = [json.loads(b) for b in blocks]
        faq = next((x for x in ld if x.get("@type") == "FAQPage"), None)
        appld = next((x for x in ld if x.get("@type") == "WebApplication"), None)
        check("jsonld.faq_count", "JSON-LD FAQPage 10문항", faq is not None and len(faq["mainEntity"]) == 10, len(faq["mainEntity"]) if faq else 0)
        check("jsonld.webapp", "JSON-LD WebApplication", appld is not None and appld.get("url") == DEPLOY_URL)
        summaries = re.findall(r"<summary>(.*?)</summary>", html, re.S)
        answers = re.findall(r"<details>\s*<summary>.*?</summary>\s*<p>(.*?)</p>\s*</details>", html, re.S)
        norm = lambda s: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip()
        match = len(summaries) == 10 and len(answers) == 10
        for i, q in enumerate(faq["mainEntity"] if faq else []):
            if i >= len(summaries):
                match = False; break
            if norm(q["name"]) != norm(summaries[i]) or norm(q["acceptedAnswer"]["text"]) != norm(answers[i]):
                match = False
                check("jsonld.faq_match_" + str(i + 1), f"FAQ {i + 1} 일치", False,
                      f"Q:{norm(q['name'])} vs {norm(summaries[i])} / A {len(norm(q['acceptedAnswer']['text']))} vs {len(norm(answers[i]))}")
        check("jsonld.faq_match", "JSON-LD FAQ 10문항이 화면 summary/답변과 완전 일치", match)
        check("html.coupang_enabled", "기본 config: 쿠팡 중간·하단 슬롯 활성 + 실제 단축 링크",
              "enabled: false" not in cfg_src and f"url: '{COUPANG_MID_URL}'" in cfg_src and f"url: '{COUPANG_BOTTOM_URL}'" in cfg_src)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 1280, "height": 900})
            page = ctx.new_page()
            tracker = ConsoleTracker(origin)
            tracker.attach(page, "desktop")
            page.goto(base + "/", wait_until="load")
            page.wait_for_timeout(350)

            # ---------- gift default ----------
            check("ui.gift_default_now", "기본(성인 5,000만) 증여세 0원", page.inner_text("#gift-now") == "0원", page.inner_text("#gift-now"))
            check("ui.gift_default_badge", "기본 배지: 증여세 없음", "증여세 없음" in page.inner_text("#gift-badge"), page.inner_text("#gift-badge"))
            check("ui.gift_default_remain", "기본 남은 한도 1억원", page.inner_text("#gift-remain-total") == "100,000,000원", page.inner_text("#gift-remain-total"))
            check("ui.step1_visible", "스텝 1(관계) 표시, 스텝 2 숨김", page.is_visible(".gift-pane[data-pane='1']") and not page.is_visible(".gift-pane[data-pane='2']"))

            # step navigation
            page.click("#gift-next")
            check("ui.step2_visible", "다음 버튼 → 스텝 2(금액) 표시", page.is_visible(".gift-pane[data-pane='2']"))
            page.fill("#gift-current", "20000")
            page.click("#gift-next")
            check("ui.step3_visible", "다음 버튼 → 스텝 3(공제·신고) 표시", page.is_visible(".gift-pane[data-pane='3']"))
            page.select_option("#gift-marriage", "marriage")
            page.wait_for_timeout(200)
            check("ui.gift_2eok_marriage", "성인 자녀 2억원 + 혼인 공제 → 4,850,000원", page.inner_text("#gift-now") == "4,850,000원", page.inner_text("#gift-now"))
            check("ui.gift_2eok_badge", "배지: 증여세 과세 · 2.43% 실효", "증여세 과세" in page.inner_text("#gift-badge") and "2.43%" in page.inner_text("#gift-badge"), page.inner_text("#gift-badge"))
            check("ui.gift_2eok_taxbase", "과세표준 50,000,000원", page.inner_text("#gr-base") == "50,000,000원", page.inner_text("#gr-base"))
            check("ui.gift_2eok_basic", "기본공제 −50,000,000원", page.inner_text("#gr-basic") == "−50,000,000원", page.inner_text("#gr-basic"))
            check("ui.gift_2eok_marriage_ded", "혼인·출산 공제 −100,000,000원", page.inner_text("#gr-marriage") == "−100,000,000원", page.inner_text("#gr-marriage"))
            check("ui.gift_2eok_calc_credit_add", "산출 5,000,000 / 신고공제 −150,000 / 추가 4,850,000",
                  page.inner_text("#gr-calc") == "5,000,000원" and page.inner_text("#gr-credit") == "−150,000원" and page.inner_text("#gr-add") == "4,850,000원",
                  page.inner_text("#gr-calc") + " / " + page.inner_text("#gr-credit") + " / " + page.inner_text("#gr-add"))

            # 10-year aggregation: prev 1억 + current 1억, marriage
            page.click("#gift-steps .step-pill[data-step='2']")
            page.fill("#gift-current", "10000")
            page.fill("#gift-prev", "10000")
            page.wait_for_timeout(200)
            check("ui.gift_10y_prev_row", "10년 합산 시 이전 기납부세액 행 표시", page.is_visible("#gr-prior-row") and page.inner_text("#gr-prior") == "−4,850,000원", page.inner_text("#gr-prior"))
            check("ui.gift_10y_add", "10년 합산: 추가 납부 0원 (이미 낸 세액 차감)", page.inner_text("#gift-now") == "0원", page.inner_text("#gift-now"))
            page.fill("#gift-prev", "0")

            # spouse 7억
            page.click("#gift-steps .step-pill[data-step='1']")
            page.locator("label.relation-card:has(input[value='spouse']) .rc-body").click()
            page.click("#gift-steps .step-pill[data-step='2']")
            page.fill("#gift-current", "70000")
            page.click("#gift-steps .step-pill[data-step='3']")
            page.select_option("#gift-marriage", "none")
            page.wait_for_timeout(200)
            check("ui.gift_spouse_7eok", "배우자 7억원 → 9,700,000원", page.inner_text("#gift-now") == "9,700,000원", page.inner_text("#gift-now"))
            check("ui.gift_spouse_remain0", "배우자 7억 공제 후 남은 한도 0원", page.inner_text("#gift-remain-total") == "0원", page.inner_text("#gift-remain-total"))

            # minor 1억 birth
            page.click("#gift-steps .step-pill[data-step='1']")
            page.locator("label.relation-card:has(input[value='ascendantMinor']) .rc-body").click()
            page.click("#gift-steps .step-pill[data-step='2']")
            page.fill("#gift-current", "10000")
            page.click("#gift-steps .step-pill[data-step='3']")
            page.select_option("#gift-marriage", "birth")
            page.wait_for_timeout(200)
            check("ui.gift_minor_birth", "미성년 1억원 + 출산 공제 → 0원", page.inner_text("#gift-now") == "0원", page.inner_text("#gift-now"))

            # other 2000만
            page.click("#gift-steps .step-pill[data-step='1']")
            page.locator("label.relation-card:has(input[value='other']) .rc-body").click()
            page.click("#gift-steps .step-pill[data-step='2']")
            page.fill("#gift-current", "2000")
            page.wait_for_timeout(200)
            check("ui.gift_other_2000", "기타 친족 2,000만원 → 970,000원", page.inner_text("#gift-now") == "970,000원", page.inner_text("#gift-now"))

            # self-report unchecked
            page.click("#gift-steps .step-pill[data-step='1']")
            page.locator("label.relation-card:has(input[value='ascendantAdult']) .rc-body").click()
            page.click("#gift-steps .step-pill[data-step='2']")
            page.fill("#gift-current", "20000")
            page.click("#gift-steps .step-pill[data-step='3']")
            page.uncheck("#gift-selfreport")
            page.select_option("#gift-marriage", "marriage")
            page.wait_for_timeout(200)
            check("ui.gift_no_selfreport", "자진신고 미체크 → 5,000,000원", page.inner_text("#gift-now") == "5,000,000원", page.inner_text("#gift-now"))
            page.check("#gift-selfreport")
            page.wait_for_timeout(150)

            # JS vs Python reference
            cases = [
                {"relation": "ascendantAdult", "current": 5000, "prev": 0, "marriageBirth": "none"},
                {"relation": "ascendantAdult", "current": 10000, "prev": 0, "marriageBirth": "marriage"},
                {"relation": "ascendantAdult", "current": 20000, "prev": 0, "marriageBirth": "marriage"},
                {"relation": "ascendantAdult", "current": 10000, "prev": 10000, "marriageBirth": "marriage"},
                {"relation": "spouse", "current": 70000, "prev": 0, "marriageBirth": "none"},
                {"relation": "ascendantMinor", "current": 10000, "prev": 0, "marriageBirth": "birth"},
                {"relation": "other", "current": 2000, "prev": 0, "marriageBirth": "none"},
                {"relation": "ascendantAdult", "current": 30000, "prev": 0, "marriageBirth": "marriage"},
                {"relation": "ascendantAdult", "current": 20000, "prev": 0, "marriageBirth": "marriage", "selfReport": False},
            ]
            js = page.evaluate("""(cases) => cases.map(c => { const x = window.GiftTaxCalc.calcGift(c); return {taxBase:x.taxBase,tax:x.taxCalc,credit:x.credit,net:x.netCum,taxNow:x.taxNow}; })""", cases)
            ok_all = True
            for i, (c, j) in enumerate(zip(cases, js)):
                ref = ref_gift(c["relation"], c["current"], c["prev"], c.get("marriageBirth", "none"), c.get("usedMarriage", 0), c.get("selfReport", True))
                ok = (close(j["taxBase"], ref["taxBase"]) and close(j["tax"], ref["tax"]) and close(j["credit"], ref["credit"]) and close(j["net"], ref["net"]) and close(j["taxNow"], ref["taxNow"]))
                if not ok:
                    ok_all = False
                    check("model.gift_case" + str(i + 1), f"증여세 Python 독립모델 케이스 {i + 1}", False, f"js={j} ref={ref}")
            check("model.gift_js_vs_python", "증여세 JS = Python 독립모델 (9개 케이스)", ok_all)

            # inheritance tab
            page.click("#tab-inherit")
            page.wait_for_timeout(200)
            check("ui.inherit_tab_visible", "상속세 탭 전환 → 상속 패널·결과 표시", page.is_visible("#panel-inherit") and page.is_visible("#result-inherit") and not page.is_visible("#result-gift"))
            check("ui.inherit_default", "기본(10억·배우자·자녀1) 상속세 0원", page.inner_text("#inh-now") == "0원", page.inner_text("#inh-now"))
            check("ui.inherit_default_badge", "기본 배지: 상속세 없음", "상속세 없음" in page.inner_text("#inh-badge"), page.inner_text("#inh-badge"))
            check("ui.inherit_default_remain", "기본 공제 합계 10억원", page.inner_text("#inh-remain") == "1,000,000,000원", page.inner_text("#inh-remain"))

            page.click("#inherit-steps .step-pill[data-step='1']")
            page.fill("#inh-estate", "200000")
            page.click("#inherit-steps .step-pill[data-step='2']")
            page.fill("#inh-spouse-amt", "50000")
            page.fill("#inh-children", "2")
            page.click("#inherit-steps .step-pill[data-step='3']")
            page.fill("#inh-fin", "30000")
            page.wait_for_timeout(200)
            check("ui.inherit_case", "20억·배우자 5억·자녀2·순금융 3억 → 215,340,000원", page.inner_text("#inh-now") == "215,340,000원", page.inner_text("#inh-now"))
            check("ui.inherit_case_breakdown", "과세표준 940,000,000원 · 공제 1,060,000,000원 · 금융공제 −60,000,000원",
                  page.inner_text("#ir-base") == "940,000,000원" and page.inner_text("#ir-ded-total") == "1,060,000,000원" and page.inner_text("#ir-fin") == "−60,000,000원",
                  page.inner_text("#ir-base") + " / " + page.inner_text("#ir-ded-total") + " / " + page.inner_text("#ir-fin"))
            page.click("#inherit-steps .step-pill[data-step='2']")
            page.uncheck("#inh-spouse")
            page.wait_for_timeout(150)
            check("ui.inherit_no_spouse", "배우자 해제 시 세액 재계산", page.inner_text("#inh-now") != "0원", page.inner_text("#inh-now"))
            page.check("#inh-spouse")
            page.wait_for_timeout(150)

            inh_cases = [
                {"estate": 100000, "debt": 0, "spouse": True, "spouseAmt": 0, "children": 1, "finNet": 0},
                {"estate": 200000, "debt": 0, "spouse": True, "spouseAmt": 50000, "children": 2, "finNet": 30000},
                {"estate": 100000, "debt": 0, "spouse": False, "spouseAmt": 0, "children": 2, "finNet": 0},
                {"estate": 500000, "debt": 10000, "spouse": True, "spouseAmt": 200000, "children": 3, "finNet": 1000000},
            ]
            jin = page.evaluate("""(cases) => cases.map(c => { const x = window.GiftTaxCalc.calcInheritance(c); return {ded:x.totalDed,taxBase:x.taxBase,tax:x.taxCalc,credit:x.credit,net:x.net}; })""", inh_cases)
            ok_inh = True
            for i, (c, j) in enumerate(zip(inh_cases, jin)):
                ref = ref_inherit(c["estate"], c["debt"], c["spouse"], c["spouseAmt"], c["children"], c["finNet"])
                ok = (close(j["ded"], ref["totalDed"]) and close(j["taxBase"], ref["taxBase"]) and close(j["tax"], ref["tax"]) and close(j["credit"], ref["credit"]) and close(j["net"], ref["net"]))
                if not ok:
                    ok_inh = False
                    check("model.inh_case" + str(i + 1), f"상속세 Python 독립모델 케이스 {i + 1}", False, f"js={j} ref={ref}")
            check("model.inh_js_vs_python", "상속세 JS = Python 독립모델 (4개 케이스)", ok_inh)

            # limits tab
            page.click("#tab-limits")
            page.wait_for_timeout(200)
            check("ui.limits_tab", "한도·세율표 탭 표시", page.is_visible("#panel-limits") and not page.is_visible("#result-gift") and not page.is_visible("#result-inherit"))
            check("ui.limits_text", "한도표에 배우자 6억원·혼인출산 1억원·일괄공제 5억원 포함",
                  "6억원" in page.inner_text("#panel-limits") and "1억원" in page.inner_text("#panel-limits") and "5억원" in page.inner_text("#panel-limits"))
            page.click("#tab-gift")
            page.wait_for_timeout(200)

            # default slots
            check("slots.default_kit_on", "기본: AI 진단기 배너 활성", page.get_attribute("#paid-kit-slot", "data-slot-state") == "active" and page.is_visible("#paid-kit-slot"))
            check("slots.default_kit_url", "AI 진단기 링크/rel", page.get_attribute("#paid-kit-cta", "href") == AI_FINDER_URL and page.get_attribute("#paid-kit-cta", "rel") == "noopener")
            check("slots.default_mid_active", "기본: 쿠팡 중간 팁 카드 활성·노출", page.get_attribute("#coupang-mid-slot", "data-slot-state") == "active" and page.is_visible("#coupang-mid-card"))
            check("slots.default_mid_link", "기본: 중간 카드 링크·rel·대가성 문구", page.get_attribute("#coupang-mid-card", "href") == COUPANG_MID_URL and "sponsored" in (page.get_attribute("#coupang-mid-card", "rel") or "") and page.inner_text("#coupang-mid-disclosure") == OFFICIAL_DISCLOSURE)
            check("slots.default_mid_caption_size", "기본: 중간 카드 대가성 문구 11px", page.evaluate("() => getComputedStyle(document.querySelector('#coupang-mid-disclosure')).fontSize") == "11px")
            check("slots.default_bottom_active", "기본: 쿠팡 하단 배너 활성·노출", page.get_attribute("#coupang-banner-slot", "data-slot-state") == "active" and page.is_visible("#coupang-banner"))
            check("slots.default_bottom_link", "기본: 하단 배너 링크·rel·대가성 문구", page.get_attribute("#coupang-cta", "href") == COUPANG_BOTTOM_URL and "sponsored" in (page.get_attribute("#coupang-cta", "rel") or "") and page.inner_text("#coupang-disclosure") == OFFICIAL_DISCLOSURE)

            # reset for screenshots
            page.click("#gift-reset")
            page.wait_for_timeout(150)
            page.click("#gift-steps .step-pill[data-step='2']")
            page.fill("#gift-current", "20000")
            page.click("#gift-steps .step-pill[data-step='3']")
            page.select_option("#gift-marriage", "marriage")
            page.wait_for_timeout(200)
            page.evaluate("window.scrollTo(0,0)")
            page.screenshot(path=os.path.join(PREVIEWS, "landing.png"))
            page.locator("#gift-result-card").screenshot(path=os.path.join(PREVIEWS, "result.png"))
            page.locator("#result-gift .side-stack").screenshot(path=os.path.join(PREVIEWS, "remain.png"))
            # inherit screenshot
            page.click("#tab-inherit")
            page.click("#inherit-steps .step-pill[data-step='1']")
            page.fill("#inh-estate", "200000")
            page.click("#inherit-steps .step-pill[data-step='2']")
            page.fill("#inh-spouse-amt", "50000")
            page.fill("#inh-children", "2")
            page.click("#inherit-steps .step-pill[data-step='3']")
            page.fill("#inh-fin", "30000")
            page.wait_for_timeout(200)
            page.locator("#inherit-result-card").screenshot(path=os.path.join(PREVIEWS, "inherit_result.png"))
            page.click("#tab-limits")
            page.wait_for_timeout(150)
            page.locator("#panel-limits").screenshot(path=os.path.join(PREVIEWS, "limits.png"))
            page.click("#tab-gift")
            page.eval_on_selector_all("details", "els => els.forEach(d => d.open = true)")
            page.wait_for_timeout(120)

            check("desktop.console", "데스크톱 콘솔 에러 0", not tracker.console_errors, tracker.console_errors[:4])
            check("desktop.pageerror", "데스크톱 페이지 예외 0", not tracker.page_errors, tracker.page_errors[:4])
            check("desktop.external_requests", "데스크톱 외부 네트워크 요청 0", not tracker.external_requests, tracker.external_requests[:4])
            check("desktop.failed_requests", "데스크톱 리소스 실패 0", not tracker.failed_requests, tracker.failed_requests[:4])
            ctx.close()

            # ---------- mobile ----------
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
            mp = mctx.new_page()
            mtracker = ConsoleTracker(origin); mtracker.attach(mp, "mobile")
            mp.goto(base + "/", wait_until="load")
            mp.wait_for_timeout(300)
            no_overflow(mp, "initial")
            mp.screenshot(path=os.path.join(PREVIEWS, "mobile_landing.png"))
            mp.click("#gift-steps .step-pill[data-step='2']")
            mp.fill("#gift-current", "20000")
            mp.click("#gift-steps .step-pill[data-step='3']")
            mp.select_option("#gift-marriage", "marriage")
            mp.wait_for_timeout(200)
            no_overflow(mp, "gift_result")
            mp.locator("#gift-result-card").screenshot(path=os.path.join(PREVIEWS, "mobile_result.png"))
            mp.click("#tab-inherit"); mp.wait_for_timeout(150); no_overflow(mp, "inherit_tab")
            mp.click("#tab-limits"); mp.wait_for_timeout(150); no_overflow(mp, "limits_tab")
            mp.click("#tab-gift")
            mp.eval_on_selector_all("details", "els => els.forEach(d => d.open = true)")
            mp.wait_for_timeout(120); no_overflow(mp, "faq_open")
            heights = mp.evaluate("""() => Array.from(document.querySelectorAll('.btn, .pill-tab, .step-pill, .chip-btn, .relation-card .rc-body')).filter(e => e.offsetParent !== null).map(e => Math.round(e.getBoundingClientRect().height))""")
            check("mobile.touch_targets", "터치 요소 높이 38px 이상", all(h >= 38 for h in heights), min(heights) if heights else "none")
            check("mobile.console", "모바일 콘솔 에러 0", not mtracker.console_errors, mtracker.console_errors[:4])
            check("mobile.pageerror", "모바일 페이지 예외 0", not mtracker.page_errors, mtracker.page_errors[:4])
            mctx.close()

            # ---------- mock-enabled slots ----------
            mock_cfg = f"""
window.GIFT_TAX_CONFIG = {{
  siteName: '2027 증여세·상속세 비과세 한도 계산기 · 증여나침반', publisherName: '증여나침반', siteUrl: '{DEPLOY_URL}',
  paidKit: {{ enabled: true, badge: '추천', title: 'AI 부수익 1분 진단', description: '테스트', bullets: [], priceLabel: '', priceNote: '', ctaLabel: '진단', url: '{AI_FINDER_URL}', note: '무료', rel: 'noopener' }},
  coupangMidBanner: {{ enabled: true, kicker: '💡 팁', title: '중간 팁 카드', description: '설명', ctaLabel: '보기', url: '{MOCK_MID_URL}', disclosure: '{OFFICIAL_DISCLOSURE}' }},
  coupangBanner: {{ enabled: true, badge: '쿠팡 파트너스', title: '하단 배너', description: '설명', imageUrl: '', ctaLabel: '쿠팡에서 보기', url: '{MOCK_BOTTOM_URL}', disclosure: '{OFFICIAL_DISCLOSURE}' }}
}};"""
            sctx = browser.new_context(viewport={"width": 1280, "height": 900})
            sp = sctx.new_page()
            sp.route("**/config.js", lambda route: route.fulfill(status=200, content_type="application/javascript", body=mock_cfg))
            stracker = ConsoleTracker(origin); stracker.attach(sp, "slots")
            sp.goto(base + "/", wait_until="load")
            sp.wait_for_timeout(350)
            check("slots.mock_mid_active", "모의 활성: 중간 팁 카드 노출", sp.get_attribute("#coupang-mid-slot", "data-slot-state") == "active" and sp.is_visible("#coupang-mid-card"))
            check("slots.mock_mid_link", "중간 카드 링크·rel·대가성 문구", sp.get_attribute("#coupang-mid-card", "href") == MOCK_MID_URL and "sponsored" in sp.get_attribute("#coupang-mid-card", "rel") and sp.inner_text("#coupang-mid-disclosure") == OFFICIAL_DISCLOSURE)
            check("slots.mock_mid_caption_size", "대가성 문구 11px", sp.evaluate("() => getComputedStyle(document.querySelector('#coupang-mid-disclosure')).fontSize") == "11px")
            check("slots.mock_bottom_active", "모의 활성: 하단 배너 노출", sp.is_visible("#coupang-banner") and sp.get_attribute("#coupang-cta", "href") == MOCK_BOTTOM_URL)
            check("slots.mock_kit_active", "모의 활성: AI 진단기 배너 노출", sp.is_visible("#paid-kit-cta") and sp.get_attribute("#paid-kit-cta", "href") == AI_FINDER_URL)
            order = sp.evaluate("""() => ['step-shell-gift','coupang-mid-slot','result-gift','paid-kit-slot','coupang-banner-slot'].map(id => { const el = document.getElementById(id) || document.querySelector('.step-shell'); const r = el.getBoundingClientRect(); return {id, top: Math.round(r.top + scrollY), bottom: Math.round(r.bottom + scrollY)}; })""")
            pos = {x["id"]: x for x in order}
            check("slots.order", "스텝 폼 → 중간 카드 → 결과 → 진단기 → 하단 배너 순", pos["coupang-mid-slot"]["top"] >= pos["step-shell-gift"]["bottom"] - 2 and pos["result-gift"]["top"] >= pos["coupang-mid-slot"]["bottom"] - 2 and pos["paid-kit-slot"]["top"] >= pos["result-gift"]["bottom"] - 2 and pos["coupang-banner-slot"]["top"] >= pos["paid-kit-slot"]["bottom"] - 2, order)
            sp.click("#tab-limits"); sp.wait_for_timeout(150)
            check("slots.mock_limits_hides_mid", "한도·세율표 탭에서는 중간 카드 숨김", not sp.is_visible("#coupang-mid-slot"))
            sp.click("#tab-gift"); sp.wait_for_timeout(150)
            sp.screenshot(path=os.path.join(PREVIEWS, "slots_stacked.png"))
            sp.locator("#coupang-mid-card").screenshot(path=os.path.join(PREVIEWS, "coupang_mid_card.png"))
            check("slots.console", "슬롯 활성 콘솔 에러 0", not stracker.console_errors, stracker.console_errors[:4])
            sctx.close()

            og_path = os.path.join(PREVIEWS, "og.png")
            make_og_image(browser, og_path)
            from PIL import Image
            im = Image.open(og_path)
            check("preview.og", "OG 이미지 previews/og.png (1200×630)", im.size == (1200, 630) and os.path.getsize(og_path) > 8000, f"{im.size} {os.path.getsize(og_path)}b")
            for f in ["landing.png", "result.png", "inherit_result.png", "limits.png", "mobile_landing.png", "mobile_result.png", "slots_stacked.png", "coupang_mid_card.png"]:
                check("preview." + f.replace('.', '_'), f"스크린샷 previews/{f}", os.path.exists(os.path.join(PREVIEWS, f)) and os.path.getsize(os.path.join(PREVIEWS, f)) > 3000)
            browser.close()
    finally:
        proc.terminate()

    passed = sum(1 for r in results if r["ok"])
    total = len(results)
    metrics["passed"] = passed; metrics["total"] = total
    report = {"tool": "gift-tax-calc", "date": TODAY, "passed": passed, "total": total,
              "failed": [r for r in results if not r["ok"]], "results": results, "metrics": metrics}
    with open(REPORT_PATH, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(f"\n== {passed}/{total} passed ==")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
