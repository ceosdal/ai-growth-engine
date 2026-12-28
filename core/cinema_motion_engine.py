from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from core.cinema_audio import mix_commercial_audio, synthesize_voice_with_timings
from core.velrix_brand_renderer import ensure_velrix_emblem, load_brand

FULL_LOGO_PATH = Path("assets/brand/velrix_full_logo.png")

TEMPLATE_HTML = r"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 540px; height: 960px; overflow: hidden;
    background: #080412; color: #F8FAFC;
    font-family: 'Segoe UI', 'Inter', 'DejaVu Sans', 'Liberation Sans', system-ui, sans-serif;
    -webkit-font-smoothing: antialiased;
  }
  #stage { position: relative; width: 540px; height: 960px; overflow: hidden; }
  #bg-canvas { position: absolute; inset: 0; width: 540px; height: 960px; z-index: 1; }

  /* Ust marka seridi (Guvenli alan) */
  #topbar {
    position: absolute; top: 34px; left: 32px; right: 32px; z-index: 30;
    display: flex; align-items: center; justify-content: space-between;
  }
  .brand-pill {
    display: flex; align-items: center; gap: 10px;
    background: rgba(16, 8, 34, 0.72);
    border: 1px solid rgba(168, 85, 247, 0.45);
    backdrop-filter: blur(12px);
    padding: 7px 14px 7px 8px; border-radius: 999px;
    box-shadow: 0 8px 28px rgba(59, 7, 100, 0.45);
  }
  .brand-pill img { width: 32px; height: 32px; object-fit: contain; filter: drop-shadow(0 0 8px rgba(168,85,247,0.85)); }
  .brand-pill span { font-size: 13px; font-weight: 800; letter-spacing: 1.6px; color: #F8FAFC; }
  .live-badge {
    display: flex; align-items: center; gap: 7px;
    padding: 7px 13px; border-radius: 999px;
    background: rgba(20, 10, 38, 0.72);
    border: 1px solid rgba(216, 180, 254, 0.25);
    font-size: 11px; font-weight: 700; letter-spacing: 1.1px; color: #D8B4FE;
  }
  .live-dot { width: 8px; height: 8px; border-radius: 50%; background: #A855F7; box-shadow: 0 0 10px #A855F7; }

  /* Ilerleme cizgisi */
  #progress-wrap {
    position: absolute; top: 14px; left: 32px; right: 32px; height: 3px; z-index: 35;
    background: rgba(255,255,255,0.08); border-radius: 4px; overflow: hidden;
  }
  #progress-fill {
    height: 100%; width: 0%;
    background: linear-gradient(90deg, #6D28D9, #A855F7, #E9D5FF);
    box-shadow: 0 0 12px #A855F7;
  }

  /* Katman 1: KAOS & KANCALAR */
  #act-chaos {
    position: absolute; inset: 0; z-index: 10;
    padding: 116px 32px 240px 32px;
    display: flex; flex-direction: column; justify-content: flex-start;
  }
  .hook-kicker {
    display: inline-flex; align-items: center; gap: 8px; align-self: flex-start;
    padding: 6px 14px; border-radius: 999px;
    background: rgba(239, 68, 68, 0.16); border: 1px solid rgba(248, 113, 113, 0.55);
    color: #FCA5A5; font-size: 12px; font-weight: 800; letter-spacing: 1.2px;
    margin-bottom: 14px; text-transform: uppercase;
  }
  .hook-title {
    font-size: 36px; line-height: 1.12; font-weight: 900; letter-spacing: -0.6px;
    color: #FFFFFF; text-shadow: 0 6px 26px rgba(0,0,0,0.75);
    margin-bottom: 22px;
  }
  .hook-title .accent-red { color: #FB7185; }
  .hook-title .accent-purple {
    background: linear-gradient(90deg, #C084FC, #F5D0FE);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  }

  /* Gercekci WhatsApp / Bildirim Kartlari */
  .notif-stack { display: flex; flex-direction: column; gap: 13px; position: relative; }
  .notif-card {
    background: rgba(22, 14, 34, 0.88);
    border: 1px solid rgba(248, 113, 113, 0.34);
    border-left: 4px solid #EF4444;
    border-radius: 18px; padding: 14px 16px;
    box-shadow: 0 14px 36px rgba(0, 0, 0, 0.55), inset 0 1px 0 rgba(255,255,255,0.06);
    backdrop-filter: blur(14px);
    opacity: 0; transform: translateY(36px) scale(0.92);
  }
  .notif-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
  .notif-app { display: flex; align-items: center; gap: 8px; font-size: 12px; font-weight: 800; color: #FCA5A5; }
  .notif-badge {
    background: #EF4444; color: #fff; font-size: 10px; font-weight: 900;
    padding: 2px 7px; border-radius: 999px;
  }
  .notif-time { font-size: 11px; color: #94A3B8; font-weight: 600; }
  .notif-sender { font-size: 15px; font-weight: 800; color: #F8FAFC; margin-bottom: 3px; }
  .notif-msg { font-size: 14px; line-height: 1.35; color: #CBD5E1; }

  /* PDF/Excel Kaos Karti & Zarar Sayaci */
  .chaos-meter {
    margin-top: 18px;
    background: linear-gradient(135deg, rgba(45, 10, 28, 0.85), rgba(18, 8, 28, 0.92));
    border: 1px solid rgba(244, 63, 94, 0.5);
    border-radius: 20px; padding: 16px 20px;
    display: flex; align-items: center; justify-content: space-between;
    box-shadow: 0 16px 38px rgba(136, 19, 55, 0.35);
  }
  .chaos-meter-label { font-size: 12px; font-weight: 800; letter-spacing: 1px; color: #FDA4AF; text-transform: uppercase; }
  .chaos-meter-val { font-size: 28px; font-weight: 900; color: #FFFFFF; font-variant-numeric: tabular-nums; margin-top: 2px; }
  .chaos-pill-red {
    background: rgba(239, 68, 68, 0.22); border: 1px solid #F87171;
    color: #FECACA; font-size: 12px; font-weight: 800; padding: 8px 12px; border-radius: 12px;
  }

  /* Katman 2: VELRIX AI COZUM ARAYUZU (Lazerle acilir) */
  #act-velrix {
    position: absolute; inset: 0; z-index: 15;
    padding: 116px 32px 240px 32px;
    background: radial-gradient(circle at 50% 28%, rgba(109, 40, 217, 0.34), rgba(8, 4, 18, 0.96) 72%);
    clip-path: inset(0 0 100% 0);
  }
  .velrix-kicker {
    display: inline-flex; align-items: center; gap: 8px;
    padding: 6px 14px; border-radius: 999px;
    background: rgba(109, 40, 217, 0.32); border: 1px solid rgba(192, 132, 252, 0.65);
    color: #E9D5FF; font-size: 12px; font-weight: 800; letter-spacing: 1.3px;
    margin-bottom: 14px; text-transform: uppercase;
  }
  .velrix-title {
    font-size: 34px; line-height: 1.12; font-weight: 900; letter-spacing: -0.5px;
    margin-bottom: 18px; color: #FFFFFF;
  }
  .velrix-title span {
    background: linear-gradient(90deg, #A855F7, #E9D5FF, #FFFFFF);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  }

  /* 3D Glass Velrix Dashboard */
  .velrix-dash {
    background: linear-gradient(155deg, rgba(30, 14, 62, 0.88), rgba(12, 6, 26, 0.94));
    border: 1.5px solid rgba(168, 85, 247, 0.58);
    border-radius: 24px; padding: 20px;
    box-shadow: 0 24px 60px rgba(88, 28, 135, 0.48), inset 0 1px 0 rgba(255,255,255,0.16);
    position: relative; overflow: hidden;
  }
  .dash-sheen {
    position: absolute; top: -40%; left: -60%; width: 45%; height: 180%;
    background: linear-gradient(90deg, transparent, rgba(216, 180, 254, 0.16), transparent);
    transform: rotate(22deg); pointer-events: none;
  }
  .dash-top {
    display: flex; align-items: center; justify-content: space-between;
    padding-bottom: 14px; margin-bottom: 14px;
    border-bottom: 1px solid rgba(168, 85, 247, 0.25);
  }
  .dash-top-left { display: flex; align-items: center; gap: 10px; }
  .dash-top-left img { width: 30px; height: 30px; }
  .dash-name { font-size: 14px; font-weight: 800; color: #F8FAFC; }
  .dash-sub { font-size: 11px; color: #C084FC; font-weight: 700; }
  .dash-status {
    background: rgba(16, 185, 129, 0.18); border: 1px solid rgba(52, 211, 153, 0.55);
    color: #6EE7B7; font-size: 11px; font-weight: 800; padding: 5px 10px; border-radius: 999px;
  }

  .ai-rows { display: flex; flex-direction: column; gap: 11px; }
  .ai-row {
    display: flex; align-items: center; gap: 12px;
    background: rgba(18, 9, 36, 0.78);
    border: 1px solid rgba(168, 85, 247, 0.30);
    border-radius: 14px; padding: 12px 14px;
    opacity: 0; transform: translateX(-18px);
  }
  .ai-check {
    width: 28px; height: 28px; flex: 0 0 28px; border-radius: 9px;
    background: linear-gradient(135deg, #6D28D9, #A855F7);
    display: flex; align-items: center; justify-content: center;
    font-size: 15px; font-weight: 900; color: #fff;
    box-shadow: 0 0 14px rgba(168, 85, 247, 0.7);
  }
  .ai-row-title { font-size: 14px; font-weight: 800; color: #F8FAFC; }
  .ai-row-desc { font-size: 12px; color: #CBD5E1; margin-top: 2px; }

  .big-impact-card {
    margin-top: 16px;
    background: linear-gradient(135deg, rgba(109, 40, 217, 0.42), rgba(59, 7, 100, 0.72));
    border: 1.5px solid rgba(216, 180, 254, 0.55);
    border-radius: 18px; padding: 15px 18px;
    display: flex; align-items: center; justify-content: space-between;
  }
  .impact-val { font-size: 32px; font-weight: 900; letter-spacing: -0.6px; color: #FFFFFF; }
  .impact-label { font-size: 12px; font-weight: 700; color: #E9D5FF; text-transform: uppercase; letter-spacing: 0.9px; }
  .impact-ring {
    width: 58px; height: 58px; border-radius: 50%;
    background: conic-gradient(#C084FC var(--pct, 0%), rgba(255,255,255,0.12) 0%);
    display: flex; align-items: center; justify-content: center;
    box-shadow: 0 0 20px rgba(168, 85, 247, 0.6);
  }
  .impact-ring-in {
    width: 44px; height: 44px; border-radius: 50%; background: #140A26;
    display: flex; align-items: center; justify-content: center;
    font-size: 12px; font-weight: 900; color: #F5D0FE;
  }

  /* Lazer Tarama Cizgisi */
  #laser-beam {
    position: absolute; left: 0; right: 0; top: -10px; height: 6px; z-index: 25;
    background: linear-gradient(90deg, #3B0764, #A855F7, #FFFFFF, #A855F7, #3B0764);
    box-shadow: 0 0 22px 8px rgba(168, 85, 247, 0.95), 0 0 60px 22px rgba(109, 40, 217, 0.75);
    opacity: 0;
  }

  /* Katman 3: IMZA VELRIX AI OUTRO */
  #act-outro {
    position: absolute; inset: 0; z-index: 28;
    background: radial-gradient(circle at 50% 42%, rgba(109, 40, 217, 0.42), rgba(8, 4, 18, 0.98) 68%);
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    padding: 40px 36px; text-align: center;
    opacity: 0; pointer-events: none;
  }
  #outro-logo {
    width: 340px; max-height: 340px; object-fit: contain;
    filter: drop-shadow(0 0 36px rgba(168, 85, 247, 0.75));
    transform: scale(0.84);
  }
  .outro-line {
    width: 110px; height: 4px; border-radius: 4px; margin: 22px 0 18px 0;
    background: linear-gradient(90deg, #6D28D9, #E9D5FF, #6D28D9);
    box-shadow: 0 0 16px #A855F7;
  }
  .outro-tagline { font-size: 17px; font-weight: 700; color: #D8B4FE; letter-spacing: 0.4px; margin-bottom: 18px; }
  .outro-cta {
    background: linear-gradient(135deg, #6D28D9, #9333EA);
    border: 1.5px solid rgba(233, 213, 255, 0.75);
    padding: 15px 26px; border-radius: 18px;
    font-size: 19px; font-weight: 900; color: #FFFFFF;
    box-shadow: 0 12px 36px rgba(147, 51, 234, 0.65);
    margin-bottom: 16px;
  }
  .outro-handle { font-size: 14px; font-weight: 700; color: #CBD5E1; letter-spacing: 1px; }

  /* Kelime-Kelime Senkron Altyazi (TikTok/Reels Guvenli Alan) */
  #caption-dock {
    position: absolute; left: 26px; right: 26px; bottom: 138px; z-index: 40;
    display: flex; justify-content: center; pointer-events: none;
  }
  #caption-box {
    background: rgba(10, 5, 22, 0.84);
    border: 1.5px solid rgba(168, 85, 247, 0.55);
    border-radius: 18px; padding: 11px 18px;
    display: flex; flex-wrap: wrap; justify-content: center; gap: 6px 9px;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.7);
    backdrop-filter: blur(10px);
    max-width: 488px; opacity: 0;
  }
  .cap-word {
    font-size: 24px; font-weight: 900; letter-spacing: -0.2px;
    color: rgba(248, 250, 252, 0.62);
    padding: 2px 6px; border-radius: 8px;
    text-shadow: 0 2px 10px rgba(0,0,0,0.85);
  }
  .cap-word.active {
    color: #FFFFFF;
    background: linear-gradient(135deg, rgba(109, 40, 217, 0.92), rgba(168, 85, 247, 0.92));
    box-shadow: 0 0 18px rgba(168, 85, 247, 0.85);
    transform: scale(1.06);
  }
</style>
</head>
<body>
<div id="stage">
  <canvas id="bg-canvas" width="540" height="960"></canvas>
  <div id="progress-wrap"><div id="progress-fill"></div></div>

  <div id="topbar">
    <div class="brand-pill">
      <img id="top-logo" src="" alt="Velrix AI" />
      <span>VELRIX AI</span>
    </div>
    <div class="live-badge"><span class="live-dot"></span><span id="top-tag">ENTERPRISE AI</span></div>
  </div>

  <!-- ACT 1: KAOS -->
  <div id="act-chaos">
    <div class="hook-kicker" id="chaos-kicker">● KRİTİK SÜREÇ KAYBI</div>
    <div class="hook-title" id="chaos-title"></div>
    <div class="notif-stack" id="notif-stack"></div>
    <div class="chaos-meter" id="chaos-meter">
      <div>
        <div class="chaos-meter-label" id="meter-label">KAYIP ZAMAN / MALİYET</div>
        <div class="chaos-meter-val" id="meter-val">00:00</div>
      </div>
      <div class="chaos-pill-red" id="meter-badge">KRİTİK</div>
    </div>
  </div>

  <!-- ACT 2: VELRIX AI COZUM -->
  <div id="act-velrix">
    <div class="velrix-kicker">✦ VELRIX AI OTOMASYON MOTORU</div>
    <div class="velrix-title" id="velrix-title"></div>
    <div class="velrix-dash" id="velrix-dash">
      <div class="dash-sheen" id="dash-sheen"></div>
      <div class="dash-top">
        <div class="dash-top-left">
          <img id="dash-logo" src="" alt="" />
          <div>
            <div class="dash-name">Velrix Command Core</div>
            <div class="dash-sub" id="dash-sub">Kurum İçi Yapay Zeka Aktif</div>
          </div>
        </div>
        <div class="dash-status">● ÇÖZÜLDÜ</div>
      </div>
      <div class="ai-rows" id="ai-rows"></div>
      <div class="big-impact-card">
        <div>
          <div class="impact-label" id="impact-label">VELRIX HIZ KAZANCI</div>
          <div class="impact-val" id="impact-val">4 SAAT → 8 SN</div>
        </div>
        <div class="impact-ring" id="impact-ring"><div class="impact-ring-in" id="impact-pct">0%</div></div>
      </div>
    </div>
  </div>

  <div id="laser-beam"></div>

  <!-- ACT 3: OUTRO -->
  <div id="act-outro">
    <img id="outro-logo" src="" alt="Velrix AI" />
    <div class="outro-line"></div>
    <div class="outro-tagline" id="outro-tagline"></div>
    <div class="outro-cta" id="outro-cta"></div>
    <div class="outro-handle" id="outro-handle"></div>
  </div>

  <!-- KELIME KELIME ALTYAZI -->
  <div id="caption-dock"><div id="caption-box"></div></div>
</div>

<script>
let CFG = null;
let CANVAS = null;
let CTX = null;
let CHUNKS = [];

function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
function easeOutCubic(x) { return 1 - Math.pow(1 - clamp(x, 0, 1), 3); }
function easeInOutCubic(x) {
  x = clamp(x, 0, 1);
  return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
}
function easeOutBack(x) {
  x = clamp(x, 0, 1);
  const c1 = 1.70158, c3 = c1 + 1;
  return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2);
}

window.initCommercial = function(cfg) {
  CFG = cfg;
  CANVAS = document.getElementById('bg-canvas');
  CTX = CANVAS.getContext('2d');

  document.getElementById('top-logo').src = cfg.emblem_uri;
  document.getElementById('dash-logo').src = cfg.emblem_uri;
  document.getElementById('outro-logo').src = cfg.full_logo_uri;
  document.getElementById('top-tag').textContent = cfg.top_tag || 'ENTERPRISE AI';

  document.getElementById('chaos-kicker').textContent = '● ' + (cfg.chaos_kicker || 'KURUMSAL KAOS');
  document.getElementById('chaos-title').innerHTML = cfg.chaos_title_html;
  document.getElementById('meter-label').textContent = cfg.meter_label || 'KAYIP ZAMAN';
  document.getElementById('meter-badge').textContent = cfg.meter_badge || 'KRİTİK';

  const stack = document.getElementById('notif-stack');
  stack.innerHTML = '';
  (cfg.chaos_cards || []).forEach((c, idx) => {
    const el = document.createElement('div');
    el.className = 'notif-card';
    el.id = 'nc-' + idx;
    el.innerHTML = `
      <div class="notif-head">
        <div class="notif-app"><span>${c.app || 'WhatsApp'}</span><span class="notif-badge">${c.badge || '!'}</span></div>
        <div class="notif-time">${c.time || 'şimdi'}</div>
      </div>
      <div class="notif-sender">${c.sender || ''}</div>
      <div class="notif-msg">${c.msg || ''}</div>
    `;
    stack.appendChild(el);
  });

  document.getElementById('velrix-title').innerHTML = cfg.velrix_title_html;
  document.getElementById('dash-sub').textContent = cfg.dash_sub || 'Belgeler & Onay Akışları Senkronize';
  document.getElementById('impact-label').textContent = cfg.impact_label || 'VELRIX ETKİSİ';
  document.getElementById('impact-val').textContent = cfg.impact_val || '4 SAAT → 8 SN';

  const rows = document.getElementById('ai-rows');
  rows.innerHTML = '';
  (cfg.velrix_rows || []).forEach((r, idx) => {
    const el = document.createElement('div');
    el.className = 'ai-row';
    el.id = 'ar-' + idx;
    el.innerHTML = `
      <div class="ai-check">✓</div>
      <div>
        <div class="ai-row-title">${r.title || ''}</div>
        <div class="ai-row-desc">${r.desc || ''}</div>
      </div>
    `;
    rows.appendChild(el);
  });

  document.getElementById('outro-tagline').textContent = cfg.tagline || 'Kurumsal Kaosa Son. Saniyeler İçinde Netlik.';
  document.getElementById('outro-cta').textContent = cfg.cta_text || "Demo için yoruma 'VELRIX' yaz";
  document.getElementById('outro-handle').textContent = (cfg.handle || '@velrixai') + '  •  ' + (cfg.website || 'velrixai.com');

  // Kelimeleri 3'erli vurucu gruplara bol
  CHUNKS = [];
  const words = cfg.word_timings || [];
  for (let i = 0; i < words.length; i += 3) {
    const group = words.slice(i, i + 3);
    if (group.length) {
      CHUNKS.push({
        start: group[0].start,
        end: group[group.length - 1].end,
        words: group
      });
    }
  }
  window.renderAt(0);
};

function drawBackground(t, laserP) {
  const ctx = CTX;
  const W = 540, H = 960;
  ctx.fillStyle = '#080412';
  ctx.fillRect(0, 0, W, H);

  // Hareketli metalik koyu mor isik bulutlari
  const orbs = [
    { x: 110 + Math.sin(t * 0.7) * 55, y: 210 + Math.cos(t * 0.5) * 45, r: 290, col: 'rgba(59, 7, 100, 0.65)' },
    { x: 430 + Math.cos(t * 0.6) * 50, y: 660 + Math.sin(t * 0.8) * 55, r: 320, col: 'rgba(109, 40, 217, 0.42)' },
    { x: 270 + Math.sin(t * 0.9) * 40, y: 420 + Math.cos(t * 0.7) * 40, r: 220, col: `rgba(168, 85, 247, ${0.18 + laserP * 0.25})` },
  ];
  for (const o of orbs) {
    const g = ctx.createRadialGradient(o.x, o.y, 10, o.x, o.y, o.r);
    g.addColorStop(0, o.col);
    g.addColorStop(1, 'rgba(8, 4, 18, 0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);
  }

  // 3D perspektif teknoloji izgarasi
  ctx.save();
  ctx.strokeStyle = 'rgba(168, 85, 247, 0.09)';
  ctx.lineWidth = 1;
  const shift = (t * 28) % 48;
  for (let y = 0; y < H + 48; y += 48) {
    ctx.beginPath();
    ctx.moveTo(0, y + shift);
    ctx.lineTo(W, y + shift);
    ctx.stroke();
  }
  for (let x = 0; x < W + 48; x += 48) {
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, H);
    ctx.stroke();
  }

  // Yukselip parlayan mikro ametist parcaciklari
  for (let i = 0; i < 34; i++) {
    const px = ((i * 73.1 + Math.sin(t * 0.6 + i) * 26) % W + W) % W;
    const py = ((H - ((t * (22 + (i % 5) * 9) + i * 47.3) % H)) + H) % H;
    const rad = 1.2 + (i % 3) * 0.9;
    const alpha = 0.25 + 0.55 * (0.5 + 0.5 * Math.sin(t * 2.5 + i));
    ctx.fillStyle = `rgba(216, 180, 254, ${alpha.toFixed(2)})`;
    ctx.beginPath();
    ctx.arc(px, py, rad, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

window.renderAt = function(t) {
  if (!CFG) return;
  const total = CFG.total_dur;
  const body = CFG.body_dur;
  const laserStart = CFG.laser_start;
  const laserEnd = CFG.laser_end;

  document.getElementById('progress-fill').style.width = (clamp(t / total, 0, 1) * 100).toFixed(2) + '%';

  const laserRaw = clamp((t - laserStart) / Math.max(0.1, laserEnd - laserStart), 0, 1);
  const laserP = easeInOutCubic(laserRaw);
  drawBackground(t, Math.sin(laserRaw * Math.PI));

  // --- ACT 1: Kaos kartlari + canli sayac ---
  const actChaos = document.getElementById('act-chaos');
  const cards = CFG.chaos_cards || [];
  cards.forEach((c, idx) => {
    const el = document.getElementById('nc-' + idx);
    if (!el) return;
    const startT = c.appear_at;
    const p = easeOutBack((t - startT) / 0.42);
    const op = clamp((t - startT) / 0.18, 0, 1);
    // Hafif panik titresimi
    const jitter = (t > startT + 0.35 && t < laserStart) ? Math.sin(t * 26 + idx * 2) * 1.4 : 0;
    el.style.opacity = op.toFixed(3);
    el.style.transform = `translate(${jitter.toFixed(2)}px, ${((1 - p) * 34).toFixed(2)}px) scale(${(0.92 + 0.08 * p).toFixed(4)})`;
  });

  // Canli artan zarar / saat sayaci
  const meterP = easeOutCubic(clamp(t / Math.max(1.0, laserStart), 0, 1));
  const mVal = document.getElementById('meter-val');
  if (CFG.meter_mode === 'money') {
    const amount = Math.round(meterP * (CFG.meter_target || 1420000));
    mVal.textContent = '-' + amount.toLocaleString('tr-TR') + ' TL';
  } else if (CFG.meter_mode === 'hours') {
    const mins = Math.round(meterP * (CFG.meter_target || 240));
    const hh = String(Math.floor(mins / 60)).padStart(2, '0');
    const mm = String(mins % 60).padStart(2, '0');
    const ss = String(Math.floor((t * 37) % 60)).padStart(2, '0');
    mVal.textContent = `${hh}:${mm}:${ss}`;
  } else {
    const cnt = Math.max(1, Math.round(meterP * (CFG.meter_target || 63)));
    mVal.textContent = `${cnt} BEKLEYEN KRİZ`;
  }

  // Lazer gecisi: Act 1 yukaridan silinir, Act 2 yukaridan acilir
  const actVelrix = document.getElementById('act-velrix');
  const beam = document.getElementById('laser-beam');
  if (t < laserStart) {
    actChaos.style.clipPath = 'inset(0 0 0 0)';
    actVelrix.style.clipPath = 'inset(0 0 100% 0)';
    beam.style.opacity = '0';
  } else if (t <= laserEnd) {
    const pct = (laserP * 100).toFixed(2);
    const rem = ((1 - laserP) * 100).toFixed(2);
    actChaos.style.clipPath = `inset(${pct}% 0 0 0)`;
    actVelrix.style.clipPath = `inset(0 0 ${rem}% 0)`;
    beam.style.top = (laserP * 960 - 3).toFixed(1) + 'px';
    beam.style.opacity = Math.sin(laserRaw * Math.PI).toFixed(3);
  } else {
    actChaos.style.clipPath = 'inset(100% 0 0 0)';
    actVelrix.style.clipPath = 'inset(0 0 0 0)';
    beam.style.opacity = '0';
  }

  // --- ACT 2: Velrix Dashboard animasyonlari ---
  const vLocal = Math.max(0, t - (laserStart + 0.25));
  const dash = document.getElementById('velrix-dash');
  const tilt = (1 - easeOutCubic(vLocal / 0.7)) * 7;
  dash.style.transform = `perspective(900px) rotateX(${tilt.toFixed(2)}deg) scale(${(0.95 + 0.05 * easeOutCubic(vLocal / 0.6)).toFixed(4)})`;
  const sheenX = -60 + ((vLocal * 70) % 220);
  document.getElementById('dash-sheen').style.left = sheenX.toFixed(1) + '%';

  (CFG.velrix_rows || []).forEach((_, idx) => {
    const el = document.getElementById('ar-' + idx);
    if (!el) return;
    const rp = easeOutCubic((vLocal - idx * 0.45) / 0.42);
    el.style.opacity = clamp(rp, 0, 1).toFixed(3);
    el.style.transform = `translateX(${((1 - rp) * -22).toFixed(2)}px)`;
  });

  const ringP = easeOutCubic(clamp((vLocal - 0.5) / 1.4, 0, 1));
  const pctNum = Math.round(ringP * (CFG.impact_pct || 98));
  document.getElementById('impact-ring').style.setProperty('--pct', pctNum + '%');
  document.getElementById('impact-pct').textContent = pctNum + '%';

  // --- ACT 3: OUTRO (Son ~2.6 sn) ---
  const outro = document.getElementById('act-outro');
  const topbar = document.getElementById('topbar');
  const outroP = clamp((t - (body - 0.15)) / 0.45, 0, 1);
  if (outroP > 0) {
    const ep = easeOutCubic(outroP);
    outro.style.opacity = ep.toFixed(3);
    topbar.style.opacity = (1 - ep).toFixed(3);
    document.getElementById('outro-logo').style.transform = `scale(${(0.84 + 0.16 * ep).toFixed(4)})`;
  } else {
    outro.style.opacity = '0';
    topbar.style.opacity = '1';
  }

  // --- KELIME KELIME SENKRON ALTYAZI ---
  const capBox = document.getElementById('caption-box');
  if (t >= body - 0.1) {
    capBox.style.opacity = '0';
  } else {
    let activeChunk = null;
    for (const ch of CHUNKS) {
      if (t >= ch.start - 0.05 && t <= ch.end + 0.25) {
        activeChunk = ch;
        break;
      }
    }
    if (!activeChunk) {
      capBox.style.opacity = '0';
    } else {
      capBox.style.opacity = '1';
      capBox.innerHTML = activeChunk.words.map(w => {
        const isOn = (t >= w.start - 0.04 && t <= w.end + 0.08);
        return `<span class="cap-word${isOn ? ' active' : ''}">${w.word}</span>`;
      }).join('');
    }
  }
};
</script>
</body>
</html>
"""


def _img_to_data_uri(path: Path) -> str:
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    ext = "png" if path.suffix.lower() == ".png" else "jpeg"
    return f"data:image/{ext};base64,{b64}"


def _build_visual_payload(script: dict[str, Any], body_dur: float, total_dur: float, word_timings: list[dict[str, Any]]) -> tuple[dict[str, Any], list[tuple[float, str]]]:
    brand = load_brand()
    profile_id = str(script.get("profile_id") or "punch_humor")
    title = str(script.get("title") or "Kurumsal süreçlerde görünmez zaman kaybı")
    scenes = script.get("scenes") or []

    emblem_path = ensure_velrix_emblem()
    full_logo = FULL_LOGO_PATH if FULL_LOGO_PATH.exists() else emblem_path

    laser_start = round(body_dur * 0.43, 2)
    laser_end = round(min(body_dur - 2.6, laser_start + 0.92), 2)

    # Profil bazli ozel sahne kartlari ve gercekci bildirimler
    if profile_id == "micro_shock_demo":
        chaos_kicker = "SATIN ALMA & PDF KAOSU"
        chaos_title_html = '14 Tedarikçi PDF\'i:<br><span class="accent-red">4 Saat</span> Excel İşkencesi'
        chaos_cards = [
            {"app": "Excel", "badge": "HATA", "time": "09:12", "sender": "Teklif_SON_v9_REVIZE.xlsx", "msg": "3 farklı birim fiyat, formül #REF! hatası veriyor."},
            {"app": "Mail", "badge": "14 PDF", "time": "09:28", "sender": "Satın Alma Ekibi", "msg": "Tedarikçilerin KDV ve vade farkları hâlâ tek tabloya geçmedi."},
            {"app": "WhatsApp", "badge": "ACİL", "time": "10:04", "sender": "Fabrika Müdürü", "msg": "Toplantı 10 dakika sonra, en kârlı teklif hangisi?!"},
        ]
        meter_mode, meter_label, meter_target, meter_badge = "hours", "MANUEL KIYAS SÜRESİ", 240, "4 SAAT KAYIP"
        velrix_title_html = 'Tek Tıkta Netlik:<br><span>8 Saniyede</span> Karar'
        velrix_rows = [
            {"title": "14 PDF Teklif Otomatik Okundu", "desc": "Birim fiyat, KDV, termin ve vade farkları ayrıştırıldı"},
            {"title": "En Kârlı Tedarikçi İşaretlendi", "desc": "Yıllık %18,4 maliyet avantajı tek ekranda"},
            {"title": "Yönetici Onayına Hazır Özet", "desc": "Sıfır manuel kopyala-yapıştır, sıfır hata"},
        ]
        impact_label, impact_val, impact_pct = "VELRIX HIZ ŞOKU", "4 SAAT → 8 SN", 98
    elif profile_id == "roi_awakening":
        chaos_kicker = "GÖRÜNMEZ ŞİRKET KANAMASI"
        chaos_title_html = 'Ekibiniz Günde <span class="accent-red">35 Dk</span><br>Sadece Evrak Arıyor'
        chaos_cards = [
            {"app": "Arşiv", "badge": "KAYIP", "time": "11:05", "sender": "Eski Mühendis PC", "msg": "Geçen yılın tedarikçi sözleşmesi hangi klasördeydi?"},
            {"app": "WhatsApp", "badge": "47+", "time": "11:19", "sender": "Operasyon Grubu", "msg": "Onay mesajı sohbetin 60 satır yukarısında kayboldu."},
            {"app": "Finans", "badge": "UYARI", "time": "11:40", "sender": "Aylık Verimlilik", "msg": "15 kişilik ekipte ayda 192 saat boşa gidiyor."},
        ]
        meter_mode, meter_label, meter_target, meter_badge = "money", "YILLIK GİZLİ ZARAR", 1420000, "SESSİZ KAYIP"
        velrix_title_html = 'Sızıntıyı Durdur:<br><span>%84 Zaman</span> Geri Kazan'
        velrix_rows = [
            {"title": "Kurum İçi Yapay Zeka Hafızası", "desc": "Tüm PDF, Excel ve sözleşmeler 2 saniyede bulunur"},
            {"title": "Akıllı Onay Akışları", "desc": "Kimde ne bekliyor tek panelde anlık takip"},
            {"title": "Veriniz Şirketinizde Kalır", "desc": "Kurumsal güvenlik ve rol bazlı yetkilendirme"},
        ]
        impact_label, impact_val, impact_pct = "NET VERİMLİLİK", "%84 TASARRUF", 96
    else:
        chaos_kicker = "HER ŞİRKETTEKİ AYNI KABUS"
        chaos_title_html = 'WhatsApp\'ta Kaybolan<br><span class="accent-red">Acil Onay</span> Krizi'
        chaos_cards = [
            {"app": "WhatsApp", "badge": "ACİL", "time": "14:02", "sender": "Bakım Şefi (Hat-3)", "msg": "Makine durdu! Yedek parça onayı bekliyoruz, üretim duruyor!"},
            {"app": "WhatsApp", "badge": "63 MSJ", "time": "14:11", "sender": "Genel Grup", "msg": "Onay mesajı çay-yemek ve kargo mesajlarının altında kayboldu..."},
            {"app": "Patron", "badge": "!", "time": "14:27", "sender": "Yönetim", "msg": "Bu hat neden hâlâ çalışmıyor? Kimin onayında takıldı?!"},
        ]
        meter_mode, meter_label, meter_target, meter_badge = "count", "KAÇIRILAN MESAJ", 63, "HAT DURDU"
        velrix_title_html = 'Fabrika WhatsApp\'la<br>Değil, <span>Velrix AI</span> ile Yönetilir'
        velrix_rows = [
            {"title": "Anlık Onay & Yetki Zinciri", "desc": "Talep doğru yöneticiye tek tıkla düşer, asla kaybolmaz"},
            {"title": "Belge & Arıza Geçmişi 2 Saniyede", "desc": "Eski çalışanın bilgisayarında dosya arama devri biter"},
            {"title": "7/24 Kesintisiz Operasyon Takibi", "desc": "Geciken onaylarda otomatik eskalasyon ve özet"},
        ]
        impact_label, impact_val, impact_pct = "OPERASYON HIZI", "10X DAHA HIZLI", 99

    # Gemini senaryosundan ozel UI verisi geldiyse uzerine yaz
    if script.get("cinema_cards") and isinstance(script["cinema_cards"], list) and len(script["cinema_cards"]) >= 2:
        chaos_cards = script["cinema_cards"][:3]
    if script.get("cinema_rows") and isinstance(script["cinema_rows"], list) and len(script["cinema_rows"]) >= 2:
        velrix_rows = script["cinema_rows"][:3]
    if script.get("cover_headline") and len(str(script["cover_headline"])) <= 18:
        impact_val = str(script["cover_headline"]).upper()

    # Kart giris zamanlarini Act 1 suresine yay
    sfx_events: list[tuple[float, str]] = [(0.05, "boom")]
    card_step = max(0.75, (laser_start - 1.1) / max(1, len(chaos_cards)))
    for i, c in enumerate(chaos_cards):
        at = round(0.45 + i * card_step, 2)
        c["appear_at"] = at
        sfx_events.append((at + 0.05, "ping"))

    sfx_events.append((laser_start, "whoosh"))
    sfx_events.append((laser_start + 0.35, "boom"))
    sfx_events.append((laser_end + 0.15, "chime"))
    sfx_events.append((body_dur - 0.15, "boom"))

    payload = {
        "total_dur": round(total_dur, 3),
        "body_dur": round(body_dur, 3),
        "laser_start": laser_start,
        "laser_end": laser_end,
        "emblem_uri": _img_to_data_uri(emblem_path),
        "full_logo_uri": _img_to_data_uri(full_logo),
        "top_tag": (script.get("profile_id") or "VELRIX AI").replace("_", " ").upper(),
        "chaos_kicker": chaos_kicker,
        "chaos_title_html": chaos_title_html,
        "chaos_cards": chaos_cards,
        "meter_mode": meter_mode,
        "meter_label": meter_label,
        "meter_target": meter_target,
        "meter_badge": meter_badge,
        "velrix_title_html": velrix_title_html,
        "dash_sub": title[:54],
        "velrix_rows": velrix_rows,
        "impact_label": impact_label,
        "impact_val": impact_val,
        "impact_pct": impact_pct,
        "tagline": brand["brand"]["tagline"],
        "cta_text": script.get("cta_text") or "Canlı demo için yoruma 'VELRIX' yaz",
        "handle": brand["brand"]["handle"],
        "website": brand["brand"]["website"],
        "word_timings": word_timings,
    }
    return payload, sfx_events


def render_cinema_commercial(script: dict[str, Any], out_mp4: Path, fps: int = 30) -> dict[str, Any]:
    """Playwright + HTML5 Canvas/CSS3 + Studio SFX + Word-Synced Altyazi ile 1080x1920 reklam filmi uretir."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg bulunamadi.")
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory(prefix="velrix_cinema_") as td:
        tmp = Path(td)
        vo_text = str(script.get("voiceover_tr") or "").strip()
        vo_wav, vo_dur, word_timings = synthesize_voice_with_timings(vo_text, tmp / "vo.wav")

        # Sure her videoda senaryo uzunluguna gore dogal olarak degisir (12-24 sn)
        body_dur = max(10.0, min(21.5, vo_dur + 0.55))
        outro_dur = 2.65
        total_dur = body_dur + outro_dur

        payload, sfx_events = _build_visual_payload(script, body_dur, total_dur, word_timings)
        mixed_wav = mix_commercial_audio(vo_wav, total_dur, sfx_events, tmp / "mixed.wav", tmp)

        html_path = tmp / "commercial.html"
        html_path.write_text(TEMPLATE_HTML, encoding="utf-8")

        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        ff_log = tmp / "ffmpeg.log"
        total_frames = int(round(total_dur * fps))

        with open(ff_log, "wb") as log_fh:
            ff_cmd = [
                "ffmpeg", "-y",
                "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(fps), "-i", "-",
                "-i", str(mixed_wav),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
                "-shortest", "-movflags", "+faststart",
                str(out_mp4),
            ]
            proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log_fh)
            assert proc.stdin is not None

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=["--disable-gpu-sandbox", "--no-sandbox"])
                page = browser.new_page(viewport={"width": 540, "height": 960}, device_scale_factor=2)
                page.goto(html_path.as_uri(), wait_until="load")
                page.evaluate("cfg => window.initCommercial(cfg)", payload)

                for f_idx in range(total_frames):
                    t = f_idx / float(fps)
                    page.evaluate("t => window.renderAt(t)", t)
                    jpg = page.screenshot(type="jpeg", quality=92)
                    proc.stdin.write(jpg)

                browser.close()

            proc.stdin.close()
            rc = proc.wait()
            if rc != 0:
                err_txt = ff_log.read_text(encoding="utf-8", errors="replace")[-350:]
                raise RuntimeError(f"FFmpeg sinema render hatasi ({rc}): {err_txt}")

        return {
            "video": str(out_mp4),
            "duration": round(total_dur, 2),
            "frames": total_frames,
            "words_synced": len(word_timings),
            "size_kb": round(out_mp4.stat().st_size / 1024.0, 1),
        }


if __name__ == "__main__":
    from core.autonomous_studio import generate_commercial_script, pick_topic_and_profile
    from core.qa_gate import evaluate_video

    profile_arg = sys.argv[1] if len(sys.argv) > 1 else "micro_shock_demo"
    topic, prof = pick_topic_and_profile(force_profile=profile_arg)
    script = generate_commercial_script(topic, prof)
    out_file = Path(f"output/studio_preview/Velrix_Cinema_Demo_{profile_arg}.mp4")
    info = render_cinema_commercial(script, out_file)
    qa = evaluate_video(out_file, script)
    print(f"[CinemaMotion] OK | {info['duration']}s | {info['frames']} kare | {info['size_kb']} KB | senkron_kelime={info['words_synced']} | QA={qa.get('score')}/10 ({'PASS' if qa.get('passed') else 'FAIL'})")
    print(f"  Video: {out_file.resolve()}")