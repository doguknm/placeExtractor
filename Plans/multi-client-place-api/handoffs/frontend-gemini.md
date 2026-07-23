Lane out of scope — no handoff needed.

Rationale (see `Plans/multi-client-place-api/frontend.md`): the website and iPhone app are
external clients the user builds separately, not deliverables of this plan. No new UI is defined.

One inline maintenance task belongs to the **backend** implementer, not to this lane:
once `X-API-Key` auth lands, the existing vanilla-JS SPA in `service/static/` will get 401 on
every call. Fix by adding the header to each `fetch` call, reading the key from a
`<meta name="x-api-key">` tag the FastAPI server injects at startup from the locally-configured
`PLACE_EXTRACTOR_API_KEY_WEB`. Dev-only convenience — do not ship a real key to a public origin.
