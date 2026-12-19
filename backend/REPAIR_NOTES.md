# Skillgrah repair notes — 19 December 2026

## Confirmed defects repaired

1. **Duplicate wordmark in header and footer.** The logo link had the visible text `Skillgrah` followed by a horizontal logo image that already contains the `Skillgrah` wordmark. The link now contains only the image, whose alternative text provides its accessible name.
2. **Repeated footer tagline.** The horizontal logo already includes “Skills at Your Home”; the footer paragraph repeated the same tagline. The paragraph now only states the launch location.
3. **Category filter chip did not clear.** Explore displays the category chip under the logical key `category`, but the actual form select is named `cat`. The chip handler now maps `category` to `cat` before clearing the field and re-running filters.
4. **Stale JavaScript cache risk.** Public pages now request a versioned `app.js` URL so a browser is less likely to keep an older script after the repair is installed.

## Validation performed in this packaging environment

- `node --check assets/app.js` — passed.
- `node --check tests-js/frontend.test.js` — passed.
- HTML local-reference audit — passed.
- Web manifest JSON parse and icon-file checks — passed.
- Favicon SVG XML parse — passed.
- Added two jsdom regression tests: single wordmark per header/footer link; category chip clears both selector and URL state.

The jsdom runtime tests and full Flask suite were not executed in this packaging environment because project dependencies are not installed here. Run `npm test` and `python -m pytest -v` in the existing local environment after extracting this package.

## Notes about the supplied saved HTML

The saved browser page also contains an inspector extension's injected script and hidden input. Those are browser-extension additions in the saved copy, not Skillgrah application source code.
