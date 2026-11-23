// Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"use strict";
/* Shared avatar SVG renderer. Used by the main app, the host screen, and the
   join screen, so all three draw the same look from one place. */

const AVATAR_HATS = {
  cap: '<path d="M10 14a10 8 0 0 1 20 0z" fill="#522498" stroke="#fff" stroke-width="1"/><rect x="18" y="13" width="17" height="3" rx="1.5" fill="#522498" stroke="#fff" stroke-width="1"/>',
  grad: '<path d="M4 11l16-6 16 6-16 6z" fill="#111" stroke="#fff" stroke-width="1"/><path d="M12 15v4c0 2 16 2 16 0v-4" fill="#111" stroke="#fff" stroke-width="1"/>',
  crown: '<path d="M10 15l2-9 5 5 3-7 3 7 5-5 2 9z" fill="#f5c542" stroke="#8a6a00" stroke-width="1"/>',
};

/**
 * outfitsCatalog: the {id: {shirt, hat}} map from GET /api/outfits, or the
 * app's cached copy of it. Missing/unknown ids fall back to the plain shirt.
 */
function drawAvatar(outfitId, outfitsCatalog, cls = "") {
  const o = (outfitsCatalog && outfitsCatalog[outfitId]) || { shirt: "#522498", hat: null };
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 40 40");
  svg.setAttribute("class", `avatar ${cls}`);
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML =
    `<path d="M4 40c0-9 7-13 16-13s16 4 16 13z" fill="${o.shirt}" stroke="#fff" stroke-width="1"/>` +
    '<circle cx="20" cy="17" r="8" fill="#f1c9a5"/>' +
    '<circle cx="17" cy="17" r="1.2" fill="#111"/><circle cx="23" cy="17" r="1.2" fill="#111"/>' +
    '<path d="M16.5 21c2 2 5 2 7 0" stroke="#111" stroke-width="1.2" fill="none" stroke-linecap="round"/>' +
    (o.hat ? AVATAR_HATS[o.hat] : "");
  return svg;
}
