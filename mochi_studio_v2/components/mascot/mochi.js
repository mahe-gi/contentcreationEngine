/**
 * MochiTeaches — Reusable Articulated Fox Mascot Rig (Mochi)
 * Independently animated SVG parts: head, body, left/right ears, left/right eyes,
 * eyelids, eyebrows, mouth, left/right arms, feet, fluffy white-tipped tail,
 * vermilion scarf (tail flutter), deep navy teacher jacket, optional held prop (seed / brush).
 *
 * Palette:
 *   Orange fur: #E98940 / shade #C96A27
 *   Warm cream: #FFF9EF
 *   Deep navy outfit: #25374A
 *   Vermilion scarf: #C23B2B
 *   Charcoal ink: #2D2926
 */
(function (global) {
  function createMochiSVG(idPrefix) {
    const p = idPrefix || "mochi";
    return `
      <svg id="${p}-svg" viewBox="0 0 380 440" width="380" height="440" overflow="visible">
        <defs>
          <radialGradient id="${p}-fur" cx="42%" cy="32%" r="68%">
            <stop offset="0%" stop-color="#f6a65d" />
            <stop offset="65%" stop-color="#e98940" />
            <stop offset="100%" stop-color="#cc6f29" />
          </radialGradient>
          <radialGradient id="${p}-tailGrad" cx="35%" cy="30%" r="75%">
            <stop offset="0%" stop-color="#f7ad68" />
            <stop offset="70%" stop-color="#e98940" />
            <stop offset="100%" stop-color="#c66622" />
          </radialGradient>
          <linearGradient id="${p}-robe" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="#314962" />
            <stop offset="100%" stop-color="#1e2d3d" />
          </linearGradient>
          <radialGradient id="${p}-seedGlow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stop-color="#fff7c2" stop-opacity="0.95" />
            <stop offset="55%" stop-color="#f2bd55" stop-opacity="0.45" />
            <stop offset="100%" stop-color="#f2bd55" stop-opacity="0" />
          </radialGradient>
        </defs>

        <!-- Contact shadow on ground -->
        <ellipse id="${p}-shadow" cx="190" cy="408" rx="94" ry="18" fill="#2d2926" opacity="0.22" />

        <!-- Fluffy white-tipped tail -->
        <g id="${p}-tail" style="transform-origin: 242px 342px;">
          <path d="M226 348 C295 344 352 292 346 218 C320 232 294 260 278 278 C258 302 238 318 220 326 Z"
                fill="url(#${p}-tailGrad)" stroke="#2d2926" stroke-width="7" stroke-linejoin="round" />
          <path d="M312 246 C329 232 342 222 346 218 C348 242 338 268 320 282 C310 270 306 258 312 246 Z"
                fill="#fff9ef" stroke="#2d2926" stroke-width="0" />
          <path d="M312 246 C328 232 342 222 346 218 C348 242 338 268 320 282"
                fill="none" stroke="#2d2926" stroke-width="6.5" stroke-linejoin="round" />
        </g>

        <!-- Feet -->
        <g id="${p}-feet">
          <ellipse id="${p}-foot-l" cx="152" cy="396" rx="28" ry="16" fill="#fff9ef" stroke="#2d2926" stroke-width="6.5" />
          <ellipse id="${p}-foot-r" cx="228" cy="396" rx="28" ry="16" fill="#fff9ef" stroke="#2d2926" stroke-width="6.5" />
          <line x1="145" y1="392" x2="145" y2="404" stroke="#d5c6b0" stroke-width="3" stroke-linecap="round" />
          <line x1="159" y1="392" x2="159" y2="404" stroke="#d5c6b0" stroke-width="3" stroke-linecap="round" />
          <line x1="221" y1="392" x2="221" y2="404" stroke="#d5c6b0" stroke-width="3" stroke-linecap="round" />
          <line x1="235" y1="392" x2="235" y2="404" stroke="#d5c6b0" stroke-width="3" stroke-linecap="round" />
        </g>

        <!-- Body & traditional deep navy teacher outfit -->
        <g id="${p}-body" style="transform-origin: 190px 380px;">
          <path d="M116 392 C104 316 122 260 158 240 L222 240 C258 260 276 316 264 392 Z"
                fill="url(#${p}-robe)" stroke="#2d2926" stroke-width="7" stroke-linejoin="round" />
          <!-- White inner collar + cream chest tuft -->
          <path d="M162 244 L190 296 L218 244 Z" fill="#fff9ef" stroke="#2d2926" stroke-width="5" stroke-linejoin="round" />
          <path d="M150 250 L190 326 L230 250" fill="none" stroke="#456482" stroke-width="6" stroke-linecap="round" />
          <!-- Gold sash obi accent -->
          <path d="M118 332 Q190 348 262 332 L264 352 Q190 368 116 352 Z" fill="#e9b949" stroke="#2d2926" stroke-width="5.5" />
          <circle cx="190" cy="346" r="10" fill="#c23b2b" stroke="#2d2926" stroke-width="4.5" />

          <!-- Vermilion scarf + fluttering tail -->
          <g id="${p}-scarf">
            <g id="${p}-scarf-tail" style="transform-origin: 146px 262px;">
              <path d="M148 260 C116 276 102 312 108 334 C122 330 134 314 148 286 Z"
                    fill="#c23b2b" stroke="#2d2926" stroke-width="6" stroke-linejoin="round" />
              <line x1="118" y1="316" x2="112" y2="330" stroke="#93281d" stroke-width="4" stroke-linecap="round" />
            </g>
            <path d="M132 238 Q190 264 248 238 Q254 258 244 268 Q190 290 136 268 Q126 258 132 238 Z"
                  fill="#c23b2b" stroke="#2d2926" stroke-width="6.5" stroke-linejoin="round" />
            <path d="M146 252 Q190 272 234 252" fill="none" stroke="#e05847" stroke-width="4" stroke-linecap="round" opacity="0.65" />
          </g>

          <!-- Left arm -->
          <g id="${p}-arm-l" style="transform-origin: 132px 274px;">
            <path d="M134 268 C104 282 88 308 98 326 C112 336 132 322 146 296"
                  fill="url(#${p}-robe)" stroke="#2d2926" stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round" />
            <circle cx="104" cy="318" r="19" fill="#fff9ef" stroke="#2d2926" stroke-width="6" />
          </g>

          <!-- Right arm + optional held glowing seed -->
          <g id="${p}-arm-r" style="transform-origin: 248px 274px;">
            <path d="M246 268 C276 282 292 308 282 326 C268 336 248 322 234 296"
                  fill="url(#${p}-robe)" stroke="#2d2926" stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round" />
            <circle cx="276" cy="318" r="19" fill="#fff9ef" stroke="#2d2926" stroke-width="6" />
            <g id="${p}-hand-seed" transform="translate(278,292)" opacity="1">
              <circle cx="0" cy="0" r="36" fill="url(#${p}-seedGlow)" />
              <ellipse cx="0" cy="2" rx="11" ry="14" fill="#d9a13b" stroke="#2d2926" stroke-width="4.5" transform="rotate(-18)" />
              <path d="M-2 -12 Q4 -20 12 -15 Q5 -10 -2 -12 Z" fill="#76966a" stroke="#2d2926" stroke-width="3" />
            </g>
          </g>
        </g>

        <!-- Head group (tilts, nods, bounces!) -->
        <g id="${p}-head" style="transform-origin: 190px 218px;">
          <!-- Left ear -->
          <g id="${p}-ear-l" style="transform-origin: 132px 132px;">
            <path d="M108 152 L88 52 C88 46 96 44 102 48 L164 106 Z"
                  fill="url(#${p}-fur)" stroke="#2d2926" stroke-width="7" stroke-linejoin="round" />
            <path d="M114 134 L102 72 L148 106 Z" fill="#f7d5c2" />
            <path d="M98 62 L92 48" stroke="#2d2926" stroke-width="0" />
          </g>
          <!-- Right ear -->
          <g id="${p}-ear-r" style="transform-origin: 248px 132px;">
            <path d="M272 152 L292 52 C292 46 284 44 278 48 L216 106 Z"
                  fill="url(#${p}-fur)" stroke="#2d2926" stroke-width="7" stroke-linejoin="round" />
            <path d="M266 134 L278 72 L232 106 Z" fill="#f7d5c2" />
          </g>

          <!-- Main rounded head -->
          <path d="M84 180 C84 114 128 88 190 88 C252 88 296 114 296 180 C296 226 254 258 190 258 C126 258 84 226 84 180 Z"
                fill="url(#${p}-fur)" stroke="#2d2926" stroke-width="7" />

          <!-- Subtle forehead cream blaze -->
          <path d="M174 118 Q190 100 206 118 Q198 148 190 162 Q182 148 174 118 Z" fill="#ffd9a8" opacity="0.45" />

          <!-- Cheek fur tufts & cream muzzle -->
          <path d="M88 182 C112 170 156 178 190 202 C224 178 268 170 292 182 C290 228 248 256 190 256 C132 256 90 228 88 182 Z"
                fill="#fff9ef" />
          <path d="M88 194 L72 198 L88 210 L76 218 L96 222" fill="#e98940" stroke="#2d2926" stroke-width="5.5" stroke-linejoin="round" />
          <path d="M292 194 L308 198 L292 210 L304 218 L284 222" fill="#e98940" stroke="#2d2926" stroke-width="5.5" stroke-linejoin="round" />

          <!-- Soft sakura blush cheeks -->
          <ellipse cx="128" cy="204" rx="18" ry="10" fill="#f1b8bf" opacity="0.78" />
          <ellipse cx="252" cy="204" rx="18" ry="10" fill="#f1b8bf" opacity="0.78" />

          <!-- Eyebrows -->
          <path id="${p}-brow-l" d="M140 144 Q154 134 168 142" fill="none" stroke="#694633" stroke-width="5.5" stroke-linecap="round" />
          <path id="${p}-brow-r" d="M212 142 Q226 134 240 144" fill="none" stroke="#694633" stroke-width="5.5" stroke-linecap="round" />

          <!-- Eyes + expressive sparkle -->
          <g id="${p}-eyes" style="transform-origin: 190px 176px;">
            <g id="${p}-eye-l">
              <ellipse cx="154" cy="174" rx="13" ry="15" fill="#2d2926" />
              <circle cx="159" cy="168" r="5" fill="#fff9ef" />
              <circle cx="149" cy="180" r="2.5" fill="#fff9ef" opacity="0.7" />
            </g>
            <g id="${p}-eye-r">
              <ellipse cx="226" cy="174" rx="13" ry="15" fill="#2d2926" />
              <circle cx="231" cy="168" r="5" fill="#fff9ef" />
              <circle cx="221" cy="180" r="2.5" fill="#fff9ef" opacity="0.7" />
            </g>
          </g>

          <!-- Happy curved eyes (shown during amazed/celebrate) -->
          <g id="${p}-eyes-happy" opacity="0">
            <path d="M140 176 Q154 160 168 176" fill="none" stroke="#2d2926" stroke-width="6.5" stroke-linecap="round" />
            <path d="M212 176 Q226 160 240 176" fill="none" stroke="#2d2926" stroke-width="6.5" stroke-linecap="round" />
          </g>

          <!-- Tiny black fox nose -->
          <path d="M180 198 Q190 192 200 198 Q196 208 190 210 Q184 208 180 198 Z" fill="#2d2926" />

          <!-- Mouth variants -->
          <path id="${p}-mouth-smile" d="M174 218 Q182 226 190 216 Q198 226 206 218" fill="none" stroke="#2d2926" stroke-width="5" stroke-linecap="round" />
          <ellipse id="${p}-mouth-wow" cx="190" cy="224" rx="10" ry="12" fill="#b84a3d" stroke="#2d2926" stroke-width="4.5" opacity="0" />
        </g>
      </svg>
    `;
  }

  /** Attach subtle organic idle animations across [0, totalDur] */
  function applyIdleAnimations(tl, p, totalDur) {
    const breathReps = Math.max(1, Math.floor(totalDur / 1.5) - 1);
    const tailReps = Math.max(1, Math.floor(totalDur / 0.85) - 1);
    const scarfReps = Math.max(1, Math.floor(totalDur / 1.2) - 1);

    tl.to(`#${p}-body`, { scaleY: 1.028, scaleX: 0.988, duration: 1.45, yoyo: true, repeat: breathReps, ease: "sine.inOut" }, 0);
    tl.to(`#${p}-tail`, { rotation: 8.5, duration: 0.82, yoyo: true, repeat: tailReps, ease: "sine.inOut" }, 0);
    tl.to(`#${p}-scarf-tail`, { rotation: 6, duration: 1.15, yoyo: true, repeat: scarfReps, ease: "sine.inOut" }, 0);

    // Natural ear twitches
    for (let t = 2.8; t < totalDur - 1.2; t += 5.4) {
      tl.to(`#${p}-ear-l`, { rotation: -9, duration: 0.12, ease: "power2.out" }, t);
      tl.to(`#${p}-ear-l`, { rotation: 0, duration: 0.18, ease: "power2.inOut" }, t + 0.13);
      if (t + 2.4 < totalDur - 0.8) {
        tl.to(`#${p}-ear-r`, { rotation: 8, duration: 0.12, ease: "power2.out" }, t + 2.4);
        tl.to(`#${p}-ear-r`, { rotation: 0, duration: 0.18, ease: "power2.inOut" }, t + 2.53);
      }
    }

    // Natural blinks
    for (let t = 1.6; t < totalDur - 0.6; t += 3.3) {
      tl.to(`#${p}-eyes`, { scaleY: 0.08, duration: 0.07, ease: "power1.in" }, t);
      tl.to(`#${p}-eyes`, { scaleY: 1.0, duration: 0.09, ease: "power1.out" }, t + 0.08);
    }
  }

  /** Set Mochi's expression deterministically at time t */
  function setExpression(tl, p, mode, t) {
    if (mode === "amazed" || mode === "wow") {
      tl.to(`#${p}-mouth-smile`, { opacity: 0, duration: 0.1 }, t);
      tl.to(`#${p}-mouth-wow`, { opacity: 1, scale: 1.1, duration: 0.14 }, t);
      tl.to(`#${p}-brow-l`, { y: -8, duration: 0.18 }, t);
      tl.to(`#${p}-brow-r`, { y: -8, duration: 0.18 }, t);
      tl.to(`#${p}-eyes`, { opacity: 1, scale: 1.08, duration: 0.16 }, t);
      tl.to(`#${p}-eyes-happy`, { opacity: 0, duration: 0.1 }, t);
    } else if (mode === "celebrate" || mode === "happy") {
      tl.to(`#${p}-eyes`, { opacity: 0, duration: 0.1 }, t);
      tl.to(`#${p}-eyes-happy`, { opacity: 1, duration: 0.12 }, t);
      tl.to(`#${p}-mouth-smile`, { opacity: 1, duration: 0.1 }, t);
      tl.to(`#${p}-mouth-wow`, { opacity: 0, duration: 0.1 }, t);
      tl.to(`#${p}-brow-l`, { y: -5, duration: 0.16 }, t);
      tl.to(`#${p}-brow-r`, { y: -5, duration: 0.16 }, t);
    } else if (mode === "curious" || mode === "thinking") {
      tl.to(`#${p}-eyes`, { opacity: 1, scale: 1, duration: 0.12 }, t);
      tl.to(`#${p}-eyes-happy`, { opacity: 0, duration: 0.1 }, t);
      tl.to(`#${p}-brow-l`, { y: -6, rotation: -6, duration: 0.2 }, t);
      tl.to(`#${p}-brow-r`, { y: 1, rotation: 4, duration: 0.2 }, t);
      tl.to(`#${p}-head`, { rotation: 6, duration: 0.3, ease: "sine.inOut" }, t);
    } else {
      tl.to(`#${p}-eyes`, { opacity: 1, scale: 1, duration: 0.14 }, t);
      tl.to(`#${p}-eyes-happy`, { opacity: 0, duration: 0.12 }, t);
      tl.to(`#${p}-mouth-smile`, { opacity: 1, duration: 0.12 }, t);
      tl.to(`#${p}-mouth-wow`, { opacity: 0, duration: 0.12 }, t);
      tl.to(`#${p}-brow-l`, { y: 0, rotation: 0, duration: 0.18 }, t);
      tl.to(`#${p}-brow-r`, { y: 0, rotation: 0, duration: 0.18 }, t);
      tl.to(`#${p}-head`, { rotation: 0, duration: 0.25, ease: "sine.inOut" }, t);
    }
  }

  global.MochiRig = {
    createMochiSVG,
    applyIdleAnimations,
    setExpression,
  };
})(window);
