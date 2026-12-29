/* ==========================================================================
   증여나침반 — 2027 증여세·상속세 비과세 한도 & 10년 합산 모의계산기
   계산 로직 + UI
   --------------------------------------------------------------------------
   기준일: 2026-12-23 / 시행: 2027-01-01 (법률 제22150호, 2026-12-22 공포)
   - 상속세 및 증여세법 제53조 증여재산공제(10년 합산)
     · 배우자 6억원 / 직계존속 5천만원(미성년 2천만원) / 직계비속 5천만원 /
       기타 친족(4촌 이내 혈족·3촌 이내 인척) 1천만원
   - 제53조의2 혼인·출산 증여재산공제: 직계존속으로부터 혼인일 전후 2년,
     자녀 출생일·입양일부터 2년 이내 → 기본공제와 별도로 1억원
     (혼인·출산 합쳐 평생 1억원 통합 한도)
   - 제26조·제56조 세율(증여세·상속세 공통): 1억 이하 10% / 5억 이하 20%
     (누진 1천만) / 10억 이하 30%(6천만) / 30억 이하 40%(1억 6천만) /
     30억 초과 50%(4억 6천만)
   - 제69조 신고세액공제 3% (신고기한 내 신고)
   - 상속세: 제18조 기초공제 2억, 제20조 자녀 1명당 5천만원, 제21조 일괄공제
     5억(기초+인적공제 합계와 큰 금액), 제19조 배우자 상속공제 5억~30억,
     제22조 금융재산 상속공제(순금융재산 2천만 이하 전액 / 2천만 초과~1억
     2천만 / 1억 초과~10억 20% / 10억 초과 2억, 상한 2억), 제25조② 과세최저한 50만
   - 2027년 개정(2026-12-22 공포): 장애인신탁 증여세 과세가액 불산입 한도
     5억→10억(2027.1.1), 가상자산사업자 일괄조회(2027.1.1), 가업상속공제 개편
     (2027.7.1), 주가 누르기 상장주식 평가(2028.1.1). 일반 증여재산공제·세율·
     상속공제는 그대로 유지.
   ※ 금액 단위는 만원(원화 표기 시 ×10,000)입니다.
   ========================================================================== */
(function () {
  'use strict';

  var CFG = window.GIFT_TAX_CONFIG || {};

  var POLICY = {
    asOf: '2026-12-23',
    lawNote: '상속세 및 증여세법 [시행 2027. 1. 1.] [법률 제22150호, 2026. 12. 22. 일부개정]',
    giftDeductions: {
      spouse: 600000000,
      ascendantAdult: 50000000,
      ascendantMinor: 20000000,
      descendant: 50000000,
      other: 10000000,
      stranger: 0
    },
    relationLabels: {
      spouse: '배우자',
      ascendantAdult: '직계존속 → 성인 자녀',
      ascendantMinor: '직계존속 → 미성년 자녀',
      descendant: '직계비속 → 직계존속',
      other: '기타 친족',
      stranger: '그 외 (친척 외)'
    },
    marriageCap: 100000000,
    brackets: [
      { upTo: 100000000, rate: 0.10, deduction: 0 },
      { upTo: 500000000, rate: 0.20, deduction: 10000000 },
      { upTo: 1000000000, rate: 0.30, deduction: 60000000 },
      { upTo: 3000000000, rate: 0.40, deduction: 160000000 },
      { upTo: Infinity, rate: 0.50, deduction: 460000000 }
    ],
    filingCreditRate: 0.03,
    minimumTaxBase: 500000, // 과세최저한 50만원
    inheritance: {
      baseDeduction: 200000000,
      childDeduction: 50000000,
      lumpSum: 500000000,
      spouseMin: 500000000,
      spouseMax: 3000000000
    }
  };

  /* ------------------------------------------------------------------ *
   *  유틸
   * ------------------------------------------------------------------ */
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function numOf(v) {
    var n = Number(String(v == null ? '' : v).replace(/[^0-9.\-]/g, ''));
    return isFinite(n) ? n : 0;
  }
  function clamp(v, min, max) { v = Number(v); if (!isFinite(v)) return min; return Math.max(min, Math.min(max, v)); }
  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function fmtWon(n) { return Math.round(Number(n) || 0).toLocaleString('ko-KR') + '원'; }
  function fmtMan(n) {
    n = Math.round(Number(n) || 0);
    var eok = Math.floor(n / 10000), man = n % 10000;
    if (eok > 0 && man > 0) return eok + '억 ' + man.toLocaleString('ko-KR') + '만원';
    if (eok > 0) return eok + '억원';
    return man.toLocaleString('ko-KR') + '만원';
  }
  function pctStr(r) { return (Math.round(r * 10000) / 100).toFixed(2) + '%'; }

  /* ------------------------------------------------------------------ *
   *  순수 계산 로직
   * ------------------------------------------------------------------ */
  function bracketTax(base) {
    if (!(base >= POLICY.minimumTaxBase)) return 0;
    for (var i = 0; i < POLICY.brackets.length; i++) {
      var b = POLICY.brackets[i];
      if (base <= b.upTo) return Math.floor(base * b.rate - b.deduction);
    }
    return 0;
  }
  function bracketInfo(base) {
    for (var i = 0; i < POLICY.brackets.length; i++) {
      var b = POLICY.brackets[i];
      if (base <= b.upTo) return { rate: b.rate, deduction: b.deduction };
    }
    return { rate: 0.5, deduction: 460000000 };
  }

  function calcGift(raw) {
    raw = raw || {};
    var relation = raw.relation || 'ascendantAdult';
    if (!POLICY.giftDeductions.hasOwnProperty(relation)) relation = 'ascendantAdult';
    var limit = POLICY.giftDeductions[relation];
    var isAscendant = relation === 'ascendantAdult' || relation === 'ascendantMinor';

    var current = Math.max(0, numOf(raw.current)) * 10000;   // 이번 증여
    var prev = Math.max(0, numOf(raw.prev)) * 10000;         // 10년 내 같은 관계 사전 증여
    var mbType = raw.marriageBirth || 'none';
    var eligibleMarriage = isAscendant && (mbType === 'marriage' || mbType === 'birth');
    var usedMarriage = clamp(numOf(raw.usedMarriage) || 0, 0, 100000) * 10000;
    var selfReport = raw.selfReport !== false;

    var G = current + prev;
    var basicDed = Math.min(limit, G);
    var marriageTotalUsed = Math.min(POLICY.marriageCap, usedMarriage);
    var marriageNew = 0;
    if (eligibleMarriage) {
      var room = Math.max(0, POLICY.marriageCap - marriageTotalUsed);
      marriageNew = Math.min(room, Math.max(0, G - basicDed - marriageTotalUsed));
    }
    var marriageDed = marriageTotalUsed + marriageNew;
    var totalDed = Math.min(G, basicDed + marriageDed);
    var taxBase = Math.max(0, G - totalDed);
    if (taxBase < POLICY.minimumTaxBase) taxBase = 0;
    var taxCalc = bracketTax(taxBase);
    var credit = selfReport ? Math.floor(taxCalc * POLICY.filingCreditRate) : 0;
    var netCum = taxCalc - credit;

    // 이전 증여(10년 내 사전 증여)에 대해 이미 냈을 것으로 보는 세액 (같은 조건·자진신고 가정)
    var prevBasicDed = Math.min(limit, prev);
    var prevMarriageDed = Math.min(marriageTotalUsed, Math.max(0, prev - prevBasicDed));
    var prevTaxBase = Math.max(0, prev - prevBasicDed - prevMarriageDed);
    if (prevTaxBase < POLICY.minimumTaxBase) prevTaxBase = 0;
    var prevTaxCalc = bracketTax(prevTaxBase);
    var prevCredit = selfReport ? Math.floor(prevTaxCalc * POLICY.filingCreditRate) : 0;
    var prevNet = prevTaxCalc - prevCredit;

    var taxNow = Math.max(0, netCum - prevNet);
    var rateInfo = bracketInfo(taxBase);
    var effectiveRate = current > 0 ? taxNow / current : 0;

    var remainingBasic = Math.max(0, limit - basicDed);
    var remainingMarriage = isAscendant ? Math.max(0, POLICY.marriageCap - marriageTotalUsed - marriageNew) : 0;
    var remainingTotal = remainingBasic + remainingMarriage;

    var reason = '';
    if (mbType !== 'none' && !isAscendant) {
      reason = '혼인·출산 증여재산공제는 직계존속(부모·조부모)에게서 받을 때만 적용돼요. 기타 친족·직계비속에게서 받은 증여에는 적용되지 않아요.';
    } else if (prev > 0 && prev < 10000000) {
      reason = '10년 내 사전 증여가 1,000만원 미만이면 과세가액 합산 대상에서 빠져요. 이 계산기는 입력한 사전 증여를 모두 합산했으니 참고하세요.';
    } else if (limit === 0) {
      reason = '친척 외 사람에게서 받은 증여는 증여재산공제가 없어요.';
    } else if (taxNow === 0) {
      reason = '이번 증여는 증여재산공제 한도 안에 들어 증여세가 없어요.';
    }

    return {
      input: { relation: relation, current: current / 10000, prev: prev / 10000, marriageBirth: mbType, usedMarriage: usedMarriage / 10000, selfReport: selfReport },
      limit: limit,
      G: G,
      basicDed: basicDed,
      marriageDed: marriageDed,
      marriageNew: marriageNew,
      eligibleMarriage: eligibleMarriage,
      totalDed: totalDed,
      taxBase: taxBase,
      rate: rateInfo.rate,
      deduction: rateInfo.deduction,
      taxCalc: taxCalc,
      credit: credit,
      netCum: netCum,
      prevTaxBase: prevTaxBase,
      prevNet: prevNet,
      taxNow: taxNow,
      effectiveRate: effectiveRate,
      remainingBasic: remainingBasic,
      remainingMarriage: remainingMarriage,
      remainingTotal: remainingTotal,
      reason: reason
    };
  }

  function calcInheritance(raw) {
    raw = raw || {};
    var estate = Math.max(0, numOf(raw.estate)) * 10000;
    var debt = Math.min(estate, Math.max(0, numOf(raw.debt)) * 10000);
    var taxableEstate = Math.max(0, estate - debt);
    var spouse = !!raw.spouse;
    var spouseAmt = Math.max(0, numOf(raw.spouseAmt)) * 10000;
    var children = Math.round(clamp(numOf(raw.children) || 0, 0, 20));
    var finNet = Math.max(0, numOf(raw.finNet)) * 10000;
    var selfReport = raw.selfReport !== false;

    var personal = POLICY.inheritance.baseDeduction + children * POLICY.inheritance.childDeduction;
    var lump = Math.max(personal, POLICY.inheritance.lumpSum);
    var spouseDed = 0;
    if (spouse) {
      var base = spouseAmt > 0 ? spouseAmt : POLICY.inheritance.spouseMin;
      spouseDed = Math.min(POLICY.inheritance.spouseMax, Math.max(POLICY.inheritance.spouseMin, base));
      spouseDed = Math.min(spouseDed, taxableEstate);
    }
    var finDed = 0;
    if (finNet > 0) {
      if (finNet <= 20000000) finDed = finNet;
      else if (finNet <= 100000000) finDed = 20000000;
      else if (finNet <= 1000000000) finDed = finNet * 0.2;
      else finDed = 200000000;
      finDed = Math.min(finDed, 200000000);
    }
    var dedSum = lump + spouseDed + finDed;
    var totalDed = Math.min(taxableEstate, dedSum);
    var taxBase = Math.max(0, taxableEstate - totalDed);
    if (taxBase < POLICY.minimumTaxBase) taxBase = 0;
    var taxCalc = bracketTax(taxBase);
    var credit = selfReport ? Math.floor(taxCalc * POLICY.filingCreditRate) : 0;
    var net = taxCalc - credit;
    var rateInfo = bracketInfo(taxBase);

    var note = '';
    if (estate === 0) note = '상속재산가액을 입력하면 바로 계산돼요.';
    else if (net === 0) note = '공제 합계가 과세가액을 덮어 상속세가 없어요.';
    else note = '배우자 상속공제는 법정상속분 한도·사전증여 합산에 따라 달라질 수 있어요.';

    return {
      input: { estate: estate / 10000, debt: debt / 10000, spouse: spouse, spouseAmt: spouseAmt / 10000, children: children, finNet: finNet / 10000, selfReport: selfReport },
      taxableEstate: taxableEstate,
      personal: personal,
      lump: lump,
      spouseDed: spouseDed,
      finDed: finDed,
      totalDed: totalDed,
      taxBase: taxBase,
      rate: rateInfo.rate,
      deduction: rateInfo.deduction,
      taxCalc: taxCalc,
      credit: credit,
      net: net,
      effectiveRate: estate > 0 ? net / estate : 0,
      note: note
    };
  }

  /* ------------------------------------------------------------------ *
   *  DOM : 탭 · 스텝
   * ------------------------------------------------------------------ */
  var state = { tab: 'gift', giftStep: 1, inheritStep: 1 };

  function setTab(tab) {
    state.tab = tab;
    $all('.pill-tab').forEach(function (btn) {
      var on = btn.getAttribute('data-tab') === tab;
      btn.classList.toggle('is-on', on);
      btn.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    ['gift', 'inherit', 'limits'].forEach(function (t) {
      var p = document.getElementById('panel-' + t);
      if (p) p.hidden = (t !== tab);
    });
    var rg = document.getElementById('result-gift');
    var ri = document.getElementById('result-inherit');
    if (rg) rg.hidden = (tab !== 'gift');
    if (ri) ri.hidden = (tab !== 'inherit');
    var mid = document.getElementById('coupang-mid-slot');
    if (mid) mid.hidden = (tab === 'limits') || mid.getAttribute('data-slot-state') !== 'active';
  }

  function setStep(prefix, n) {
    var max = 3;
    n = clamp(n, 1, max);
    if (prefix === 'gift') state.giftStep = n; else state.inheritStep = n;
    $all('#' + prefix + '-steps .step-pill').forEach(function (pill) {
      var sn = Number(pill.getAttribute('data-step'));
      pill.classList.toggle('is-on', sn === n);
      pill.classList.toggle('is-done', sn < n);
      pill.setAttribute('aria-current', sn === n ? 'step' : 'false');
    });
    $all('.' + prefix + '-pane').forEach(function (pane) {
      pane.hidden = Number(pane.getAttribute('data-pane')) !== n;
    });
    var prev = document.getElementById(prefix + '-prev');
    var next = document.getElementById(prefix + '-next');
    var submit = document.getElementById(prefix + '-submit');
    if (prev) prev.hidden = (n === 1);
    if (next) next.hidden = (n === max);
    if (submit) submit.hidden = (n !== max);
  }

  /* ------------------------------------------------------------------ *
   *  DOM : 폼 읽기 · 렌더
   * ------------------------------------------------------------------ */
  function readGift() {
    var checked = $('input[name="gift-relation"]:checked');
    return {
      relation: checked ? checked.value : 'ascendantAdult',
      current: $('#gift-current') ? $('#gift-current').value : 0,
      prev: $('#gift-prev') ? $('#gift-prev').value : 0,
      marriageBirth: $('#gift-marriage') ? $('#gift-marriage').value : 'none',
      usedMarriage: $('#gift-used-marriage') ? $('#gift-used-marriage').value : 0,
      selfReport: $('#gift-selfreport') ? $('#gift-selfreport').checked : true
    };
  }
  function readInherit() {
    return {
      estate: $('#inh-estate') ? $('#inh-estate').value : 0,
      debt: $('#inh-debt') ? $('#inh-debt').value : 0,
      spouse: $('#inh-spouse') ? $('#inh-spouse').checked : false,
      spouseAmt: $('#inh-spouse-amt') ? $('#inh-spouse-amt').value : 0,
      children: $('#inh-children') ? $('#inh-children').value : 0,
      finNet: $('#inh-fin') ? $('#inh-fin').value : 0,
      selfReport: $('#inh-selfreport') ? $('#inh-selfreport').checked : true
    };
  }
  function setText(sel, text) { var el = $(sel); if (el) el.textContent = text; }

  function renderGift() {
    var res = calcGift(readGift());

    var badge = $('#gift-badge');
    if (badge) {
      if (res.input.current <= 0) { badge.textContent = '금액을 입력하세요'; badge.className = 'badge'; }
      else if (res.taxNow === 0) { badge.textContent = '증여세 없음 · 공제 한도 이내'; badge.className = 'badge badge-good'; }
      else { badge.textContent = '증여세 과세 · ' + pctStr(res.effectiveRate) + ' 실효'; badge.className = 'badge badge-tax'; }
    }
    setText('#gift-now', fmtWon(res.taxNow));
    setText('#gift-now-sub', res.input.current > 0
      ? (res.input.relation ? POLICY.relationLabels[res.input.relation] + ' · ' + fmtMan(res.input.current) + ' 증여 기준' : '')
      : '이번 증여 재산가액을 입력하면 바로 계산돼요.');

    setText('#gr-total', fmtWon(res.G));
    setText('#gr-basic', '−' + fmtWon(res.basicDed));
    setText('#gr-marriage', '−' + fmtWon(res.marriageDed));
    var mRow = $('#gr-marriage-row');
    if (mRow) mRow.hidden = !(res.marriageDed > 0 || res.input.marriageBirth !== 'none');
    setText('#gr-base', fmtWon(res.taxBase));
    setText('#gr-rate', res.taxBase > 0 ? pctStr(res.rate) + ' (누진공제 ' + fmtWon(res.deduction) + ')' : '0%');
    setText('#gr-calc', fmtWon(res.taxCalc));
    setText('#gr-credit', '−' + fmtWon(res.credit));
    var cRow = $('#gr-credit-row'); if (cRow) cRow.hidden = !res.input.selfReport;
    setText('#gr-cum', fmtWon(res.netCum));
    setText('#gr-prior', '−' + fmtWon(res.prevNet));
    var pRow = $('#gr-prior-row'); if (pRow) pRow.hidden = !(res.input.prev > 0);
    setText('#gr-add', fmtWon(res.taxNow));

    setText('#gift-remain-basic', fmtWon(res.remainingBasic));
    setText('#gift-remain-marriage', res.input.relation === 'ascendantAdult' || res.input.relation === 'ascendantMinor' ? fmtWon(res.remainingMarriage) : '—');
    setText('#gift-remain-total', fmtWon(res.remainingTotal));

    setText('#gift-reason', res.reason || '2027년 기준 증여재산공제와 세율을 적용했어요.');
    var reasonBox = $('#gift-reason');
    if (reasonBox) reasonBox.classList.toggle('is-warn', !!res.reason && res.taxNow > 0);
  }

  function renderInherit() {
    var res = calcInheritance(readInherit());

    var badge = $('#inh-badge');
    if (badge) {
      if (res.input.estate <= 0) { badge.textContent = '금액을 입력하세요'; badge.className = 'badge'; }
      else if (res.net === 0) { badge.textContent = '상속세 없음 · 공제 한도 이내'; badge.className = 'badge badge-good'; }
      else { badge.textContent = '상속세 과세 · ' + pctStr(res.effectiveRate) + ' 실효'; badge.className = 'badge badge-tax'; }
    }
    setText('#inh-now', fmtWon(res.net));
    setText('#inh-now-sub', res.input.estate > 0 ? '상속재산 ' + fmtMan(res.input.estate) + ' 기준 · 참고용 모의계산' : '상속재산가액을 입력하면 바로 계산돼요.');

    setText('#ir-estate', fmtWon(res.input.estate * 10000));
    setText('#ir-debt', '−' + fmtWon(res.input.debt * 10000));
    setText('#ir-taxable-estate', fmtWon(res.taxableEstate));
    setText('#ir-personal', fmtWon(res.personal));
    setText('#ir-lump', fmtWon(res.lump));
    setText('#ir-spouse', '−' + fmtWon(res.spouseDed));
    var sRow = $('#ir-spouse-row'); if (sRow) sRow.hidden = !res.input.spouse;
    setText('#ir-fin', '−' + fmtWon(res.finDed));
    var fRow = $('#ir-fin-row'); if (fRow) fRow.hidden = !(res.input.finNet > 0);
    setText('#ir-ded-total', fmtWon(res.totalDed));
    setText('#ir-base', fmtWon(res.taxBase));
    setText('#ir-rate', res.taxBase > 0 ? pctStr(res.rate) + ' (누진공제 ' + fmtWon(res.deduction) + ')' : '0%');
    setText('#ir-calc', fmtWon(res.taxCalc));
    setText('#ir-credit', '−' + fmtWon(res.credit));
    var icRow = $('#ir-credit-row'); if (icRow) icRow.hidden = !res.input.selfReport;
    setText('#ir-net', fmtWon(res.net));
    setText('#inh-remain', fmtWon(res.totalDed));
    setText('#inh-note', res.note);
  }

  function render() { renderGift(); renderInherit(); }

  /* 공유 링크 */
  function setUrlQuery() {
    if (!history.replaceState) return;
    var g = readGift(), i = readInherit();
    var q = 'tab=' + encodeURIComponent(state.tab) +
      '&gr=' + encodeURIComponent(g.relation) + '&gc=' + Math.round(numOf(g.current)) + '&gp=' + Math.round(numOf(g.prev)) +
      '&gm=' + encodeURIComponent(g.marriageBirth) + '&gu=' + Math.round(numOf(g.usedMarriage)) +
      '&ie=' + Math.round(numOf(i.estate)) + '&id=' + Math.round(numOf(i.debt)) + '&is=' + (i.spouse ? '1' : '0') +
      '&isa=' + Math.round(numOf(i.spouseAmt)) + '&ic=' + Math.round(numOf(i.children)) + '&ifn=' + Math.round(numOf(i.finNet));
    try { history.replaceState(null, '', '?' + q + location.hash); } catch (e) { /* ignore */ }
  }
  function setVal(sel, v) { var el = $(sel); if (el && v != null) el.value = v; }
  function applyQuery() {
    var p = new URLSearchParams(location.search);
    if (!p.toString()) return;
    if (p.has('tab')) state.tab = p.get('tab');
    var rel = p.get('gr');
    if (rel) { var r = $('input[name="gift-relation"][value="' + rel.replace(/"/g, '') + '"]'); if (r) r.checked = true; }
    if (p.has('gc')) setVal('#gift-current', p.get('gc'));
    if (p.has('gp')) setVal('#gift-prev', p.get('gp'));
    if (p.has('gm')) setVal('#gift-marriage', p.get('gm'));
    if (p.has('gu')) setVal('#gift-used-marriage', p.get('gu'));
    if (p.has('ie')) setVal('#inh-estate', p.get('ie'));
    if (p.has('id')) setVal('#inh-debt', p.get('id'));
    if (p.has('is')) { var sp = $('#inh-spouse'); if (sp) sp.checked = p.get('is') === '1'; }
    if (p.has('isa')) setVal('#inh-spouse-amt', p.get('isa'));
    if (p.has('ic')) setVal('#inh-children', p.get('ic'));
    if (p.has('ifn')) setVal('#inh-fin', p.get('ifn'));
  }
  function resetGift() {
    var r = $('input[name="gift-relation"][value="ascendantAdult"]'); if (r) r.checked = true;
    setVal('#gift-current', 5000);
    setVal('#gift-prev', 0);
    setVal('#gift-marriage', 'none');
    setVal('#gift-used-marriage', 0);
    var s = $('#gift-selfreport'); if (s) s.checked = true;
    render(); setUrlQuery();
  }
  function resetInherit() {
    setVal('#inh-estate', 100000);
    setVal('#inh-debt', 0);
    var sp = $('#inh-spouse'); if (sp) sp.checked = true;
    setVal('#inh-spouse-amt', 0);
    setVal('#inh-children', 1);
    setVal('#inh-fin', 0);
    var s = $('#inh-selfreport'); if (s) s.checked = true;
    render(); setUrlQuery();
  }

  function toast(msg) {
    var el = $('#toast'); if (!el) return;
    el.textContent = msg; el.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { el.hidden = true; }, 2200);
  }
  function copyText(text, done) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { toast(done); }, function () { fallbackCopy(text, done); });
    } else { fallbackCopy(text, done); }
  }
  function fallbackCopy(text, done) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text; ta.setAttribute('readonly', '');
      ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      document.execCommand('copy'); document.body.removeChild(ta);
      toast(done);
    } catch (e) { toast('복사에 실패했어요. 직접 선택해 복사해 주세요.'); }
  }
  function giftSummary() {
    var res = calcGift(readGift());
    return [
      '2027 증여세 모의계산 — 증여나침반',
      POLICY.relationLabels[res.input.relation] + ' · 이번 증여 ' + fmtMan(res.input.current) + (res.input.prev > 0 ? ' · 10년 합산 ' + fmtMan(res.input.prev) : ''),
      '합산 증여재산가액 ' + fmtWon(res.G) + ' − 공제 ' + fmtWon(res.totalDed) + ' = 과세표준 ' + fmtWon(res.taxBase),
      '산출세액 ' + fmtWon(res.taxCalc) + ' − 신고세액공제 ' + fmtWon(res.credit) + ' → 이번 증여 추가 납부세액 ' + fmtWon(res.taxNow),
      '남은 비과세 한도 ' + fmtWon(res.remainingTotal)
    ].join('\n');
  }
  function inheritSummary() {
    var res = calcInheritance(readInherit());
    return [
      '2027 상속세 모의계산 — 증여나침반',
      '상속재산 ' + fmtMan(res.input.estate) + ' − 채무 ' + fmtMan(res.input.debt) + ' = 과세가액 ' + fmtWon(res.taxableEstate),
      '공제 합계 ' + fmtWon(res.totalDed) + ' → 과세표준 ' + fmtWon(res.taxBase),
      '산출세액 ' + fmtWon(res.taxCalc) + ' − 신고세액공제 ' + fmtWon(res.credit) + ' → 납부세액 ' + fmtWon(res.net)
    ].join('\n');
  }

  /* 배너 슬롯 렌더 */
  function renderSlots() {
    var kit = CFG.paidKit || {};
    var kitSlot = document.getElementById('paid-kit-slot');
    if (kitSlot) {
      if (kit.enabled && kit.url) {
        kitSlot.hidden = false;
        kitSlot.setAttribute('data-slot-state', 'active');
        var bullets = Array.isArray(kit.bullets) && kit.bullets.length
          ? '<ul class="promo-bullets">' + kit.bullets.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul>' : '';
        kitSlot.innerHTML =
          '<aside class="promo-card promo-kit" id="paid-kit-card" aria-label="' + esc(kit.title || '연결 배너') + '">' +
            '<div class="promo-body">' +
              '<span class="promo-badge">' + esc(kit.badge || '추천') + '</span>' +
              '<h3 class="promo-title">' + esc(kit.title || '') + '</h3>' +
              '<p class="promo-desc">' + esc(kit.description || '') + '</p>' + bullets +
              (kit.note ? '<p class="promo-note">' + esc(kit.note) + '</p>' : '') +
            '</div>' +
            '<div class="promo-action">' +
              (kit.priceLabel ? '<p class="promo-price"><span>' + esc(kit.priceLabel) + '</span></p>' : '') +
              (kit.priceNote ? '<p class="promo-price-note">' + esc(kit.priceNote) + '</p>' : '') +
              '<a class="btn btn-primary" id="paid-kit-cta" href="' + esc(kit.url) + '" target="_blank" rel="' + esc(kit.rel || 'noopener') + '">' + esc(kit.ctaLabel || '보러 가기') + '</a>' +
            '</div>' +
          '</aside>';
      } else {
        kitSlot.hidden = true; kitSlot.setAttribute('data-slot-state', 'off'); kitSlot.innerHTML = '';
      }
    }

    var cp = CFG.coupangBanner || {};
    var cpSlot = document.getElementById('coupang-banner-slot');
    if (cpSlot) {
      if (cp.enabled && cp.url) {
        cpSlot.hidden = false; cpSlot.setAttribute('data-slot-state', 'active');
        cpSlot.innerHTML =
          '<aside class="promo-card promo-coupang" id="coupang-banner" aria-label="' + esc(cp.title || '쿠팡 파트너스 배너') + '">' +
            (cp.imageUrl ? '<img class="promo-image" src="' + esc(cp.imageUrl) + '" alt="" loading="lazy">' : '') +
            '<div class="promo-body">' +
              '<span class="promo-badge promo-badge-coupang">' + esc(cp.badge || '쿠팡 파트너스') + '</span>' +
              '<h3 class="promo-title">' + esc(cp.title || '') + '</h3>' +
              '<p class="promo-desc">' + esc(cp.description || '') + '</p>' +
              '<p class="promo-disclosure" id="coupang-disclosure">' + esc(cp.disclosure || '') + '</p>' +
            '</div>' +
            '<div class="promo-action"><a class="btn btn-primary" id="coupang-cta" href="' + esc(cp.url) + '" target="_blank" rel="noopener sponsored" data-goatcounter-click="coupang:gift-tax-calc-bottom">' + esc(cp.ctaLabel || '보러 가기') + '</a></div>' +
          '</aside>';
      } else {
        cpSlot.hidden = true; cpSlot.setAttribute('data-slot-state', 'off'); cpSlot.innerHTML = '';
      }
    }

    var cm = CFG.coupangMidBanner || {};
    var cmSlot = document.getElementById('coupang-mid-slot');
    if (cmSlot) {
      if (cm.enabled && cm.url) {
        cmSlot.hidden = false; cmSlot.setAttribute('data-slot-state', 'active');
        cmSlot.innerHTML =
          '<a class="tip-pick" id="coupang-mid-card" href="' + esc(cm.url) + '" target="_blank" rel="noopener sponsored" data-goatcounter-click="coupang:gift-tax-calc-mid">' +
            (cm.kicker ? '<span class="tip-pick-kicker">' + esc(cm.kicker) + '</span>' : '') +
            '<span class="tip-pick-title">' + esc(cm.title || '') + '</span>' +
            '<span class="tip-pick-desc">' + esc(cm.description || '') + '</span>' +
            '<span class="tip-pick-more" id="coupang-mid-cta">' + esc(cm.ctaLabel || '자세히 보기') + ' <span aria-hidden="true">→</span></span>' +
            '<span class="tip-pick-foot"><span class="tip-pick-partner">쿠팡 파트너스</span><span id="coupang-mid-disclosure">' + esc(cm.disclosure || '') + '</span></span>' +
          '</a>';
      } else {
        cmSlot.hidden = true; cmSlot.setAttribute('data-slot-state', 'off'); cmSlot.innerHTML = '';
      }
    }
  }

  function init() {
    if (!$('#gift-form')) return;
    applyQuery();

    $all('.pill-tab').forEach(function (btn) {
      btn.addEventListener('click', function () { setTab(btn.getAttribute('data-tab')); setUrlQuery(); });
    });

    $all('#gift-steps .step-pill').forEach(function (pill) {
      pill.addEventListener('click', function () { setStep('gift', Number(pill.getAttribute('data-step'))); });
    });
    $all('#inherit-steps .step-pill').forEach(function (pill) {
      pill.addEventListener('click', function () { setStep('inherit', Number(pill.getAttribute('data-step'))); });
    });

    ['gift', 'inherit'].forEach(function (prefix) {
      var prev = document.getElementById(prefix + '-prev');
      var next = document.getElementById(prefix + '-next');
      var submit = document.getElementById(prefix + '-submit');
      if (prev) prev.addEventListener('click', function () { setStep(prefix, (prefix === 'gift' ? state.giftStep : state.inheritStep) - 1); });
      if (next) next.addEventListener('click', function () { setStep(prefix, (prefix === 'gift' ? state.giftStep : state.inheritStep) + 1); });
      if (submit) submit.addEventListener('click', function () {
        var target = document.getElementById('result-' + prefix);
        if (target && target.scrollIntoView) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    });

    $all('.chip-btn[data-gift-current]').forEach(function (btn) {
      btn.addEventListener('click', function () { setVal('#gift-current', btn.getAttribute('data-gift-current')); render(); setUrlQuery(); });
    });
    $all('.chip-btn[data-gift-prev]').forEach(function (btn) {
      btn.addEventListener('click', function () { setVal('#gift-prev', btn.getAttribute('data-gift-prev')); render(); setUrlQuery(); });
    });
    $all('.chip-btn[data-inh-estate]').forEach(function (btn) {
      btn.addEventListener('click', function () { setVal('#inh-estate', btn.getAttribute('data-inh-estate')); render(); setUrlQuery(); });
    });

    var gf = $('#gift-form');
    if (gf) {
      gf.addEventListener('submit', function (e) { e.preventDefault(); render(); setUrlQuery(); });
      gf.addEventListener('input', function () { render(); setUrlQuery(); });
      gf.addEventListener('change', function () { render(); setUrlQuery(); });
    }
    var inf = $('#inherit-form');
    if (inf) {
      inf.addEventListener('submit', function (e) { e.preventDefault(); render(); setUrlQuery(); });
      inf.addEventListener('input', function () { render(); setUrlQuery(); });
      inf.addEventListener('change', function () { render(); setUrlQuery(); });
    }

    var rg = $('#gift-reset'); if (rg) rg.addEventListener('click', resetGift);
    var ri = $('#inherit-reset'); if (ri) ri.addEventListener('click', resetInherit);
    var cg = $('#copy-gift-result'); if (cg) cg.addEventListener('click', function () { copyText(giftSummary(), '증여세 결과를 복사했어요.'); });
    var ci = $('#copy-inherit-result'); if (ci) ci.addEventListener('click', function () { copyText(inheritSummary(), '상속세 결과를 복사했어요.'); });
    var linkBtn = $('#copy-link'); if (linkBtn) linkBtn.addEventListener('click', function () { copyText(location.href.split('#')[0] + location.search, '링크를 복사했어요.'); });

    renderSlots();
    setTab(state.tab);
    setStep('gift', state.giftStep);
    setStep('inherit', state.inheritStep);
    render();
  }

  window.GiftTaxCalc = {
    POLICY: POLICY,
    bracketTax: bracketTax,
    calcGift: calcGift,
    calcInheritance: calcInheritance,
    fmtWon: fmtWon
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
