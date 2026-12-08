"""HTTP views backing the captcha step of the config flow.

Home Assistant's config flow dialog can only show plain form fields and
sanitized markdown text - it has no way to run an interactive drag widget
inside the dialog itself. So the two puzzle images are served from here,
plus a small self-contained HTML page (not run through the dialog's
markdown sanitizer at all) that lets the user actually slide the piece
over the background with a native <input type="range">, instead of having
to estimate a pixel offset by eye.
"""

from __future__ import annotations

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers.http import KEY_HASS

from .const import DOMAIN

_SOLVER_PAGE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Horwin captcha</title>
<style>
  body {{
    font-family: -apple-system, Roboto, Helvetica, Arial, sans-serif;
    margin: 0;
    padding: 16px;
    background: #111;
    color: #eee;
  }}
  h1 {{ font-size: 1.1rem; font-weight: 500; }}
  #stage {{
    position: relative;
    max-width: 100%;
    width: 620px;
    line-height: 0;
    border: 1px solid #444;
    touch-action: none;
  }}
  #background {{ display: block; width: 100%; height: auto; }}
  #piece {{
    position: absolute;
    top: 0;
    left: 0;
    display: block;
    height: 100%;
    width: auto;
    will-change: transform;
  }}
  #slider {{ width: 620px; max-width: 100%; margin-top: 16px; }}
  #readout {{
    font-size: 2rem;
    margin-top: 8px;
    font-variant-numeric: tabular-nums;
  }}
  button {{
    margin-top: 12px;
    padding: 10px 18px;
    font-size: 1rem;
    border-radius: 8px;
    border: none;
    background: #03a9f4;
    color: white;
  }}
  p {{ color: #bbb; max-width: 620px; }}
</style>
</head>
<body>
  <h1>Puzzleteil an die Lücke schieben</h1>
  <p>Zieh den Regler, bis das Teil in die Lücke im Hintergrundbild passt.
     Trag die angezeigte Zahl danach im Home-Assistant-Dialog beim Feld
     <b>gap_x</b> ein.</p>
  <div id="stage">
    <img id="background" src="{image_base}/original" alt="Hintergrund">
    <img id="piece" src="{image_base}/jigsaw" alt="Puzzleteil">
  </div>
  <input type="range" id="slider" min="0" max="0" value="0" step="1">
  <div id="readout">x = 0</div>
  <button id="copy">Zahl kopieren</button>

<script>
  const bg = document.getElementById('background');
  const piece = document.getElementById('piece');
  const slider = document.getElementById('slider');
  const readout = document.getElementById('readout');
  const copyBtn = document.getElementById('copy');

  function setupRange() {{
    if (!bg.naturalWidth || !piece.naturalWidth) return;
    const max = Math.max(0, bg.naturalWidth - piece.naturalWidth);
    slider.max = String(max);
    slider.value = String(Math.round(max / 2));
    update();
  }}

  function update() {{
    const scale = bg.clientWidth / bg.naturalWidth;
    const x = Number(slider.value);
    piece.style.transform = `translateX(${{x * scale}}px)`;
    readout.textContent = `x = ${{x}}`;
  }}

  bg.addEventListener('load', setupRange);
  piece.addEventListener('load', setupRange);
  slider.addEventListener('input', update);
  window.addEventListener('resize', update);

  copyBtn.addEventListener('click', () => {{
    navigator.clipboard?.writeText(slider.value);
    copyBtn.textContent = 'Kopiert!';
    setTimeout(() => {{ copyBtn.textContent = 'Zahl kopieren'; }}, 1200);
  }});
</script>
</body>
</html>
"""


class HorwinCaptchaImageView(HomeAssistantView):
    """Serves captcha images, or the interactive solver page, for a flow."""

    url = "/api/horwin/captcha/{flow_id}/{which}"
    name = "api:horwin:captcha"
    requires_auth = False

    async def get(self, request: web.Request, flow_id: str, which: str) -> web.Response:
        hass: HomeAssistant = request.app[KEY_HASS]
        cache = hass.data.get(DOMAIN, {}).get("captcha_cache", {})
        images = cache.get(flow_id)
        if not images:
            return web.Response(status=404)

        if which == "solve":
            html = _SOLVER_PAGE.format(image_base=f"/api/horwin/captcha/{flow_id}")
            return web.Response(text=html, content_type="text/html")

        if which not in images:
            return web.Response(status=404)
        return web.Response(body=images[which], content_type="image/png")


def async_register_captcha_view(hass: HomeAssistant) -> None:
    """Register the view once per HA run."""
    store = hass.data.setdefault(DOMAIN, {})
    if store.get("http_view_registered"):
        return
    hass.http.register_view(HorwinCaptchaImageView())
    store["http_view_registered"] = True


def store_captcha_images(
    hass: HomeAssistant, flow_id: str, original_png: bytes, jigsaw_png: bytes
) -> None:
    cache = hass.data.setdefault(DOMAIN, {}).setdefault("captcha_cache", {})
    cache[flow_id] = {"original": original_png, "jigsaw": jigsaw_png}


def discard_captcha_images(hass: HomeAssistant, flow_id: str) -> None:
    cache = hass.data.get(DOMAIN, {}).get("captcha_cache", {})
    cache.pop(flow_id, None)
