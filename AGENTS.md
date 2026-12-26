# HelioTail · Windows UI quality

After adding or changing any UI banner, panel, badge, menu, dialog or window,
always check for blurry text, icons and images before marking it complete.

- Start with DPI awareness enabled before Tk creates the first window.
  Render at the target size. Avoid scaling screenshots or rasterized controls.
- Check Russian and English at 100%, 125% and 150%. Run
  `python -I -B tests/team_dpi_smoke.py` for Agent Teams. Extend the smoke
  coverage when adding a window or panel.
- Inspect actual native-size screenshots of the changed controls on synthetic
  data. Check for blur, pixelation, clipped text, overlap and hidden actions.
  Include enabled, disabled and long-label states. Repeat after any fixes.
- If different DPI monitors are available, move the window between them.
  Report which scales were native, which were simulated and any unverified
  cases. Geometry checks alone do not establish visual sharpness.
